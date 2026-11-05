"""Phase 4: build summary.csv, the chart and REPORT.md. Every number comes from results.csv.

  python -m lfe.report [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics as st
import sys
from collections import defaultdict

from .common import DATASETS, RESULTS, ROOT, TASK_TYPES, load_config
from .models import FRONTIER_MAX_TOKENS as FRONTIER_MAX
from .models import MAX_TOKENS as QWEN_MAX
from .run_eval import out_dir

ORDER = ["qwen3.5-4b-base", "qwen3.5-4b-lattanye-lora", "gpt-5.5-zeroshot", "gpt-5.5-3shot"]
OURS = "qwen3.5-4b-lattanye-lora"


def combine(d) -> None:
    """Concatenate results/runs/<model>.csv into results/results.csv."""
    from .run_eval import FIELDS
    parts = sorted((d / "runs").glob("*.csv"))
    with open(d / "results.csv", "w", newline="") as out:
        w = csv.DictWriter(out, fieldnames=FIELDS)
        w.writeheader()
        for p in parts:
            with open(p) as f:
                w.writerows(csv.DictReader(f))


def load(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["score"] = float(r["score"])
        r["serious_error"] = int(r["serious_error"])
        r["invalid_json"] = int(r["invalid_json"])
        r["truncated"] = int(r.get("truncated") or 0)
        r["cost_usd"] = float(r["cost_usd"])
    return rows


def reprice_gpu(rows, usd_per_hour: float) -> None:
    """Qwen cost is batch GPU time divided by tasks, so it can be recomputed at the price actually
    billed. Every Qwen row is priced the same way, whatever price was set when it ran."""
    for r in rows:
        if r.get("latency_note") == "batch wall time / tasks" and not str(r["model"]).startswith("gpt"):
            r["cost_usd"] = float(r["latency_s"]) * usd_per_hour / 3600


def summarise(rows):
    full = [r for r in rows if r["run"] == "full"]
    g = defaultdict(list)
    for r in full:
        g[(r["model"], r["task_type"])].append(r)
        g[(r["model"], "ALL")].append(r)
    summary = []
    models = [m for m in ORDER if any(r["model"] == m for r in full)] + sorted({r["model"] for r in full} - set(ORDER))
    for m in models:
        per_type = []
        for tt in TASK_TYPES + ["ALL"]:
            rs = g.get((m, tt), [])
            if not rs:
                continue
            n = len(rs)
            score = sum(r["score"] for r in rs) / n
            if tt != "ALL":
                per_type.append(score)
            summary.append({
                "model": m, "task_type": tt, "n_tasks": n,
                "score": round(score, 4) if tt != "ALL" else round(sum(per_type) / len(per_type), 4),
                "score_micro": round(score, 4),
                "serious_errors_per_1000": round(1000 * sum(r["serious_error"] for r in rs) / n, 1),
                # a reply with no parseable JSON cannot have a serious error, so also report the rate among answers
                "serious_errors_per_1000_answered": round(1000 * sum(r["serious_error"] for r in rs) /
                                                          max(1, n - sum(r["invalid_json"] + r["truncated"] for r in rs)), 1),
                "invalid_json_per_1000": round(1000 * sum(r["invalid_json"] for r in rs) / n, 1),
                "truncated_per_1000": round(1000 * sum(r["truncated"] for r in rs) / n, 1),
                "cost_per_1000_tasks_usd": round(1000 * sum(r["cost_usd"] for r in rs) / n, 4),
                "api_errors": sum(1 for r in rs if r["error"]),
            })
    return summary


def variance(rows):
    out = {}
    for m in {r["model"] for r in rows}:
        means = []
        for run in sorted({r["run"] for r in rows if r["model"] == m and r["run"].startswith("var")}):
            rs = [r for r in rows if r["model"] == m and r["run"] == run]
            means.append(sum(r["score"] for r in rs) / len(rs))
        if len(means) >= 2:
            out[m] = {"runs": len(means), "mean": round(st.mean(means), 4), "stdev": round(st.stdev(means), 4),
                      "min": round(min(means), 4), "max": round(max(means), 4)}
    return out


def chart(summary, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pts = [s for s in summary if s["task_type"] == "ALL"]
    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    for s in pts:
        c = s["cost_per_1000_tasks_usd"] or 1e-6
        ours = s["model"] == OURS
        ax.scatter([c], [100 * s["score"]], s=90, color="#c8102e" if ours else "#555555", zorder=3)
        ax.annotate(f"{s['model']}\n{100 * s['score']:.1f}%, {s['serious_errors_per_1000']:.0f} serious/1k",
                    (c, 100 * s["score"]), textcoords="offset points", xytext=(8, -4), fontsize=7)
    others = sorted([s for s in pts if s["model"] != OURS], key=lambda s: s["cost_per_1000_tasks_usd"])
    if len(others) >= 2:
        ax.plot([s["cost_per_1000_tasks_usd"] or 1e-6 for s in others], [100 * s["score"] for s in others],
                color="#999999", alpha=0.4, lw=1, zorder=1)
    base = next((s for s in pts if s["model"] == "qwen3.5-4b-base"), None)
    ours = next((s for s in pts if s["model"] == OURS), None)
    if base and ours:
        ax.annotate("", xy=(ours["cost_per_1000_tasks_usd"], 100 * ours["score"]),
                    xytext=(base["cost_per_1000_tasks_usd"], 100 * base["score"]),
                    arrowprops={"arrowstyle": "->", "color": "#c8102e"})
    ax.set_xscale("log")
    ax.set_xlabel("Cost to run 1,000 held-out tasks (USD, log scale)")
    ax.set_ylabel("Score (mean across reported task types, %)")
    ax.set_ylim(0, 100)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(path)


def table(summary, tt):
    lines = ["| Model | Score | Serious errors / 1k | Serious / 1k answered | Invalid JSON / 1k | Truncated / 1k | Cost / 1k tasks (USD) | Tasks |",
             "|---|---|---|---|---|---|---|---|"]
    for s in summary:
        if s["task_type"] == tt:
            lines.append(f"| {s['model']} | {100 * s['score']:.1f}% | {s['serious_errors_per_1000']:.1f} | "
                         f"{s['serious_errors_per_1000_answered']:.1f} | "
                         f"{s['invalid_json_per_1000']:.1f} | {s['truncated_per_1000']:.1f} | "
                         f"{s['cost_per_1000_tasks_usd']:.4f} | {s['n_tasks']} |")
    return "\n".join(lines)


def losses(summary, rows):
    """Every task type, and every individual task, where our model is not the best."""
    out = []
    for tt in TASK_TYPES + ["ALL"]:
        ss = {s["model"]: s for s in summary if s["task_type"] == tt}
        if OURS not in ss:
            continue
        for m, s in ss.items():
            if m == OURS:
                continue
            if s["score"] > ss[OURS]["score"]:
                out.append(f"- {tt}: {m} scores {100 * s['score']:.1f}% against our {100 * ss[OURS]['score']:.1f}%.")
            if s["serious_errors_per_1000"] < ss[OURS]["serious_errors_per_1000"]:
                out.append(f"- {tt}: {m} makes fewer serious errors ({s['serious_errors_per_1000']:.1f} against our "
                           f"{ss[OURS]['serious_errors_per_1000']:.1f} per 1,000).")
    full = defaultdict(dict)
    for r in rows:
        if r["run"] == "full":
            full[r["task_id"]][r["model"]] = r["score"]
    worse = defaultdict(int)
    for tid, sc in full.items():
        if OURS in sc and any(v > sc[OURS] for m, v in sc.items() if m != OURS):
            worse[tid.split("-heldout")[0]] += 1
    if worse:
        out.append("- Individual held-out tasks where at least one other model scored higher than ours: " +
                   ", ".join(f"{k} {v}" for k, v in sorted(worse.items())) + ".")
    return out or ["- Our model is at least as good as every other model on every task type and on serious errors."]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    d = out_dir(args.dry_run)
    combine(d)
    rows = load(d / "results.csv")
    if not args.dry_run and any(r["model_version"] == "mock" for r in rows):
        print("STOPPED: results.csv contains mock rows; refusing to build a report from them", file=sys.stderr)
        return 1
    cfg = load_config()
    reprice_gpu(rows, cfg["models"]["gpu"]["usd_per_hour"])
    summary = summarise(rows)
    with open(d / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)
    var = variance(rows)
    chart(summary, d / "cost_vs_score.png")

    leak = json.loads((RESULTS / "leakage.json").read_text()) if (RESULTS / "leakage.json").exists() else {}
    prov_p = ROOT / "adapter" / "PROVENANCE.json"
    prov = json.loads(prov_p.read_text()) if prov_p.exists() else {}
    versions = sorted({(r["model"], r["model_version"], r["setting"]) for r in rows})
    dates = sorted({r["date"][:10] for r in rows})
    notes = (d / "notes.md").read_text() if (d / "notes.md").exists() else ""
    serving = json.loads((d / "serving_path.json").read_text()) if (d / "serving_path.json").exists() else {}
    decisions = json.loads((DATASETS / "decisions.json").read_text()) if (DATASETS / "decisions.json").exists() else {}
    reported = sorted({r["task_type"] for r in rows})

    md = []
    if args.dry_run:
        md += ["# DRY RUN: mock models, not real results", ""]
    ver = cfg.get("experiment", {}).get("version", "v1")
    md += [f"# Post-training Qwen3.5-4B on South African public-finance tasks ({ver})", "",
           *([f"This is {ver}, planned in PLAN_V2.md before any {ver} model ran. v1's results are in v1/results/REPORT.md. "
              "v2 changes: training answers include a 'work' field (each check written out, generated by code from the "
              "same rules as the labels); payroll training uses varied ID, account and date formats, none of which appear "
              "in held-out; a fresh seed and split, so the held-out municipalities and payrolls are new; and an "
              "entity-held dev set for validation. Graders, serious-error definitions and hyperparameters are unchanged. "
              "Every model, including GPT-5.5, received the same prompt asking for the work field.", ""] if ver != "v1" else []),
           "Generated by `python -m lfe.report` from `results/results.csv`. No number in this report was typed by hand.", "",
           "## Method", "",
           f"{len(reported)} task types with deterministically checkable answers: "
           f"{len([t for t in reported if t != 't4_payroll'])} built from public South African data"
           + (" and one from a synthetic payroll generator" if "t4_payroll" in reported else "") + ". "
           "Base Qwen3.5-4B was adapted with LoRA "
           "supervised fine-tuning on training examples whose answers come only from the source data or the "
           "generator. No frontier model produced any label or training answer. All models saw the same prompt; "
           "GPT-5.5 was also run with three worked examples from the training set.", "",
           f"Models and versions: " + "; ".join(f"{m} = {v} ({s})" for m, v, s in versions) + ".",
           f"Run dates (UTC): {', '.join(dates)}. Temperature {cfg['eval']['temperature']}.",
           "",
           f"Thinking and reasoning settings differ between the models, and this matters for the comparison: "
           f"Qwen3.5-4B (base and adapted) ran with thinking off (chat template argument enable_thinking=false, "
           f"up to {QWEN_MAX} output tokens). GPT-5.5 ran with reasoning on, reasoning_effort="
           f"{cfg['eval']['frontier_reasoning_effort']}, up to {FRONTIER_MAX} output tokens including reasoning tokens. "
           "A reply cut off at its token limit is counted as truncated, separately from invalid JSON, and scores zero.",
           "",
           f"GPU: {cfg['models']['gpu']['type']} at ${cfg['models']['gpu']['usd_per_hour']}/hour. "
           f"GPT-5.5 priced at ${cfg['models']['frontier']['usd_per_1m_input_tokens']} / "
           f"${cfg['models']['frontier']['usd_per_1m_output_tokens']} per million input / output tokens.",
           "Qwen cost is GPU time for the batch divided by tasks, at the hourly price RunPod billed for the pod "
           "(GPU plus disk); GPT-5.5 cost is tokens times the published price.", ""]
    if serving:
        md += [f"Serving path for the adapted model: {serving['description']}."
               + (f" vLLM's LoRA path failed with: {serving['lora_error']}" if serving.get("lora_error") else "")
               + " The unmerged adapter is what was pushed to Hugging Face; merged weights were kept local.", ""]
    if prov:
        md += [f"Adapter: {prov.get('hub_repo')} at commit {prov.get('hub_commit')}, code {prov.get('git_commit', '')[:12]}, "
               f"seed {prov.get('seed')}, {prov.get('n_train')} training and {prov.get('n_val')} validation examples "
               f"({prov.get('dropped_too_long', 0)} longer than {cfg['train']['max_seq_len']} tokens were left out), "
               f"final train loss {prov.get('final_train_loss')}, final validation loss {prov.get('final_eval_loss')}.", "",
               f"Qwen3.5-4B is multimodal (a language model with a vision encoder; its text layers mix Gated DeltaNet "
               f"and gated full-attention layers). It was loaded with {prov.get('loader')}. LoRA was applied to "
               f"{len(prov.get('lora_modules', []))} text-model projections only: the full-attention q, k, v and o "
               "projections and the FFN gate, up and down projections. Vision modules, DeltaNet projections and the "
               "multi-token-prediction head were not adapted. vLLM ran the model in language-model-only mode.", ""]
    md += ["## Data and splits", "", (DATASETS / "README.md").read_text() if (DATASETS / "README.md").exists() else "", "",
           *([f"Pre-registered before any model ran: {decisions['rule']}. Result: t2_audit {decisions['t2_audit']} "
              f"({decisions['t2_heldout_reports']} held-out reports). This report covers {len(reported)} task types: "
              f"{', '.join(reported)}.", ""] if decisions else []),
           "## Graders and serious errors", "", (ROOT / "SERIOUS_ERRORS.md").read_text(), "",
           "Scores: numeric match within 0.5% (t1), exact class match (t2), mean F1 over flag types (t3, t4). "
           f"The overall score is the unweighted mean of the {len(reported)} task types reported.", "",
           "A reply without parseable JSON, or cut off at the token limit, scores zero but cannot be judged for a "
           "serious error. So a model that fails to answer can show fewer serious errors per 1,000 tasks than one that "
           "answers every task; the 'per 1k answered' column divides by the replies that could be judged. "
           "On t3 and t4 a single missed or wrong flag makes the whole reply a serious error.", "",
           "## Results", "", "### All task types", "", table(summary, "ALL"), ""]
    for tt in TASK_TYPES:
        if any(s["task_type"] == tt for s in summary):
            md += [f"### {tt}", "", table(summary, tt), ""]
        elif decisions.get("t2_audit") == "dropped" and tt == "t2_audit":
            md += [f"### {tt}", "", "Dropped before any model ran, under the pre-registered rule above.", ""]
        else:
            md += [f"### {tt}", "", "No results for this task type.", ""]
    md += ["![cost versus score](cost_vs_score.png)", "",
           "## Where the adapted model loses", "", *losses(summary, rows), "",
           "## Variance", "", f"Score on the same random sample across repeated runs:", "",
           "| Model | Runs | Mean | Std dev | Min | Max |", "|---|---|---|---|---|---|",
           *[f"| {m} | {v['runs']} | {100 * v['mean']:.1f}% | {100 * v['stdev']:.2f} pts | {100 * v['min']:.1f}% | {100 * v['max']:.1f}% |"
             for m, v in sorted(var.items())], "",
           "## Leakage check", "",
           f"Passed: {leak.get('passed')}. Entity overlaps: {len(leak.get('entity_overlap', []))}. "
           f"Near-duplicate inputs (Jaccard 0.8 or more): {len(leak.get('near_duplicates', []))}.", "",
           "## Limitations", "",
           "- t4_payroll is entirely synthetic. Held-out payrolls use different generator settings from training, "
           "but the task still measures rule application on generated data, not detection of real payroll fraud.",
           "- t3_budget labels are two stated variance rules applied to published budget and audited figures. A flag "
           "means the item meets a rule, not that anything was wrong. It replaced a procurement task before any model "
           "ran, because the eTenders data had too few usable award records.",
           "- t2_audit removes the Opinion and Basis for opinion sections and masks outcome words in the rest, but the "
           "findings that remain still correlate with the outcome by design. Where an outcome class is defined by a "
           "section's presence (for example emphasis of matter items), that section's heading is a direct cue.",
           "- Each model ran once on the full suite at temperature 0; variance was measured on a sample only.",
           "- The suite is a few hundred tasks from one country's public data. It is evidence about these tasks, "
           "not about public finance work in general.",
           "- This is a new experiment on public data. It is not a reproduction of Lattanye's May 2026 research, which "
           "used different data and methods.", ""]
    if notes:
        md += ["## Run notes", "", notes]
    (d / "REPORT.md").write_text("\n".join(md))
    print(f"wrote {d / 'REPORT.md'}, {d / 'summary.csv'}, {d / 'cost_vs_score.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

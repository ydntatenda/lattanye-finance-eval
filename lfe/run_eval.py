"""Run one model setting over the held-out suite and grade it.

  python -m lfe.run_eval --model base|adapted|frontier|frontier_fewshot [--dry-run]

Serving the adapter: the serve_smoke probe first tries vLLM's LoRA support. If vLLM cannot load
the adapter on this architecture, it merges the adapter into the base weights (PEFT
merge_and_unload) and serves the merged model with no LoRA, in language-model-only mode. The
path that worked is saved to serving_path.json and eval_adapted uses the same path.

Each setting runs once on the full suite, plus three runs on a fixed random sample of
tasks to measure variance. Rows are written to results/runs/<model>.csv (one file per model, so
models can run at the same time); the report combines them into results/results.csv. Raw
replies are kept in results/replies/. A setting that already has rows is skipped, so reruns resume.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .common import DATA_ROOT, DATASETS, ROOT, GateError, load_config, read_jsonl, rng, write_jsonl
from .graders import grade

FIELDS = ["model", "model_version", "setting", "task_id", "task_type", "run", "score", "serious_error",
          "serious_error_type", "invalid_json", "truncated", "finish_reason", "input_tokens", "output_tokens", "latency_s", "latency_note",
          "cost_usd", "error", "date"]
NAMES = {"base": "qwen3.5-4b-base", "adapted": "qwen3.5-4b-lattanye-lora",
         "frontier": "gpt-5.5-zeroshot", "frontier_fewshot": "gpt-5.5-3shot"}


def out_dir(dry: bool) -> Path:
    return DATA_ROOT / ("results_dryrun" if dry else "results")


def existing(path: Path, name: str) -> set[str]:
    if not path.exists():
        return set()
    with open(path) as f:
        return {r["run"] for r in csv.DictReader(f) if r["model"] == name}


def fewshot_examples(cfg) -> dict[str, list[dict]]:
    train = read_jsonl(DATASETS / "train.jsonl")
    shots = {}
    for tt in {r["task_type"] for r in train}:
        rs = sorted([r for r in train if r["task_type"] == tt], key=lambda r: len(r["messages"][1]["content"]))
        shots[tt] = rs[: cfg["eval"]["fewshot_examples"]]
    return shots


SERVING_LABEL = {"lora": "LoRA adapter loaded by vLLM",
                 "merged": "adapter merged into the base weights (PEFT merge_and_unload), served without LoRA"}


def serving_file(dry: bool) -> Path:
    return out_dir(dry) / "serving_path.json"


def backend(cfg, which: str, dry: bool, adapter_path: str | None = None, serving: str = "lora"):
    adapter_name = adapter_path or "adapter"
    if which == "adapted":
        if not (DATA_ROOT / adapter_name / "adapter_config.json").exists():
            raise GateError(f"{DATA_ROOT / adapter_name} not found. Run training first.")
        if serving == "merged":
            from .merge_adapter import merged_dir
            md = merged_dir(adapter_name)
            if not (md / "MERGED.json").exists():
                # merge in a separate process so its GPU memory is released before vLLM starts
                r = subprocess.run([sys.executable, "-m", "lfe.merge_adapter", "--adapter", adapter_name,
                                    *(["--dry-run"] if dry else [])], cwd=ROOT)
                if r.returncode != 0:
                    raise GateError(f"merging {adapter_name} into the base model failed")
    if dry:
        from .models import MockBackend
        if which == "adapted" and serving == "lora" and os.environ.get("LFE_FAKE_LORA_FAIL"):
            raise RuntimeError("simulated: vLLM cannot load LoRA adapters for this architecture")
        acc = {"base": 0.3, "adapted": 0.75, "frontier": 0.6, "frontier_fewshot": 0.65}[which]
        tag = f" [{SERVING_LABEL[serving]}]" if which == "adapted" else ""
        return MockBackend(cfg, NAMES[which], acc), "mock" + tag
    if which in ("base", "adapted"):
        from .models import VLLMBackend
        hf_id = cfg["models"]["base_qwen"]["hf_id"]
        if which == "base":
            b = VLLMBackend(cfg)
            return b, f"{hf_id} [{b.mode}]"
        if serving == "lora":
            b = VLLMBackend(cfg, adapter_path=str(DATA_ROOT / adapter_name))
        else:
            from .merge_adapter import merged_dir
            b = VLLMBackend(cfg, model_path=str(merged_dir(adapter_name)))
        return b, f"{hf_id} + {adapter_name} {adapter_version(adapter_name)}, {SERVING_LABEL[serving]} [{b.mode}]"
    from .models import OpenAIBackend
    return OpenAIBackend(cfg), cfg["models"]["frontier"]["openai_model"]


def make_row(name, version, setting, run, task, rep, now) -> dict:
    """One results.csv row. A reply cut off at the token limit counts as truncated, not as invalid JSON."""
    g = grade(task, rep["text"])
    truncated = rep.get("finish_reason") == "length"
    return {"model": name, "model_version": version, "setting": setting, "task_id": task["task_id"],
            "task_type": task["task_type"], "run": run, "score": round(g["score"], 4),
            "serious_error": int(g["serious_error"]), "serious_error_type": g["serious_error_type"],
            "invalid_json": int(g["serious_error_type"] == "invalid_json" and not truncated),
            "truncated": int(truncated), "finish_reason": rep.get("finish_reason", ""),
            "input_tokens": rep["input_tokens"], "output_tokens": rep["output_tokens"],
            "latency_s": round(rep["latency_s"], 3), "latency_note": rep["latency_note"],
            "cost_usd": f"{rep['cost_usd']:.6f}", "error": rep["error"], "date": now}


def adapter_version(adapter_name: str = "adapter") -> str:
    p = DATA_ROOT / adapter_name / "PROVENANCE.json"
    return json.loads(p.read_text()).get("hub_commit", "local") if p.exists() else "local"


def record_serving(adapter_name: str, path: str, dry: bool, push: bool) -> None:
    """Write the serving path into the adapter's PROVENANCE.json (and the Hugging Face copy of
    that file only; the merged weights are never uploaded)."""
    p = DATA_ROOT / adapter_name / "PROVENANCE.json"
    prov = json.loads(p.read_text()) if p.exists() else {}
    prov["serving_path"] = path
    prov["serving_path_description"] = SERVING_LABEL[path]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(prov, indent=1))
    if push and not dry and prov.get("hub_repo"):
        try:
            from huggingface_hub import HfApi
            HfApi().upload_file(path_or_fileobj=str(p), path_in_repo="PROVENANCE.json", repo_id=prov["hub_repo"],
                                repo_type="model", commit_message=f"serving path: {path}")
        except Exception as e:  # noqa: BLE001
            print(f"warning: could not update PROVENANCE.json on Hugging Face ({e}); the local copy is updated")


def probe_auto(cfg, args) -> int:
    """Try serving with vLLM LoRA; if that fails, merge and serve the merged weights.
    Each attempt runs in its own process so a failed vLLM load cannot hold GPU memory."""
    base_cmd = [sys.executable, "-m", "lfe.run_eval", "--model", "adapted", "--probe", str(args.probe),
                *(["--adapter-path", args.adapter_path] if args.adapter_path else []),
                *(["--dry-run"] if args.dry_run else [])]
    lora = subprocess.run(base_cmd + ["--serving", "lora"], cwd=ROOT, capture_output=True, text=True)
    print(lora.stdout, end="")
    if lora.returncode == 0:
        chosen, err = "lora", ""
    else:
        err = (lora.stderr or lora.stdout).strip().splitlines()[-1:] or ["unknown error"]
        err = err[0][:400]
        print(f"vLLM could not serve the LoRA adapter ({err}); falling back to merged weights")
        merged = subprocess.run(base_cmd + ["--serving", "merged"], cwd=ROOT, capture_output=True, text=True)
        print(merged.stdout, end="")
        if merged.returncode != 0:
            raise GateError("serving failed on both paths. LoRA: " + err + " | merged: " +
                            ((merged.stderr or merged.stdout).strip().splitlines() or ["unknown"])[-1][:400])
        chosen = "merged"
    sf = serving_file(args.dry_run)
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps({"path": chosen, "description": SERVING_LABEL[chosen], "decided_on": args.adapter_path or "adapter",
                              "lora_error": err}, indent=1))
    record_serving(args.adapter_path or "adapter", chosen, args.dry_run, push=False)
    print(f"serving path: {SERVING_LABEL[chosen]} (saved to {sf.name}; eval_adapted will use it)")
    return 0


def probe(cfg, args, held) -> int:
    """Serving check: load the model (and adapter) exactly as the real run will, push a few
    held-out tasks through generation and the grader, and print the results. Writes nothing."""
    if args.model == "adapted" and args.serving == "auto":
        return probe_auto(cfg, args)
    tasks = rng(cfg["seed"], "probe").sample(held, min(args.probe, len(held)))
    b, version = backend(cfg, args.model, args.dry_run, args.adapter_path,
                         args.serving if args.serving != "auto" else "lora")
    if hasattr(b, "check_lengths"):
        b.check_lengths(tasks)
    replies = b.run(tasks, None)
    by_id = {t["task_id"]: t for t in tasks}
    print(f"probe of {version}:")
    for rep in replies:
        row = make_row(NAMES[args.model], version, "probe", "probe", by_id[rep["task_id"]], rep, "")
        print(f"  {row['task_id']}: score {row['score']}, finish {row['finish_reason']}, "
              f"invalid_json {row['invalid_json']}, reply starts {rep['text'][:80]!r}")
    if all(not r["text"].strip() for r in replies):
        raise GateError("the adapter loaded but every reply was empty")
    print("probe passed: the adapter loads, generates and grades end to end")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=list(NAMES))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--adapter-path", help="adapter folder relative to the repo, e.g. adapter_smoke")
    ap.add_argument("--probe", type=int, default=0,
                    help="run N held-out tasks end to end and print the grades; nothing is written to results")
    ap.add_argument("--serving", choices=["auto", "lora", "merged"], default="auto",
                    help="how to serve the adapter; auto = the path the serve_smoke probe chose")
    args = ap.parse_args(argv)
    cfg = load_config()
    held = read_jsonl(DATASETS / "heldout.jsonl")
    if args.probe:
        return probe(cfg, args, held)
    name = NAMES[args.model]
    out = out_dir(args.dry_run)
    out.mkdir(exist_ok=True)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    csv_path = out / "runs" / f"{name}.csv"
    done = existing(csv_path, name)

    sample = rng(cfg["seed"], "variance").sample(held, min(cfg["eval"]["variance_sample_size"], len(held)))
    plan = [("full", held)] + [(f"var{i}", sample) for i in range(1, cfg["eval"]["variance_runs"] + 1)]
    plan = [(run, ts) for run, ts in plan if run not in done]
    if not plan:
        print(f"{name}: already complete, skipping")
        return 0

    serving = None
    if args.model == "adapted":
        serving = args.serving
        if serving == "auto":
            sf = serving_file(args.dry_run)
            if not sf.exists():
                raise GateError("no serving_path.json; run the serve_smoke probe first so the serving path is decided")
            serving = json.loads(sf.read_text())["path"]
        print(f"serving the adapter as: {SERVING_LABEL[serving]}")
    b, version = backend(cfg, args.model, args.dry_run, args.adapter_path, serving or "lora")
    if hasattr(b, "check_lengths"):
        b.check_lengths(held)
    shots = fewshot_examples(cfg) if args.model == "frontier_fewshot" else None
    setting = "3-shot" if shots else "zero-shot"
    if args.model.startswith("frontier"):
        setting += f", reasoning {cfg['eval']['frontier_reasoning_effort']}"
    else:
        setting += ", thinking off"
    by_id = {t["task_id"]: t for t in held}
    new_file = not csv_path.exists()
    with open(csv_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for run, tasks in plan:
            replies = b.run(tasks, shots)
            # an API failure (rate limit, server error) is not a model answer: retry those tasks, and if any
            # still fail, write nothing for this run and stop, so no API error is ever scored as a wrong answer
            for _ in range(3):
                failed = [r["task_id"] for r in replies if r.get("error")]
                if not failed:
                    break
                print(f"{name} {run}: {len(failed)} API errors, retrying them after a pause")
                time.sleep(60)
                again = {r["task_id"]: r for r in b.run([by_id[i] for i in failed], shots)}
                replies = [again.get(r["task_id"], r) for r in replies]
            failed = [r for r in replies if r.get("error")]
            if failed:
                raise GateError(f"{len(failed)} API errors in {name} {run} after retries (first: {failed[0]['error'][:120]}). "
                                "Nothing was written for this run; rerun to resume.")
            write_jsonl(out / "replies" / f"{name}_{run}.jsonl", replies)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for rep in replies:
                t = by_id[rep["task_id"]]
                w.writerow(make_row(name, version, setting, run, t, rep, now))
            f.flush()
            print(f"{name} {run}: {len(replies)} tasks graded")
    if args.model == "adapted":
        record_serving(args.adapter_path or "adapter", serving, args.dry_run, push=True)
    if getattr(b, "temperature_supported", True) is False:
        (out / "notes.md").open("a").write(f"- {name}: the API rejected temperature, so it ran with the default.\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GateError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        sys.exit(1)

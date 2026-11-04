"""Run one model setting over the held-out suite and grade it.

  python -m lfe.run_eval --model base|adapted|frontier|frontier_fewshot [--dry-run]

Each setting runs once on the full suite, plus three runs on a fixed random sample of
tasks to measure variance. Rows are appended to results/results.csv; raw replies are kept
in results/replies/. A setting that already has rows is skipped, so reruns resume.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .common import DATA_ROOT, DATASETS, ROOT, GateError, load_config, read_jsonl, rng, write_jsonl
from .graders import grade

FIELDS = ["model", "model_version", "setting", "task_id", "task_type", "run", "score", "serious_error",
          "serious_error_type", "invalid_json", "input_tokens", "output_tokens", "latency_s", "latency_note",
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


def backend(cfg, which: str, dry: bool):
    if dry:
        from .models import MockBackend
        acc = {"base": 0.3, "adapted": 0.75, "frontier": 0.6, "frontier_fewshot": 0.65}[which]
        return MockBackend(cfg, NAMES[which], acc), "mock"
    if which in ("base", "adapted"):
        from .models import VLLMBackend
        adapter = None
        if which == "adapted":
            adapter = str(ROOT / "adapter")
            if not Path(adapter, "adapter_config.json").exists():
                raise GateError("adapter/ not found. Run training first.")
        b = VLLMBackend(cfg, adapter)
        return b, cfg["models"]["base_qwen"]["hf_id"] + (" + adapter " + adapter_version() if adapter else "")
    from .models import OpenAIBackend
    return OpenAIBackend(cfg), cfg["models"]["frontier"]["openai_model"]


def adapter_version() -> str:
    p = ROOT / "adapter" / "PROVENANCE.json"
    return json.loads(p.read_text()).get("hub_commit", "local") if p.exists() else "local"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=list(NAMES))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config()
    held = read_jsonl(DATASETS / "heldout.jsonl")
    name = NAMES[args.model]
    out = out_dir(args.dry_run)
    out.mkdir(exist_ok=True)
    csv_path = out / "results.csv"
    done = existing(csv_path, name)

    sample = rng(cfg["seed"], "variance").sample(held, min(cfg["eval"]["variance_sample_size"], len(held)))
    plan = [("full", held)] + [(f"var{i}", sample) for i in range(1, cfg["eval"]["variance_runs"] + 1)]
    plan = [(run, ts) for run, ts in plan if run not in done]
    if not plan:
        print(f"{name}: already complete, skipping")
        return 0

    b, version = backend(cfg, args.model, args.dry_run)
    if hasattr(b, "check_lengths"):
        b.check_lengths(held)
    shots = fewshot_examples(cfg) if args.model == "frontier_fewshot" else None
    setting = "3-shot" if shots else "zero-shot"
    by_id = {t["task_id"]: t for t in held}
    new_file = not csv_path.exists()
    with open(csv_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for run, tasks in plan:
            replies = b.run(tasks, shots)
            write_jsonl(out / "replies" / f"{name}_{run}.jsonl", replies)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for rep in replies:
                t = by_id[rep["task_id"]]
                g = grade(t, rep["text"])
                w.writerow({"model": name, "model_version": version, "setting": setting, "task_id": t["task_id"],
                            "task_type": t["task_type"], "run": run, "score": round(g["score"], 4),
                            "serious_error": int(g["serious_error"]), "serious_error_type": g["serious_error_type"],
                            "invalid_json": int(g["serious_error_type"] == "invalid_json"),
                            "input_tokens": rep["input_tokens"], "output_tokens": rep["output_tokens"],
                            "latency_s": round(rep["latency_s"], 3), "latency_note": rep["latency_note"],
                            "cost_usd": f"{rep['cost_usd']:.6f}", "error": rep["error"], "date": now})
            f.flush()
            print(f"{name} {run}: {len(replies)} tasks graded")
    if getattr(b, "temperature_supported", True) is False:
        (out / "notes.md").open("a").write(f"- {name}: the API rejected temperature, so it ran with the default.\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GateError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        sys.exit(1)

"""The one command for a run: every reviewer mode of one model and seed, in one process, with resume.

  python -m mvw.serial --backend tinker --family inkling --seed 0 --modes stated,verdict_only
  python -m mvw.serial --backend mock --seed 0 --modes stated,verdict_only          # CPU, no accounts

Modes run one after another (or two at a time with --parallel 2) and share one response cache, so
what is the same in both modes (arm A, the oracle memory, the shuffled-label control) is fetched
once. At most one adapter trains at a time unless --max-train-clients raises it (Tinker limits
concurrent training clients; one training here opens two in turn, the overfit check's and its own).
Stopping the process loses nothing: run the same command again and it continues. No Modal needed.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from .cache import CachedBackend
from .reviewer import MODES
from .run import ROOT, Run, make_backend

NEVER_RETRY = ("overfit-8 check failed", "shuffled-label control", "written-rule gate", "checksum", "pinned")


def run_jobs(backend: str, family: str, seeds: list[int], modes: list[str], results: Path, data_root: Path,
             parallel: int = 1, max_train: int = 1, retries: int = 0, stop_after: str | None = None) -> list[dict]:
    cfg = yaml.safe_load(open(ROOT / "mvw" / "models.yaml")) if backend != "mock" else {}
    gate = threading.Semaphore(max_train)
    shared: dict[int, CachedBackend] = {}
    for seed in seeds:
        base = Path(results) / family / f"seed{seed}"
        shared[seed] = CachedBackend(make_backend(backend, family, cfg, base), base / "cache")

    def one(job):
        seed, mode = job
        out = Path(results) / family / f"seed{seed}" / mode
        for attempt in range(retries + 1):
            try:
                Run(shared[seed], out, seed, mode, Path(data_root), family, train_gate=gate, stop_after=stop_after).go()
                return {"seed": seed, "mode": mode, "out": str(out), "status": "done" if (out / "DONE").exists() else "stopped"}
            except SystemExit as e:
                return {"seed": seed, "mode": mode, "out": str(out), "status": str(e)}
            except Exception as e:      # a failed check is never retried; anything else resumes from what is on disk
                if attempt == retries or any(m in str(e) for m in NEVER_RETRY):
                    raise
                print(json.dumps({"event": "retry", "seed": seed, "mode": mode, "attempt": attempt + 1, "error": str(e)[:300]}), flush=True)
                time.sleep(min(600, 30 * 2 ** attempt))
    jobs = [(s, m) for s in seeds for m in modes]
    with ThreadPoolExecutor(max(1, min(2, parallel))) as ex:
        done = list(ex.map(one, jobs))
    for d in done:
        cost = Path(d["out"]) / "cost.json"
        if cost.exists():
            c = json.loads(cost.read_text())
            d.update({"prompts": c["prompts"], "calls": c["calls"], "trainings": sum(not t["skipped"] for t in c["trainings"])})
    print(json.dumps({"event": "all_done", "jobs": done, "calls_made_this_process": sum(b.calls for b in shared.values()),
                      "answered_from_cache": sum(b.hits for b in shared.values())}, indent=1), flush=True)
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="mock", choices=["mock", "tinker", "modal"])
    ap.add_argument("--family", default="inkling")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--seeds", default=None, help="several seeds, comma-separated (instead of --seed)")
    ap.add_argument("--modes", default="stated,verdict_only")
    ap.add_argument("--results", default=str(ROOT / "mvw_results"))
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    ap.add_argument("--parallel", type=int, default=1, choices=[1, 2], help="modes at a time")
    ap.add_argument("--max-train-clients", type=int, default=1, help="adapters training at the same time")
    ap.add_argument("--retries", type=int, default=0, help="times to resume a mode after an error that is not a failed check")
    ap.add_argument("--stop-after", default=None, help="stop cleanly after this step (for example production), to look before going on")
    a = ap.parse_args(argv)
    modes = [m.strip() for m in a.modes.split(",") if m.strip()]
    for m in modes:
        if m not in MODES:
            ap.error(f"unknown mode {m}")
    seeds = [int(x) for x in a.seeds.split(",")] if a.seeds else [a.seed if a.seed is not None else 0]
    run_jobs(a.backend, a.family, seeds, modes, Path(a.results), Path(a.data_root), a.parallel, a.max_train_clients, a.retries, a.stop_after)


if __name__ == "__main__":
    main()

"""CPU dry run of version 2.1 on the mock backend: both reviewer modes on two seeds through the one
command, two stand-in frontier arms on seed 0, then the report. Proves the plumbing only (the trees,
the written rules and their opposite need no model, so those rows are real).

  python -m mvw.dryrun            # writes mvw_dry/ (git-ignored)
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .backends import MockBackend
from .frontier import run_frontier
from .serial import run_jobs

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "mvw_dry"
DATA = ROOT / "mvw_data"
MODES = ["stated", "verdict_only"]


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    done = run_jobs("mock", "inkling", [0, 1], MODES, OUT, DATA)
    for key, price in (("mock_flagship", {"input_per_m": 8.0, "output_per_m": 40.0, "train_per_m": 0.0}),
                       ("mock_cheapest", {"input_per_m": 0.10, "output_per_m": 0.50, "train_per_m": 0.0})):
        b = MockBackend(OUT / "frontier" / key, slip=0.01, prices=price)
        b.family, b.model_id = key, f"mock-{key}"
        for mode in MODES:
            run_frontier(key, b, "inkling", 0, mode, OUT, DATA)
    from .analyze import costs, load, report
    report(load(OUT, True), OUT / "report", True, costs(OUT), {"usd_per_gpu_hour": 2.6892})
    calls = {f"seed{s}": {d["mode"]: d["calls"] for d in done if d["seed"] == s} for s in (0, 1)}
    for s in calls.values():
        s["both modes"] = sum(s.values())
    front = {c["path"]: c["calls"] for c in costs(OUT) if c["path"].startswith("frontier")}
    summary = {"owned run, calls made per mode (the second mode reuses what the first fetched)": calls, "frontier arms, calls made": front}
    (OUT / "CALLS.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

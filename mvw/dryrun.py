"""CPU dry run of the whole experiment on the mock backend: three stand-in families, three
seeds, the clean-reviewer condition, arm E, then the report. Proves the plumbing only.

  python -m mvw.dryrun            # writes mvw_dry/ (git-ignored)
"""
from __future__ import annotations

import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .backends import MockBackend
from .memory import Memory
from .run import Run

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "mvw_dry"
DATA = ROOT / "mvw_data"


def one(job):
    fam, seed, noise, arms, curve = job
    out = OUT / fam / f"seed{seed}_noise{int(noise * 100)}"
    b = MockBackend(out, slip={"gemma": 0.03, "qwen": 0.05, "inkling": 0.02}[fam])
    b.family, b.model_id = fam, f"mock-{fam}"
    Run(b, out, seed, noise, DATA, arms, curve, fam).go()
    return str(out)


def frontier(seed):
    out = OUT / "frontier" / "mock_flagship" / f"seed{seed}"
    b = MockBackend(out, slip=0.01)
    b.family, b.model_id = "mock_flagship", "mock-frontier"
    r = Run(b, out, seed, 0.10, DATA, arms="E", curve=[], family="mock_flagship")
    r.cost["E"] = {"gen_usd": 0.0, "train_usd": 0.0, "gen_calls": 0, "train_tokens": 0, "gpu_s": 0.0}
    r.evaluate("E", 0, None, None, sets=("later", "inst_b"))
    r.evaluate("E", 6, Memory.load(OUT / "gemma" / f"seed{seed}_noise10" / "memory_B", 6), None, sets=("later",))
    r.finish({})


if __name__ == "__main__":
    shutil.rmtree(OUT, ignore_errors=True)
    jobs = [(f, s, 0.10, "ABCD", list(range(7))) for f in ("gemma", "qwen", "inkling") for s in (0, 1, 2)]
    jobs += [(f, 0, 0.0, "BD", [0, 6]) for f in ("gemma", "qwen", "inkling")]
    with ProcessPoolExecutor(2) as ex:
        for o in ex.map(one, jobs):
            print("done", o)
    for s in (0, 1, 2):
        frontier(s)
    from .analyze import load, report
    report(load(OUT, True), OUT / "report", True)

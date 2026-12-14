"""Arm E: a rented frontier model given arm B's memory files (from the primary owned family).
State 0 is the frontier model with the best harness and no memory; state N gives it the memory as
it stood after round N. Institution B has no memory of its own, so it is scored once, at state 0."""
from __future__ import annotations

from pathlib import Path

from .backends import APIBackend
from .memory import Memory
from .run import Run


def run_frontier(fcfg: dict, key: str, seed: int, noise: float, mem_dir: Path, out: Path, data_root: Path,
                 states=(0, 1, 2, 3, 4, 5, 6)) -> None:
    b = APIBackend(fcfg["provider"], fcfg["model_id"], {"input_per_m": float(fcfg["input_per_m"]), "output_per_m": float(fcfg["output_per_m"])},
                   thinking_budget=fcfg.get("thinking_budget"), reasoning_effort=fcfg.get("reasoning_effort"))
    b.model_id = fcfg["model_id"]
    r = Run(b, out, seed, noise, data_root, arms="E", curve=[], family=key)
    r.cost["E"] = {"gen_usd": 0.0, "train_usd": 0.0, "gen_calls": 0, "train_tokens": 0, "gpu_s": 0.0}
    r.evaluate("E", 0, None, None, sets=("later", "inst_b"))
    for st in [x for x in states if x > 0]:
        r.evaluate("E", st, Memory.load(mem_dir, st), None, sets=("later",), corrections=None)
    r.finish({})

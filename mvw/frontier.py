"""Frontier arms (after the owned arms have finished, on API credits). A rented model is given the
same reviews as the owned model: the same notes and retrieval, rules it distils itself, the same
out-of-sample check on later reviews, and the same held-out cases. Its arm is F in the rows.

  python -m mvw.frontier --key anthropic_flagship --family inkling --seed 0 --modes stated,verdict_only
  python -m mvw.frontier --key anthropic_cheapest --family inkling --seed 0 --modes stated,verdict_only

--family is the owned run whose reviews are used (it must have finished). The unchanging start of
every prompt is marked for the provider's prompt cache. Like every run, it resumes when started again."""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from . import harness
from .cache import CachedBackend
from .run import ROOT, Run


def run_frontier(key: str, backend, family: str, seed: int, mode: str, results: Path, data_root: Path) -> Path:
    owned = Path(results) / family / f"seed{seed}" / mode
    if not (owned / "DONE").exists():
        raise SystemExit(f"the owned run {owned} has not finished; the frontier arm uses its reviews")
    base = Path(results) / "frontier" / key / f"{family}_seed{seed}"
    b = backend if isinstance(backend, CachedBackend) else CachedBackend(backend, base / "cache")
    Run(b, base / mode, seed, mode, Path(data_root), family=key, reviews_from=owned, source_family=family).go()
    return base / mode


def main(argv=None):
    from .backends import APIBackend, MockBackend
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True, help="an entry under frontier: in mvw/models.yaml")
    ap.add_argument("--family", default="inkling")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--modes", default="stated,verdict_only")
    ap.add_argument("--results", default=str(ROOT / "mvw_results"))
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    ap.add_argument("--backend", default="api", choices=["api", "mock"])
    a = ap.parse_args(argv)
    base = Path(a.results) / "frontier" / a.key / f"{a.family}_seed{a.seed}"
    if a.backend == "mock":
        b = MockBackend(base, slip=0.01, prices={"input_per_m": 8.0, "output_per_m": 40.0, "train_per_m": 0.0})
        b.family, b.model_id = a.key, f"mock-{a.key}"
    else:
        f = yaml.safe_load(open(ROOT / "mvw" / "models.yaml"))["frontier"][a.key]
        if f.get("skip"):
            raise SystemExit(f"{a.key} is marked skip in models.yaml: {f['skip']}")
        if not APIBackend.has_key(f["provider"]):
            raise SystemExit(f"no API key for {f['provider']} in the environment")
        b = APIBackend(f["provider"], f["model_id"], {"input_per_m": float(f["input_per_m"]), "output_per_m": float(f["output_per_m"])},
                       thinking_budget=f.get("thinking_budget"), reasoning_effort=f.get("reasoning_effort"), cache_prefix=harness.prefix())
        b.family = a.key
    shared = CachedBackend(b, base / "cache")
    for mode in [m.strip() for m in a.modes.split(",") if m.strip()]:
        print("done", run_frontier(a.key, shared, a.family, a.seed, mode, Path(a.results), Path(a.data_root)))


if __name__ == "__main__":
    main()

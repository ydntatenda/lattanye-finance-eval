"""Check that the baselines, run through the method interface and the jail, give the published
numbers of the asking experiment's no-model track (mvw/ASK_IDEAL_RESULTS.json; mvw/PLAN_ASK.md).

    python -m swarm.reproduce --seeds 0-199        # about 12 minutes on 2 cores

Each seed's data is built by mvw.data.build, each method is run by the evaluator's own two-process
path (swarm/episodes.py), and the runs are summarised by mvw.ask_ideal.summarise, the code that
made the published file. The largest difference from any published number is printed.

These are numbers for an ideal learner that knows the template families: a ceiling with no
language model, not a model result."""
from __future__ import annotations

import argparse
import json
import tempfile

from mvw import ask_ideal

from . import contract, evaluate, sandbox

METHODS = {"PASSIVE": "passive", "RANDOM": "random_order", "INFOGAIN": "infogain"}
PUBLISHED = contract.ROOT / "mvw" / "ASK_IDEAL_RESULTS.json"


def runs(seeds: list[int], procs: int, data_root: str) -> list[dict]:
    """The same record per seed that mvw.ask_ideal.one_seed makes, with the methods run through the interface."""
    c = contract.load()
    files, insts = contract.method_files(contract.ROOT, c), [{"key": str(s), "root": data_root, "seed": s, "rng_seed": s, "practice": None} for s in seeds]
    res = {pol: evaluate.run(insts, files, m, c["evaluator"], sandbox.isolation(), True, 86400, procs) for pol, m in METHODS.items()}
    return [{"seed": s, "written_rules": res["PASSIVE"][str(s)]["written_rules"], "acc": {pol: res[pol][str(s)]["acc"] for pol in METHODS},
             "reviewed_lines": {pol: res[pol][str(s)]["reviewed_lines"] for pol in METHODS}} for s in seeds]


def largest_difference(a, b) -> float:
    """Over every number two nested records share. Raises if their shapes differ."""
    if isinstance(a, dict):
        assert a.keys() == b.keys(), (sorted(a), sorted(b))
        return max((largest_difference(a[k], b[k]) for k in a), default=0.0)
    if isinstance(a, list):
        assert len(a) == len(b)
        return max((largest_difference(x, y) for x, y in zip(a, b)), default=0.0)
    return abs(a - b) if isinstance(a, (int, float)) and not isinstance(a, bool) else float(a != b)


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", default="0-199")
    ap.add_argument("--procs", type=int, default=2)
    a = ap.parse_args(argv)
    lo, _, hi = a.seeds.partition("-")
    seeds = list(range(int(lo), int(hi or lo) + 1))
    with tempfile.TemporaryDirectory() as d:
        got = runs(seeds, a.procs, d)
    pub = json.loads(PUBLISHED.read_text())
    out = {"seeds": a.seeds, "isolation": sandbox.isolation(), "what": "ideal template learner, no language model: a ceiling, not a model result"}
    theirs = {r["seed"]: r for r in pub["runs_on_the_experiment_seeds"]}
    shared = [r for r in got if r["seed"] in theirs]
    if shared:
        out["largest_difference_per_seed_runs"] = max(largest_difference(r, theirs[r["seed"]]) for r in shared)
        out["per_seed_runs_compared"] = [r["seed"] for r in shared]
    if seeds == pub["summary"]["seeds"]:
        out["largest_difference_summary_of_200_seeds"] = largest_difference(ask_ideal.summarise(got), pub["summary"])
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    main()

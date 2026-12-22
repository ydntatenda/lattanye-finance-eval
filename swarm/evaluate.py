"""The evaluator: the only thing that scores a method, and the only thing whose word counts.

    python -m swarm.evaluate --candidate <worktree> --method <name> --tier screen|sealed --agent <id> --claim <n>

Run it from the pinned checkout (`python -m swarm.hub list` shows where the hub is; contract.json
in it names the checkout). For every call, in this order:

  1. The candidate is compared, file by file, with the pinned manifest. Anything changed, added or
     deleted outside methods/ gets it rejected, and the rejection is recorded.
  2. Only the candidate's methods/*.py are read. They are put in a fresh jail with the trusted
     runner (swarm/sandbox.py). The scorer, the data and the reviewer never enter the jail, and
     nothing else of the candidate is used.
  3. The method reviews and answers each institution over the two-process protocol
     (swarm/episodes.py), within a time limit.
  4. screen: the 40 development institutions. Returns the reviewed cases needed to reach the
     target, the accuracy table by rule family, the seed noise, and what the method did on the
     ordinary lines (accuracy, wrong "changed" answers, and whether the guard holds).
     sealed: two blocks, each with its own 40 sealed seeds of the development practice and its
     own 40 institutions with contrary practice (swarm/contrary.py). Returns, for each block, two
     rounded numbers, whether the guard held and whether the block confirms; and accepted or not.
     Nothing else.
  5. One `evaluation` entry and its cost go to the ledger in a single write.

The headline is mvw/PLAN_ASK.md's, on rule families K2 + K3: each institution's target is the
written rules' score plus 80% of the gain the trusted PASSIVE shows at 300 reviewed cases; a
method's cost there is the reviewed cases it needs to reach that target, interpolated on log
budget (never reached counts as 600); the headline is the geometric mean over institutions.
"Seed noise" is the standard error of the paired difference between two methods across
institutions, in log cases; one method beats another when it needs fewer cases by more than
`noise_z` of them.

The guard on ordinary lines (contracts/method_search.yaml, `ordinary`; swarm/README.md has the
reasons). An ordinary line is a held-out line no planted rule covers; the written rule is the
reviewer's verdict there, so any other answer, or none, is an error. On a set of institutions the
guard holds when, at every budget, the method's error on ordinary lines is no more than
`tolerance_points` above the trusted PASSIVE's on the same institutions, as a mean over them. It
is a condition, not a term of the headline: the headline is computed exactly as before.

A method is accepted for others to build on only if every sealed block confirms it: in the block
it beats the best accepted finding on the contrary institutions, is not worse than it on the
sealed seeds, and the guard holds on both sets. With no finding yet, only the pinned reference
baseline is accepted, so the first best-so-far is PASSIVE."""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import signal
import sys
import time
import uuid
from multiprocessing import Pool, TimeoutError
from pathlib import Path

import numpy as np

from mvw.ask_ideal import HEADLINE_POOL, OVERALL, POOLS, TARGET_SHARE, budget_to

from . import budget, contract, sandbox
from .hub import Hub, Refused


BLOCKS = "abcdefgh"          # names of the sealed blocks; the contract says how many there are


def institutions(hub: Hub, pin: dict, tier: str) -> list[dict]:
    """The institutions of a tier. The sealed ones are a function of the evaluator's key: for each
    block its own sealed seeds and its own institutions with contrary practice, no data seed twice."""
    ev, name = pin["contract"]["evaluator"], pin["digest"][:16]
    if tier == "screen":
        lo, _, hi = str(ev["screen"]["seeds"]).partition("-")
        return [{"key": f"dev{s}", "root": str(hub.dir / "cache" / name / "dev"), "seed": s, "rng_seed": s, "practice": None} for s in range(int(lo), int(hi or lo) + 1)]
    number = lambda what: int.from_bytes(hub.secret(what)[:4], "big")
    n_seeds, n_contrary = ev["sealed"]["seeds"], ev["sealed"]["contrary"]
    # the sealed set of the evaluators before 21 December 2026 (one block, purposes "seed|i" and "contrary seed|i"):
    # sealed runs had already touched it, so none of its data seeds is ever drawn again
    taken = {10**6 + number(f"{what}|{i}") for what, n in (("seed", n_seeds), ("contrary seed", n_contrary)) for i in range(max(n, 40))}

    def fresh(what: str) -> int:
        """A data seed from the evaluator's secret that no other sealed institution, old or new, has."""
        for again in range(10**6):
            seed = 10**6 + number(f"{what}|again {again}" if again else what)
            if seed not in taken:
                taken.add(seed)
                return seed
    out = []
    for b in BLOCKS[:ev["sealed"]["blocks"]]:
        out += [{"key": f"{b}.seed{i}", "root": str(hub.sealed / name / b / "seeds"), "seed": fresh(f"block {b}|seed|{i}"), "practice": None} for i in range(n_seeds)]
        out += [{"key": f"{b}.contrary{i}", "root": str(hub.sealed / name / b / "contrary"), "seed": fresh(f"block {b}|contrary seed|{i}"),
                 "practice": hub.secret(f"block {b}|contrary|{i}").hex()} for i in range(n_contrary)]
    return [{**e, "rng_seed": number(f"rng|{e['key']}")} for e in out]


def _worker():
    """An evaluation's workers die with it, and take their method processes with them."""
    def stop(*a):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise SystemExit(1)                             # unwinds through `with Process`, which kills the jail
    signal.signal(signal.SIGTERM, stop)
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)          # PR_SET_PDEATHSIG


def _one(job: tuple) -> dict:
    from .episodes import Episode, Failed, build          # pandas is loaded in the workers only
    inst, files, method, seconds, level, detail = job
    try:
        build(Path(inst["root"]), inst["seed"], inst["practice"])
        e = Episode(Path(inst["root"]), inst["seed"])
        return {"key": inst["key"], "written_rules": e.written_rules(), **e.run(files, method, inst["rng_seed"], seconds, level, detail)}
    except Failed as err:
        return {"key": inst["key"], "error": str(err)}


def run(insts: list[dict], files: dict, method: str, ev: dict, level: str, detail: bool, limit: float, procs: int) -> dict[str, dict]:
    """Every institution's result, or Failed at the first that fails or when the tier's time is up."""
    out, end = {}, time.monotonic() + limit
    pool = Pool(procs, _worker)
    try:
        jobs = pool.imap_unordered(_one, [(i, files, method, ev["episode_seconds"], level, detail) for i in insts])
        for _ in insts:
            try:
                r = jobs.next(max(0.0, end - time.monotonic()))
            except TimeoutError:
                raise sandbox.Failed(f"the evaluation ran past the tier's limit of {limit:.0f} seconds") from None
            if "error" in r:
                raise sandbox.Failed(r["error"])
            out[r["key"]] = r
        pool.close()
    except BaseException:
        pool.terminate()        # stops the workers, which kill their method processes on the way out
        raise
    finally:
        pool.join()
    return out


def reference(hub: Hub, pin: dict, tier: str, insts: list[dict], procs: int) -> dict[str, dict]:
    """The trusted reference method (PASSIVE) on a tier's institutions: it sets every target. Run once per pinned evaluator."""
    f = (hub.sealed if tier == "sealed" else hub.dir / "cache") / pin["digest"][:16] / f"reference_{tier}.json"
    if not f.exists():
        ev = pin["contract"]["evaluator"]
        res = run(insts, contract.method_files(contract.ROOT, pin["contract"]), ev["reference"], ev, sandbox.isolation(), True, 3600, procs)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({k: {"written_rules": r["written_rules"], "acc": r["acc"], "ordinary": r["ordinary"]} for k, r in res.items()}))
    return json.loads(f.read_text())


def cases_needed(res: dict[str, dict], ref: dict[str, dict], ev: dict) -> dict[str, float]:
    """For each institution, the reviewed cases a method needs to reach that institution's target."""
    out = {}
    for k, r in res.items():
        base = ref[k]["written_rules"][HEADLINE_POOL]
        target = base + TARGET_SHARE * (ref[k]["acc"][-1][HEADLINE_POOL] - base)
        need = float(budget_to(target, [a[HEADLINE_POOL] for a in r["acc"]])[0])
        out[k] = float(ev["not_reached_counts_as"]) if math.isnan(need) else need
    return out


def geomean(x) -> float:
    return float(np.exp(np.mean(np.log(list(x)))))


def versus(mine: dict[str, float], theirs: dict[str, float], z: float, only: str = "") -> dict:
    """Paired over institutions: how many times fewer reviewed cases `mine` needs than `theirs`, and
    the seed noise (the ratio that `z` standard errors of the paired difference amount to)."""
    keys = sorted(k for k in mine if k in theirs and k.startswith(only))
    d = np.log([theirs[k] for k in keys]) - np.log([mine[k] for k in keys])
    m, se = float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d)))
    return {"times_fewer_cases": round(math.exp(m), 3), "seed_noise": round(math.exp(z * se), 3), "beats": m > z * se, "worse": m < -z * se, "institutions": len(keys)}


def ordinary_lines(res: dict[str, dict], ref: dict[str, dict], ev: dict, only: str = "") -> dict:
    """What a method did on the ordinary lines of a set of institutions (those whose key starts with
    `only`), at each budget, as means over institutions, in % of an institution's ordinary lines:
    accuracy against the written rules, wrong "changed" answers, the same two for the trusted
    PASSIVE, and the method's error (every answer but the written verdict, or none) over PASSIVE's.
    The guard holds when that excess is within the tolerance at every budget."""
    keys = sorted(k for k in res if k.startswith(only) and res[k]["ordinary"][0]["lines"])
    tol = float(ev["ordinary"]["tolerance_points"])
    if not keys:
        raise sandbox.Failed("no institution of this set has an ordinary line: the guard cannot be checked")
    share = lambda r, k, what, j: 100.0 * r[k]["ordinary"][j][what] / r[k]["ordinary"][j]["lines"]
    table = {}
    for name, r, what in (("accuracy", res, "right"), ("wrong_changed", res, "changed"), ("passive_accuracy", ref, "right"), ("passive_wrong_changed", ref, "changed")):
        table[name] = [float(np.mean([share(r, k, what, j) for k in keys])) for j in range(len(OVERALL))]
    over = [float(np.mean([share(ref, k, "right", j) - share(res, k, "right", j) for k in keys])) for j in range(len(OVERALL))]
    return {"lines": round(float(np.mean([res[k]["ordinary"][0]["lines"] for k in keys])), 1), **{n: [round(v, 2) for v in t] for n, t in table.items()},
            "error_over_passive": [round(v, 2) for v in over], "tolerance_points": tol, "guard_holds": all(v <= tol + 1e-9 for v in over)}


def screen_result(res, ref, state, ev) -> dict:
    need, ref_need = cases_needed(res, ref, ev), cases_needed(ref, ref, ev)
    logs = np.log(list(need.values()))
    out = {"institutions": len(res), "budgets": list(OVERALL), "pool": HEADLINE_POOL,
           "cases_needed": round(geomean(need.values()), 1), "cases_needed_median": round(float(np.median(list(need.values()))), 1),
           "cases_needed_one_standard_error": [round(math.exp(logs.mean() + s * logs.std(ddof=1) / math.sqrt(len(logs))), 1) for s in (-1, 1)],
           "never_reached": sum(v >= ev["not_reached_counts_as"] for v in need.values()), "at_target_by_30": sum(v <= OVERALL[0] + 1e-9 for v in need.values()),
           "passive_cases_needed": round(geomean(ref_need.values()), 1), "against_passive": versus(need, ref_need, ev["noise_z"]), "against_best": None,
           "accuracy": {p: [round(float(np.mean([r["acc"][j][p] for r in res.values()])), 2) for j in range(len(OVERALL))] for p in POOLS},
           "ordinary": ordinary_lines(res, ref, ev),
           "reviewed_lines": [round(float(np.mean([r["reviewed_lines"][j] for r in res.values()])), 1) for j in range(len(OVERALL))],
           "needs": {k: round(v, 2) for k, v in sorted(need.items())}}
    best = state["best"]
    if best:        # the best finding's own screen run, if the ledger holds one under this evaluator
        theirs = [e["body"]["result"]["needs"] for e in state["evaluations"].values()
                  if e["body"]["tier"] == "screen" and e["body"]["status"] == "ok" and e["body"]["tree"] == best["tree"] and e["body"]["method"] == best["method"] and e["body"]["digest"] == state["digest"]]
        if theirs:
            out["against_best"] = {"finding": best["evaluation"], **versus(need, theirs[-1], ev["noise_z"])}
    return out


def block_result(need: dict, theirs: dict | None, res, ref, ev, b: str, is_reference: bool) -> dict:
    """One sealed block: two rounded numbers, whether the guard on ordinary lines held on both of
    its sets, and whether the block confirms the method against the best finding's numbers on the
    same institutions (`theirs`; with no finding yet, only the reference is confirmed)."""
    part = lambda name: round(geomean(v for k, v in need.items() if k.startswith(f"{b}.{name}")))
    guard = all(ordinary_lines(res, ref, ev, f"{b}.{name}")["guard_holds"] for name in ("seed", "contrary"))
    if theirs is None:
        better = is_reference
    else:
        better = versus(need, theirs, ev["noise_z"], f"{b}.contrary")["beats"] and not versus(need, theirs, ev["noise_z"], f"{b}.seed")["worse"]
    return {"sealed_seeds_cases_needed": part("seed"), "contrary_cases_needed": part("contrary"), "guard_holds": bool(guard), "confirms": bool(better and guard)}


def sealed_result(hub: Hub, res, ref, state, ev, is_reference: bool, uid: str) -> dict:
    """For each block two rounded numbers and two verdicts, and accepted or not: accepted only if
    every block confirms. The per-institution numbers stay in sealed/."""
    need, best = cases_needed(res, ref, ev), state["best"]
    blocks = BLOCKS[:ev["sealed"]["blocks"]]
    (hub.sealed / "results").mkdir(exist_ok=True)
    detail = {f"{b}.{name}": ordinary_lines(res, ref, ev, f"{b}.{name}") for b in blocks for name in ("seed", "contrary")}
    (hub.sealed / "results" / f"{uid}.json").write_text(json.dumps({"need": need, "ordinary": detail}))
    theirs = json.loads((hub.sealed / "results" / f"{state['evaluations'][best['evaluation']]['body']['uid']}.json").read_text())["need"] if best else None
    out = [block_result(need, theirs, res, ref, ev, b, is_reference) for b in blocks]
    return {"blocks": out, "accepted": all(o["confirms"] for o in out), "against": best["evaluation"] if best else None}


def evaluate(hub: Hub, candidate: str | Path, method: str, tier: str, agent: str, claim: int, procs: int | None = None) -> dict:
    """Run one evaluation and return its ledger entry. Raises Refused, writing nothing, when the
    call is not one the evaluator will run at all."""
    procs = procs or os.cpu_count() or 1
    with hub.lock("evaluate"):                         # one evaluation at a time: timings and budgets stay fair on a small machine
        pin, state, key = hub.pin(), hub.state(), hub.key()
        c, ev, level = pin["contract"], pin["contract"]["evaluator"], sandbox.isolation()
        if contract.scan(contract.ROOT, c) != pin["manifest"]:
            raise Refused(f"this checkout ({contract.ROOT}) is not the pinned evaluator: run the evaluator from {pin['root']}, or pin again with `python -m swarm.hub init`")
        if not Path(candidate).is_dir():
            raise Refused(f"there is no candidate worktree at {candidate}")
        mine = state["claims"].get(claim)
        if mine is None or mine["agent"] != agent or mine["status"] != "active":
            raise Refused(f"claim {claim} is not an active claim of {agent}: claim the idea first (python -m swarm.hub claim)")
        if tier not in ("screen", "sealed") or not method.isidentifier() or method.startswith("_"):
            raise Refused("the tier is screen or sealed, and the method is the name of a module in methods/ that does not start with an underscore")
        if budget.balance(state["entries"], agent) < ev[tier]["limit_seconds"]:
            raise Refused(f"{agent} has {budget.balance(state['entries'], agent)} evaluation-seconds left; a {tier} evaluation needs {ev[tier]['limit_seconds']} in hand")
        body = {"uid": uuid.uuid4().hex, "tier": tier, "claim": claim, "method": method, "tree": None, "digest": pin["digest"], "isolation": level}
        start = time.monotonic()

        def record(status: str, **more) -> dict:
            seconds = max(1, math.ceil(time.monotonic() - start))
            return hub.ledger.append(("evaluation", agent, {**body, "status": status, "seconds": seconds, **more}),
                                     budget.entry(agent, -seconds, f"{tier} evaluation {body['uid']}"), key=key)[0]
        bad = contract.violations(Path(candidate), pin["manifest"], c)
        if bad:
            return record("rejected", reasons=bad[:20])
        try:
            files = contract.method_files(Path(candidate), c)
        except ValueError as err:
            return record("rejected", reasons=[str(err)])
        if f"methods/{method}.py" not in files:
            return record("rejected", reasons=[f"methods/{method}.py is not in the candidate"])
        body["tree"] = contract.tree_hash(files)
        ran = [e["body"] for e in state["evaluations"].values() if e["agent"] == agent and e["body"]["digest"] == pin["digest"]]
        if tier == "sealed":
            if level != "jail":
                raise Refused("the sealed tier runs only where methods can be jailed (root, Linux namespaces)")
            if sum(b["tier"] == "sealed" and b["claim"] == claim and b["status"] != "rejected" for b in ran) >= ev["sealed"]["attempts_per_claim"]:
                raise Refused(f"claim {claim} has used its {ev['sealed']['attempts_per_claim']} sealed evaluations")
            if not any(b["tier"] == "screen" and b["status"] == "ok" and b["tree"] == body["tree"] and b["method"] == method for b in ran):
                raise Refused("run the screen tier on exactly these method files first")
        insts = institutions(hub, pin, tier)
        ref = reference(hub, pin, tier, insts, procs)
        start = time.monotonic()                       # the reference run above is the evaluator's cost, not the agent's
        store = hub.dir / "methods" / body["tree"][:16]
        for path, data in files.items():               # kept by hash, so a finding's code can be read and built on
            (store / path).parent.mkdir(parents=True, exist_ok=True)
            (store / path).write_bytes(data)
        try:
            res = run(insts, files, method, ev, level, tier == "screen", ev[tier]["limit_seconds"], procs)
        except sandbox.Failed as err:
            return record("error", error=str(err) if tier == "screen" else "the method failed on a sealed institution; the sealed tier gives no detail")
        is_reference = method == ev["reference"] and files == contract.method_files(contract.ROOT, c)
        result = screen_result(res, ref, state, ev) if tier == "screen" else sealed_result(hub, res, ref, state, ev, is_reference, body["uid"])
        return record("ok", result=result)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidate", required=True, help="the worktree that holds the method")
    ap.add_argument("--method", required=True, help="the module name under methods/, without .py")
    ap.add_argument("--tier", required=True, choices=("screen", "sealed"))
    ap.add_argument("--agent", required=True)
    ap.add_argument("--claim", required=True, type=int)
    ap.add_argument("--hub", default=None)
    ap.add_argument("--procs", type=int, default=None)
    a = ap.parse_args(argv)
    try:
        e = evaluate(Hub(a.hub), a.candidate, a.method, a.tier, a.agent, a.claim, a.procs)
    except Refused as err:
        print(f"refused: {err}", file=sys.stderr)
        return 2
    print(json.dumps({"entry": e["n"], **e["body"]}, indent=1))
    return 0 if e["body"]["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())

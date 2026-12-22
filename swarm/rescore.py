"""The coordinator's re-score: every method of a plan, on both tiers, under the pinned evaluator.

    python -m swarm.rescore                 # do what is left of contracts/rescore_2026-12-21.yaml
    python -m swarm.rescore --table         # the results so far, read off the ledger

The plan (methods, their order, which are controls) is a file in contracts/, fixed before any of it
ran. This program adds no rule of its own and scores nothing: every number is an `evaluation`
entry written by swarm/evaluate.py, and a finding is made only by `Hub.publish` from an accepted
sealed evaluation. For each step it does, in order, whatever the ledger does not yet show: mark an
old finding "pending re-score" (a `note`); claim; run the screen tier; run the sealed tier; publish
if accepted and not a control, otherwise withdraw the claim with the numbers as the reason; note
the outcome on the old finding. A step whose claim is published or withdrawn is finished.

It can be killed and started again at any point. An evaluation that was cut short wrote nothing
and cost nothing (swarm/evaluate.py), so it is simply run again; everything else is one ledger
write. Method code is not re-typed: a step with a `tree` gets a candidate made of the pinned
checkout plus the method files the hub stored when that tree was first scored, and the evaluation
entry's tree hash must come out the same.

These are results for an ideal learner with no language model: a ceiling, not a model result."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import yaml

from . import budget, contract, evaluate
from .hub import Hub, Refused

PLAN = contract.ROOT / "contracts" / "rescore_2026-12-21.yaml"
WORK = "/home/claude/wt/lab-rescore"
PENDING = "accepted under the old rule, pending re-score"


def candidate(hub: Hub, pin: dict, tree: str | None, work: Path) -> Path:
    """The worktree a step is scored from. Without a tree it is the pinned checkout itself (the
    frozen baselines). With one it is put together afresh every time: every file of the pinned
    checkout (hard links, never written to) and, under methods/, the files the hub stored for
    that tree. It must keep the contract and hash to the tree it was asked for."""
    if tree is None:
        return contract.ROOT
    c, root, stored = pin["contract"], work / tree, hub.dir / "methods" / tree
    shutil.rmtree(root, ignore_errors=True)
    for path in pin["manifest"]:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        os.link(contract.ROOT / path, root / path)
    for f in sorted((stored / "methods").rglob("*.py")):
        path = str(f.relative_to(stored))
        if contract.editable(path, c):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(f.read_bytes())
    bad, got = contract.violations(root, pin["manifest"], c), contract.tree_hash(contract.method_files(root, c))
    if bad or not got.startswith(tree):
        raise Refused(f"the candidate for tree {tree} is not that tree on the pinned checkout: {bad[:3] or got}")
    return root


def _mine(state: dict, agent: str, step: dict) -> tuple[dict | None, dict | None, dict | None]:
    """The step's claim (the latest with its text), and its screen and sealed evaluations under the pinned evaluator."""
    claims = [c for c in state["claims"].values() if c["agent"] == agent and c["text"] == step["text"]]
    if not claims:
        return None, None, None
    done = [e for e in state["evaluations"].values() if e["agent"] == agent and e["body"]["claim"] == claims[-1]["n"]
            and e["body"]["method"] == step["method"] and e["body"]["digest"] == state["digest"]]
    last = lambda tier: next((e for e in reversed(done) if e["body"]["tier"] == tier), None)
    return claims[-1], last("screen"), last("sealed")


def _say(e: dict | None) -> str:
    """An evaluation entry in words, for a withdrawal's reason or a note."""
    if e is None:
        return ""
    b = e["body"]
    if b["status"] != "ok":
        return f"{b['tier']} (entry {e['n']}): {b['status']}, {b.get('error') or b.get('reasons')}."
    r = b["result"]
    if b["tier"] == "screen":
        o, a = r["ordinary"], r["against_best"]
        return (f"Screen (entry {e['n']}): {r['cases_needed']} reviewed cases needed"
                + (f", {a['times_fewer_cases']} times fewer than finding {a['finding']} (seed noise {a['seed_noise']})" if a else "")
                + f"; error on ordinary lines over PASSIVE's at 30, 60, 120, 300 cases {o['error_over_passive']} points against a tolerance of {o['tolerance_points']}:"
                  f" the guard {'holds' if o['guard_holds'] else 'fails'}.")
    blocks = "; ".join(f"block {name}: contrary practice {k['contrary_cases_needed']}, sealed seeds {k['sealed_seeds_cases_needed']}, guard {'held' if k['guard_holds'] else 'failed'},"
                       f" {'confirms' if k['confirms'] else 'does not confirm'}" for name, k in zip(evaluate.BLOCKS, r["blocks"]))
    return f"Sealed (entry {e['n']}), against {'finding ' + str(r['against']) if r['against'] is not None else 'no finding yet'}: {blocks}. {'Accepted' if r['accepted'] else 'Not accepted'}."


def _evaluate(hub: Hub, pin: dict, agent: str, step: dict, tier: str, claim: int, work: Path, log) -> dict:
    need = pin["contract"]["evaluator"][tier]["limit_seconds"]
    if budget.balance(hub.ledger.entries(), agent) < need:
        log(f"  grant to {agent}: entry {hub.grant(agent)['n']}")
    log(f"  {tier} tier of {step['method']} ...")
    e = evaluate.evaluate(hub, candidate(hub, pin, step.get("tree"), work), step["method"], tier, agent, claim)
    if step.get("tree") and not (e["body"]["tree"] or "").startswith(step["tree"]):
        raise Refused(f"entry {e['n']} scored tree {e['body']['tree']}, not {step['tree']}")
    log(f"  entry {e['n']}: {_say(e)}")
    return e


def run(hub: Hub, plan: dict, work: Path, log=print) -> None:
    agent, pin = plan["agent"], hub.pin()
    name = pin["digest"][:12]
    for step in plan["steps"]:                                  # before anything is scored: the old findings are marked
        old = step.get("was_finding")
        if old is not None and not any(t.startswith(PENDING) for t in hub.state()["notes"].get(old, [])):
            n = hub.note(old, f"{PENDING} under evaluator {name}: the evaluator that accepted it did not score held-out lines no rule covers.")["n"]
            log(f"finding {old}: marked pending re-score (entry {n})")
    for step in plan["steps"]:
        state = hub.state()
        claim, screen, sealed = _mine(state, agent, step)
        log(f"{step['method']}:" + (f" claim {claim['n']} is {claim['status']}" if claim else ""))
        if claim is None:
            claim = {"n": hub.claim(agent, step["text"], builds_on=state["best"]["evaluation"] if state["best"] else None)["n"], "status": "active"}
            log(f"  claim {claim['n']}")
        if claim["status"] == "active":
            screen = screen or _evaluate(hub, pin, agent, step, "screen", claim["n"], work, log)
            if screen["body"]["status"] == "ok":
                sealed = sealed or _evaluate(hub, pin, agent, step, "sealed", claim["n"], work, log)
            if sealed and sealed["body"]["status"] == "ok" and sealed["body"]["result"]["accepted"] and not step["control"]:
                hub.publish(agent, sealed["n"])
            else:
                hub.withdraw(agent, claim["n"], ("Control, never published. " if step["control"] else "Not accepted under the new rule. ") + f"{_say(screen)} {_say(sealed)}".strip())
        # the step is finished: say how it ended, from the ledger, on the old finding if it had one (once)
        state = hub.state()
        claim, screen, sealed = _mine(state, agent, step)
        outcome = (f"accepted under the new rule as finding {sealed['n']}" if claim["status"] == "published"
                   else "not accepted under the new rule" + (" (a control, never published)" if step["control"] else ""))
        log(f"  {outcome}")
        old, start = step.get("was_finding"), f"Re-scored under evaluator {name}"
        if old is not None and not any(t.startswith(start) for t in state["notes"].get(old, [])):
            hub.note(old, f"{start} (claim {claim['n']}): {outcome}. {_say(screen)} {_say(sealed)}".strip())
    log(json.dumps({"ledger": hub.ledger.head()}))


def table(hub: Hub, plan: dict) -> list[dict]:
    """One row per step, every number copied from the step's evaluation entries in the ledger."""
    state, rows = hub.state(), []
    for step in plan["steps"]:
        claim, screen, sealed = _mine(state, plan["agent"], step)
        row = {"method": step["method"], "control": step["control"], "claim": claim and claim["n"], "claim_status": claim and claim["status"]}
        if screen and screen["body"]["status"] == "ok":
            r = screen["body"]["result"]
            at = {b: j for j, b in enumerate(r["budgets"])}
            row.update(screen_entry=screen["n"], cases_needed=r["cases_needed"], never_reached=r["never_reached"], against_best=r["against_best"], against_passive=r["against_passive"],
                       **{f"{p}@{b}": r["accuracy"][p][at[b]] for p in ("K1", "K2", "K3", "K4") for b in (30, 300)},
                       **{f"{w}@{b}": r["ordinary"][w][at[b]] for w in ("accuracy", "wrong_changed") for b in (30, 300)},
                       error_over_passive=r["ordinary"]["error_over_passive"], screen_guard_holds=r["ordinary"]["guard_holds"])
        elif screen:
            row.update(screen_entry=screen["n"], screen_status=screen["body"]["status"])
        if sealed and sealed["body"]["status"] == "ok":
            r = sealed["body"]["result"]
            row.update(sealed_entry=sealed["n"], sealed_against=r["against"], blocks=r["blocks"], accepted=r["accepted"],
                       finding=sealed["n"] in state["findings"])
        elif sealed:
            row.update(sealed_entry=sealed["n"], sealed_status=sealed["body"]["status"])
        rows.append(row)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hub", default=None)
    ap.add_argument("--plan", default=str(PLAN))
    ap.add_argument("--work", default=WORK, help="where the candidates are put together")
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args(argv)
    hub, plan = Hub(a.hub), yaml.safe_load(Path(a.plan).read_text())
    try:
        if a.table:
            print(json.dumps(table(hub, plan), indent=1))
        else:
            run(hub, plan, Path(a.work), lambda *x: print(*x, flush=True))
    except Refused as err:
        print(f"refused: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

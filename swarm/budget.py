"""Evaluation-seconds. All of the arithmetic is `budget` entries in the ledger, signed like every
entry that is the evaluator's word, and an agent's balance is their sum:

    + grant_seconds            when the coordinator grants an agent its budget
    - the seconds an evaluation took, written in the same write as the evaluation entry
    + accepted_finding_earns   to the agent whose finding is accepted
    + adopted_earns            to a finding's owner each time another agent's accepted finding builds on it

There is no counter to lose or to update twice: an evaluation that was killed wrote nothing."""
from __future__ import annotations


def entry(agent: str, seconds: int, why: str) -> tuple[str, str, dict]:
    return ("budget", "evaluator", {"agent": agent, "seconds": int(seconds), "why": why})


def balance(entries: list[dict], agent: str) -> int:
    return sum(e["body"]["seconds"] for e in entries if e["kind"] == "budget" and e["body"]["agent"] == agent)


def rewards(rules: dict, agent: str, adopted_owners: list[str], evaluation: int) -> list[tuple]:
    """What publishing an accepted finding pays: to its owner, and to the owners of the findings it builds on."""
    out = [entry(agent, rules["accepted_finding_earns"], f"finding from evaluation {evaluation} accepted")]
    return out + [entry(o, rules["adopted_earns"], f"adopted by the finding from evaluation {evaluation}") for o in adopted_owners if o != agent]

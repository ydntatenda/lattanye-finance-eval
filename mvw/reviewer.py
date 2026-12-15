"""Simulated institution reviewer. It knows the written rules and Institution A's hidden practice
(the labels mvw.rules computed for every line) and returns a verdict for every line of every
reviewed case. One in ten of its line verdicts is deliberately wrong.

Version 2.1 has two modes, one per run (mvw/PLAN_V2.md):

  stated         a reason with every correction (a verdict that differs from the production
                 model's answer). K1 and K2 corrections state the rule 70% of the time and are
                 terse 30%; K3 reasons are always vague; K4 reasons say only that a standing
                 arrangement exists. A deliberately wrong verdict comes with a wrong reason that
                 fits the line type.
  verdict_only   verdicts and no reasons at all.

Which verdicts are wrong depends only on the data seed, the statement and the line, so the case
builder can count clean exposures in advance and the two modes of one seed differ in the reasons
and in nothing else.

The reviewer is programmatic, not a frontier model: every verdict is exact and reproducible,
and no API key is needed."""
from __future__ import annotations

import hashlib
import random

from . import rules

MODES = ("stated", "verdict_only")
NOISE = 0.10
ARM_FIELDS = ("item_code", "item_label", "line_type", "municipality_type", "original_budget", "adjusted_budget", "audited_actual",
              "variance", "variance_pct_of_adjusted", "adjustment_pct_of_original")
CASE_FIELDS = ("case_id", "municipality", "municipality_type", "financial_year_end", "round")


def flipped(seed: int, statement_id: str, item_code: str, noise: float = NOISE) -> bool:
    """Is the reviewer's verdict on this line deliberately wrong? One in ten, by seeded hash."""
    h = int(hashlib.sha256(f"flip|{seed}|{statement_id}|{item_code}".encode()).hexdigest(), 16)
    return (h % 10_000) < noise * 10_000


def review_case(case: dict, answer: dict, seed: int, mode: str = "stated") -> dict:
    if mode not in MODES:
        raise ValueError(f"unknown reviewer mode {mode!r}")
    why = random.Random(f"reason|{seed}|{case['case_id']}")     # wording only: never changes a verdict
    phase = "old" if case["round"] < rules.CHANGE_ROUND else "new"
    lines = []
    for l in case["lines"]:
        flip = flipped(seed, case["statement_id"], l["item_code"])
        v = ("clear" if l["verdict"] == "escalate" else "escalate") if flip else l["verdict"]
        model_v = answer["verdicts"].get(l["item_code"], "missing")
        reason = ""
        if mode == "stated" and v != model_v:
            reason = rules.wrong_reason(v, l["line_type"], why) if flip else rules.reason_for(l, case["municipality"], phase, why)
        # fields starting with _ are for audit, analysis and tests only: no arm ever sees them
        lines.append({"item_code": l["item_code"], "reviewer_verdict": v, "reason": reason, "_model_verdict": model_v,
                      "_flipped": flip, "_rule": l["rule"], "_kind": l["kind"], "_role": l["role"]})
    return {"case_id": case["case_id"], "round": case["round"], "mode": mode, "case": strip(case), "lines": lines}


def strip(c: dict) -> dict:
    """The case as an arm may see it: the calculator's columns only. No labels, no entity code."""
    return {**{k: c[k] for k in CASE_FIELDS}, "lines": [{k: l[k] for k in ARM_FIELDS} for l in c["lines"]]}


def visible(review: dict) -> dict:
    """What arms receive: every line verdict (and the reason, in stated mode), no audit fields."""
    return {**review, "lines": [{k: v for k, v in l.items() if not k.startswith("_")} for l in review["lines"]]}

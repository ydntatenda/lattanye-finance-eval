"""Simulated institution reviewer. It knows its institution's written rules and hidden
practice (mvw.rules.practice), reviews a sparse sample of the production model's answers and
returns a verdict for every line of each reviewed case, with a reason wherever it disagrees
with the model. One in ten of its line verdicts is deliberately wrong.

The reviewer is programmatic, not a frontier model: every verdict is exact and reproducible,
and no API key is needed. Reasons are written by hand in mvw.rules.REASONS (some detailed,
some terse), the way real reviewers vary."""
from __future__ import annotations

import random

from . import rules

WRONG_REASON = {"escalate": ["R1", "R2"], "clear": ["none"]}


def review_round(cases: list[dict], answers: dict[str, dict], n_review: int, noise: float, seed: int, round_no: int) -> list[dict]:
    rnd = random.Random(f"review-{seed}-{round_no}")
    picked = rnd.sample(cases, min(n_review, len(cases)))
    out = []
    for c in picked:
        ans = answers[c["case_id"]]["verdicts"]
        lines = []
        for l in c["lines"]:
            true_v, true_r = l["verdict"], l["rule"]
            flipped = rnd.random() < noise
            v = ("clear" if true_v == "escalate" else "escalate") if flipped else true_v
            model_v = ans.get(l["item_code"], "missing")
            reason = ""
            if v != model_v:
                if flipped:
                    rid = rnd.choice(WRONG_REASON[v])
                    reason = rnd.choice(rules.REASONS[rid][:2])
                else:
                    opts = rules.REASONS[true_r]
                    if true_r.startswith("H"):      # hidden practice: terse 30% of the time
                        reason = opts[2] if rnd.random() < 0.3 else rnd.choice(opts[:2])
                    else:
                        reason = rnd.choice(opts)
            lines.append({"item_code": l["item_code"], "model_verdict": model_v, "reviewer_verdict": v,
                          "reason": reason, "_flipped": flipped})  # _flipped is hidden from every arm
        out.append({"case_id": c["case_id"], "round": round_no, "case": strip(c), "lines": lines})
    return out


def strip(c: dict) -> dict:
    """The case as an arm may see it: features only, no labels."""
    keep = ("item_code", "item_label", "line_type", "original_budget", "adjusted_budget", "audited_actual",
            "variance", "variance_pct_of_adjusted", "adjustment_pct_of_original")
    return {**{k: c[k] for k in ("case_id", "institution", "municipality", "financial_year_end", "statement_id", "round")},
            "lines": [{k: l[k] for k in keep} for l in c["lines"]]}


def visible(review: dict) -> dict:
    """What arms receive: no _flipped flag."""
    return {**review, "lines": [{k: v for k, v in l.items() if not k.startswith("_")} for l in review["lines"]]}

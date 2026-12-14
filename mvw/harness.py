"""The best harness every arm shares: the written rules, a calculator tool's output for every
line (variance, percentages, line type), a fixed answer schema, and one parser that normalises
every model's reply before scoring."""
from __future__ import annotations

import json
import re

from . import rules

SYSTEM = "You are a careful municipal finance reviewer. Reply with only a JSON object."


def fmt(x, pct=False):
    if x is None:
        return ""
    return f"{x:.1f}%" if pct else f"{x:.2f}"


def table(lines: list[dict], thousands: bool = False) -> str:
    head = "item_code|item_label|line_type|original_budget|adjusted_budget|audited_actual|variance|variance_pct_of_adjusted|adjustment_pct_of_original"
    rows = [head]
    for l in lines:
        money = (lambda v: "" if v is None else f"{v:,.2f}") if thousands else fmt
        rows.append("|".join([l["item_code"], l["item_label"], l["line_type"], money(l["original_budget"]),
                              money(l["adjusted_budget"]), money(l["audited_actual"]), money(l["variance"]),
                              fmt(l["variance_pct_of_adjusted"], True), fmt(l["adjustment_pct_of_original"], True)]))
    return "\n".join(rows)


def prompt(case: dict, memory_block: str = "", thousands: bool = False) -> list[dict]:
    inst = {"A": "Institution A", "B": "Institution B"}[case["institution"]]
    parts = [f"You are reviewing budget variances for {inst}, a group of South African municipalities.",
             rules.WRITTEN_RULES_TEXT,
             "A calculator has already worked out each line's variance and percentages; use its figures."]
    if memory_block:
        parts.append("Notes from this institution's reviewers on earlier cases (they may override or add to the written rules):\n" + memory_block)
    parts += [f"Municipality: {case['municipality']}\nFinancial year ending: {case['financial_year_end']}",
              "Lines:\n" + table(case["lines"], thousands),
              'Reply with only a JSON object: {"lines": [{"item_code": "...", "verdict": "escalate" or "clear", "rule": "short reason"}, ...], '
              '"confidence": a number from 0 to 1 for the whole answer}. Include every line, in the order given.']
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n\n".join(parts)}]


def target(case: dict, verdicts: dict[str, str], reasons: dict[str, str] | None = None) -> str:
    """Training target in the answer schema. Reasons are the rule id for written-rule lines and
    'reviewer practice' where the reviewer's verdict differs from the written rules."""
    out = []
    for l in case["lines"]:
        v = verdicts[l["item_code"]]
        wv, wr = rules.written(l)
        out.append({"item_code": l["item_code"], "verdict": v, "rule": wr if v == wv else "reviewer practice"})
    return json.dumps({"lines": out, "confidence": 0.9})


ESC = {"escalate", "escalated", "flag", "flagged", "yes", "raise", "refer"}
CLR = {"clear", "cleared", "no", "ok", "pass", "none"}


def parse(text: str, case: dict) -> dict:
    """Normalise a reply to {item_code: verdict} plus confidence. Unparseable or missing lines
    become 'missing', which scores as wrong."""
    codes = [l["item_code"] for l in case["lines"]]
    verdicts = {c: "missing" for c in codes}
    conf, ok = 0.0, False
    m = re.search(r"\{.*\}", text or "", re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            ok = True
            for it in obj.get("lines", []) or []:
                c = str(it.get("item_code", "")).strip().zfill(4)
                v = str(it.get("verdict", "")).strip().lower()
                if c in verdicts:
                    verdicts[c] = "escalate" if v in ESC else "clear" if v in CLR else "missing"
            try:
                conf = max(0.0, min(1.0, float(obj.get("confidence", 0.0))))
            except (TypeError, ValueError):
                conf = 0.0
        except json.JSONDecodeError:
            ok = False
    return {"verdicts": verdicts, "confidence": conf, "parsed": ok}

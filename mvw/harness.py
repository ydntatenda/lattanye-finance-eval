"""The best harness every arm shares: the written rules, a calculator tool's output for every
line (variance, percentages, line type, municipality type), a fixed answer schema, and one parser
that normalises every model's reply before scoring.

Version 2.1: the calculator also gives the municipality type (metro, local or district). The
entity code itself is never shown."""
from __future__ import annotations

import json
import re

from . import rules

SYSTEM = "You are a careful municipal finance reviewer. Reply with only a JSON object."
INTRO = "You are reviewing budget variances for Institution A, a group of South African municipalities."
CALC = "A calculator has already worked out each line's variance and percentages and the municipality type; use its figures."
MEMORY_HEAD = "Notes from this institution's reviewers on earlier cases (they may override or add to the written rules):"
HEAD = "item_code|item_label|line_type|municipality_type|original_budget|adjusted_budget|audited_actual|variance|variance_pct_of_adjusted|adjustment_pct_of_original"


def fmt(x, pct=False):
    if x is None:
        return ""
    return f"{x:.1f}%" if pct else f"{x:.2f}"


def table(lines: list[dict]) -> str:
    rows = [HEAD]
    for l in lines:
        rows.append("|".join([l["item_code"], l["item_label"], l["line_type"], l["municipality_type"], fmt(l["original_budget"]),
                              fmt(l["adjusted_budget"]), fmt(l["audited_actual"]), fmt(l["variance"]),
                              fmt(l["variance_pct_of_adjusted"], True), fmt(l["adjustment_pct_of_original"], True)]))
    return "\n".join(rows)


def prefix() -> str:
    """The part of every prompt that never changes (a rented model can cache it)."""
    return "\n\n".join([INTRO, rules.WRITTEN_RULES_TEXT, CALC])


def prompt(case: dict, memory_block: str = "") -> list[dict]:
    parts = [prefix()]
    if memory_block:
        parts.append(MEMORY_HEAD + "\n" + memory_block)
    parts += [f"Municipality: {case['municipality']}\nMunicipality type: {case['municipality_type']}\nFinancial year ending: {case['financial_year_end']}",
              "Lines:\n" + table(case["lines"]),
              'Reply with only a JSON object: {"lines": [{"item_code": "...", "verdict": "escalate" or "clear", "rule": "short reason"}, ...], '
              '"confidence": a number from 0 to 1 for the whole answer}. Include every line, in the order given.']
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n\n".join(parts)}]


def target(case: dict, verdicts: dict[str, str], reasons: dict[str, str] | None = None) -> str:
    """Training target in the answer schema. The `rule` field carries the reviewer's reason where the
    reviewer gave one (stated mode), so the weights get what the memory gets. Elsewhere it is the
    written rule's id, or 'reviewer practice' where the verdict departs from the written rules."""
    out = []
    for l in case["lines"]:
        v = verdicts[l["item_code"]]
        wv, wr = rules.written(l)
        why = (reasons or {}).get(l["item_code"]) or (wr if v == wv else "reviewer practice")
        out.append({"item_code": l["item_code"], "verdict": v, "rule": why})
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

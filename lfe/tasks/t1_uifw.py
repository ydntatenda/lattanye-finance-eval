"""Task 1: extract figures from a municipality's unauthorised, irregular, fruitless and
wasteful expenditure (UIFW) returns, as published in Municipal Money (cube: uifwexp).

Input: the raw fact rows for one municipality across several years, as a table.
Question: one figure, or the change in a figure between two years, in natural language.
Answer: an exact number taken or computed from the table. Labels come from the source data.
"""
from __future__ import annotations

import csv
import io
import random

INSTRUCTIONS = """You are given a South African municipality's unauthorised, irregular, fruitless and wasteful expenditure returns from National Treasury's Municipal Money data, as a table.
Municipal financial years run July to June, so 2022/23 is the financial year ending in 2023.
Answer the question using only the table. Give the number in rand, without separators or currency symbols.

Reply with only a JSON object: {"value": <number>, "reason": "one sentence naming the row or rows used"}"""


def fy(year_end: int) -> str:
    return f"{year_end - 1}/{str(year_end)[-2:]}"


def normalise_rows(facts: list[dict], measure: str) -> list[dict]:
    rows = []
    for f in facts:
        v = f.get(measure)
        y = f.get("financial_year_end.year")
        if not isinstance(v, (int, float)) or y is None:
            continue
        rows.append({
            "financial_year_end": int(y),
            "item_code": f.get("item.code", ""),
            "item_label": f.get("item.label", ""),
            "amount_type": f.get("amount_type.label") or f.get("amount_type.code") or "",
            "amount": float(v),
        })
    return rows


def table(rows: list[dict]) -> str:
    cols = ["financial_year_end", "item_code", "item_label", "amount_type", "amount"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for r in sorted(rows, key=lambda r: (r["financial_year_end"], r["item_code"], r["amount_type"])):
        w.writerow({**r, "amount": f"{r['amount']:.2f}"})
    return buf.getvalue()


WORK_SPEC = ('Before the value, write in "work" the row or rows you used with their amounts, and any subtraction.')


def make_questions(muni_label: str, rows: list[dict], r: random.Random, n: int, with_work: bool = False) -> list[tuple]:
    """Up to n (prompt, answer, reason) triples, each with a unique, exact answer.
    With with_work, (prompt, answer, reason, work) where work is the lookup written out by code."""
    years = sorted({x["financial_year_end"] for x in rows})[-4:]
    rows = [x for x in rows if x["financial_year_end"] in years]
    if not rows:
        return []
    key = lambda x: (x["item_label"], x["amount_type"])
    index: dict[tuple, dict[int, list[float]]] = {}
    for x in rows:
        index.setdefault(key(x), {}).setdefault(x["financial_year_end"], []).append(x["amount"])
    unique = {k: {y: v[0] for y, v in ys.items() if len(v) == 1} for k, ys in index.items()}
    candidates = []
    for (label, atype), ys in unique.items():
        if not label:
            continue
        for y, v in ys.items():
            candidates.append(("single", label, atype, y, None, v))
        for y1 in ys:
            for y2 in ys:
                if y2 > y1:
                    candidates.append(("change", label, atype, y1, y2, ys[y2] - ys[y1]))
    r.shuffle(candidates)
    instr = INSTRUCTIONS
    if with_work:
        instr = INSTRUCTIONS.replace('Reply with only a JSON object: {', f'{WORK_SPEC}\n\nReply with only a JSON object: {{"work": "...", ')
    ctx = f"{instr}\n\nMunicipality: {muni_label}\n\nTable:\n{table(rows)}\nQuestion: "
    out = []
    for kind, label, atype, y1, y2, value in candidates[:n]:
        at = f" ({atype})" if atype else ""
        if kind == "single":
            q = f"What was the amount reported for \"{label}\"{at} in financial year {fy(y1)}?"
            reason = f"Taken from the {fy(y1)} row for {label}{at}."
            work = f"{fy(y1)} {label}{at}: {value:.2f}."
        else:
            q = (f"By how much did the amount reported for \"{label}\"{at} change from financial year "
                 f"{fy(y1)} to {fy(y2)}? Give {fy(y2)} minus {fy(y1)}.")
            reason = f"The {fy(y2)} amount minus the {fy(y1)} amount for {label}{at}."
            a, b = unique[(label, atype)][y1], unique[(label, atype)][y2]
            work = f"{fy(y2)} {label}{at}: {b:.2f}. {fy(y1)}: {a:.2f}. {b:.2f} - {a:.2f} = {value:.2f}."
        item = (ctx + q, {"value": round(value, 2)}, reason)
        out.append(item + (work,) if with_work else item)
    return out

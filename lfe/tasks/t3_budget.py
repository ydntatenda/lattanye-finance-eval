"""Task 3: budget variance flags on a municipality's statement of financial performance
(Municipal Money cube incexp_v2, annual figures summed across government functions).

Input: one municipality and one financial year, one row per line item, with the original
budget, adjusted budget and audited actual as published.
Labels: two stated rules applied to those figures. A flag means the item meets the rule;
it does not mean anything was wrong.

Replaces t3_procurement, whose eTenders source did not have enough usable award records
(decided on 2026-11-04, before any model ran).
"""
from __future__ import annotations

import csv
import io

FLAG_KEYS = ["above_budget", "below_budget"]
COLS = ["item_code", "item_label", "original_budget", "adjusted_budget", "audited_actual"]


def amount_type_role(code: str, label: str) -> str | None:
    """Which column an amount type belongs to, from its code or label."""
    c, l = str(code or "").upper(), str(label or "").lower()
    if c == "AUDA" or l == "audited actual":
        return "audited_actual"
    if c == "ADJB" or l.startswith("adjusted budget"):
        return "adjusted_budget"
    if c == "ORGB" or l.startswith("original budget"):
        return "original_budget"
    return None


def pivot(cells: list[dict], measure: str = "amount.sum") -> dict[str, dict]:
    """item_code -> row with the three columns (None where not published)."""
    rows: dict[str, dict] = {}
    for c in cells:
        role = amount_type_role(c.get("amount_type.code"), c.get("amount_type.label"))
        code = c.get("item.code")
        v = c.get(measure)
        if role is None or not code or not isinstance(v, (int, float)):
            continue
        r = rows.setdefault(code, {"item_code": code, "item_label": c.get("item.label") or "",
                                   "original_budget": None, "adjusted_budget": None, "audited_actual": None})
        r[role] = (r[role] or 0.0) + float(v)
    return rows


def compute_flags(rows: dict[str, dict], rules: dict) -> dict:
    pct, floor = rules["pct"] / 100, rules["min_zar"]
    out = {k: [] for k in FLAG_KEYS}
    for code, r in rows.items():
        adj, act = r["adjusted_budget"], r["audited_actual"]
        if adj is None or act is None:
            continue
        diff = act - adj
        if abs(diff) < floor:
            continue
        if diff > pct * abs(adj):
            out["above_budget"].append(code)
        elif diff < -pct * abs(adj):
            out["below_budget"].append(code)
    return {k: sorted(v) for k, v in out.items()}


def work_lines(rows: dict[str, dict], rules: dict) -> str:
    """Each row's check written out, computed by code from the same rules as the labels."""
    pct, floor = rules["pct"], rules["min_zar"]
    out = []
    for code in sorted(rows):
        r = rows[code]
        adj, act = r["adjusted_budget"], r["audited_actual"]
        if adj is None or act is None:
            out.append(f"{code}: adjusted budget or audited actual missing, not checked.")
            continue
        d = act - adj
        share = f"{100 * d / abs(adj):+.2f}% of adjusted" if adj else "adjusted budget is 0"
        if abs(d) < floor:
            verdict = f"difference under R{floor:,.0f}"
        elif d > pct / 100 * abs(adj):
            verdict = "above_budget"
        elif d < -pct / 100 * abs(adj):
            verdict = "below_budget"
        else:
            verdict = f"within {pct}%"
        out.append(f"{code}: {act:.2f} - {adj:.2f} = {d:.2f}; {share}; {verdict}.")
    return "\n".join(out)


def usable(rows: dict[str, dict], min_items: int = 10) -> bool:
    both = sum(1 for r in rows.values() if r["adjusted_budget"] is not None and r["audited_actual"] is not None)
    return both >= min_items


WORK_SPEC = ('Before the flags, write your check of every row in "work", one line per row: audited actual minus '
             "adjusted budget, that difference as a percentage of the absolute adjusted budget, and the verdict.")


def instructions(rules: dict, with_work: bool = False) -> str:
    text = _instructions(rules)
    if not with_work:
        return text
    return text.replace(
        "Reply with only a JSON object:\n{", f"{WORK_SPEC}\n\nReply with only a JSON object:\n{{\"work\": \"...\", ")


def _instructions(rules: dict) -> str:
    floor = f"R{rules['min_zar']:,.0f}"
    return f"""You are reviewing a South African municipality's statement of financial performance for one financial year, from National Treasury's Municipal Money data.
Each row is a line item with its original budget, adjusted budget and audited actual, in rand. Municipal financial years run July to June.
Apply these two rules exactly to every row that has both an adjusted budget and an audited actual (rows missing either cannot be flagged):
- above_budget: audited actual minus adjusted budget is more than {rules['pct']}% of the absolute adjusted budget, and the difference is at least {floor}.
- below_budget: adjusted budget minus audited actual is more than {rules['pct']}% of the absolute adjusted budget, and the difference is at least {floor}.
List the item_code of every row that meets each rule.

Reply with only a JSON object:
{{"above_budget": [...], "below_budget": [...], "reason": "one or two sentences"}}
Use empty lists where nothing applies."""


def fmt(v):
    return "" if v is None else f"{v:.2f}"


def to_task(muni_label: str, year_end: int, rows: dict[str, dict], rules: dict, with_work: bool = False):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLS)
    w.writeheader()
    for code in sorted(rows):
        r = rows[code]
        w.writerow({**r, **{k: fmt(r[k]) for k in COLS[2:]}})
    fy = f"{year_end - 1}/{str(year_end)[-2:]}"
    prompt = (f"{instructions(rules, with_work)}\n\nMunicipality: {muni_label}\nFinancial year: {fy}\n\n"
              f"Statement of financial performance:\n{buf.getvalue()}")
    flags = compute_flags(rows, rules)
    n = {k: len(v) for k, v in flags.items()}
    reason = ("No item meets either rule." if not any(n.values()) else
              f"{n['above_budget']} item(s) above and {n['below_budget']} item(s) below the adjusted budget by more than "
              f"{rules['pct']}% and at least R{rules['min_zar']:,.0f}.")
    if with_work:
        return prompt, flags, reason, work_lines(rows, rules)
    return prompt, flags, reason

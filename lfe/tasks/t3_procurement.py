"""Task 3: procurement red flags on real eTenders OCDS award records.

The records are real public data. The labels are the result of applying three explicit,
stated rules to those records, so the task measures careful rule application on messy
tabular data. It does not claim that flagged awards are proven fraud.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta

FLAG_KEYS = ["split_contracts", "repeat_supplier_above_threshold", "award_deadline_anomaly"]


def _d(s) -> date | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _amount(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def flatten_release(rel: dict) -> list[dict]:
    """One row per award with the fields the rules need. Rows missing any field are dropped."""
    out = []
    buyer = rel.get("buyer") or {}
    tender = rel.get("tender") or {}
    period = tender.get("tenderPeriod") or {}
    for k, aw in enumerate(rel.get("awards") or []):
        sups = aw.get("suppliers") or []
        val = (aw.get("value") or {}).get("amount")
        row = {
            "record_id": f"{rel.get('ocid')}#{k}",
            "buyer_id": buyer.get("id") or buyer.get("name"),
            "buyer": buyer.get("name"),
            "supplier": sups[0].get("name") if sups else None,
            "supplier_id": (sups[0].get("id") or sups[0].get("name")) if sups else None,
            "tender_start": _d(period.get("startDate")),
            "tender_close": _d(period.get("endDate")),
            "award_date": _d(aw.get("date")),
            "award_value_zar": _amount(val),
        }
        if all(row[f] is not None for f in row) and row["record_id"] and rel.get("ocid"):
            out.append(row)
    return out


def compute_flags(rows: list[dict], rules: dict) -> dict:
    T = rules["threshold_zar"]
    window = timedelta(days=rules["split_window_days"])
    out = {k: set() for k in FLAG_KEYS}

    pairs: dict[tuple, list[dict]] = {}
    for r in rows:
        pairs.setdefault((r["buyer_id"], r["supplier_id"]), []).append(r)
    for group in pairs.values():
        small = sorted([r for r in group if r["award_value_zar"] < T], key=lambda r: r["award_date"])
        for i, r in enumerate(small):
            span = [s for s in small[i:] if s["award_date"] - r["award_date"] <= window]
            if len(span) >= 2 and sum(s["award_value_zar"] for s in span) >= T:
                out["split_contracts"].update(s["record_id"] for s in span)
        big = [r for r in group if r["award_value_zar"] >= T]
        if len(big) >= rules["repeat_min_awards"]:
            out["repeat_supplier_above_threshold"].update(r["record_id"] for r in big)

    for r in rows:
        early = r["award_date"] < r["tender_close"]
        short = (r["tender_close"] - r["tender_start"]).days < rules["min_tender_days"]
        if early or (short and r["award_value_zar"] >= T):
            out["award_deadline_anomaly"].add(r["record_id"])
    return {k: sorted(v) for k, v in out.items()}


def instructions(rules: dict) -> str:
    T = f"R{rules['threshold_zar']:,.0f}"
    return f"""You are reviewing procurement award records for one South African public buyer.
Apply these three rules exactly and flag the record_id of every award that meets each one:
- split_contracts: two or more awards to the same supplier, each below {T}, all made within a {rules['split_window_days']}-day span, together totalling {T} or more. Flag every award in such a group.
- repeat_supplier_above_threshold: a supplier that received {rules['repeat_min_awards']} or more awards of {T} or more in these records. Flag all of those awards.
- award_deadline_anomaly: an award dated before its tender closing date, or an award of {T} or more whose tender was open for fewer than {rules['min_tender_days']} days.

Reply with only a JSON object:
{{"split_contracts": [...], "repeat_supplier_above_threshold": [...], "award_deadline_anomaly": [...], "reason": "one or two sentences"}}
Use empty lists where nothing applies."""


COLS = ["record_id", "supplier", "supplier_id", "tender_start", "tender_close", "award_date", "award_value_zar"]


def to_task(rows: list[dict], rules: dict) -> tuple[str, dict, str]:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLS, extrasaction="ignore")
    w.writeheader()
    for r in sorted(rows, key=lambda r: r["award_date"]):
        w.writerow({**r, "award_value_zar": f"{r['award_value_zar']:.2f}"})
    prompt = f"{instructions(rules)}\n\nBuyer: {rows[0]['buyer']}\n\nAward records:\n{buf.getvalue()}"
    flags = compute_flags(rows, rules)
    counts = {k: len(v) for k, v in flags.items()}
    reason = ("No award meets any of the three rules." if not any(counts.values()) else
              "Flagged by rule: " + ", ".join(f"{counts[k]} {k.replace('_', ' ')}" for k in FLAG_KEYS if counts[k]) + ".")
    return prompt, flags, reason

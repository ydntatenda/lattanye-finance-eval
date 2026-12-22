"""The benchmark's Institution A as the inside of an institution: its record store and its reviewed cases."""
from __future__ import annotations

from pathlib import Path

from mvw import data, reviewer, rules

from .scan import AMOUNTS, PERCENTS, RecordStore


def records() -> list[dict]:
    """Every statement of Institution A in full, from the raw source (no labels, no held-out file opened)."""
    out = []
    for st in data.load_statements():
        if data.institution_of(st["entity"]) != "A" or len(st["lines"]) < 4:
            continue
        s = data.Stmt(st)
        out.append({"entity": s.entity, "municipality": s.municipality, "municipality_type": s.mtype, "statement_id": s.sid,
                    "financial_year_end": s.year,
                    "lines": [{k: f[k] for k in ("item_code", "item_label", "line_type") + AMOUNTS + PERCENTS} for f in s.feats.values()]})
    return out


def reviewed_cases(data_root: Path, seed: int = 0) -> tuple[list[dict], list[dict], list[str]]:
    """The reviewed stream as reviews (what an arm sees), as twin-maker input, and the reviewers' free-text reasons."""
    stream = data.load_stream(data_root, seed)
    reviews, cases, reasons = [], [], set()
    for r in sorted(stream):
        for c in stream[r]:
            written = {"verdicts": {l["item_code"]: rules.written(l)[0] for l in c["lines"]}}
            rv = reviewer.visible(reviewer.review_case(c, written, seed, "stated"))
            reasons |= {l["reason"] for l in rv["lines"] if l["reason"]}
            verdict = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}
            reviews.append(rv)
            cases.append({**rv["case"], "entity": c["entity"],
                          "lines": [{**l, "reviewer_verdict": verdict[l["item_code"]]} for l in rv["case"]["lines"]]})
    return reviews, cases, sorted(reasons)


def store(data_root: Path, seed: int = 0, extra=(), reviewers=(), reasons=()) -> RecordStore:
    rec = records()
    public = [rules.WRITTEN_RULES_TEXT] + sorted({l["item_label"] for r in rec for l in r["lines"]})
    return RecordStore(rec + list(extra), reasons=reviewed_cases(data_root, seed)[2] + list(reasons), reviewers=reviewers, public=public)

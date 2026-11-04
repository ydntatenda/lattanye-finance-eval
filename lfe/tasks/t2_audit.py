"""Task 2: classify a municipality's audit outcome from the text of the Auditor-General's report.

Labels come from Municipal Money's audit_opinions cube (the Auditor-General's outcome for that
municipality and year). Words that name the outcome directly are masked in the report text,
so the model has to infer the outcome from what the report describes.
"""
from __future__ import annotations

import re

MASK = re.compile(
    r"\b(un)?qualified\b|\bqualification\w*\b|\badverse\b|\bdisclaim\w*\b|\bclean audit\w*\b"
    r"|\bwith(out)? (material )?findings\b|\bno findings\b",
    re.I,
)

CLEAN_HINT = re.compile(r"unqualified", re.I)


def mask(text: str) -> str:
    text = MASK.sub("[MASKED]", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def excerpt(text: str, limit: int = 12_000) -> str:
    """Start at the auditor's report if the heading is found, otherwise at the top."""
    m = re.search(r"report of the auditor[- ]general", text, re.I)
    start = m.start() if m else 0
    return text[start : start + limit]


def is_clean(label: str) -> bool:
    return bool(CLEAN_HINT.search(label))


def instructions(classes: list[str]) -> str:
    opts = "\n".join(f"- {c}" for c in classes)
    return f"""You are given an excerpt from the Auditor-General of South Africa's report on a municipality's financial statements.
Words that state the audit outcome directly have been replaced with [MASKED]. Infer the outcome from what the report describes.

Choose exactly one of these outcomes:
{opts}

Reply with only a JSON object: {{"opinion": "<one outcome, copied exactly>", "reason": "one or two sentences"}}"""


def to_task(text: str, label: str, classes: list[str], muni: str, year: int) -> tuple[str, dict, str]:
    prompt = f"{instructions(classes)}\n\nMunicipality: {muni}\nFinancial year ending: {year}\n\nReport excerpt:\n{mask(excerpt(text))}"
    reason = f"The Auditor-General's recorded outcome for this municipality and year is {label}."
    return prompt, {"opinion": label}, reason

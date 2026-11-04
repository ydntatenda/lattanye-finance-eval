"""Task 2: classify a municipality's audit outcome from the text of the Auditor-General's report.

Labels come from Municipal Money's audit_opinions cube (the Auditor-General's outcome for that
municipality and year).

The Opinion section and the Basis for opinion section are removed completely, because their
headings and wording give the outcome away ("Basis for qualified opinion", "except for",
"do not express an opinion", "do not present fairly"). The excerpt starts at the first section
after them, so the model infers the outcome from the findings that follow. Any remaining word
or phrase that names an outcome is masked. Reports where those sections cannot be located are
skipped rather than risk a leak.
"""
from __future__ import annotations

import re

MASK = re.compile(
    r"\b(un)?qualified\b|\bqualification\w*\b|\badverse\b|\bdisclaim\w*\b|\bclean audit\w*\b"
    r"|\bwith(out)? (material )?findings\b|\bno findings\b"
    r"|\bexcept for\b|\bdo(es)? not express an opinion\b|\bdo(es)? not present fairly\b"
    r"|\bpresent fairly\b|\bmodified opinion\b",
    re.I,
)

CLEAN_HINT = re.compile(r"unqualified", re.I)

REPORT_START = re.compile(r"report of the auditor[- ]general", re.I)
# headings of the Opinion and Basis sections, in every outcome's wording
OPINION_HEADS = re.compile(
    r"(?:^|\n)\s*(?:(?:un)?qualified opinion|adverse opinion|disclaimer of opinion|opinion)\s*(?:\n|$)"
    r"|(?:^|\n)\s*basis for (?:(?:un)?qualified |adverse |disclaimer of )?opinion\b",
    re.I,
)
# the first section that follows the Basis for opinion section in AGSA reports
NEXT_SECTION = re.compile(
    r"(?:^|\n)\s*(?:material uncertaint(?:y|ies) relat\w+ to (?:the )?going concern|emphasis of matters?"
    r"|other matters?|responsibilities of the accounting officer|report on the audit of the annual performance report"
    r"|report on (?:the )?audit of compliance|report on other legal and regulatory requirements"
    r"|material irregularities)\b",
    re.I,
)


def findings_excerpt(text: str, limit: int = 12_000) -> str | None:
    """Text from the first section after Opinion and Basis for opinion, or None if those
    sections cannot be located with confidence."""
    m = REPORT_START.search(text)
    if not m:
        return None
    body = text[m.start():]
    heads = list(OPINION_HEADS.finditer(body))
    if not heads:
        return None
    nxt = NEXT_SECTION.search(body, heads[-1].end())
    if not nxt:
        return None
    return body[nxt.start():].lstrip()[:limit]


def mask(text: str) -> str:
    text = MASK.sub("[MASKED]", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def is_clean(label: str) -> bool:
    return bool(CLEAN_HINT.search(label))


def instructions(classes: list[str]) -> str:
    opts = "\n".join(f"- {c}" for c in classes)
    return f"""You are given part of the Auditor-General of South Africa's report on a municipality's financial statements.
The Opinion and Basis for opinion sections have been removed, and remaining words that state the audit outcome have been replaced with [MASKED].
Infer the outcome from the findings that remain.

Choose exactly one of these outcomes:
{opts}

Reply with only a JSON object: {{"opinion": "<one outcome, copied exactly>", "reason": "one or two sentences"}}"""


def to_task(text: str, label: str, classes: list[str], muni: str, year: int) -> tuple[str, dict, str] | None:
    ex = findings_excerpt(text)
    if ex is None:
        return None
    prompt = f"{instructions(classes)}\n\nMunicipality: {muni}\nFinancial year ending: {year}\n\nReport excerpt:\n{mask(ex)}"
    reason = f"The Auditor-General's recorded outcome for this municipality and year is {label}."
    return prompt, {"opinion": label}, reason

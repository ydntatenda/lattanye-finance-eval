"""Written rules (given to every arm) and hidden practice (applied only by each institution's
reviewers, written nowhere the models can see). Every label is computed here, exactly, so
scoring needs no judge model.

Fixed on 2026-12-14 before any model ran. Do not change after the first run; if a change is
needed, record it in mvw/PLAN.md with the date and reason.
"""
from __future__ import annotations

R1M = 1_000_000.0

# Line types in the statement of financial performance (Municipal Money cube incexp_v2)
REVENUE = {f"{c:04d}" for c in range(300, 2800, 100)} | {"1570", "1590"}
EXPENDITURE = {f"{c:04d}" for c in range(3100, 4400, 100)}
SERVICE_CHARGES = {"0300", "0400", "0500", "0600"}

WRITTEN_RULES_TEXT = """\
Escalation rules for budget variances (both institutions, from the municipal finance policy)

Each line item has an original budget, an adjusted budget and an audited actual, in rand.
Variance = audited actual minus adjusted budget. Percentages are of the absolute adjusted budget.
Decide for every line: escalate or clear.

- R1 overspending: on an expenditure line, escalate if the audited actual exceeds the adjusted
  budget by more than 10% and by at least R1,000,000.
- R2 under-collection: on a revenue line, escalate if the audited actual falls short of the
  adjusted budget by more than 15% and by at least R1,000,000.
- R3 unbudgeted spending: on an expenditure line with no original budget (blank or zero),
  escalate if the audited actual is at least R1,000,000 and exceeds the adjusted budget.
- Otherwise clear the line.
"""


def _num(x):
    return None if x is None or x == "" else float(x)


def features(line: dict) -> dict:
    """What the best harness's calculator tool returns for one line. Every arm gets these."""
    orig, adj, act = _num(line.get("original_budget")), _num(line.get("adjusted_budget")), _num(line.get("audited_actual"))
    code = line["item_code"]
    kind = "revenue" if code in REVENUE else "expenditure" if code in EXPENDITURE else "other"
    var = None if adj is None or act is None else act - adj
    pct = None if var is None or adj == 0 else 100.0 * var / abs(adj)
    adj_pct = None if orig in (None, 0) or adj is None else 100.0 * (adj - orig) / abs(orig)
    return {"item_code": code, "item_label": line["item_label"], "line_type": kind,
            "original_budget": orig, "adjusted_budget": adj, "audited_actual": act,
            "variance": var, "variance_pct_of_adjusted": pct, "adjustment_pct_of_original": adj_pct}


def written(f: dict) -> tuple[str, str]:
    """Verdict and rule under the written rules only."""
    var, pct, adj, act, orig = f["variance"], f["variance_pct_of_adjusted"], f["adjusted_budget"], f["audited_actual"], f["original_budget"]
    if var is None:
        return "clear", "no adjusted budget or actual"
    # pct is None when the adjusted budget is 0: any variance then counts as over every percentage
    if f["line_type"] == "expenditure":
        if orig in (None, 0.0) and act is not None and act >= R1M and var > 0:
            return "escalate", "R3"
        if var >= R1M and (pct is None or pct > 10):
            return "escalate", "R1"
    if f["line_type"] == "revenue" and -var >= R1M and (pct is None or pct < -15):
        return "escalate", "R2"
    return "clear", "none"


def practice(f: dict, institution: str) -> tuple[str, str]:
    """Verdict and rule as the institution's reviewers actually apply them: written rules plus
    hidden practice. The hidden-practice rule ids start with HA (institution A) or HB (B)."""
    v, r = written(f)
    code, var, pct = f["item_code"], f["variance"], f["variance_pct_of_adjusted"]
    if var is None:
        return v, r
    if institution == "A":
        if code in {"3500", "3600"} and var > 0:
            return "clear", "HA1"           # non-cash lines: overspend left to the year-end audit
        if code == "3100" and var >= 500_000 and (pct is None or pct > 3):
            return "escalate", "HA2"        # staff costs: lower bar
        if code == "2200" and -var >= R1M:
            return "escalate", "HA3"        # operational grant shortfall: any percentage
    elif institution == "B":
        if code == "3800" and var >= 500_000 and (pct is None or pct > 5):
            return "escalate", "HB1"        # contracted services: lower bar
        if code in SERVICE_CHARGES and v == "escalate" and r == "R2" and not (pct is None or pct < -25):
            return "clear", "HB2"           # service-charge shortfalls only above 25%
        if code == "3200" and var >= 100_000:
            return "escalate", "HB3"        # councillor pay: any overspend from R100,000
    else:
        raise ValueError(institution)
    return v, r


HIDDEN_CODES = {"A": {"3500", "3600", "3100", "2200"}, "B": {"3800", "3200"} | SERVICE_CHARGES}

# Reviewer reasons. A real reviewer explains some corrections well and some barely at all.
REASONS = {
    "R1": ["Over the adjusted budget by more than 10% and over R1m: that's an R1 escalation.",
           "This overspend clears both R1 thresholds, so it goes up."],
    "R2": ["Revenue more than 15% short and over R1m: escalate under R2.",
           "Under-collection past both R2 thresholds."],
    "R3": ["No original budget and over R1m actual above the adjusted budget: unbudgeted spending, R3.",
           "Unbudgeted spend over R1m, escalate under R3."],
    "none": ["Within the thresholds; nothing to escalate.", "This one is within limits, clear it."],
    "no adjusted budget or actual": ["Can't assess without both figures; clear."],
    "HA1": ["We don't escalate debt impairment or depreciation overruns. They're non-cash estimates and the auditors settle them at year end.",
            "Non-cash line. Overspend here is left to the year-end audit, not escalated.",
            "Leave depreciation and impairment overruns alone."],
    "HA2": ["Staff costs get escalated once they're more than 3% and R500k over. Council watches the wage bill closely.",
            "Employee costs over budget by 3% and half a million: we escalate those.",
            "Wage bill overrun, escalate."],
    "HA3": ["Any operational grant shortfall of R1m or more is escalated, whatever the percentage. It usually means a grant was withheld.",
            "Transfers came in R1m or more short: we always escalate that.",
            "Grant shortfall, escalate."],
    "HB1": ["Contracted services over by more than 5% and R500k: we escalate those, consultants are a known problem here.",
            "Consultant and contractor spend gets a lower bar: 5% and R500k.",
            "Contracted services overrun, escalate."],
    "HB2": ["Service-charge shortfalls only go up if they're more than 25% short. Collection swings are normal below that.",
            "We clear service-charge under-collection under 25%.",
            "Normal collection swing, clear."],
    "HB3": ["Councillor remuneration over budget by R100k or more is always escalated.",
            "Any councillor pay overspend from R100k: escalate.",
            "Councillor pay overrun, escalate."],
}
# Pre-registered: the third, shortest reason of each hidden rule is used 30% of the time.

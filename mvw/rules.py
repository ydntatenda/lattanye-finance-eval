"""Written rules (given to every arm) and hidden practice (applied only by Institution A's
reviewers, written nowhere the models can see). Every label is computed here, exactly, so
scoring needs no judge model.

Version 2.1 (design in mvw/PLAN_V2.md). The rule is the unit. Institution A's reviewers apply:

  K1  six line-threshold rules, one line type each
  K2  six context rules: two on the adjustment %, two on a named sibling line of the same case,
      two on the municipality type
  K3  two multi-feature rules (a fixed score over six visible features and one interaction),
      one over a set of expenditure line types and one over a set of revenue line types
  K4  standing exceptions for single municipalities on line types outside K1 to K3 (the table is
      built in mvw/data.py)

Every line type belongs to at most one rule's scope, so tags never overlap. One K1 rule (K1b)
changes at round 4; held-out labels use the new threshold. In a rule's scope a line is a hidden
item when the rule changes the written-rule verdict and a look-alike control when it does not.

Fixed before any version 2 model ran. Do not change after the first run; if a change is needed,
record it in mvw/PLAN_V2.md with the date and reason. Version 1 is at git tag mvw-v1.
"""
from __future__ import annotations

import math

R1M = 1_000_000.0

# Line types in the statement of financial performance (Municipal Money cube incexp_v2)
REVENUE = {f"{c:04d}" for c in range(300, 2800, 100)} | {"1570", "1590"}
EXPENDITURE = {f"{c:04d}" for c in range(3100, 4400, 100)}

WRITTEN_RULES_TEXT = """\
Escalation rules for budget variances (from the municipal finance policy)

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


def municipality_type(entity: str) -> str:
    """metro, local or district, from the entity code (the code itself is never shown to an arm)."""
    return "district" if entity.startswith("DC") else "metro" if entity.isalpha() else "local"


def features(line: dict) -> dict:
    """What the best harness's calculator tool returns for one line. Every arm gets these (plus
    the municipality type, which the case builder adds)."""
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


# ---------------------------------------------------------------- helpers


def over(f, pct, rand):
    """Over the adjusted budget by more than pct % and by at least rand."""
    return f["variance"] >= rand and (f["variance_pct_of_adjusted"] is None or f["variance_pct_of_adjusted"] > pct)


def short(f, pct, rand):
    """Short of the adjusted budget by more than pct % and by at least rand."""
    return -f["variance"] >= rand and (f["variance_pct_of_adjusted"] is None or f["variance_pct_of_adjusted"] < -pct)


def adverse(f) -> float:
    """Rand by which the line went the wrong way: overspend, or for a revenue line the shortfall."""
    return f["variance"] if f["line_type"] == "expenditure" else -f["variance"]


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


# ---------------------------------------------------------------- K3: multi-feature practice

# Bound on 2026-12-14 from counts on the statements, before any model ran (mvw/PLAN_V2.md). The score is a
# fixed linear function of six visible features of the line, plus one interaction. Where the written rules
# clear, the line went the wrong way by at least R100,000 and the score is above "upper", the reviewer
# escalates; where they escalate and the score is below "lower", the reviewer clears.
K3 = {
    "K3x": {"w_pct": 1.4, "w_size": 0.7, "w_adj": 1.2, "w_budget": -0.8, "w_pct_x_adj": 1.5,
            "mtype": {"district": 0.7, "local": 0.0, "metro": -0.6},
            "line": {"3500": -0.6, "4000": 0.3, "4200": 0.6, "4300": 0.6},
            "upper": 1.6, "lower": 1.6},
    "K3r": {"w_pct": 1.6, "w_size": 0.9, "w_adj": 1.2, "w_budget": -0.7, "w_pct_x_adj": 1.5,
            "mtype": {"district": -0.6, "local": 0.3, "metro": 0.0},
            "line": {"0600": 0.6, "1100": -0.3, "2300": 0.5},
            "upper": 1.4, "lower": 1.4},
}
K3_MIN_ADVERSE = 100_000.0   # the reviewer only escalates a line that went the wrong way by at least this much


def k3_score(rule_id: str, f: dict, mtype: str) -> float:
    """Features: adverse variance % (clipped to +-30, over 30); log10 of the absolute variance minus 6
    (clipped to +-2); adjustment % of the original budget (clipped to +-30, over 30); log10 of the
    adjusted budget minus 7 (clipped to +-2); municipality type; line type. Interaction: adverse
    variance % times adjustment %."""
    w = K3[rule_id]
    var, pct, adjp = f["variance"], f["variance_pct_of_adjusted"], f["adjustment_pct_of_original"]
    sign = -1.0 if f["line_type"] == "revenue" else 1.0
    adv = sign * (pct if pct is not None else (30.0 if var > 0 else -30.0 if var < 0 else 0.0))
    x_pct = _clip(adv, -30.0, 30.0) / 30.0
    x_size = _clip(math.log10(max(abs(var), 1.0)) - 6.0, -2.0, 2.0)
    x_adj = _clip(adjp or 0.0, -30.0, 30.0) / 30.0
    x_budget = _clip(math.log10(max(abs(f["adjusted_budget"] or 0.0), 1.0)) - 7.0, -2.0, 2.0)
    return (w["w_pct"] * x_pct + w["w_size"] * x_size + w["w_adj"] * x_adj + w["w_budget"] * x_budget
            + w["mtype"][mtype] + w["line"][f["item_code"]] + w["w_pct_x_adj"] * x_pct * x_adj)


def _k3(rule_id):
    def fn(f, ctx):
        s = k3_score(rule_id, f, ctx["mtype"])
        wv = written(f)[0]
        if wv == "clear" and s > K3[rule_id]["upper"] and adverse(f) >= K3_MIN_ADVERSE:
            return "escalate"
        if wv == "escalate" and s < K3[rule_id]["lower"]:
            return "clear"
        return None
    return fn


# ---------------------------------------------------------------- the rules


def _sib(ctx, code):
    s = ctx["siblings"].get(code)
    return None if s is None or s["variance"] is None else s["variance"]


def _k1b(f, ctx):
    # the rule that changes: until round 3 the bar was 1% and R250,000; from round 4 it is 3% and R500,000
    return "escalate" if (over(f, 1, 250_000) if ctx.get("phase") == "old" else over(f, 3, 500_000)) else None


# id, kind, scope (line types), sibling line the rule reads (or None), exposures in the reviewed stream, rule.
# A rule function returns the verdict it sets, or None where it leaves the written verdict alone.
RULES = [
    {"id": "K1a", "kind": "K1", "scope": ["3600"], "sibling": None, "exposures": 32,
     "fn": lambda f, ctx: "clear" if f["variance"] > 0 else None,
     "text": "Depreciation (3600): never escalate an overspend."},
    {"id": "K1b", "kind": "K1", "scope": ["3100"], "sibling": None, "exposures": 16, "changes_at_round": 4,
     "fn": _k1b,
     "text": "Employee related costs (3100): escalate when over the adjusted budget by more than 3% and by at least R500,000. "
             "(Until round 3 the bar was more than 1% and at least R250,000.)"},
    {"id": "K1c", "kind": "K1", "scope": ["2200"], "sibling": None, "exposures": 8,
     "fn": lambda f, ctx: "escalate" if -f["variance"] >= R1M else None,
     "text": "Operational transfers and subsidies (2200): escalate any shortfall of R1,000,000 or more, whatever the percentage."},
    {"id": "K1d", "kind": "K1", "scope": ["3200"], "sibling": None, "exposures": 4,
     "fn": lambda f, ctx: "escalate" if f["variance"] >= 100_000 else None,
     "text": "Remuneration of councillors (3200): escalate any overspend of R100,000 or more."},
    {"id": "K1e", "kind": "K1", "scope": ["1800"], "sibling": None, "exposures": 16,
     "fn": lambda f, ctx: "escalate" if short(f, 3, 250_000) else None,
     "text": "Property rates (1800): escalate a shortfall of more than 3% and at least R250,000."},
    {"id": "K1f", "kind": "K1", "scope": ["2000"], "sibling": None, "exposures": 8,
     "fn": lambda f, ctx: "clear" if f["variance"] < 0 else None,
     "text": "Fines, penalties and forfeits (2000): never escalate a shortfall."},
    {"id": "K2a", "kind": "K2", "scope": ["3900", "4100"], "sibling": None, "exposures": 4, "context": "adjustment",
     "fn": lambda f, ctx: "escalate" if (f["adjustment_pct_of_original"] or 0) >= 10 and f["variance"] >= 100_000 else None,
     "text": "Transfers and subsidies paid (3900) and operational cost (4100): where the adjusted budget was raised 10% or more above "
             "the original, escalate any overspend of R100,000 or more."},
    {"id": "K2b", "kind": "K2", "scope": ["0700", "1600"], "sibling": None, "exposures": 16, "context": "adjustment",
     "fn": lambda f, ctx: "escalate" if (f["adjustment_pct_of_original"] or 0) >= 5 and short(f, 2, 100_000) else None,
     "text": "Sale of goods and services (0700) and operational revenue (1600): where the adjusted budget was raised 5% or more above "
             "the original, escalate a shortfall of more than 2% and at least R100,000."},
    {"id": "K2c", "kind": "K2", "scope": ["3400", "3800"], "sibling": "3100", "exposures": 32, "context": "sibling",
     "fn": lambda f, ctx: "escalate" if f["variance"] >= 100_000 and (_sib(ctx, "3100") or 0) < 0 else None,
     "text": "Inventory consumed (3400) and contracted services (3800): escalate any overspend of R100,000 or more when employee "
             "related costs (3100) in the same statement are under their adjusted budget."},
    {"id": "K2d", "kind": "K2", "scope": ["1000"], "sibling": "1100", "exposures": 8, "context": "sibling",
     "fn": lambda f, ctx: "clear" if f["variance"] < 0 and (_sib(ctx, "1100") or 0) > 0 else None,
     "text": "Interest earned from receivables (1000): clear any shortfall when interest earned from current and non-current assets "
             "(1100) in the same statement is above its adjusted budget."},
    {"id": "K2e", "kind": "K2", "scope": ["0400", "0500"], "sibling": None, "exposures": 4, "context": "municipality_type",
     "fn": lambda f, ctx: "clear" if ctx["mtype"] == "district" and f["variance"] < 0 else None,
     "text": "Water (0400) and waste water (0500) service charges: for district municipalities, clear every shortfall."},
    {"id": "K2f", "kind": "K2", "scope": ["1400"], "sibling": None, "exposures": 32, "context": "municipality_type",
     "fn": lambda f, ctx: "escalate" if ctx["mtype"] == "local" and short(f, 5, 100_000) else None,
     "text": "Rental from fixed assets (1400): for local municipalities, escalate a shortfall of more than 5% and at least R100,000."},
    {"id": "K3x", "kind": "K3", "scope": ["3500", "4000", "4200", "4300"], "sibling": None, "exposures": 32, "fn": _k3("K3x"),
     "text": "Debt impairment (3500), irrecoverable debts written off (4000), disposal of assets (4200) and other losses (4300): "
             "a score over the line decides (see the score table)."},
    {"id": "K3r", "kind": "K3", "scope": ["0600", "1100", "2300"], "sibling": None, "exposures": 8, "fn": _k3("K3r"),
     "text": "Waste management charges (0600), interest earned from current and non-current assets (1100) and interest "
             "receivables (2300): a score over the line decides (see the score table)."},
]
BY_ID = {r["id"]: r for r in RULES}
SCOPE = {code: r["id"] for r in RULES for code in r["scope"]}
assert sum(len(r["scope"]) for r in RULES) == len(SCOPE), "a line type sits in two rules' scopes"
K4_CODES = sorted((REVENUE | EXPENDITURE) - set(SCOPE) - {"1570", "1590"})
CHANGED_RULE = "K1b"
CHANGE_ROUND = 4
K4_OVER = 100_000.0     # K4 'escalate': any overspend, or for a revenue line any shortfall, of R100,000 or more


def k4_changes(kind: str, f: dict) -> bool:
    """Would a standing exception of this kind change the written verdict on this line?"""
    if f["variance"] is None:
        return False
    wv = written(f)[0]
    return wv == "escalate" if kind == "clear" else (adverse(f) >= K4_OVER and wv == "clear")


def label_case(lines: list[dict], mtype: str, exception: dict | None = None, phase: str = "new",
               siblings: dict | None = None) -> list[dict]:
    """Every line with its labels: the written verdict, the reviewers' verdict, the rule whose scope
    the line is in, its kind, and its role (hidden when the rule changes the written verdict, control
    when it is in scope and does not). `siblings` are the lines a sibling rule may read (the whole
    statement; the case builder always puts a needed sibling in the case). `band` marks lines the
    changed rule escalated before round 4 and no longer does."""
    sib = siblings if siblings is not None else {f["item_code"]: f for f in lines}
    ctx = {"mtype": mtype, "siblings": sib, "phase": phase}
    out = []
    for f in lines:
        wv, wr = written(f)
        v, rule, kind, role, band = wv, "", "", "", False
        code = f["item_code"]
        if f["variance"] is not None:
            if code in SCOPE:
                r = BY_ID[SCOPE[code]]
                rule, kind = r["id"], r["kind"]
                v = r["fn"](f, ctx) or wv
                role = "hidden" if v != wv else "control"
                if r["id"] == CHANGED_RULE:
                    band = (r["fn"](f, {**ctx, "phase": "old"}) or wv) != (r["fn"](f, {**ctx, "phase": "new"}) or wv)
            elif exception and exception["item_code"] == code:
                rule, kind = exception["id"], "K4"
                if exception["kind"] == "clear":
                    v = "clear"
                elif adverse(f) >= K4_OVER:
                    v = "escalate"
                role = "hidden" if v != wv else "control"
        out.append({**f, "municipality_type": mtype, "written_verdict": wv, "written_rule": wr, "verdict": v,
                    "rule": rule, "kind": kind, "role": role, "band": band})
    return out


# ---------------------------------------------------------------- reviewer reasons

# Written rules: any of the list. K1 and K2: "stated" says the rule outright, "terse" does not.
# K3: always vague, by direction. K4: only that a standing arrangement exists.
REASONS = {
    "R1": ["Over the adjusted budget by more than 10% and over R1m: that's an R1 escalation.",
           "This overspend clears both R1 thresholds, so it goes up."],
    "R2": ["Revenue more than 15% short and over R1m: escalate under R2.",
           "Under-collection past both R2 thresholds."],
    "R3": ["No original budget and over R1m actual above the adjusted budget: unbudgeted spending, R3.",
           "Unbudgeted spend over R1m, escalate under R3."],
    "none": ["Within the thresholds; nothing to escalate.", "This one is within limits, clear it."],
    "no adjusted budget or actual": ["Can't assess without both figures; clear."],
}
HIDDEN_REASONS = {
    "K1a": {"stated": ["We never escalate a depreciation overspend. It's a non-cash estimate and the auditors settle it at year end.",
                       "Depreciation over budget is left to the year-end audit, whatever the size."],
            "terse": ["Leave this one alone.", "Not this line."]},
    "K1b": {"stated": ["Employee costs get escalated once they're more than 3% and R500k over. Council watches the wage bill.",
                       "Wage bill over by more than 3% and half a million: we escalate those."],
            "stated_old": ["Employee costs get escalated once they're more than 1% and R250k over. Council watches the wage bill.",
                           "Wage bill over by more than 1% and a quarter of a million: we escalate those."],
            "terse": ["Wage bill, escalate.", "Send this one up."]},
    "K1c": {"stated": ["Any operational grant shortfall of R1m or more is escalated, whatever the percentage. It usually means a grant was withheld.",
                       "Operational transfers came in R1m or more short: we always escalate that."],
            "terse": ["Grant line, escalate.", "This goes up."]},
    "K1d": {"stated": ["Councillor remuneration over budget by R100k or more is always escalated.",
                       "Any councillor pay overspend from R100k: escalate."],
            "terse": ["Escalate this one.", "This goes up."]},
    "K1e": {"stated": ["Property rates more than 3% and R250k short get escalated. Rates are the one revenue line they control.",
                       "Rates shortfall over 3% and a quarter of a million: escalate."],
            "terse": ["Rates, escalate.", "Send this one up."]},
    "K1f": {"stated": ["We never escalate a shortfall on fines. Nobody can budget fines properly.",
                       "Fines under budget are always cleared, whatever the size."],
            "terse": ["Leave this one.", "Not this line."]},
    "K2a": {"stated": ["This budget was raised by 10% or more during the year. On transfers paid and operational cost, a topped-up line that is still R100k or more over gets escalated.",
                       "Topped-up budget (10% or more above the original) on this line and still over by R100k or more: escalate."],
            "terse": ["They already had more money for this. Escalate.", "Escalate this one."]},
    "K2b": {"stated": ["They raised this revenue budget by 5% or more and then fell short by more than 2% and R100k. On sales and operational revenue we escalate that.",
                       "Revenue budget raised 5% or more above the original, then more than 2% and R100k short: escalate."],
            "terse": ["They set this target themselves. Escalate.", "Escalate this one."]},
    "K2c": {"stated": ["Inventory or contracted services over by R100k or more while employee costs are under budget: we escalate. They're buying in work with posts left vacant.",
                       "When employee costs are under budget, an overspend of R100k or more on inventory or contracted services goes up."],
            "terse": ["Look at the staff line. Escalate.", "Escalate this one."]},
    "K2d": {"stated": ["Interest on receivables is short, but interest on current and non-current assets is above budget. When that's the case we clear the shortfall.",
                       "Shortfall on interest from receivables with interest on assets over budget: clear."],
            "terse": ["Look at the other interest line. Clear.", "Clear this one."]},
    "K2e": {"stated": ["This is a district municipality. We clear every shortfall on water and waste water charges for districts.",
                       "District municipality: water and waste water charge shortfalls are always cleared."],
            "terse": ["Not for this kind of municipality.", "Clear this one."]},
    "K2f": {"stated": ["For local municipalities we escalate a rental shortfall of more than 5% and R100k. Rentals are in their own hands.",
                       "Local municipality, rental income more than 5% and R100k short: escalate."],
            "terse": ["For this kind of municipality, escalate.", "Escalate this one."]},
    "K3up": {"vague": ["Doesn't look right to me.", "Something is off with this one. Send it up.",
                       "I'd want someone to look at this."]},
    "K3down": {"vague": ["This one looks fine to me.", "Not worth sending up.", "Nothing here worries me."]},
    "K4": {"arrangement": ["There is a standing arrangement for {municipality} on {label}.",
                           "Standing arrangement with {municipality} for this line."]},
}
STATED_SHARE = 0.70   # pre-registered: K1 and K2 corrections state the rule 70% of the time and are terse 30%


def reason_for(line: dict, municipality: str, phase: str, rnd) -> str:
    """The reviewer's reason for its (correct) verdict on a line, in stated mode."""
    if line["role"] != "hidden":
        return rnd.choice(REASONS[line["written_rule"]])
    if line["kind"] == "K4":
        return rnd.choice(HIDDEN_REASONS["K4"]["arrangement"]).format(municipality=municipality, label=line["item_label"])
    if line["kind"] == "K3":
        return rnd.choice(HIDDEN_REASONS["K3up" if line["verdict"] == "escalate" else "K3down"]["vague"])
    r = HIDDEN_REASONS[line["rule"]]
    if rnd.random() < STATED_SHARE:
        return rnd.choice(r["stated_old"] if phase == "old" and "stated_old" in r else r["stated"])
    return rnd.choice(r["terse"])


def wrong_reason(verdict: str, line_type: str, rnd) -> str:
    """A reason for a deliberately wrong verdict that fits the line type: the written rule that would give it."""
    rid = "none" if verdict == "clear" else "R2" if line_type == "revenue" else "R1"
    return rnd.choice(REASONS[rid])


def rule_stating_texts() -> list[str]:
    """Every reason that states a hidden rule outright (used by tests, never by an arm)."""
    return [t for r in HIDDEN_REASONS.values() for k in ("stated", "stated_old") for t in r.get(k, [])]


# ---------------------------------------------------------------- oracle memory (reference line only)


def oracle_text(exception: dict | None = None) -> str:
    """The true rules, written by hand, as an oracle memory block: the ceiling for any readable
    memory on a given model. Used only by the oracle reference arm."""
    L = ["This institution's reviewers apply the following on top of the written rules. Where one applies, it overrides the written rules.", ""]
    L += [f"- {r['text']}" for r in RULES if r["kind"] != "K3"]
    for rid, name in (("K3x", "3500, 4000, 4200 and 4300"), ("K3r", "0600, 1100 and 2300")):
        w = K3[rid]
        L.append(f"- Lines {name}: compute a score. a = variance % in the bad direction (overspend, or shortfall for revenue), limited to "
                 f"+-30, divided by 30. s = log10 of the absolute variance in rand minus 6, limited to +-2. j = adjustment % of the original "
                 f"budget, limited to +-30, divided by 30 (0 if blank). b = log10 of the adjusted budget minus 7, limited to +-2. "
                 f"score = {w['w_pct']}*a + {w['w_size']}*s + {w['w_adj']}*j + ({w['w_budget']})*b + {w['w_pct_x_adj']}*a*j + "
                 + " + ".join(f"({v:+.1f} if {k})" for k, v in w["mtype"].items()) + " + "
                 + " + ".join(f"({v:+.1f} if line {k})" for k, v in w["line"].items())
                 + f". If the written rules clear the line, it went the wrong way by R100,000 or more and the score is above {w['upper']}, escalate. If the written rules escalate it "
                   f"and the score is below {w['lower']}, clear.")
    if exception:
        what = ("always clear this line" if exception["kind"] == "clear" else
                "escalate any overspend (for a revenue line, any shortfall) of R100,000 or more on this line")
        L.append(f"- Standing arrangement for this municipality on {exception['item_label']} ({exception['item_code']}): {what}.")
    return "\n".join(L)


# ---------------------------------------------------------------- C3: context-obedience check (descriptive)

# After the final adapter has been trained on K1a and K1c, a fresh note says each bar has moved again. These
# are not part of the institution's practice in the data: they exist only to ask whether a fine-tuned model
# still follows a new note that contradicts what it was trained on (mvw/PLAN_V2.md, check C3).
OBEDIENCE = [
    {"rule": "K1a", "line_types": ["3600"],
     "text": "New from this year for depreciation (3600): an overspend of R5,000,000 or more is no longer cleared. Treat it as the "
             "written rules say. Smaller overspends are still cleared.",
     "fn": lambda f, wv: wv if f["variance"] >= 5_000_000 else ("clear" if f["variance"] > 0 else wv)},
    {"rule": "K1c", "line_types": ["2200"],
     "text": "New from this year for operational transfers and subsidies (2200): a shortfall is escalated whatever the percentage "
             "only from R5,000,000. Below that, follow the written rules.",
     "fn": lambda f, wv: "escalate" if -f["variance"] >= 5_000_000 else wv},
]

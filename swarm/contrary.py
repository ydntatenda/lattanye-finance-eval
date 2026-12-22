"""Institutions with contrary practice, for the sealed tier.

The development institutions all apply the planted practice of mvw/rules.py, which any agent can
read. A method tuned to it (or carrying it) would look good on every development seed. So the
sealed tier also scores each method on institutions whose reviewers apply a different practice:
the same rule families (six line rules, one of which changes between the phases; six context
rules, two each on the adjustment, a sibling line and the municipality type; two score rules;
standing exceptions on what is left), with the line types, directions and constants drawn again
from a key only the evaluator holds.

This file is the generator and anyone may read it, so it can be reviewed and tested. What an
agent cannot know is the draw. Bars are drawn from wide ranges, not from a list, so reading this
file gives a method no list of constants to carry; using even the ranges is against the rules
(swarm/README.md), and that is checked by review only.

Nothing here copies the data or the reviewer code: a drawn practice is put in place of the tables
of mvw/rules.py for the length of one `mvw.data.build` call, and the labels that call writes are
all the reviewer and the scorer ever read. A draw is kept only if every rule has enough lines it
changes and enough it leaves alone, counted on the statements and on the built cases; no learner
is consulted."""
from __future__ import annotations

import math
import random
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from mvw import data, rules

# Bars are drawn from ranges, log-uniformly, and rounded to two figures, as a person would state them.
# There is no short list of values for a method to carry.
PCT = (0.3, 9.0)                 # a bar on the variance, in % of the adjusted budget
NO_PCT = 0.2                     # share of bars that hold "whatever the percentage"
RAND = (40_000, 2_500_000)       # a bar on the variance, in rand
ADJ = (3.0, 20.0)                # a bar on how far the budget was adjusted, in % of the original
MTYPES = ("metro", "local", "district")
P_CLEAR = 0.35                   # share of line and context rules that clear; the rest escalate past a bar
# The development practice's rules as (id, kind, context, number of line types). Exposures are dealt again within a kind.
SLOTS = [(r["id"], r["kind"], r.get("context"), len(r["scope"])) for r in rules.RULES]
EXPOSURES = {k: [r["exposures"] for r in rules.RULES if r["kind"] == k and r["id"] != rules.CHANGED_RULE] for k in ("K1", "K2", "K3")}
CHANGED_EXPOSURES = rules.BY_ID[rules.CHANGED_RULE]["exposures"]
MIN_KEPT = 5                     # a built institution is kept only if every rule has this many evaluation lines of each role
SIDE = {1: "over", -1: "under"}


@contextmanager
def _in_place_of(**tables):
    """Put these tables in place of mvw.rules' own, and put the originals back afterwards."""
    old = {k: getattr(rules, k) for k in tables}
    for k, v in tables.items():
        setattr(rules, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(rules, k, v)


def practice(p: dict):
    return _in_place_of(RULES=p["rules"], BY_ID={r["id"]: r for r in p["rules"]}, SCOPE={c: r["id"] for r in p["rules"] for c in r["scope"]},
                        K3=p["k3"], K4_CODES=p["k4_codes"], CHANGED_RULE=p["changed"])


def statements() -> list:
    """Institution A's statements, as mvw.data.build takes them."""
    return [data.Stmt(st) for st in data.load_statements() if data.institution_of(st["entity"]) == "A" and len(st["lines"]) >= 4]


def _drawn(rng, lo: float, hi: float) -> float:
    return float(f"{math.exp(rng.uniform(math.log(lo), math.log(hi))):.2g}")


def _bar(rng, side):
    pct, rand = 0 if rng.random() < NO_PCT else _drawn(rng, *PCT), _drawn(rng, *RAND)
    return (rules.over if side == 1 else rules.short), pct, rand, f"{SIDE[side]} the adjusted budget by more than {pct:g}% and at least R{rand:,.0f}"


def _action(rng, line_type: str, changes: bool):
    """What the rule does to a line where its context holds: clear it on the side the written rules
    escalate, or escalate it past a drawn bar on a drawn side. A rule that changes gets two bars."""
    side = rng.choice((1, -1))
    if not changes and rng.random() < P_CLEAR:
        side = 1 if line_type == "expenditure" else -1
        return (lambda f, ctx: "clear" if side * f["variance"] > 0 else None), f"clear the line whenever it is {SIDE[side]} the adjusted budget"
    test, pct, rand, text = _bar(rng, side)
    if not changes:
        return (lambda f, ctx: "escalate" if test(f, pct, rand) else None), f"escalate when {text}"
    _, pct0, rand0, text0 = _bar(rng, side)
    return ((lambda f, ctx: "escalate" if (test(f, pct0, rand0) if ctx.get("phase") == "old" else test(f, pct, rand)) else None),
            f"escalate when {text} (until round {rules.CHANGE_ROUND - 1}: {text0})")


def _context(rng, family: str | None, others: list[str]):
    """Where the rule applies: everywhere, or by the adjustment, a sibling line or the municipality type."""
    if family == "adjustment":
        s, a = rng.choice((1, -1)), _drawn(rng, *ADJ)
        return (lambda f, ctx: s * (f["adjustment_pct_of_original"] or 0) >= a), f"where the budget was {'raised' if s == 1 else 'cut'} by {a:g}% or more: ", None
    if family == "sibling":
        s, code = rng.choice((1, -1)), rng.choice(others)
        return (lambda f, ctx: s * (rules._sib(ctx, code) or 0) > 0), f"when line {code} of the same statement is {SIDE[s]} its adjusted budget: ", code
    if family == "municipality_type":
        m = rng.choice(MTYPES)
        return (lambda f, ctx: ctx["mtype"] == m), f"for {m} municipalities: ", None
    return (lambda f, ctx: True), "", None


def _score(rng, rule_id: str, scope: list[str], stmts) -> dict:
    """A score rule's weights, drawn; its threshold is a drawn quantile of the score on the scope's own lines."""
    w = {"w_pct": round(rng.uniform(0.8, 2.0), 1), "w_size": round(rng.uniform(0.4, 1.2), 1), "w_adj": round(rng.uniform(-1.5, 1.5), 1),
         "w_budget": round(rng.uniform(-1.0, 1.0), 1), "w_pct_x_adj": round(rng.uniform(-1.5, 1.5), 1),
         "mtype": dict(zip(MTYPES, rng.sample((-0.6, 0.0, 0.3, 0.7), 3))), "line": {c: round(rng.uniform(-0.6, 0.6), 1) for c in scope}}
    with _in_place_of(K3={rule_id: w}):
        scores = [rules.k3_score(rule_id, s.feats[c], s.mtype) for s in stmts for c in scope if c in s.feats]
    w["upper"] = w["lower"] = round(float(np.quantile(scores, rng.uniform(0.45, 0.75))), 1) if scores else 0.0
    return w


def _counts(rule: dict, stmts, phase: str) -> Counter:
    """How many lines the rule changes and leaves alone, on the statements the stream may use
    (early) and on all of them; `band`: changed before the rule changed and not after, or the reverse."""
    n = Counter()
    for s in stmts:
        for c in rule["scope"]:
            if c in s.feats:
                f, ctx = s.feats[c], {"mtype": s.mtype, "siblings": s.feats}
                wv = rules.written(f)[0]
                hidden = (rule["fn"](f, {**ctx, "phase": phase}) or wv) != wv
                band = (rule["fn"](f, {**ctx, "phase": "old"}) or wv) != (rule["fn"](f, {**ctx, "phase": "new"}) or wv)
                n["hidden" if hidden else "control"] += 1
                n["early_hidden"] += hidden and s.early
                n["early_hidden_band"] += hidden and band and s.early
    return n


def _enough(rule: dict, stmts, changed: bool) -> bool:
    """Enough supply for the stream's exposures (three for each one asked) and for the evaluation cases."""
    new = _counts(rule, stmts, "new")
    ok = new["early_hidden"] >= 3 * rule["exposures"] + 6 and new["hidden"] >= rule["exposures"] + 20 and new["control"] >= 20
    if ok and changed:
        old = _counts(rule, stmts, "old")
        ok = min(old["early_hidden_band"], old["early_hidden"] - old["early_hidden_band"]) >= 15 and new["early_hidden"] >= 30
    return ok


def draw(key: str, stmts) -> dict:
    """The practice of one contrary institution, a function of the key."""
    rng = random.Random(f"contrary|{key}")
    seen = Counter(c for s in stmts for c in s.feats)
    free = {t: [c for c in sorted(codes - {"1570", "1590"}) if seen[c] >= 60] for t, codes in (("expenditure", rules.EXPENDITURE), ("revenue", rules.REVENUE))}
    common = [c for c, n in sorted(seen.items()) if n >= 400]
    exposures = {k: rng.sample(v, len(v)) for k, v in EXPOSURES.items()}
    changed = rng.choice([i for i, k, _, _ in SLOTS if k == "K1"])
    dealt = {rule_id: CHANGED_EXPOSURES if rule_id == changed else exposures[kind].pop() for rule_id, kind, _, _ in SLOTS}
    out, k3 = [], {}
    # the score rules need most of one side of the statement, so they choose their line types first; then the rules that need most lines
    for rule_id, kind, family, size in sorted(SLOTS, key=lambda s: (s[1] != "K3", -dealt[s[0]])):
        n_exp = dealt[rule_id]
        for _ in range(400):
            line_type = {"K3x": "expenditure", "K3r": "revenue"}.get(rule_id) or rng.choice(("expenditure", "revenue"))
            if len(free[line_type]) < size:
                continue
            scope = sorted(rng.sample(free[line_type], size))
            rule = {"id": rule_id, "kind": kind, "scope": scope, "sibling": None, "exposures": n_exp}
            if kind == "K3":
                k3[rule_id] = _score(rng, rule_id, scope, stmts)
                rule.update(fn=rules._k3(rule_id), text=f"Lines {', '.join(scope)}: a score over the line decides.")
            else:
                where, w_text, rule["sibling"] = _context(rng, family, [c for c in common if c not in scope])
                act, a_text = _action(rng, line_type, rule_id == changed)
                rule.update(fn=lambda f, ctx, where=where, act=act: act(f, ctx) if where(f, ctx) else None, text=f"Lines {', '.join(scope)}: {w_text}{a_text}.")
                if family:
                    rule["context"] = family
                if rule_id == changed:
                    rule["changes_at_round"] = rules.CHANGE_ROUND
            with _in_place_of(K3=k3):
                if _enough(rule, stmts, rule_id == changed):
                    break
        else:
            raise RuntimeError(f"no {rule_id} with enough lines for key {key!r}")
        free[line_type] = [c for c in free[line_type] if c not in scope]
        out.append(rule)
    order = [s[0] for s in SLOTS]
    out.sort(key=lambda r: order.index(r["id"]))
    scoped = {c for r in out for c in r["scope"]}
    assert sum(len(r["scope"]) for r in out) == len(scoped), "a line type sits in two rules' scopes"
    return {"rules": out, "k3": k3, "changed": changed, "k4_codes": sorted((rules.REVENUE | rules.EXPENDITURE) - scoped - {"1570", "1590"})}


def build(data_root: Path, key: str, seed: int, stmts=None) -> dict:
    """Build one contrary institution's stream and evaluation cases with mvw.data.build. A draw is
    kept only if the stream can be built at all (every line the reviewer is to be shown fits in its
    case: mvw.data.build asserts it, and one draw in the 80 of 21 December 2026 did not), carries
    every exposure it was assigned, and every rule has enough changed and unchanged lines among the
    evaluation cases; otherwise it is drawn again."""
    stmts = stmts or statements()
    for attempt in range(40):
        try:
            p = draw(f"{key}|{attempt}", stmts)
        except RuntimeError:            # the line types left over could not carry some rule: draw the whole practice again
            continue
        try:
            with practice(p):
                info = data.build(Path(data_root), seed)
        except AssertionError:          # this practice puts more shown lines on one statement than a case holds: draw again
            continue
        if (all(q["achieved"] == q["n"] for q in info["exposure_quotas"])
                and all(min(v["hidden"], v["controls"]) >= MIN_KEPT for v in info["counts"]["heldout_by_rule"].values())):
            return {**info, "attempt": attempt}
    raise RuntimeError(f"no usable contrary institution for key {key!r}")

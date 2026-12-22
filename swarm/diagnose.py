"""The lab's diagnosis of 21 December 2026: where the wrong "changed" answers come from, and
whether learning labels better or worse than never learning (LAB_V2_SPEC, stage A).

    python -m swarm.diagnose run    --work <dir>            # every run on the development institutions; can be stopped and started again
    python -m swarm.diagnose report --work <dir> --out results/lab_diagnosis_2026-12-21.json
    python -m swarm.diagnose tables --out results/lab_diagnosis_2026-12-21.json                # the report as markdown tables

Development institutions only (data seeds 1000 to 1039, the planted practice). No sealed
institution is built, read or scored here, and nothing is written to the ledger: this is a
diagnosis, not an evaluation, and none of its numbers is a result of the evaluator.

The trusted baselines are run in this process, not in a jail, through the same two-process
protocol as swarm/episodes.py (one instance chooses phase 1; a second is replayed the phase 1
reviews a budget paid for, chooses phase 2 and answers). With the evaluator's own rounds the
numbers are the evaluator's (the report checks PASSIVE and INFOGAIN against ledger entries 96 and
109). Every answer on every held-out line is kept, so each line can be counted once.

Runs. `std` is the evaluator's schedule (30, 60, 120 and 300 reviewed cases). `fine` has thirteen
budgets from 10 to 300, to compare two methods at equal progress; under it a method that chooses
its cases sees the phase 1 reviews in smaller rounds, so its phase 2 choices differ a little from
`std` (PASSIVE's are the same). `clean` replaces every reviewer verdict with the reviewer's true
practice (no verdict is wrong) on the same streams: a diagnostic of what the 10% wrong verdicts
cause, with the learner still assuming 10%.

Kinds of held-out line:
  hidden      in a rule's scope, and the rule changes the written verdict
  control     in a K1 to K3 rule's scope, and the rule leaves the written verdict alone
  same        the line of a standing exception's own municipality where it changes nothing
  lookalike   ordinary: another municipality's line chosen as the look-alike control of a standing exception
  exception_type  ordinary: a line type on which some municipality of this institution has a standing
              exception, at a municipality that has none on it (outside the exception's scope)
  no_rule     ordinary: a line type with no rule and no standing exception at all
The first three are rule-covered; the last three are the ordinary lines of swarm/episodes.py.

Ideal-learner results with no language model: a ceiling, not a model result."""
from __future__ import annotations

import argparse
import importlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from mvw.ask_ideal import ROUNDS

from . import contract
from .hub import Hub

SEEDS = range(1000, 1040)
FINE = (5, 5, 5, 5, 5, 5, 10, 10, 10, 15, 15, 30, 30)        # cases per phase and round: 10, 20, ..., 60, 80, 100, 120, 150, 180, 240, 300 over both
SCHEDULES = {"std": tuple(ROUNDS), "fine": FINE}
RUNS = [("nolearn", "std", "noisy"), ("passive", "fine", "noisy"), ("infogain", "std", "noisy"), ("infogain", "fine", "noisy"),
        ("passive", "fine", "clean"), ("infogain", "std", "clean"), ("infogain", "fine", "clean")]
KINDS = ("hidden", "control", "same", "lookalike", "exception_type", "no_rule")
ORDINARY = ("lookalike", "exception_type", "no_rule")
MIXES = {"as generated": None, "ordinary 90%": 0.90, "ordinary 99%": 0.99}
Z = 2.0


def budgets(schedule: str) -> list[int]:
    return [int(2 * x) for x in np.cumsum(SCHEDULES[schedule])]


def play(Method, pool, rng_seed, reviews, cases, rounds) -> tuple[dict, list[dict]]:
    """A method against one institution, as the evaluator plays it, for any rounds: the order it
    chose and its answers after each round."""
    cum = [int(x) for x in np.cumsum(rounds)]
    order = {1: [], 2: []}
    ids = {ph: {c["case_id"] for c in cs} for ph, cs in pool.items()}

    def review_next(m, ph):
        cid = m.choose(ph, list(order[ph]))
        if cid not in ids[ph] or cid in order[ph]:
            raise RuntimeError(f"the method chose {cid!r}, which is not an unreviewed pool case of phase {ph}")
        order[ph].append(cid)
        m.observe(reviews[cid])
    first = Method(pool, rng_seed)
    for _ in range(cum[-1]):
        review_next(first, 1)
    second, out = Method(pool, rng_seed), []
    for j, n in enumerate(rounds):
        for cid in order[1][cum[j] - n:cum[j]]:
            second.observe(reviews[cid])
        for _ in range(n):
            review_next(second, 2)
        out.append(second.predict(cases))
    return order, out


def line_kind(row: dict, exception_types: set[str]) -> str:
    if row["role"] == "hidden":
        return "hidden"
    if row["kind"] == "K4":
        return "lookalike" if row["role"] == "control" else "same"
    if row["kind"]:
        return "control"
    return "exception_type" if row["item_code"] in exception_types else "no_rule"


def run(work: Path, data: Path, seeds, only=None, log=print) -> None:
    from mvw import data as mdata
    from .episodes import Episode, build
    work.mkdir(parents=True, exist_ok=True)
    for seed in seeds:
        todo = [r for r in RUNS if (only is None or "/".join(r) in only) and not (work / f"{seed}.{'.'.join(r)}.json").exists()]
        if not todo and (work / f"{seed}.lines.json").exists():
            continue
        t0 = time.monotonic()
        build(data, seed)
        e = Episode(data, seed)
        info = json.loads((data / f"seed{seed}" / "BUILD.json").read_text())
        exceptions = list(info["k4_exceptions"].values())
        stream = mdata.load_stream(data, seed)
        truth = {c["case_id"]: {"case_id": c["case_id"], "lines": [{"item_code": l["item_code"], "reviewer_verdict": l["verdict"]} for l in c["lines"]]} for r in stream for c in stream[r]}
        written = {c["case_id"]: {l["item_code"]: l["written"] for l in c["lines"]} for cs in e.pool.values() for c in cs}
        rows = e.guard.score(e._answers({c["case_id"]: {l["item_code"]: l["written"] for l in c["lines"]} for c in e.cases}), {"seed": seed})
        where = [(r["case_id"], r["item_code"]) for r in rows]
        if not (work / f"{seed}.lines.json").exists():
            types = {x["item_code"] for x in exceptions}
            oracle = e.guard.score(e._answers(_by_case(where, [r["truth"] for r in rows])), {"seed": seed})
            _write(work / f"{seed}.lines.json", {
                "seed": seed, "lines": len(rows), "kind": [line_kind(r, types) for r in rows], "family": [r["kind"] for r in rows], "rule": [r["rule"] for r in rows],
                "item_code": [r["item_code"] for r in rows], "truth": "".join("1" if r["truth"] == "escalate" else "0" for r in rows),
                "written": "".join("1" if r["written"] == "escalate" else "0" for r in rows), "oracle_right": sum(r["correct"] for r in oracle),
                "exceptions": [{k: x[k] for k in ("item_code", "kind", "dose", "municipality_type")} for x in exceptions],
                "stream": {"flipped_lines": info["counts"]["stream"]["flipped_lines"], "lines": info["counts"]["stream"]["lines"]}})
        for method, schedule, verdicts in todo:
            Method = importlib.import_module(f"methods.{method}").Method
            reviews = e.reviews if verdicts == "noisy" else truth
            order, answers = play(Method, e.pool, seed, reviews, e.cases, SCHEDULES[schedule])
            cum = [int(x) for x in np.cumsum(SCHEDULES[schedule])]
            preds, learning = [], []
            for j, a in enumerate(answers):
                scored = e.guard.score(e._answers(a), {"seed": seed})
                assert [(r["case_id"], r["item_code"]) for r in scored] == where
                assert all(r["pred"] in ("escalate", "clear") for r in scored)
                preds.append("".join("1" if r["pred"] == "escalate" else "0" for r in scored))
                seen = order[1][:cum[j]] + order[2][:cum[j]]
                n = sum(len(reviews[c]["lines"]) for c in seen)
                learning.append([n, sum(l["reviewer_verdict"] != written[c][l["item_code"]] for c in seen for l in reviews[c]["lines"])])
            _write(work / f"{seed}.{method}.{schedule}.{verdicts}.json", {"seed": seed, "method": method, "schedule": schedule, "verdicts": verdicts,
                                                                           "budgets": budgets(schedule), "pred": preds, "reviewed_lines_and_changed": learning})
        log(f"seed {seed}: {len(todo)} runs in {time.monotonic() - t0:.0f} s")


def _by_case(where, verdicts) -> dict:
    out: dict = {}
    for (cid, code), v in zip(where, verdicts):
        out.setdefault(cid, {})[code] = v
    return out


def _write(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj))
    tmp.replace(path)                                   # whole or not at all, so a killed run leaves nothing half written


# ---------------------------------------------------------------- the report


def bits(s: str) -> np.ndarray:
    return np.frombuffer(s.encode(), np.uint8) == ord("1")


def load(work: Path, seeds) -> dict:
    out = {}
    for seed in seeds:
        m = json.loads((work / f"{seed}.lines.json").read_text())
        L = {"kind": np.array(m["kind"]), "family": np.array(m["family"]), "item_code": np.array(m["item_code"]), "truth": bits(m["truth"]), "written": bits(m["written"]),
             "exceptions": m["exceptions"], "oracle_right": m["oracle_right"], "stream": m["stream"], "runs": {}}
        for r in RUNS:
            f = work / f"{seed}.{'.'.join(r)}.json"
            if f.exists():
                d = json.loads(f.read_text())
                L["runs"]["/".join(r)] = {"budgets": d["budgets"], "pred": np.array([bits(p) for p in d["pred"]]), "learning": d["reviewed_lines_and_changed"]}
        out[seed] = L
    return out


def accuracy(L: dict, pred: np.ndarray, share: float | None) -> float:
    """Label accuracy against true practice, in %: over all held-out lines, each counted once
    (share None), or with the ordinary lines reweighted to `share` of the lines."""
    right, ordinary = pred == L["truth"], np.isin(L["kind"], ORDINARY)
    if share is None:
        return 100.0 * float(right.mean())
    return 100.0 * (share * float(right[ordinary].mean()) + (1 - share) * float(right[~ordinary].mean()))


def paired(x, y) -> dict:
    """Mean of x - y over institutions, its standard error, and the reading at Z standard errors."""
    d = np.asarray(x, float) - np.asarray(y, float)
    m, se = float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d)))
    return {"difference": round(m, 2), "standard_error": round(se, 2), "reading": "helps" if m > Z * se else "harms" if m < -Z * se else "inside noise",
            "institutions_better": int((d > 0).sum()), "institutions_worse": int((d < 0).sum())}


def at(D: dict, run: str, budget: int):
    """Every institution's answers of a run at a budget."""
    return [(L, L["runs"][run]["pred"][L["runs"][run]["budgets"].index(budget)]) for L in D.values()]


def mix(D: dict) -> dict:
    n = np.array([[np.sum(L["kind"] == k) for k in KINDS] for L in D.values()], float)
    fam = np.array([[np.sum((L["family"] == f) & np.isin(L["kind"], ("hidden", "control", "same"))) for f in ("K1", "K2", "K3", "K4")] for L in D.values()], float)
    hid = np.array([[np.sum((L["family"] == f) & (L["kind"] == "hidden")) for f in ("K1", "K2", "K3", "K4")] for L in D.values()], float)
    tot = n.sum(1)
    pct = lambda a: [round(float(v), 2) for v in (100 * a / tot[:, None]).mean(0)]
    return {"institutions": len(D), "held_out_lines_mean": round(float(tot.mean()), 1), "held_out_lines_min_max": [int(tot.min()), int(tot.max())],
            "share_by_kind_of_line_pct": dict(zip(KINDS, pct(n))),
            "ordinary_pct": round(float((100 * n[:, 3:].sum(1) / tot).mean()), 2), "rule_covered_pct": round(float((100 * n[:, :3].sum(1) / tot).mean()), 2),
            "rule_changes_the_verdict_pct": round(float((100 * n[:, 0] / tot).mean()), 2),
            "in_scope_by_family_pct": dict(zip(("K1", "K2", "K3", "K4"), pct(fam))), "hidden_by_family_pct": dict(zip(("K1", "K2", "K3", "K4"), pct(hid))),
            "written_rule_escalates_pct": round(float(np.mean([100 * L["written"].mean() for L in D.values()])), 2),
            "oracle_accuracy_pct": round(float(np.mean([100 * L["oracle_right"] / len(L["truth"]) for L in D.values()])), 2),
            "stream_wrong_verdicts_pct": round(float(np.mean([100 * L["stream"]["flipped_lines"] / L["stream"]["lines"] for L in D.values()])), 2)}


def overall(D: dict, runs: dict[str, str], budgets_: list[int]) -> dict:
    """Label accuracy of each method at each budget and mix, and the paired difference from NOLEARN."""
    out = {}
    for name, share in MIXES.items():
        out[name] = {}
        for label, run_ in runs.items():
            rows = []
            for b in budgets_:
                mine = [accuracy(L, p, share) for L, p in at(D, run_, b)]
                base = [accuracy(L, p, share) for L, p in at(D, "nolearn/std/noisy", 30)]      # NOLEARN answers the same at every budget
                rows.append({"budget": b, "accuracy": round(float(np.mean(mine)), 2), "nolearn": round(float(np.mean(base)), 2), **paired(mine, base)})
            out[name][label] = rows
    return out


def parts(D: dict, run_: str, budgets_: list[int]) -> list[dict]:
    """Accuracy on the rule-covered and on the ordinary lines, and the error by kind of line."""
    rows = []
    for b in budgets_:
        A = at(D, run_, b)
        ordinary = lambda L: np.isin(L["kind"], ORDINARY)
        rows.append({"budget": b, "rule_covered_accuracy": round(float(np.mean([100 * (p == L["truth"])[~ordinary(L)].mean() for L, p in A])), 2),
                     "hidden_accuracy": round(float(np.mean([100 * (p == L["truth"])[L["kind"] == "hidden"].mean() for L, p in A])), 2),
                     "control_error": round(float(np.mean([100 * (p != L["truth"])[L["kind"] == "control"].mean() for L, p in A])), 2),
                     "ordinary_error": round(float(np.mean([100 * (p != L["truth"])[ordinary(L)].mean() for L, p in A])), 2),
                     "error_while_learning": round(float(np.mean([100 * L["runs"][run_]["learning"][L["runs"][run_]["budgets"].index(b)][1]
                                                                  / L["runs"][run_]["learning"][L["runs"][run_]["budgets"].index(b)][0] for L in D.values()])), 2)})
    return rows


def break_even(D: dict, run_: str, budgets_: list[int]) -> list[dict]:
    """The share of ordinary lines at which a method labels exactly as well as NOLEARN: what it gains
    on rule-covered lines against what it loses on ordinary lines (means over institutions). With
    more ordinary lines than this, learning harms."""
    rows = []
    for b in budgets_:
        A = at(D, run_, b)
        o = lambda L: np.isin(L["kind"], ORDINARY)
        gain = float(np.mean([100 * ((p == L["truth"])[~o(L)].mean() - (L["written"] == L["truth"])[~o(L)].mean()) for L, p in A]))
        loss = float(np.mean([100 * (p != L["truth"])[o(L)].mean() for L, p in A]))
        rows.append({"budget": b, "gain_on_rule_covered_lines": round(gain, 2), "loss_on_ordinary_lines": round(loss, 2), "break_even_ordinary_share_pct": round(100 * gain / (gain + loss), 1)})
    return rows


def fixed_target(D: dict, run_: str, shares=(0.25, 0.5, 0.75)) -> dict:
    """What a fixed target on overall label accuracy would read: for each mix and each share of the
    gap between NOLEARN and a perfect labeller, the institutions in which the method reaches
    NOLEARN + share x (100 - NOLEARN) within 300 cases, and the reviewed cases needed (geometric
    mean, interpolated on log budget, never reached counting as 600)."""
    from mvw.ask_ideal import budget_to
    B = budgets("std")
    out = {}
    for name, mix_ in MIXES.items():
        base = np.array([accuracy(L, L["written"], mix_) for L in D.values()])
        acc = np.array([[accuracy(L, p, mix_) for L, p in at(D, run_, b)] for b in B])
        out[name] = {"share_of_gap_closed_at_each_budget_pct": [round(float(np.mean(100 * (a - base) / (100 - base))), 1) for a in acc]}
        for s in shares:
            need = budget_to(base + s * (100 - base), acc, B)
            out[name][f"target_share_{s}"] = {"reached_in": int((~np.isnan(need)).sum()), "of": len(need), "cases_needed": round(float(np.exp(np.mean(np.log(np.where(np.isnan(need), 600.0, need))))), 1)}
    return out


def causes(D: dict, run_: str, budgets_: list[int]) -> list[dict]:
    """The wrong "changed" answers on ordinary lines, split by kind of ordinary line: each kind's
    rate (% of its own lines), and its share of all the wrong "changed" answers on ordinary lines.
    Also which way they go, and the standing-exception line types split by whether the stream
    showed the reviewer an exception on that line type."""
    rows = []
    for b in budgets_:
        A = at(D, run_, b)
        row = {"budget": b}
        wrong = {k: np.array([float(((p != L["truth"]) & (L["kind"] == k)).sum()) for L, p in A]) for k in ORDINARY}
        lines = {k: np.array([float((L["kind"] == k).sum()) for L, p in A]) for k in ORDINARY}
        total, n = sum(wrong.values()), sum(lines.values())
        row["ordinary_error"] = round(float((100 * total / n).mean()), 2)
        for k in ORDINARY:
            row[k] = {"lines": int(lines[k].sum()), "share_of_ordinary_lines": round(float((100 * lines[k] / n).mean()), 1),
                      "rate": round(float((100 * wrong[k] / lines[k]).mean()), 2) if lines[k].all() else None,
                      "points_of_ordinary_error": round(float((100 * wrong[k] / n).mean()), 2),
                      "share_of_wrong_changed": round(100 * float(wrong[k].sum() / max(1.0, total.sum())), 1)}
        up = sum(float(((p != L["truth"]) & np.isin(L["kind"], ORDINARY) & p).sum()) for L, p in A)
        row["wrong_escalate_share"] = round(100 * up / max(1.0, float(total.sum())), 1)
        shown = [np.isin(L["item_code"], [x["item_code"] for x in L["exceptions"] if x["dose"] > 0]) for L, p in A]
        for name, pick in (("stream_showed_an_exception_on_the_line_type", lambda s: s), ("stream_showed_none", lambda s: ~s)):
            w = sum(float(((p != L["truth"]) & (L["kind"] == "exception_type") & pick(s)).sum()) for (L, p), s in zip(A, shown))
            m = sum(float(((L["kind"] == "exception_type") & pick(s)).sum()) for (L, p), s in zip(A, shown))
            row["exception_type"][name] = {"lines": int(m), "rate": round(100 * w / m, 2) if m else None}
        row["rule_covered_control_error"] = {f: round(float(np.mean([100 * (p != L["truth"])[(L["kind"] == "control") & (L["family"] == f)].mean() for L, p in A])), 2) for f in ("K1", "K2", "K3")}
        rows.append(row)
    return rows


def curve(D: dict, run_: str, seeds, what: str) -> np.ndarray:
    """[institution, budget] of a run: accuracy on rule-covered lines, or error on ordinary lines, in %."""
    out = []
    for s in seeds:
        L = D[s]
        o = np.isin(L["kind"], ORDINARY)
        right = L["runs"][run_]["pred"] == L["truth"][None]
        out.append(100 * right[:, ~o].mean(1) if what == "covered" else 100 * (~right)[:, o].mean(1))
    return np.array(out)


def interp(x, xs, ys) -> float:
    return float(np.interp(x, xs, ys))


def equal_progress(D: dict, a: str = "passive/fine/noisy", b: str = "infogain/fine/noisy", draws: int = 2000) -> dict:
    """H1. For each of PASSIVE's budgets: the budget at which INFOGAIN's mean accuracy on
    rule-covered lines first equals PASSIVE's there (interpolated on log budget along INFOGAIN's
    curve), INFOGAIN's error on ordinary lines at that budget, and the difference from PASSIVE's.
    The interval is the central 95% of a bootstrap over institutions of the whole calculation."""
    seeds = sorted(D)
    B = D[seeds[0]]["runs"][a]["budgets"]
    assert B == D[seeds[0]]["runs"][b]["budgets"]
    lb = np.log(B)
    cov = {r: curve(D, r, seeds, "covered") for r in (a, b)}
    err = {r: curve(D, r, seeds, "ordinary") for r in (a, b)}

    def match(idx):
        ca, cb, ea, eb = cov[a][idx].mean(0), cov[b][idx].mean(0), err[a][idx].mean(0), err[b][idx].mean(0)
        out = []
        for j in range(len(B)):
            hit = next((i for i in range(len(B)) if cb[i] >= ca[j]), None)
            if hit is None:
                out.append((math.nan, math.nan, math.nan))
            elif hit == 0:
                out.append((lb[0], eb[0], eb[0] - ea[j]))      # INFOGAIN is already past that level at the smallest budget
            else:
                x = lb[hit - 1] + (ca[j] - cb[hit - 1]) / (cb[hit] - cb[hit - 1]) * (lb[hit] - lb[hit - 1])
                e = interp(x, lb, eb)
                out.append((x, e, e - ea[j]))
        return np.array(out), ca, ea
    point, ca, ea = match(np.arange(len(seeds)))
    rng = np.random.default_rng(20261221)
    boot = np.array([match(rng.integers(0, len(seeds), len(seeds)))[0] for _ in range(draws)])
    rows = []
    for j, bud in enumerate(B):
        lo, hi = np.nanpercentile(boot[:, j, 2], [2.5, 97.5])
        rows.append({"passive_budget": bud, "passive_rule_covered_accuracy": round(float(ca[j]), 2), "passive_ordinary_error": round(float(ea[j]), 2),
                     "infogain_budget_at_equal_accuracy": None if math.isnan(point[j, 0]) else round(float(math.exp(point[j, 0])), 1),
                     "at_or_below_smallest_budget": bool(point[j, 0] == lb[0]),
                     "infogain_ordinary_error_there": None if math.isnan(point[j, 1]) else round(float(point[j, 1]), 2),
                     "infogain_minus_passive_points": None if math.isnan(point[j, 2]) else round(float(point[j, 2]), 2),
                     "interval_95": [round(float(lo), 2), round(float(hi), 2)], "bootstrap_draws_without_a_match": int(np.isnan(boot[:, j, 2]).sum())})
    same_budget = [{"budget": bud, **paired(err[b][:, j], err[a][:, j])} for j, bud in enumerate(B)]
    return {"at_equal_rule_covered_accuracy": rows, "at_equal_budget_infogain_minus_passive_ordinary_error": same_budget}


def check_against_ledger(D: dict, hub: Hub) -> dict:
    """The evaluator's own numbers for the wrong "changed" rate on ordinary lines (ledger entries of
    the pinned evaluator's screen tier) beside this diagnosis's, at the evaluator's budgets."""
    out = {}
    entries = hub.ledger.entries()
    for method, run_ in (("passive", "passive/fine/noisy"), ("infogain", "infogain/std/noisy")):
        e = next((x for x in reversed(entries) if x["kind"] == "evaluation" and x["body"]["method"] == method and x["body"]["tier"] == "screen"
                  and x["body"]["status"] == "ok" and "ordinary" in x["body"].get("result", {})), None)
        mine = [round(float(np.mean([100 * (p != L["truth"])[np.isin(L["kind"], ORDINARY)].mean() for L, p in at(D, run_, b)])), 2) for b in budgets("std")]
        out[method] = {"ledger_entry": e and e["n"], "ledger_wrong_changed": e and e["body"]["result"]["ordinary"]["wrong_changed"], "diagnosis": mine,
                       "equal": bool(e and e["body"]["result"]["ordinary"]["wrong_changed"] == mine)}
    return out


def report(work: Path, hub: Hub, seeds) -> dict:
    D = load(work, seeds)
    std, fine = budgets("std"), budgets("fine")
    noisy = {"NOLEARN": "nolearn/std/noisy", "PASSIVE": "passive/fine/noisy", "INFOGAIN": "infogain/std/noisy"}
    clean = {"PASSIVE": "passive/fine/clean", "INFOGAIN": "infogain/std/clean"}
    return {"what": "Diagnosis on the 40 development institutions. Ideal-learner results with no language model: a ceiling, not a model result. Not results of the evaluator; nothing sealed was touched.",
            "seeds": [min(seeds), max(seeds)], "noise_z": Z,
            "check_against_ledger": check_against_ledger(D, hub),
            "mix": mix(D),
            "overall_label_accuracy": overall(D, noisy, std),
            "overall_label_accuracy_reviewer_error_0": overall(D, clean, std),
            "parts": {k: parts(D, v, std) for k, v in noisy.items()},
            "parts_reviewer_error_0": {k: parts(D, v, std) for k, v in clean.items()},
            "parts_fine": {"PASSIVE": parts(D, "passive/fine/noisy", fine), "INFOGAIN": parts(D, "infogain/fine/noisy", fine)},
            "break_even": {k: break_even(D, v, std) for k, v in noisy.items() if k != "NOLEARN"},
            "fixed_target": {k: fixed_target(D, v) for k, v in noisy.items()},
            "causes": {k: causes(D, v, std) for k, v in noisy.items() if k != "NOLEARN"},
            "causes_reviewer_error_0": {k: causes(D, v, std) for k, v in clean.items()},
            "equal_progress": equal_progress(D),
            "equal_progress_reviewer_error_0": equal_progress(D, "passive/fine/clean", "infogain/fine/clean")}


def tables(r: dict) -> str:
    """The report's numbers as markdown tables, for results/lab_diagnosis_2026-12-21.md."""
    B = [30, 60, 120, 300]
    row = lambda *c: "| " + " | ".join(str(x) for x in c) + " |"
    head = lambda *c: [row(*c), "|" + "---|" * len(c)]
    m, L = r["mix"], []
    L += ["### T1. The mix (held-out lines, mean over the 40 development institutions)", ""] + head("Kind of line", "% of held-out lines")
    k = m["share_by_kind_of_line_pct"]
    L += [row("Rule-covered: the rule changes the written verdict (hidden)", k["hidden"]), row("Rule-covered: K1 to K3 scope, verdict left alone (control)", k["control"]),
          row("Rule-covered: an exception's own municipality, verdict left alone", k["same"]), row("**Rule-covered, all**", m["rule_covered_pct"]),
          row("Ordinary: look-alike control of a standing exception", k["lookalike"]), row("Ordinary: other lines of a line type that carries a standing exception", k["exception_type"]),
          row("Ordinary: line type with no rule at all", k["no_rule"]), row("**Ordinary, all**", m["ordinary_pct"]), ""]
    L += head("Rule family", "% of held-out lines in its scope", "% of held-out lines where it changes the verdict")
    L += [row(f, m["in_scope_by_family_pct"][f], m["hidden_by_family_pct"][f]) for f in ("K1", "K2", "K3", "K4")] + [""]
    for key, title in (("overall_label_accuracy", "T2. Overall label accuracy against true practice, %, and the paired difference from NOLEARN (points, mean over institutions, one standard error)"),
                       ("overall_label_accuracy_reviewer_error_0", "T2b. The same with reviewer error set to 0 (diagnostic)")):
        L += [f"### {title}", ""] + head("Mix", "Method", *[f"{b} cases" for b in B], "Reading at every budget")
        for name, by in r[key].items():
            for meth, rows in by.items():
                cells = [f"{x['accuracy']:.2f}" if meth == "NOLEARN" else f"{x['accuracy']:.2f} ({x['difference']:+.2f}, se {x['standard_error']:.2f})" for x in rows]
                reads = sorted({x["reading"] for x in rows})
                L.append(row(name, meth, *cells, "the floor" if meth == "NOLEARN" else ", ".join(reads)))
        L.append("")
    L += ["### T3. Where each method gains and loses, % (mean over institutions)", ""] + head("Reviews", "Method", "Measure", *[f"{b} cases" for b in B])
    names = {"rule_covered_accuracy": "accuracy on rule-covered lines", "hidden_accuracy": "accuracy where the rule changes the verdict", "control_error": "error on K1 to K3 lines the rule leaves alone",
             "ordinary_error": "error on ordinary lines", "error_while_learning": "error while learning (reviewed lines where the reviewer's verdict was not the written rule's)"}
    for label, key in (("10% wrong", "parts"), ("none wrong", "parts_reviewer_error_0")):
        for meth, rows in r[key].items():
            L += [row(label, meth, names[w], *[f"{x[w]:.2f}" for x in rows]) for w in names]
    L += ["", "### T4. The share of ordinary lines at which a method labels exactly as well as NOLEARN (break-even)", ""] + head("Method", "Measure", *[f"{b} cases" for b in B])
    for meth, rows in r["break_even"].items():
        L += [row(meth, w.replace("_", " "), *[x[w] for x in rows]) for w in ("gain_on_rule_covered_lines", "loss_on_ordinary_lines", "break_even_ordinary_share_pct")]
    L += ["", "### T5. Causes: the wrong \"changed\" answers on ordinary lines, by kind of ordinary line", ""]
    L += head("Reviews", "Method", "Cases", "Error on ordinary lines, %", "Look-alike controls: rate %, share of the wrong answers %", "Other lines of exception line types: rate %, share %",
              "of which, stream showed an exception on the line type: rate % (lines)", "stream showed none: rate % (lines)", "Line types with no rule: lines", "Wrong answers that are a wrong \"escalate\", %")
    for label, key in (("10% wrong", "causes"), ("none wrong", "causes_reviewer_error_0")):
        for meth, rows in r[key].items():
            for x in rows:
                e, a = x["exception_type"], x["lookalike"]
                s1, s0 = e["stream_showed_an_exception_on_the_line_type"], e["stream_showed_none"]
                L.append(row(label, meth, x["budget"], x["ordinary_error"], f"{a['rate']}, {a['share_of_wrong_changed']}", f"{e['rate']}, {e['share_of_wrong_changed']}",
                             f"{s1['rate']} ({s1['lines']})", f"{s0['rate']} ({s0['lines']})", x["no_rule"]["lines"], x["wrong_escalate_share"]))
    L += ["", "### T6. Equal progress: PASSIVE and INFOGAIN at equal accuracy on rule-covered lines (fine schedule)", ""]
    for label, key in (("10% of reviewer verdicts wrong", "equal_progress"), ("reviewer error 0", "equal_progress_reviewer_error_0")):
        L += [f"{label}:", ""] + head("PASSIVE cases", "PASSIVE accuracy on rule-covered lines", "PASSIVE error on ordinary lines", "INFOGAIN cases at that accuracy", "INFOGAIN error on ordinary lines there",
                                      "INFOGAIN minus PASSIVE, points [95% interval]", "Same budget instead: INFOGAIN minus PASSIVE (se), reading")
        for x, y in zip(r[key]["at_equal_rule_covered_accuracy"], r[key]["at_equal_budget_infogain_minus_passive_ordinary_error"]):
            n = f"{x['infogain_budget_at_equal_accuracy']}" + (" or fewer (already past it at the smallest budget)" if x["at_or_below_smallest_budget"] else "")
            more = {"helps": "INFOGAIN has more", "harms": "INFOGAIN has less", "inside noise": "inside noise"}[y["reading"]]
            L.append(row(x["passive_budget"], x["passive_rule_covered_accuracy"], x["passive_ordinary_error"], n, x["infogain_ordinary_error_there"],
                         f"{x['infogain_minus_passive_points']:+.2f} [{x['interval_95'][0]:+.2f}, {x['interval_95'][1]:+.2f}]", f"{y['difference']:+.2f} ({y['standard_error']:.2f}), {more}"))
        L.append("")
    L += ["### T7. What a fixed target on overall label accuracy would read (NOLEARN plus a share of the gap to a perfect labeller)", ""]
    L += head("Mix", "Method", "Share of the gap closed at 30, 60, 120, 300 cases, %", "Target 25%: reached in, cases needed", "Target 50%", "Target 75%")
    for meth, by in r["fixed_target"].items():
        if meth != "NOLEARN":
            for name, x in by.items():
                L.append(row(name, meth, ", ".join(str(v) for v in x["share_of_gap_closed_at_each_budget_pct"]),
                             *[f"{x[f'target_share_{s}']['reached_in']} of {x[f'target_share_{s}']['of']}, {x[f'target_share_{s}']['cases_needed']}" for s in (0.25, 0.5, 0.75)]))
    c = r["check_against_ledger"]
    L += ["", "### T8. Check against the evaluator", ""] + head("Method", "Ledger entry", "Wrong \"changed\" on ordinary lines in the ledger", "In this diagnosis", "Equal")
    L += [row(k, v["ledger_entry"], v["ledger_wrong_changed"], v["diagnosis"], v["equal"]) for k, v in c.items()]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("run", "report", "tables"))
    ap.add_argument("--work", default=None, help="where each institution's answers are kept, one file a run")
    ap.add_argument("--hub", default=None)
    ap.add_argument("--data", default=None, help="the development data; default: the pinned evaluator's own cache in the hub")
    ap.add_argument("--seeds", default=f"{SEEDS[0]}-{SEEDS[-1]}")
    ap.add_argument("--only", nargs="*", default=None, help="runs to do, as method/schedule/verdicts")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "tables":
        print(tables(json.loads(Path(a.out).read_text())))
        return 0
    hub = Hub(a.hub)
    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    if a.cmd == "run":
        sys.path.insert(0, str(contract.ROOT))
        data = Path(a.data) if a.data else hub.dir / "cache" / hub.pin()["digest"][:16] / "dev"
        run(Path(a.work), data, seeds, a.only, lambda *x: print(*x, flush=True))
        return 0
    r = report(Path(a.work), hub, seeds)
    text = json.dumps(r, indent=1)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

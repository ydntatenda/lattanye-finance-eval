"""How private and how useful the twins are, on Institution A, seed 0:  python -m resident.twin_report"""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np

from mvw import data, tabular
from mvw.evalguard import Guard

from . import benchmark
from .gateway import Gateway, canonical
from .twin import TwinMaker

FIGURES = ("original_budget", "adjusted_budget", "audited_actual")


def direction(l):
    return (l["variance"] > 0) - (l["variance"] < 0)


def spread(x) -> dict:
    return {f"p{p}": round(float(np.percentile(x, p)), 3) for p in (0, 50, 90, 99, 100)}


def privacy(twins: list[dict], cases: list[dict], store) -> dict:
    real_lines = {(l["item_code"],) + tuple(l[f] for f in FIGURES) for r in store.records for l in r["lines"]}
    real_amounts = {abs(l[f]) for r in store.records for l in r["lines"] for f in FIGURES + ("variance",) if l[f]}
    amounts = [abs(l[f]) for t in twins for l in t["lines"] for f in FIGURES + ("variance",) if l[f]]
    in_twin = [{(l["item_code"],) + tuple(l[f] for f in FIGURES) for l in t["lines"]} for t in twins]
    # what the same measure gives for a real reviewed case against the statements of OTHER municipalities
    entity = np.array([r["entity"] for r in store.records])
    whole, others = store.M, []
    for c in cases:
        store.M = whole[entity != c["entity"]]
        others.append(store.nearest(c)[0])
    store.M = whole
    names = store.find(canonical(twins))
    return {"twins": len(twins),
            "twins_equal_to_a_real_case": sum(bool(t) and t <= real_lines for t in in_twin),
            "twin_lines_equal_to_a_real_line": sum(len(t & real_lines) for t in in_twin),
            "closest_real_case_share_of_figures_within_1pct": spread([store.nearest(t)[0] for t in twins]),
            "same_measure_real_case_against_other_municipalities": spread(others),
            "scan_hits_names_codes_amounts_percentages_text": sorted(names),
            "twin_amounts": len(amounts),
            "twin_amounts_equal_to_some_real_amount": sum(a in real_amounts for a in amounts),
            "of_which_large_enough_to_be_scanned_for": sum(str(int(a)) in store.amounts for a in amounts)}


def linked(twins: list[dict], sources: list[str], statement_of: dict, store) -> float:
    """An outsider holds every published statement and looks, for each twin, for the one whose lines moved
    in the same directions. How often is that the case the twin's outline came from? (Ties share the credit.)"""
    held = [({l["item_code"]: direction(l) for l in r["lines"]}, r) for r in store.records]
    credit = 0.0
    for t, src in zip(twins, sources):
        score = [sum(d.get(l["item_code"]) == direction(l) for l in t["lines"]) if r["municipality_type"] == t["municipality_type"] else -1
                 for d, r in held]
        top = [r["statement_id"] for s, (_, r) in zip(score, held) if s == max(score)]
        credit += (statement_of[src] in top) / len(top)
    return round(credit / len(twins), 4)


def accuracy(reviews: list[dict], guard: Guard) -> dict:
    return score(tabular.fit_predict(reviews, guard.cases(), 0), guard)


def score(answers, guard) -> dict:
    rows = guard.score(answers, {})
    by = {"all": [r["correct"] for r in rows]}
    for r in rows:
        if r["kind"]:
            by.setdefault(r["kind"], []).append(r["correct"])
    return {k: round(float(np.mean(by[k])), 4) for k in sorted(by)}


def as_reviews(twins):
    return [{"case": t, "lines": t["lines"]} for t in twins]


def main() -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--twin-seeds", type=int, default=3)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        data.build(root, a.seed)
        guard = Guard(root, a.seed)
        store = benchmark.store(root, a.seed)
        reviews, cases, _ = benchmark.reviewed_cases(root, a.seed)
        statement_of = {c["case_id"]: c["statement_id"] for cs in data.load_stream(root, a.seed).values() for c in cs}
        n = len(cases)
        maker = TwinMaker(cases, store)
        twins = maker.make(2 * n, 0)
        runs = [accuracy(as_reviews(twins[:n]), guard)]
        for s in range(1, a.twin_seeds):
            runs.append(accuracy(as_reviews(TwinMaker(cases, store).make(n, s)), guard))
        receipt = Gateway(root / "gateway", store, maker).send_out("twin", twins)
        lifelike = TwinMaker(cases, store, redraw=0.3)
        sample = lifelike.make(n, 0)
        blank = [{**r, "case": {**r["case"], "municipality": "x"}} for r in reviews]
        out = {"privacy": privacy(twins, cases, store),
               "drawn_again_before_passing_the_checks": maker.rejected,
               "gateway_lets_the_batch_out": receipt.allowed,
               "share_of_twins_traced_to_their_outline_case": {"default_redraw_1": linked(twins, maker.sources, statement_of, store),
                                                               "redraw_0.3": linked(sample, lifelike.sources, statement_of, store),
                                                               "chance": round(1 / len(store.records), 4)},
               "accuracy_on_real_held_out_lines": {"written_rules_only": score(tabular.written_answers(guard.cases()), guard),
                                                   "trained_on_real_reviews": accuracy(reviews, guard),
                                                   "trained_on_real_reviews_names_blanked": accuracy(blank, guard),
                                                   "trained_on_as_many_twins_by_twin_seed": runs,
                                                   "trained_on_twice_as_many_twins": accuracy(as_reviews(twins), guard)}}
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    main()

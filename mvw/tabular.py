"""Tabular reference line: gradient-boosted trees trained on exactly the reviewed line verdicts the
arms get (10% deliberately wrong), from the calculator's columns. No model calls, so its numbers
are real whatever backend the arms ran on. It shows what the verdicts alone support: if an arm does
no better than this, it has learned nothing the numbers do not already give away.

  python -m mvw.tabular --seed 0        # trains on the stream's reviewer verdicts and prints its scores
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from . import rules

CODES = sorted(c for c in rules.REVENUE | rules.EXPENDITURE if c not in ("1570", "1590"))
MTYPES = ["metro", "local", "district"]
NAN = float("nan")


def features(case: dict, line: dict, munis: dict[str, int]) -> list[float]:
    """Everything the prompt shows for a line: its own columns, the written rules' verdict on it, the
    municipality (as a category) and its type, and the variance % of every other line in the case."""
    var, pct, adj = line["variance"] or 0.0, line["variance_pct_of_adjusted"], line["adjustment_pct_of_original"]
    sgn = (var > 0) - (var < 0)
    by_code = {l["item_code"]: l for l in case["lines"]}
    f = [float(CODES.index(line["item_code"])), float(munis.get(case["municipality"], -1)) if case["municipality"] in munis else NAN,
         sgn * math.log10(1 + abs(var)), max(-200.0, min(200.0, pct if pct is not None else 999.0 * sgn)),
         max(-200.0, min(200.0, adj)) if adj is not None else NAN, float(line["original_budget"] in (None, 0.0)),
         math.log10(1 + abs(line["adjusted_budget"] or 0.0)), float(line["line_type"] == "expenditure"),
         float(rules.written(line)[0] == "escalate")]
    f += [float(case["municipality_type"] == t) for t in MTYPES]
    f += [(by_code[c]["variance_pct_of_adjusted"] if by_code[c]["variance_pct_of_adjusted"] is not None else NAN)
          if c in by_code and c != line["item_code"] else NAN for c in CODES]
    return f


def fit_predict(reviews: list[dict], cases: list[dict], seed: int = 0) -> dict[str, dict]:
    """Train on the reviewer's verdicts of the reviewed cases; answer the given cases."""
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    munis = {m: i for i, m in enumerate(sorted({rv["case"]["municipality"] for rv in reviews}))}
    X, y = [], []
    for rv in reviews:
        got = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}
        for l in rv["case"]["lines"]:
            X.append(features(rv["case"], l, munis)); y.append(got[l["item_code"]] == "escalate")
    X = np.array(X)
    keep = ~np.all(np.isnan(X), axis=0)        # a line type never seen in a reviewed case gives an empty column
    mdl = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, random_state=seed, categorical_features=[0, 1])
    mdl.fit(X[:, keep], np.array(y))
    out = {}
    for c in cases:
        p = mdl.predict(np.array([features(c, l, munis) for l in c["lines"]])[:, keep])
        out[c["case_id"]] = {"verdicts": {l["item_code"]: "escalate" if v else "clear" for l, v in zip(c["lines"], p)},
                             "confidence": 1.0, "parsed": True}
    return out


def written_answers(cases: list[dict], opposite: bool = False) -> dict[str, dict]:
    """The written rules applied exactly, or always their opposite (the check on the metric)."""
    flip = {"escalate": "clear", "clear": "escalate"}
    return {c["case_id"]: {"verdicts": {l["item_code"]: (flip if opposite else {}).get(rules.written(l)[0], rules.written(l)[0]) for l in c["lines"]},
                           "confidence": 1.0, "parsed": True} for c in cases}


def main():
    from . import analyze, data
    from .evalguard import Guard
    from .reviewer import review_case, strip, visible
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default=str(Path(__file__).resolve().parent.parent / "mvw_data"))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    stream = data.load_stream(Path(a.data_root), a.seed)
    guard = Guard(Path(a.data_root), a.seed)
    # the reviewer's verdicts do not depend on any model's answers (only the reasons do), so no model is needed here
    blank = {"verdicts": {}}
    reviews = [visible(review_case(c, blank, a.seed, "verdict_only")) for r in sorted(stream) for c in stream[r]]
    import pandas as pd
    rows = []
    for k in (3, 6):
        ans = fit_predict([rv for rv in reviews if rv["round"] <= k], guard.cases(), a.seed)
        rows += guard.score(ans, {"arm": "TAB", "checkpoint": k, "seed": a.seed, "mode": "verdict_only", "family": "trees", "backend": "none"})
    for arm, opp in (("WR", False), ("OPP", True)):
        rows += guard.score(written_answers(guard.cases(), opp), {"arm": arm, "checkpoint": 0, "seed": a.seed, "mode": "verdict_only", "family": "trees", "backend": "none"})
    df = pd.DataFrame(rows)
    out = {}
    for (arm, k), d in df.groupby(["arm", "checkpoint"]):
        out[f"{arm}@{k}"] = {kind: analyze.sba_point(d, kinds) for kind, kinds in analyze.POOLS.items()}
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    main()

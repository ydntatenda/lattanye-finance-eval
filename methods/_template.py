"""The template learner of the asking experiment, ported from mvw/ask_ideal.py (mvw/PLAN_ASK.md)
so that it runs through the method interface. Shared by the three baselines; not a method.

A Bayesian learner that keeps, for every line type, a posterior over candidate reviewer rules
drawn from generic template families, and updates it from the reviewer's verdicts under an assumed
10% verdict error. It is told the written rules' verdict on each line, that reviewers are wrong
about one time in ten, and that practice may have changed between the two phases. It is not told
which line types carry a rule or any planted constant: every bar it considers is a quantile of the
phase 1 pool's own visible columns.

The arithmetic is the original's, in the original order, so the numbers match it exactly
(tests/test_swarm.py). Two things differ. The bookkeeping of which reviews a choice may read is
gone: the evaluator now enforces that by what it sends (methods/__init__.py), so the posterior
here is simply over everything observed. And equal candidates are grouped by a faster routine
that returns what numpy's returns (`same_rows`)."""
from __future__ import annotations

import math

import numpy as np

VERDICT_ERROR = 0.10                         # assumed chance that a reviewer verdict is wrong
HAZARD = 0.10                                # assumed chance that a line type's practice was redrawn between the phases
P_NONE = 0.50                                # prior that reviewers just follow the written rules on a line type
DECILES = tuple(i / 10 for i in range(1, 10))
QUARTILES = (0.25, 0.50, 0.75)
MTYPES = ("metro", "local", "district")
LOG_OK, LOG_BAD = math.log(1 - VERDICT_ERROR), math.log(VERDICT_ERROR)


def columns(cases: list[dict]) -> dict[str, dict]:
    """The visible columns of every line of these cases, as arrays, grouped by line type."""
    by: dict[str, list] = {}
    for i, c in enumerate(cases):
        signs = {l["item_code"]: (l["variance"] > 0) - (l["variance"] < 0) for l in c["lines"]}
        for l in c["lines"]:
            by.setdefault(l["item_code"], []).append((i, l, signs))
    out = {}
    for t, rows in by.items():
        pct = [l["variance_pct_of_adjusted"] for _, l, _ in rows]
        out[t] = {"case": np.array([i for i, _, _ in rows]), "var": np.array([l["variance"] for _, l, _ in rows], float),
                  "apct": np.array([math.inf if p is None else abs(p) for p in pct]),     # no adjusted budget: over every percentage bar
                  "adj": np.array([l["adjustment_pct_of_original"] or 0.0 for _, l, _ in rows]),
                  "mtype": np.array([l["municipality_type"] for _, l, _ in rows]),
                  "written": np.array([l["written"] == "escalate" for _, l, _ in rows]),
                  "signs": [s for _, _, s in rows]}
    return out


def _cuts(x, levels) -> list[float]:
    return sorted(set(np.quantile(x, levels).tolist())) if len(x) else []


def template(t: str, a: dict | None) -> dict:
    """The bars and sibling lines the candidate rules for line type t may use, read off the type's own
    lines in the phase 1 pool (a; None if it has none): deciles of the variance % and of the absolute
    variance on each side of the budget, quartiles of the adjustment share in each direction, and
    every other line type seen in the same cases."""
    if a is None:
        return {"bars": {s: ([-math.inf], [0.0]) for s in (1, -1)}, "adj": {1: [], -1: []}, "siblings": []}
    side = {s: np.sign(a["var"]) == s for s in (1, -1)}
    return {"bars": {s: ([-math.inf] + _cuts(a["apct"][side[s] & np.isfinite(a["apct"])], DECILES),
                         [0.0] + _cuts(np.abs(a["var"][side[s]]), DECILES)) for s in (1, -1)},
            "adj": {s: _cuts(s * a["adj"][s * a["adj"] > 0], QUARTILES) for s in (1, -1)},
            "siblings": sorted({k for sg in a["signs"] for k in sg} - {t})}


def predictions(tpl: dict, a: dict) -> tuple[np.ndarray, np.ndarray]:
    """Every candidate rule's verdict on every line of a (True = escalate), and the rules' prior.

    A candidate is 'no rule' (the written rules decide; prior P_NONE) or a context and an action.
    Context families, equal prior each, equal within a family: none; the municipality type is one of
    three; the adjusted budget was raised or cut at all, or by at least a bar; a named sibling line
    of the same case is over or under budget. Actions, for the line over or under budget (equal
    prior): clear it, or escalate it when it is past a bar on variance % and a bar on absolute
    variance (either bar may be absent). Where the context does not hold or the action does not
    fire, the written rules decide."""
    n = len(a["var"])
    side = {s: np.sign(a["var"]) == s for s in (1, -1)}
    families = [[np.ones(n, bool)],
                [a["mtype"] == m for m in MTYPES],
                [s * a["adj"] > 0 for s in (1, -1)] + [s * a["adj"] >= x for s in (1, -1) for x in tpl["adj"][s]],
                [np.array([sg.get(k, 0) == s for sg in a["signs"]], bool) for k in tpl["siblings"] for s in (1, -1)]]
    families = [f for f in families if f]
    ctx = np.array([c for f in families for c in f])
    w_ctx = np.concatenate([np.full(len(f), 1 / len(families) / len(f)) for f in families])
    act, clear, w_act = [], [], []
    for s in (1, -1):
        bars = [side[s] & (a["apct"] > p) & (np.abs(a["var"]) >= r) for p in tpl["bars"][s][0] for r in tpl["bars"][s][1]]
        act += [side[s]] + bars
        clear += [True] + [False] * len(bars)
        w_act += [0.25] + [0.25 / len(bars)] * len(bars)
    fires = ctx[:, None, :] & np.array(act)[None]
    m = np.where(np.array(clear)[None, :, None], a["written"] & ~fires, a["written"] | fires).reshape(-1, n)
    return np.vstack([a["written"][None], m]), np.concatenate([[P_NONE], (1 - P_NONE) * np.outer(w_ctx, w_act).ravel()])


def _entropy(q):
    return -(q * np.log2(q) + (1 - q) * np.log2(1 - q))


def _posterior(logp, ll1, ll2=None) -> np.ndarray:
    """Phase 1 (ll2 is None): the prior times the likelihood of the phase 1 verdicts. Phase 2: with
    chance HAZARD the line type's practice was redrawn from the prior at the boundary, otherwise it
    is as phase 1 left it; then the likelihood of the phase 2 verdicts."""
    p = np.exp(logp + ll1 - (logp + ll1).max())
    p /= p.sum()
    if ll2 is None:
        return p
    p = ((1 - HAZARD) * p + HAZARD * np.exp(logp)) * np.exp(ll2 - ll2.max())
    return p / p.sum()


def same_rows(rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Group equal rows: the first row of each group, groups in sorted order, and each row's group.
    The same answer as np.unique(rows, axis=0, return_index=True, return_inverse=True), which the
    original calls, about ten times sooner (it is most of the time a learner takes to set up)."""
    o = np.lexsort(rows.T[::-1])
    new = np.r_[True, (rows[o][1:] != rows[o][:-1]).any(axis=1)]
    group = np.empty(len(o), np.intp)
    group[o] = np.cumsum(new) - 1
    return o[new], group


class Learner:
    """One posterior per line type over that type's candidate rules. Candidates that give the same
    verdicts on every pool line are merged (their priors add): no review can tell them apart."""

    def __init__(self, pool: dict[int, list[dict]]):
        self.pool = {ph: [c["case_id"] for c in cases] for ph, cases in pool.items()}
        cases = pool[1] + pool[2]
        self.row = {c["case_id"]: i for i, c in enumerate(cases)}
        self.phase = {c["case_id"]: ph for ph, cs in pool.items() for c in cs}
        first = columns(pool[1])
        self.types = {}
        for t, a in columns(cases).items():
            tpl = template(t, first.get(t))
            m0, w0 = predictions(tpl, a)
            keep, group = same_rows(np.packbits(m0, axis=1))
            self.types[t] = {"tpl": tpl, "w0": w0, "group": group, "m": m0[keep], "mf": m0[keep].astype(np.float32),
                             "logp": np.log(np.bincount(group, w0)), "case": a["case"], "col": {int(i): j for j, i in enumerate(a["case"])},
                             "ll": {ph: np.zeros(len(keep)) for ph in (1, 2)},      # log likelihood of the verdicts seen in each phase
                             "gain": {}}
        self._eval = (None, {})

    def gains(self, ph: int) -> np.ndarray:
        """Expected information gain (bits) of reviewing each pool case now: summed over its lines,
        the entropy of the verdict we expect minus the entropy a verdict has anyway from reviewer error."""
        g = np.zeros(len(self.row))
        for T in self.types.values():
            if ph not in T["gain"]:
                post = _posterior(T["logp"], T["ll"][1]) if ph == 1 else _posterior(T["logp"], T["ll"][1], T["ll"][2])
                q = VERDICT_ERROR + (1 - 2 * VERDICT_ERROR) * np.clip(post @ T["mf"], 0.0, 1.0)
                T["gain"][ph] = _entropy(q) - _entropy(VERDICT_ERROR)
            g[T["case"]] += T["gain"][ph]
        return g

    def best(self, ph: int, taken: list[str]) -> str:
        """The unreviewed case of this phase with the highest expected gain; ties by case id."""
        g, done = self.gains(ph), set(taken)
        return min((c for c in self.pool[ph] if c not in done), key=lambda c: (-round(float(g[self.row[c]]), 9), c))

    def observe(self, review: dict) -> None:
        """Update from one reviewed case: the reviewer's verdict on each of its lines, nothing else."""
        ph, i = self.phase[review["case_id"]], self.row[review["case_id"]]
        for l in review["lines"]:
            T = self.types[l["item_code"]]
            said = l["reviewer_verdict"] == "escalate"
            T["ll"][ph] = T["ll"][ph] + np.where(T["m"][:, T["col"][i]] == said, LOG_OK, LOG_BAD)
            T["gain"] = {}

    def predictive(self, cases: list[dict]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        """For each line type the pool has shown: which of these cases hold a line of it, and the
        chance the practice escalates that line under the posterior over everything observed.
        Candidates merged in the pool keep their prior proportions."""
        if self._eval[0] is not cases:          # each candidate group's prior-weighted verdicts on these lines, worked out once
            table = {}
            for t, a in columns(cases).items():
                T = self.types.get(t)
                if T is not None:
                    o = np.argsort(T["group"], kind="stable")
                    weighted = (T["w0"][:, None] * predictions(T["tpl"], a)[0])[o]
                    table[t] = (a["case"], np.add.reduceat(weighted, np.searchsorted(T["group"][o], np.arange(len(T["logp"]))), axis=0))
            self._eval = (cases, table)
        out = {}
        for t, (case, mean) in self._eval[1].items():
            T = self.types[t]
            post = _posterior(T["logp"], T["ll"][1], T["ll"][2])
            out[t] = (case, (post / np.exp(T["logp"])) @ mean)
        return out

    def answers(self, cases: list[dict]) -> dict[str, dict[str, str]]:
        """On each line, the verdict the posterior gives more than even odds. A line type the pool
        never showed gets the written verdict."""
        out = {c["case_id"]: {l["item_code"]: l["written"] for l in c["lines"]} for c in cases}
        for t, (case, p) in self.predictive(cases).items():
            for i, e in zip(case, p > 0.5):
                out[cases[i]["case_id"]][t] = "escalate" if e else "clear"
        return out

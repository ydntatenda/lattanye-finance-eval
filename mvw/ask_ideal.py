"""The asking experiment's template learner, and its no-model track (mvw/PLAN_ASK.md).

A Bayesian learner that keeps, for every line type, a posterior over candidate reviewer rules drawn
from generic template families, and updates it from the reviewer's verdicts under an assumed 10%
verdict error. It is used twice:

  - by mvw/ask.py, as the INFOGAIN policy: it picks which case the expert reviews next (the case
    with the highest expected information gain summed over its lines). No model call is involved.
  - here, alone, as an ideal learner: it also answers the evaluation cases from its posterior, so
    PASSIVE, RANDOM and INFOGAIN can be compared with no language model at all.

      python -m mvw.ask_ideal --seeds 0-199

The no-model numbers are a ceiling for a learner that knows the template families. They are not a
language-model result.

What the learner is told: the written rules (every arm has them), the calculator's columns for each
line, that reviewers are wrong about one time in ten, and that practice may have changed between the
two phases. What it is not told: which line types carry a rule, any planted constant, or any label.
Every bar it considers is a quantile of the phase 1 pool's own visible columns."""
from __future__ import annotations

import argparse
import json
import math
import random
import tempfile
from pathlib import Path

import numpy as np

from . import rules
from .reviewer import strip

ROUNDS = (15, 15, 30, 90)                    # cases chosen per selection round, in each phase
CUM = tuple(int(x) for x in np.cumsum(ROUNDS))      # 15, 30, 60, 150 reviewed cases per phase
OVERALL = tuple(2 * x for x in CUM)          # 30, 60, 120, 300 reviewed cases over both phases
PHASES = {1: (1, 2, 3), 2: (4, 5, 6)}        # stream rounds in each phase's pool
POOLS = {"K1": ["K1"], "K2": ["K2"], "K3": ["K3"], "K2+K3": ["K2", "K3"], "K4": ["K4"], "all": ["K1", "K2", "K3", "K4"]}
HEADLINE_POOL = "K2+K3"
TARGET_SHARE = 0.80                          # the target is arm A's level plus this share of PASSIVE's gain at budget 300

VERDICT_ERROR = 0.10                         # assumed chance that a reviewer verdict is wrong
HAZARD = 0.10                                # assumed chance that a line type's practice was redrawn between the phases
P_NONE = 0.50                                # prior that reviewers just follow the written rules on a line type
DECILES = tuple(i / 10 for i in range(1, 10))
QUARTILES = (0.25, 0.50, 0.75)
MTYPES = ("metro", "local", "district")
LOG_OK, LOG_BAD = math.log(1 - VERDICT_ERROR), math.log(VERDICT_ERROR)


# ---------------------------------------------------------------- pools and the orders that need no learner


def pools(stream: dict[int, list[dict]]) -> dict[int, list[dict]]:
    """Each phase's pool as an arm may see it: the calculator's columns, no labels, in stream order."""
    return {ph: [strip(c) for r in rounds for c in stream[r]] for ph, rounds in PHASES.items()}


def fixed_order(policy: str, pool: dict[int, list[dict]], seed: int) -> dict[int, list[str]] | None:
    """PASSIVE: the order the cases arrive in the stream. RANDOM: uniform from the phase pool, seeded.
    Any other policy has no fixed order (None)."""
    if policy == "PASSIVE":
        return {ph: [c["case_id"] for c in cases] for ph, cases in pool.items()}
    if policy == "RANDOM":
        return {ph: random.Random(f"ask-random|{seed}|{ph}").sample(sorted(c["case_id"] for c in cases), len(cases)) for ph, cases in pool.items()}
    return None


def reviewed_at(order: dict[int, list[str]], j: int) -> list[str]:
    """The cases reviewed at budget OVERALL[j]: the first CUM[j] chosen in each phase."""
    return order[1][:CUM[j]] + order[2][:CUM[j]]


def budget_to(target, curve, budgets=OVERALL) -> np.ndarray:
    """Reviewed cases needed to reach the target: the first budget at which the curve is at or above
    it, interpolated on log budget between the two budgets around the crossing. A curve already at
    the target at the smallest budget gives that budget (so the true need may be smaller). A curve
    that never reaches it gives nan ('not reached'). curve: one row per budget, one column per draw."""
    y = np.atleast_2d(np.asarray(curve, float).T).T
    t = np.broadcast_to(np.asarray(target, float), y.shape[1:])
    lb, out = np.log(budgets), np.full(y.shape[1], np.nan)
    done = y[0] >= t
    out[done] = lb[0]
    for i in range(1, len(budgets)):
        hit = ~done & (y[i] >= t)
        with np.errstate(divide="ignore", invalid="ignore"):
            x = lb[i - 1] + (t - y[i - 1]) / (y[i] - y[i - 1]) * (lb[i] - lb[i - 1])
        out[hit] = x[hit]
        done |= hit
    return np.exp(out)


# ---------------------------------------------------------------- the template families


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
                  "written": np.array([rules.written(l)[0] == "escalate" for _, l, _ in rows]),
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


# ---------------------------------------------------------------- the learner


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
            _, keep, group = np.unique(np.packbits(m0, axis=1), axis=0, return_index=True, return_inverse=True)
            group = group.ravel()
            self.types[t] = {"tpl": tpl, "w0": w0, "group": group, "m": m0[keep], "mf": m0[keep].astype(np.float32),
                             "logp": np.log(np.bincount(group, w0)), "case": a["case"], "col": {int(i): j for j, i in enumerate(a["case"])}}
        self._eval = (None, {})
        self.reset()

    def reset(self) -> "Learner":
        for T in self.types.values():
            T["ll"] = {ph: np.zeros(len(T["logp"])) for ph in (1, 2)}      # log likelihood of the verdicts seen in each phase
            T["ll1"] = T["ll"][1]                                           # the phase 1 evidence a phase 2 choice may read
            T["gain"] = {}
        self.snap = {}
        return self

    def gains(self, ph: int) -> np.ndarray:
        """Expected information gain (bits) of reviewing each pool case now: summed over its lines,
        the entropy of the verdict we expect minus the entropy a verdict has anyway from reviewer error."""
        g = np.zeros(len(self.row))
        for T in self.types.values():
            if ph not in T["gain"]:
                post = _posterior(T["logp"], T["ll"][1]) if ph == 1 else _posterior(T["logp"], T["ll1"], T["ll"][2])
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

    def run(self, reveal, order: dict[int, list[str]] | None = None) -> dict[int, list[str]]:
        """Review every case of both pools in four selection rounds a phase, one case at a time.
        order=None chooses each case by expected information gain; otherwise the given order is
        followed. reveal(case_id) returns the reviewer's visible review of a case and is called only
        for a case that has just been chosen.

        What a choice may read: a phase 1 choice reads the phase 1 reviews made before it. A phase 2
        choice in selection round j reads the phase 1 reviews of rounds 1 to j and the phase 2
        reviews made before it. So the cases reviewed at every budget were chosen from reviews that
        budget also holds, and the reviewed sets are nested."""
        out = {1: [], 2: []}
        for ph in (1, 2):
            for j, n in enumerate(ROUNDS):
                if ph == 2:
                    for t, T in self.types.items():
                        T["ll1"], T["gain"] = self.snap[(1, j)][t], {}
                for _ in range(n):
                    cid = order[ph][len(out[ph])] if order else self.best(ph, out[ph])
                    self.observe(reveal(cid))
                    out[ph].append(cid)
                self.snap[(ph, j)] = {t: T["ll"][ph].copy() for t, T in self.types.items()}
        return out

    def predictive(self, cases: list[dict], j: int) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        """For each line type the pool has shown: which of these cases hold a line of it, and the
        chance the practice escalates that line under the posterior after selection round j of both
        phases. Candidates merged in the pool keep their prior proportions."""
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
            post = _posterior(T["logp"], self.snap[(1, j)][t], self.snap[(2, j)][t])
            out[t] = (case, (post / np.exp(T["logp"])) @ mean)
        return out

    def answers(self, cases: list[dict], j: int) -> dict[str, dict]:
        """The ideal learner's answers at budget OVERALL[j]: on each line, the verdict its posterior
        gives more than even odds. A line type the pool never showed gets the written verdict."""
        out = {c["case_id"]: {"verdicts": {l["item_code"]: rules.written(l)[0] for l in c["lines"]}, "confidence": 1.0, "parsed": True} for c in cases}
        for t, (case, p) in self.predictive(cases, j).items():
            for i, e in zip(case, p > 0.5):
                out[cases[i]["case_id"]]["verdicts"][t] = "escalate" if e else "clear"
        return out


def infogain_order(pool: dict[int, list[dict]], reveal) -> dict[int, list[str]]:
    """The INFOGAIN policy: the order in which the template learner asks for each phase's cases."""
    return Learner(pool).run(reveal)


# ---------------------------------------------------------------- the no-model track

IDEAL_POLICIES = ("PASSIVE", "RANDOM", "INFOGAIN")


def one_seed(seed: int) -> dict:
    """One seeded run: build that seed's data (stream, evaluation cases, which verdicts are wrong),
    let the template learner review both pools under each policy, and score its answers at every
    budget on all the evaluation cases with the experiment's own scorer."""
    import pandas as pd

    from . import analyze, data, tabular
    from .evalguard import Guard
    from .reviewer import review_case, visible
    with tempfile.TemporaryDirectory() as d:
        data.build(Path(d), seed)
        stream, guard = data.load_stream(Path(d), seed), Guard(Path(d), seed)
        cases = guard.cases()

        def score(ans):
            df = pd.DataFrame(guard.score(ans, {"seed": seed}))
            return {pool: analyze.sba_point(df, kinds) for pool, kinds in POOLS.items()}
        # the reviewer's verdicts do not depend on any model's answers (only its reasons do), so no model is needed
        reviews = {c["case_id"]: visible(review_case(c, {"verdicts": {}}, seed, "verdict_only")) for r in stream for c in stream[r]}
        pool = pools(stream)
        learner = Learner(pool)
        out = {"seed": seed, "written_rules": score(tabular.written_answers(cases)), "acc": {}, "reviewed_lines": {}}
        for pol in IDEAL_POLICIES:
            order = learner.reset().run(reviews.__getitem__, fixed_order(pol, pool, seed))
            out["acc"][pol] = [score(learner.answers(cases, j)) for j in range(len(ROUNDS))]
            out["reviewed_lines"][pol] = [sum(len(reviews[c]["lines"]) for c in reviewed_at(order, j)) for j in range(len(ROUNDS))]
    return out


def summarise(runs: list[dict]) -> dict:
    """Across seeded runs: scope-balanced accuracy by rule family, policy and budget (mean and the
    central 95% of runs), and the budget each policy needs to reach the target on the headline pool."""
    pct = lambda x: [float(v) for v in np.nanpercentile(x, [2.5, 50, 97.5])]
    acc = {pol: {pool: np.array([[r["acc"][pol][j][pool] for r in runs] for j in range(len(ROUNDS))]) for pool in POOLS} for pol in IDEAL_POLICIES}
    out = {"runs": len(runs), "seeds": [r["seed"] for r in runs], "budgets": list(OVERALL), "accuracy": {}, "target": {}}
    for pol in IDEAL_POLICIES:
        out["accuracy"][pol] = {pool: [{"mean": float(a.mean()), "lo": pct(a)[0], "hi": pct(a)[2]} for a in acc[pol][pool]] for pool in POOLS}
        out.setdefault("reviewed_lines", {})[pol] = [float(np.mean([r["reviewed_lines"][pol][j] for r in runs])) for j in range(len(ROUNDS))]
    for pool in (HEADLINE_POOL, "K1", "K2", "K3"):
        base = np.array([r["written_rules"][pool] for r in runs])
        target = base + TARGET_SHARE * (acc["PASSIVE"][pool][-1] - base)       # per run, as the plan defines it
        need = {pol: budget_to(target, acc[pol][pool]) for pol in IDEAL_POLICIES}
        res = {"written_rules_mean": float(base.mean()), "target_mean": float(target.mean()), "policies": {}}
        for pol in IDEAL_POLICIES:
            b, ratio = need[pol], need["PASSIVE"] / need[pol]
            res["policies"][pol] = {"budget_median": pct(b)[1], "budget_lo": pct(b)[0], "budget_hi": pct(b)[2], "budget_mean": float(np.nanmean(b)),
                                    "not_reached_runs": int(np.isnan(b).sum()), "at_smallest_budget_runs": int((b <= OVERALL[0] + 1e-9).sum()),
                                    "passive_budget_over_this_median": pct(ratio)[1], "ratio_lo": pct(ratio)[0], "ratio_hi": pct(ratio)[2],
                                    "ratio_of_mean_curves": float((budget_to(target.mean(), acc["PASSIVE"][pool].mean(1)) / budget_to(target.mean(), acc[pol][pool].mean(1)))[0]),
                                    "runs_needing_fewer_than_passive": int((ratio > 1).sum()), "runs_needing_at_most_half": int((ratio >= 2).sum()),
                                    "runs_needing_more_than_passive": int((ratio < 1).sum())}
        out["target"][pool] = res
    return out


def table(s: dict) -> str:
    L = [f"Ideal template learner, no language model: a ceiling, not a model result. {s['runs']} seeded runs. Scope-balanced accuracy (%), "
         "mean over runs [central 95% of runs]. 50 is what the written rules score.", "",
         "| Rule family | Policy | " + " | ".join(f"{b} cases" for b in s["budgets"]) + " |", "|---|---|" + "---|" * len(s["budgets"])]
    for pool in POOLS:
        for pol in IDEAL_POLICIES:
            L.append(f"| {pool} | {pol} | " + " | ".join(f"{x['mean']:.1f} [{x['lo']:.1f}, {x['hi']:.1f}]" for x in s["accuracy"][pol][pool]) + " |")
    L += ["", "Reviewed cases needed to reach the target (the written rules' score plus 80% of PASSIVE's gain at 300 cases, set per run), "
          "interpolated on log budget. Median over runs [central 95%]. A run already at the target at 30 cases counts as 30.", "",
          "| Rule family | Policy | Cases needed | PASSIVE's cases / this policy's | Same ratio on the mean curves | Runs needing fewer / at most half / more than PASSIVE | Runs at the target by 30 cases | Not reached |",
          "|---|---|---|---|---|---|---|---|"]
    for pool, res in s["target"].items():
        for pol, x in res["policies"].items():
            L.append(f"| {pool} | {pol} | {x['budget_median']:.0f} [{x['budget_lo']:.0f}, {x['budget_hi']:.0f}] | "
                     f"{x['passive_budget_over_this_median']:.2f} [{x['ratio_lo']:.2f}, {x['ratio_hi']:.2f}] | {x['ratio_of_mean_curves']:.2f} | "
                     f"{x['runs_needing_fewer_than_passive']} / {x['runs_needing_at_most_half']} / {x['runs_needing_more_than_passive']} | "
                     f"{x['at_smallest_budget_runs']} | {x['not_reached_runs']} |")
    return "\n".join(L)


def main(argv=None):
    from multiprocessing import Pool
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", default="0-199", help="data seeds, as a range (0-199) or a comma-separated list")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--out", default=None, help="write the per-run numbers and the summary here as JSON")
    a = ap.parse_args(argv)
    lo, _, hi = a.seeds.partition("-")
    seeds = list(range(int(lo), int(hi) + 1)) if hi else [int(x) for x in a.seeds.split(",")]
    with Pool(a.procs) as p:
        runs = sorted(p.imap_unordered(one_seed, seeds), key=lambda r: r["seed"])
    s = summarise(runs)
    if a.out:
        Path(a.out).write_text(json.dumps({"summary": s, "runs": runs}, indent=1))
    print(table(s))
    return s


if __name__ == "__main__":
    main()

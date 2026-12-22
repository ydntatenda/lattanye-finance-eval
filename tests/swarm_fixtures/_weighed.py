"""Shared code of ex-structure's methods (claim 43); not a method.

Two changes to how the template learner (methods/_template.py) turns reviews into answers. The
asking is untouched: the next case is still INFOGAIN's.

1. Answers for the balanced score. The template answers a line "escalate" when the posterior
   gives that more than even odds. Practice differs from the written rules on few lines, and the
   lab's score counts the lines practice changes and the lines it leaves alone equally, so even
   odds is the wrong bar: it leaves a likely rule unused until one candidate holds half the
   posterior by itself. Here a line is answered against the written rules when that raises the
   expected balanced score under the posterior. For candidate rule r that changes h_r of the
   line type's n lines being answered, saying "changed" on line i is worth

        + post(r) / h_r          if r changes line i
        - post(r) / (n - h_r)    if r leaves it alone

   and a candidate that changes none of these lines (including "no rule") costs post(r) / n: a
   line type with no rule is counted as all lines left alone, so the method is not paid for
   inventing practice where the reviews show none. Summed over candidates this is a weighted
   vote of every single-factor rule still standing, so a line that several plausible rules
   would change is answered as changed even when no one rule is likely: a judgment that weighs
   several factors is read off the posterior without being told its form.

2. No single rule may fit (optional, ETAS). When reviewers weigh several factors, no candidate is
   right and the posterior piles onto whichever single rule is least wrong. The likelihood is
   raised to a power eta <= 1 (a flatter posterior, more rules keep a vote), and the powers are
   mixed per line type by leave-one-out evidence: how well each power's posterior predicts every
   reviewed verdict from the other reviews of the same phase.

Nothing here is a constant of any institution's practice: every bar is still a quantile of the
pool's own columns, and the counts h_r and n are read off the unlabelled lines being answered."""
from __future__ import annotations

import math

import numpy as np

from ._template import VERDICT_ERROR, Learner, _posterior, columns, predictions
from .passive import Method as Passive


def loo_evidence(T: dict, obs: dict, eta: float) -> float:
    """Sum over the reviewed lines of a line type of the log chance the tempered posterior gives
    the verdict that was seen, from the other reviews (phase 1 lines under the phase 1 posterior,
    phase 2 lines under the phase 2 posterior). Exact for a posterior that is a prior times a
    product of likelihoods; the phase 2 posterior's redraw term is left as it is."""
    ok, bad, total = 1 - VERDICT_ERROR, VERDICT_ERROR, 0.0
    for ph in (1, 2):
        if not obs[ph]:
            continue
        cols = np.array([c for c, _ in obs[ph]])
        said = np.array([s for _, s in obs[ph]])
        post = _posterior(T["logp"], eta * T["ll"][1]) if ph == 1 else _posterior(T["logp"], eta * T["ll"][1], eta * T["ll"][2])
        a = np.clip(post @ (T["m"][:, cols] == said[None]), 0.0, 1.0)        # posterior mass that agrees with each verdict
        num = a * ok ** (1 - eta) + (1 - a) * bad ** (1 - eta)
        den = a * ok ** (-eta) + (1 - a) * bad ** (-eta)
        total += float(np.log(num / den).sum())
    return total


class Method(Passive):
    """INFOGAIN's asking; answers by expected balanced score, optionally over tempered posteriors."""

    ETAS = (1.0,)              # likelihood powers mixed by leave-one-out evidence; (1.0,) is the plain posterior
    BALANCED = True            # False: the template's more-than-even-odds answers (for ablation)
    NONE_COST = 1.0            # weight of "this line type has no rule" as a reason not to answer against the written rules

    def __init__(self, pool, rng_seed):
        super().__init__(pool, rng_seed)
        self.obs = {t: {1: [], 2: []} for t in self.learner.types}
        self._table = (None, {})

    def choose(self, phase, reviewed):
        return self.learner.best(phase, reviewed)

    def observe(self, review):
        L = self.learner
        L.observe(review)
        ph, i = L.phase[review["case_id"]], L.row[review["case_id"]]
        for l in review["lines"]:
            self.obs[l["item_code"]][ph].append((L.types[l["item_code"]]["col"][i], l["reviewer_verdict"] == "escalate"))

    # ------------------------------------------------------------------ answering

    def _posterior(self, t: str) -> np.ndarray:
        """The posterior over a line type's candidate groups: one tempered posterior per power,
        mixed by leave-one-out evidence."""
        T = self.learner.types[t]
        posts = [_posterior(T["logp"], e * T["ll"][1], e * T["ll"][2]) for e in self.ETAS]
        if len(posts) == 1:
            return posts[0]
        ev = np.array([loo_evidence(T, self.obs[t], e) for e in self.ETAS])
        w = np.exp(ev - ev.max())
        w /= w.sum()
        return sum(wi * p for wi, p in zip(w, posts))

    def _changes(self, cases):
        """For each line type the pool has shown: the cases that hold a line of it, the written
        verdicts, and which of these lines every candidate rule changes (worked out once)."""
        if self._table[0] is not cases:
            table = {}
            for t, a in columns(cases).items():
                T = self.learner.types.get(t)
                if T is not None:
                    m, _ = predictions(T["tpl"], a)
                    table[t] = (a["case"], a["written"], m ^ a["written"][None])
            self._table = (cases, table)
        return self._table[1]

    def predict(self, cases):
        if not self.BALANCED and len(self.ETAS) == 1:
            return self.learner.answers(cases)
        out = {c["case_id"]: {l["item_code"]: l["written"] for l in c["lines"]} for c in cases}
        for t, (case, written, dev) in self._changes(cases).items():
            T = self.learner.types[t]
            pc = (self._posterior(t) / np.exp(T["logp"]))[T["group"]] * T["w0"]       # posterior of every candidate, merged or not
            n = dev.shape[1]
            if self.BALANCED:
                h = dev.sum(axis=1)
                some = h > 0
                d = dev[some].astype(np.float32)
                up = (pc[some] / h[some]) @ d                                         # worth of "changed" where the candidate changes the line
                rest = np.where(h[some] < n, pc[some] / np.maximum(n - h[some], 1), 0.0)
                down = rest.sum() - rest @ d                                          # cost where the candidate leaves the line alone
                flip = up - down - self.NONE_COST * pc[~some].sum() / n > 0
            else:
                flip = pc @ dev.astype(np.float32) > 0.5
            for i, f, w in zip(case, flip, written):
                out[cases[i]["case_id"]][t] = ("clear" if w else "escalate") if f else ("escalate" if w else "clear")
        return out

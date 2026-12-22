"""Shared code of ex-design's methods (builds on finding 48, methods/_weighed.py); not a method.

The cost of a wrong "changed" answer, put where the look-alikes are. Finding 48 answers a line
against the written rules when that raises the expected balanced score, and for a candidate rule r
that leaves a line alone it charges post(r) / (n - h_r): the lines r leaves alone are taken to be
all n - h_r other lines of the line type. Most of those could never be mistaken for a line r
changes: they sit on the other side of the budget, or the written rules already give them the
verdict r would. The lines that test whether a rule's reach is known are its look-alikes: same
line type, same side of the budget, same written verdict as the lines r changes, but outside its
context or short of its bar. Spreading the cost over all other lines makes each look-alike nearly
free to answer as changed, so once a rule is seen it is applied to everything near it.

Here a share ALPHA of that cost is charged on r's look-alikes only: post(r) / k_r each, k_r the
number of lines of r's side and written verdict that r leaves alone. The rest is charged as in
finding 48. ALPHA = 0 is finding 48 exactly. Asking, learner and posterior are unchanged.

Nothing here is a constant of any institution's practice: sides, written verdicts and counts are
read off the unlabelled lines being answered."""
from __future__ import annotations

import numpy as np

from ._template import columns, predictions
from ._weighed import Method as Weighed


class Method(Weighed):
    ETAS = (1.0,)
    ALPHA = 1.0
    PRICE = 1.0                # multiplies every cost of a wrong 'changed' answer; 1.0 is finding 48's (with ALPHA = 0)

    def _changes(self, cases):
        if self._table[0] is not cases:
            table = {}
            for t, a in columns(cases).items():
                T = self.learner.types.get(t)
                if T is not None:
                    m, _ = predictions(T["tpl"], a)
                    dev = m ^ a["written"][None]
                    cls = (np.sign(a["var"]) > 0) * 2 + a["written"]            # side of the budget and written verdict; a line on budget is changed by no rule
                    masks = np.array([(cls == c) & (a["var"] != 0) for c in range(4)])
                    per = dev.astype(np.float32) @ masks.T.astype(np.float32)    # lines each candidate changes, by class (all in one class)
                    own = per.argmax(axis=1)
                    table[t] = (a["case"], a["written"], dev, own, masks.sum(axis=1), np.where(a["var"] != 0, cls, -1))
            self._table = (cases, table)
        return self._table[1]

    def predict(self, cases):
        out = {c["case_id"]: {l["item_code"]: l["written"] for l in c["lines"]} for c in cases}
        for t, (case, written, dev, own, size, cls) in self._changes(cases).items():
            T = self.learner.types[t]
            pc = (self._posterior(t) / np.exp(T["logp"]))[T["group"]] * T["w0"]
            n = dev.shape[1]
            h = dev.sum(axis=1)
            some = h > 0
            d = dev[some].astype(np.float32)
            p, hs, cl = pc[some], h[some], own[some]
            up = (p / hs) @ d
            rest = np.where(hs < n, p / np.maximum(n - hs, 1), 0.0)                 # finding 48: over every line the candidate leaves alone
            down = rest.sum() - rest @ d
            k = size[cl] - hs                                                       # the candidate's look-alikes
            near = np.where(k > 0, p / np.maximum(k, 1), 0.0)
            by_class = np.bincount(cl, near, minlength=4)
            look = np.where(cls >= 0, by_class[np.maximum(cls, 0)], 0.0) - near @ d  # a candidate changes lines of its own class only
            flip = up - self.PRICE * ((1 - self.ALPHA) * down + self.ALPHA * look + self.NONE_COST * pc[~some].sum() / n) > 0
            for i, f, w in zip(case, flip, written):
                out[cases[i]["case_id"]][t] = ("clear" if w else "escalate") if f else ("escalate" if w else "clear")
        return out

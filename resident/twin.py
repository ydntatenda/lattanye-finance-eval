"""The twin maker: made-up cases that behave like the institution's reviewed cases.

Method. Every line is blended from two real lines of different municipalities:
 1. The outline of a twin (municipality type and which line types) comes from one randomly chosen real
    case with one line dropped. Each line's direction of variance and reviewer verdict are then drawn
    again from other cases with that line type (share `redraw` of the lines; the default is all).
    Keeping the real case's own directions looks more lifelike but lets anyone holding the published
    statements work out which case a twin came from (seed 1: 68% of twins at redraw 0, 25% at 0.3,
    0.8% at 1), so the default gives up the link between lines of one case.
 2. For each line, the stratum is the real lines with the same line type, direction, verdict and pattern
    of blanks and zeros. One donor is drawn from it and mixed, at a random weight between 0.25 and 0.75,
    with one of its five nearest lines from another municipality (size, variance %, adjustment %, on
    compressed scales). Small noise is added. This is SMOTE-style interpolation.
 3. Amounts are rebuilt from the mixed values and rounded to whole rand; variance and percentages are
    worked out again from them. Names, ids and years are invented or drawn at random.
 4. A twin that the gateway's own checks would stop is thrown away and drawn again.
Line types and strata seen in fewer than MIN_ENTITIES municipalities are not used.

Why it does not copy: no amount is carried over, and no line comes from a single real line. This is not
a formal guarantee (it is not differential privacy). resident/twin_report.py measures what is left."""
from __future__ import annotations

import random
from collections import defaultdict

import numpy as np

from .gateway import CASE_FIELDS, LINE_FIELDS, canonical, digest, too_close
from .scan import RecordStore

MIN_ENTITIES = 5
NOISE = 0.03
TOWNS = {"local": 150, "district": 40, "metro": 10}      # invented entities of each type: about as many as real ones


def _id(number):
    """Runs of three digits only: a longer one, read backwards, can equal a real amount and block the twin for ever."""
    return f"T-{number // 1000}-{number % 1000:03d}"


def _pattern(l):
    sign = lambda x: "none" if x is None else (x > 0) - (x < 0)
    return tuple(sign(l[f]) for f in ("original_budget", "adjusted_budget", "audited_actual"))


def _to_scale(l):
    """Four numbers per line on compressed scales: size, variance %, adjustment % (rand instead of % where the base is 0)."""
    slog = lambda x: np.arcsinh((x or 0.0) / 1000.0)
    var, adj = l["variance_pct_of_adjusted"], l["adjustment_pct_of_original"]
    return np.array([slog(l["adjusted_budget"]), np.arcsinh(var / 5) if var is not None else slog(l["audited_actual"]),
                     np.arcsinh(adj / 5) if adj is not None else slog(l["original_budget"]), slog(l["variance"])])


def _from_scale(x, like):
    """Whole-rand amounts with the same pattern of blanks and zeros as `like`."""
    size = float(np.sinh(x[0]) * 1000) if like["adjusted_budget"] else 0.0
    act = size + float(np.sinh(x[1]) * 5) / 100 * abs(size) if like["variance_pct_of_adjusted"] is not None else float(np.sinh(x[1]) * 1000)
    pct = float(np.sinh(x[2]) * 5) / 100
    if like["original_budget"] in (None, 0.0):
        orig = like["original_budget"]
    elif like["adjusted_budget"]:       # adjusted = original + pct * |original|
        orig = size / (1 + pct) if like["original_budget"] > 0 and pct != -1 else size / (1 - pct) if pct != 1 else size
    else:
        orig = float(np.sinh(x[2]) * 1000)
    return orig if orig is None else float(round(orig)), float(round(size)), 0.0 if like["audited_actual"] == 0 else float(round(act))


class TwinMaker:
    """cases: reviewed cases as the arms see them, each line carrying the reviewer's verdict in
    `reviewer_verdict`; `entity` is used to keep the two donors of a line apart and never leaves."""

    def __init__(self, cases: list[dict], store: RecordStore, redraw: float = 1.0):
        self.cases, self.store, self.redraw = cases, store, redraw
        self.issued: set[str] = set()       # digests of the twins made here; the gateway sends no others
        self.rejected = 0
        self.sources: list[str] = []        # which real case each twin's outline came from: inside only, for the report
        self.strata, self.by_code = defaultdict(list), defaultdict(list)
        entities = defaultdict(set)
        for c in cases:
            for l in c["lines"]:
                d = (l, _to_scale(l), c["entity"])
                self.strata[self._key(l)].append(d)
                self.by_code[l["item_code"]].append(d)
                entities[l["item_code"]].add(c["entity"])
        self.strata = {k: v for k, v in self.strata.items() if len({e for _, _, e in v}) >= MIN_ENTITIES}
        self.common = {k for k, v in entities.items() if len(v) >= MIN_ENTITIES}

    @staticmethod
    def _key(l):
        return l["item_code"], (l["variance"] > 0) - (l["variance"] < 0), l["reviewer_verdict"], _pattern(l)

    def _line(self, like, rnd, gen):
        pool = self.strata.get(self._key(like))
        if pool is None:        # too rare to imitate: draw another line of the same type instead
            options = [d for d in self.by_code[like["item_code"]] if self._key(d[0]) in self.strata]
            if not options:
                return None
            pool = self.strata[self._key(rnd.choice(options)[0])]
        l, x, ent = rnd.choice(pool)
        others = sorted((d for d in pool if d[2] != ent), key=lambda d: float(np.sum((d[1] - x) ** 2)))[:5]
        w = rnd.uniform(0.25, 0.75)
        y = w * x + (1 - w) * rnd.choice(others)[1] + gen.normal(0, NOISE, 4)
        orig, adj, act = _from_scale(y, l)
        var = act - adj
        if (var > 0) - (var < 0) != self._key(l)[1]:
            return None
        return {"item_code": l["item_code"], "item_label": l["item_label"], "line_type": l["line_type"],
                "original_budget": orig, "adjusted_budget": adj, "audited_actual": act, "variance": var,
                "variance_pct_of_adjusted": 100.0 * var / abs(adj) if adj else None,
                "adjustment_pct_of_original": 100.0 * (adj - orig) / abs(orig) if orig else None,
                "reviewer_verdict": l["reviewer_verdict"]}

    def _case(self, number, rnd, gen):
        src = rnd.choice(self.cases)
        outline = [l for l in src["lines"] if l["item_code"] in self.common]
        if len(outline) > 4:
            outline.remove(rnd.choice(outline))
        lines = []
        for l in outline:
            like = rnd.choice(self.by_code[l["item_code"]])[0] if rnd.random() < self.redraw else l
            made = self._line(like, rnd, gen)
            if made:
                lines.append({**made, "municipality_type": src["municipality_type"]})
        case = {"case_id": _id(number), "municipality": f"Madeup {src['municipality_type'].title()} {rnd.randint(1, TOWNS[src['municipality_type']])}",
                "municipality_type": src["municipality_type"], "financial_year_end": rnd.choice(self.cases)["financial_year_end"],
                "round": src["round"], "lines": [{k: l[k] for k in LINE_FIELDS} for l in lines]}
        assert set(case) == set(CASE_FIELDS)
        return case, src["case_id"]

    def make(self, n: int, seed: int = 0) -> list[dict]:
        rnd, gen = random.Random(f"twins|{seed}"), np.random.default_rng(seed)
        out, tries = [], 0
        while len(out) < n:
            case, src = self._case(len(out), rnd, gen)
            if len(case["lines"]) < 3 or self.store.find(canonical(case)) or too_close(case, self.store):
                self.rejected += 1
                tries += 1
                if tries > 200:
                    raise RuntimeError("the twin maker cannot make a twin that passes the gateway's checks")
                continue
            tries = 0
            self.issued.add(digest(case))
            self.sources.append(src)
            out.append(case)
        return out

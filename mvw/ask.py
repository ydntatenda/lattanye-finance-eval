"""The asking experiment (experiment 2, mvw/PLAN_ASK.md): with the same model and the same memory
code, does choosing which case the expert reviews cut the reviewed cases needed to reach a fixed
accuracy on the evaluation cases, against ordinary review?

  python -m mvw.ask --backend tinker --family inkling --seed 0      # after stage 0 (mvw/RUNBOOK.md)
  python -m mvw.ask --backend mock --seed 0                         # CPU, no accounts; writes mvw_dry/

Only the choice of case differs between policies. The model, the memory code (mvw/memory.py), the
reviewer, the evaluation cases and the scoring are the main experiment's. No adapter is trained.

  PASSIVE     the order the cases arrive in the stream
  RANDOM      uniform from the phase pool, seeded
  UNCERTAIN   the cases the current model and memory are least confident about
  INFOGAIN    the cases a template learner expects to learn most from (mvw/ask_ideal.py; no model calls)

Each phase's pool (stream rounds 1 to 3, then 4 to 6) is reviewed in selection rounds of 15, 15, 30
and 90 cases. At 30, 60, 120 and 300 reviewed cases the model answers the evaluation cases with the
memory built on the reviewed set. A run resumes like the main one: step files, and the same
response cache (shared with the main run of the same model and seed, so arm A is fetched once).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from . import analyze, data
from .ask_ideal import CUM, HEADLINE_POOL, OVERALL, PHASES, POOLS, ROUNDS, TARGET_SHARE, budget_to, fixed_order, infogain_order, pools, reviewed_at
from .cache import CachedBackend
from .evalguard import Guard
from .memory import ALLOWED_ROUNDS, MAX_MUNI_PROMPTS, MAX_TYPE_PROMPTS, Memory
from .reviewer import MODES, visible
from .run import ROOT, Run, make_backend
from .serial import NEVER_RETRY

POLICIES = {"verdict_only": ("PASSIVE", "RANDOM", "UNCERTAIN", "INFOGAIN"), "stated": ("PASSIVE", "INFOGAIN")}
HEADLINE = ("INFOGAIN", "verdict_only")
MAX_UNDEFINED = 0.05        # share of bootstrap draws without a defined ratio above which the headline is undetermined
ROWS, COST = "ask_rows.csv.gz", "ask_cost.json"     # not rows.csv.gz or cost.json: the main report must not pick these up


def split(revs: list[dict], seed: int) -> tuple[list[dict], list[dict]]:
    """Arm B writes rules from two thirds of its reviews and keeps a rule only if it helps on the
    other third, which is from the latest rounds. Here the third is a seeded draw, not a stream
    round (the round would favour or handicap a policy by the order it reviews in): with phase 2
    reviews, two in three of them are the check set; with phase 1 reviews only, one in three."""
    third = lambda rv: int(hashlib.sha256(f"ask-check|{seed}|{rv['case_id']}".encode()).hexdigest(), 16) % 3 == 0
    if any(rv["round"] in PHASES[2] for rv in revs):
        check = [rv for rv in revs if rv["round"] in PHASES[2] and not third(rv)]
    else:
        check = [rv for rv in revs if third(rv)]
    ids = {rv["case_id"] for rv in check}
    return [rv for rv in revs if rv["case_id"] not in ids], check


def projection(modes: dict[str, tuple], n_eval: int, n_sub: int) -> dict:
    """Model calls, known before anything runs. Evaluation and selection counts are exact. A memory
    is built with at most 12 distilling prompts and, for each rule proposed, one prompt with and one
    shared prompt without it for every check case: the bound assumes 12 rules that each cover every
    check case, which the mock never comes near."""
    mem = lambda n_check: MAX_TYPE_PROMPTS + MAX_MUNI_PROMPTS + (MAX_TYPE_PROMPTS + MAX_MUNI_PROMPTS + 1) * n_check
    left = lambda j: CUM[-1] - (CUM[j - 1] if j else 0)
    out = {}
    for i, (mode, pols) in enumerate(modes.items()):
        m = {"shared by the policies": {"arm A on the 300 pool cases": 0 if i else 2 * CUM[-1], "arm A on the evaluation cases": 0 if i else n_eval,
                                        f"evaluation at {OVERALL[-1]} cases": n_eval, f"memory at {OVERALL[-1]} cases, at most": mem(CUM[-1])}}
        for p in pols:
            m[p] = {"evaluation": (len(OVERALL) - 1) * n_sub, "memories, at most": sum(mem(n) for n in CUM[:-1]), "selection": 0, "selection memories, at most": 0}
            if p == "UNCERTAIN":    # phase 1 rounds 2 and 3, phase 2 rounds 1 to 3; the first round has no memory (arm A's answers) and the last takes all that is left
                m[p]["selection"] = sum(left(j) for j in (1, 2)) + sum(left(j) for j in (0, 1, 2))
                m[p]["selection memories, at most"] = sum(mem(n) for n in (CUM[0], CUM[1], CUM[0], CUM[1]))
        m["exact calls (evaluation and selection)"] = sum(v for k, v in m["shared by the policies"].items() if "at most" not in k) + sum(m[p]["evaluation"] + m[p]["selection"] for p in pols)
        m["memory calls, at most"] = m["shared by the policies"][f"memory at {OVERALL[-1]} cases, at most"] + sum(m[p]["memories, at most"] + m[p]["selection memories, at most"] for p in pols)
        out[mode] = m
    return out


class Ask(Run):
    """One reviewer mode of the asking experiment. It reuses the main run's plumbing (steps, cache,
    arm A's answers and gate, the reviewer, evaluation through the guard) and replaces its plan."""

    def __init__(self, backend, out: Path, seed: int, mode: str, data_root: Path, family: str | None = None,
                 policies=None, stop_after: str | None = None):
        super().__init__(backend, out, seed, mode, data_root, family, stop_after=stop_after)
        self.policies = tuple(policies or POLICIES[mode])
        self.revealed: list[str] = []       # every review handed to a policy, in order (audit)

    def project(self, made: int, wall: float) -> None:
        p = projection({self.mode: self.policies}, len(self.guard.cases()), len(self.guard.cases(True)))[self.mode]
        rate = round(3600 * made / wall) if made and wall > 0 else None
        proj = {"event": "projection", "first_calls": made, "wall_s": round(wall, 1), "calls_per_hour": rate,
                "exact_calls_this_mode_before_the_cache": p["exact calls (evaluation and selection)"], "memory_calls_at_most": p["memory calls, at most"]}
        if rate:
            proj["projected_hours_this_mode"] = [round(p["exact calls (evaluation and selection)"] / rate, 1),
                                                 round((p["exact calls (evaluation and selection)"] + p["memory calls, at most"]) / rate, 1)]
        (self.out / "projection.json").write_text(json.dumps({**proj, "by_policy": p}, indent=1))
        self.log(**proj)

    def build(self, arm: str, name: str, revs: list[dict]) -> dict:
        """Arm B's memory on a reviewed set, by the existing Memory code: a note for every review;
        rules distilled from the write part and kept only if they help on the check part. The memory
        depends on which cases were reviewed, not on the order they were reviewed in."""
        revs = sorted(revs, key=lambda rv: rv["case_id"])
        write, check = split(revs, self.seed)
        early = Memory().add_reviews(write)
        cands = early.propose(lambda convs, meta=None: self.generate(arm, convs, None, meta), set(ALLOWED_ROUNDS), len(revs))
        info = early.validate(lambda pairs: self.answer(arm, pairs), check, cands, set(ALLOWED_ROUNDS))
        mem = Memory(self.out / "memory").add_reviews(revs)
        mem.rules, mem.log = early.rules, early.log
        mem.save(name)
        self.log(event="memory", name=name, notes=len(mem.notes), written_from=len(write), checked_on=len(check), size_tokens=mem.size_tokens(), **info)
        return mem.state()

    def uncertain(self, pool: dict, reveal, prod: dict) -> dict:
        """UNCERTAIN: at the start of each selection round the current model and memory answer the
        cases left in the phase pool, and the round takes those with the lowest stated confidence
        (ties by case id). The memory holds what the round may read: phase 1 reviews so far, and in
        phase 2 round j the phase 1 reviews of rounds 1 to j and the phase 2 reviews so far. Before
        any review the answers are arm A's. The last round takes every case left, so nothing is asked."""
        order, before, got = {1: [], 2: []}, {}, {}
        for ph in (1, 2):
            for j, n in enumerate(ROUNDS):
                left = [c for c in pool[ph] if c["case_id"] not in set(order[ph])]
                if n >= len(left):
                    pick = [c["case_id"] for c in left]
                else:
                    known = order[1][:CUM[j]] + order[2] if ph == 2 else order[1]
                    if known:
                        mem = Memory().set_state(self.build("UNCERTAIN", f"select-phase{ph}-round{j + 1}", [got[c] for c in known]))
                        res = self.answer("UNCERTAIN", [(c, mem.block(c)) for c in left])
                    else:
                        res = [prod[c["case_id"]] for c in left]
                    ranked = sorted(zip(left, res), key=lambda cr: (cr[1]["confidence"], cr[0]["case_id"]))[:n]
                    pick = [c["case_id"] for c, _ in ranked]
                    before.update({c["case_id"]: r["verdicts"] for c, r in ranked})
                got.update({cid: reveal(cid) for cid in pick})
                order[ph] += pick
        return {"order": order, "answers_before_review": before}

    def choose(self, policy: str, pool: dict, reveal, prod: dict) -> dict:
        if policy == "UNCERTAIN":
            return self.uncertain(pool, reveal, prod)
        order = fixed_order(policy, pool, self.seed) or (infogain_order(pool, reveal) if policy == "INFOGAIN" else None)
        if order is None:
            raise ValueError(f"unknown policy {policy!r}")
        return {"order": order, "answers_before_review": {}}

    def go(self):
        if (self.out / "DONE").exists():
            self.log(event="already_done", out=str(self.out))
            return
        mark = self.out / "MODEL"
        if mark.exists() and mark.read_text() != self.b.model_id:
            raise RuntimeError(f"{self.out} holds steps from {mark.read_text()}, not {self.b.model_id}: use another --results folder")
        mark.write_text(self.b.model_id)
        n_eval, n_sub = len(self.guard.cases()), len(self.guard.cases(True))
        self.log(event="start", experiment="ask", family=self.family, model=self.b.model_id, seed=self.seed, mode=self.mode, policies=self.policies,
                 calls_before_running=projection({self.mode: self.policies}, n_eval, n_sub)[self.mode])
        self.stream = data.load_stream(self.data_root, self.seed)
        pool = pools(self.stream)
        prod = self.step("production", self.production)
        raw = {rv["case_id"]: rv for rv in self.step("reviews", lambda: self.make_reviews(prod))}
        vis = {cid: visible(rv) for cid, rv in raw.items()}

        def reveal(cid):        # the only way a policy gets a review: the visible part, of a case it has chosen
            self.revealed.append(cid)
            return vis[cid]
        self.step("eval-A", lambda: self.evaluate("A", None, None, False))
        chosen, evals = {}, []
        last = OVERALL[-1]
        for pol in self.policies:
            chosen[pol] = self.step(f"order-{pol}", lambda: self.choose(pol, pool, reveal, prod))
            order = {int(ph): ids for ph, ids in chosen[pol]["order"].items()}
            for j, b in enumerate(OVERALL):
                # at the last budget every policy has reviewed every case: one memory and one evaluation serve them all
                who = pol if b != last else "ALL"
                revs = [vis[c] for c in reviewed_at(order, j)]
                mem = Memory(self.out / "memory").set_state(self.step(f"memory-{who}-{b}", lambda: self.build(who, f"{who}-{b}", revs)))
                self.step(f"eval-{who}-{b}", lambda: self.evaluate(who, mem, None, b != last))
                evals.append((pol, b, f"eval-{who}-{b}", reviewed_at(order, j)))
        self.finish_ask(evals, raw, chosen)

    def finish_ask(self, evals, raw, chosen):
        base = {"backend": self.b.backend, "family": self.family, "model_id": self.b.model_id, "source_family": "", "seed": self.seed, "mode": self.mode}
        answers = lambda name: json.loads((self.out / "steps" / f"{name}.json").read_text())["result"]
        rows = self.guard.score(answers("eval-A"), {**base, "arm": "A", "checkpoint": 0}, False, {})
        record = {}
        for pol, c in chosen.items():       # every case in the order it was chosen, with the model's errors on it before its review
            record[pol] = {"order": c["order"], "budgets": [], "cases": [
                {"case_id": cid, "phase": int(ph), "lines": len(raw[cid]["lines"]),
                 "base_model_lines_the_reviewer_changed": sum(l["_model_verdict"] != l["reviewer_verdict"] for l in raw[cid]["lines"]),
                 "current_memory_lines_the_reviewer_changed": (sum(c["answers_before_review"][cid].get(l["item_code"]) != l["reviewer_verdict"] for l in raw[cid]["lines"])
                                                               if cid in c["answers_before_review"] else None)}
                for ph, ids in sorted(c["order"].items(), key=lambda kv: int(kv[0])) for cid in ids]}
        for pol, b, name, ids in evals:
            lines = [(l, chosen[pol]["answers_before_review"].get(cid, {}).get(l["item_code"])) for cid in ids for l in raw[cid]["lines"]]
            seen = {}
            for l, _ in lines:      # audit fields (which lines were hidden, which verdicts were wrong): for the record, never for a policy
                if l["_role"] == "hidden" and not l["_flipped"]:
                    seen[l["_rule"]] = seen.get(l["_rule"], 0) + 1
            rows += self.guard.score(answers(name), {**base, "arm": pol, "checkpoint": b}, b != OVERALL[-1], seen)
            asked = [(l, v) for l, v in lines if v is not None]
            record[pol]["budgets"].append({
                "reviewed_cases": len(ids), "reviewed_lines": len(lines), "clean_hidden_lines_reviewed": sum(seen.values()),
                "base_model_lines_the_reviewer_changed": sum(l["_model_verdict"] != l["reviewer_verdict"] for l, _ in lines),
                "lines_answered_with_the_current_memory_before_review": len(asked),
                "of_those_the_reviewer_changed": sum(v != l["reviewer_verdict"] for l, v in asked)})
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
        with open(self.out / ROWS, "wb") as f:      # no timestamp in the gzip header: the same rows give the same bytes
            with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g:
                g.write(buf.getvalue().encode())
        (self.out / "selection.json").write_text(json.dumps(record, indent=1))
        steps = {k: {x: y for x, y in v.items() if x != "first"} for k, v in self.stats.items()}
        by_policy = {}
        for k, v in steps.items():
            who = k.split("-")[1] if k.split("-")[0] in ("order", "memory", "eval") and "-" in k else "shared"
            who = "shared" if who in ("A", "ALL") else who
            by_policy[who] = {x: by_policy.get(who, {}).get(x, 0) + v[x] for x in ("prompts", "calls")}
        (self.out / COST).write_text(json.dumps({"steps": steps, "by_policy": by_policy, "prompts": sum(s["prompts"] for s in steps.values()),
                                                 "calls": sum(s["calls"] for s in steps.values()), "usd": sum(s["usd"] for s in steps.values()),
                                                 "note": "calls are replies fetched from the model in this run; prompts answered from the cache are not calls"}, indent=1))
        (self.out / "DONE").write_text("done\n")
        self.log(event="done", rows=len(rows), prompts=sum(s["prompts"] for s in steps.values()), calls=sum(s["calls"] for s in steps.values()))


# ---------------------------------------------------------------- analysis (fixed in mvw/PLAN_ASK.md before any model result)


def load(base: Path) -> pd.DataFrame:
    files = sorted(Path(base).glob(f"ask/*/{ROWS}"))
    if not files:
        raise SystemExit(f"no {ROWS} under {base}/ask")
    df = pd.concat([pd.read_csv(f, dtype={"item_code": str, "rule": str, "kind": str, "role": str, "dose": str, "source_family": str},
                                keep_default_na=False) for f in files], ignore_index=True)
    df["cluster"] = df["seed"].astype(str) + ":" + df["statement_id"]
    return df


def _frame(df, mode, arm, budget=None):
    d = df[(df["mode"] == mode) & (df.arm == arm)]
    return d if arm == "A" else d[d.checkpoint == budget]


def reading(point: float, lo: float, hi: float, undefined: float) -> str:
    """The three readings, fixed in advance. ratio = PASSIVE's budget / the policy's budget."""
    if np.isnan(point) or undefined > MAX_UNDEFINED:
        return "undetermined"
    if point >= 2 and lo > 1:
        return "supported"
    if lo <= 1 <= hi or point < 1:
        return "not supported"
    return "undetermined"


def headline(df, policy: str, mode: str, target_mode: str, pool: str = HEADLINE_POOL) -> dict:
    """Budget to the target for PASSIVE (in target_mode) and for a policy (in mode), and their ratio,
    with the existing paired bootstrap over statements. The target is arm A's level plus 80% of the
    gain PASSIVE shows at budget 300 in target_mode, worked out again inside every draw. All frames
    are cut to the statements every one of them holds, which are the 200-case subset's."""
    frames = [_frame(df, target_mode, "A")] + [_frame(df, target_mode, "PASSIVE", b) for b in OVERALL] + [_frame(df, mode, policy, b) for b in OVERALL]
    kept = {}

    def stat(a, *v):
        p, x = np.array(v[:len(OVERALL)]), np.array(v[len(OVERALL):])
        t = a + TARGET_SHARE * (p[-1] - a)
        bp, bx = budget_to(t, p), budget_to(t, x)
        kept[len(a)] = {"arm_A": a, "target": t, "passive": bp, "policy": bx, "passive_curve": p, "policy_curve": x}
        return bp / bx
    point, lo, hi = analyze.boot(frames, POOLS[pool], stat)
    if 1 not in kept:
        return {"policy": policy, "mode": mode, "target_mode": target_mode, "reading": "not run"}
    one, draws = kept[1], kept[max(kept)]
    undefined = float(np.isnan(draws["passive"] / draws["policy"]).mean())
    f = lambda v: None if np.isnan(v) else float(v)
    return {"policy": policy, "mode": mode, "target_mode": target_mode, "pool": pool, "arm_A": f(one["arm_A"][0]), "target": f(one["target"][0]),
            "passive_curve": [f(v[0]) for v in one["passive_curve"]], "policy_curve": [f(v[0]) for v in one["policy_curve"]],
            "passive_budget": f(one["passive"][0]), "policy_budget": f(one["policy"][0]),
            "policy_at_target_by_the_smallest_budget": bool(one["policy"][0] <= OVERALL[0] + 1e-9), "ratio": f(point), "ratio_lo": f(lo), "ratio_hi": f(hi),
            "share_of_draws_without_a_ratio": undefined, "reading": reading(point, lo, hi, undefined)}


def analyse(df) -> dict:
    out = {"headline": headline(df, *HEADLINE, HEADLINE[1]), "budget_to_target": [], "levels": {}, "minus_passive": {}}
    modes = [m for m in POLICIES if m in set(df["mode"])]
    for mode in modes:
        pols = [p for p in POLICIES[mode] if ((df["mode"] == mode) & (df.arm == p)).any()]
        for pol in pols:
            out["budget_to_target"].append(headline(df, pol, mode, mode))
            if mode != HEADLINE[1] and HEADLINE[1] in modes:      # what stating reasons buys: stated policies against the verdict-only target
                out["budget_to_target"].append(headline(df, pol, mode, HEADLINE[1]))
        lv, dp = {}, {}
        sub = set(df[(df["mode"] == mode) & (df.eval_cases == "subset")].case_id)
        for pol in ["A"] + pols:
            for b in ((0,) if pol == "A" else OVERALL):
                d = _frame(df, mode, pol, b)
                cuts = {"subset": d[d.case_id.isin(sub)]} | ({"all": d} if b in (0, OVERALL[-1]) else {})
                for cut, x in cuts.items():
                    lv[f"{pol}|{b}|{cut}"] = {pool: analyze.boot([x], kinds, lambda v: v) for pool, kinds in POOLS.items()}
                if pol not in ("A", "PASSIVE"):
                    dp[f"{pol}|{b}"] = {pool: analyze.boot([d, _frame(df, mode, "PASSIVE", b)], kinds, lambda a, p: a - p) for pool, kinds in POOLS.items()}
        out["levels"][mode], out["minus_passive"][mode] = lv, dp
    return out


def report(base: Path, minutes: dict | None = None) -> dict:
    """Write <base>/ask/ASK_REPORT.md and ask_analysis.json from the rows files."""
    base = Path(base)
    df = load(base)
    res = analyse(df)
    mock = bool((df.backend == "mock").any())
    (base / "ask" / "ask_analysis.json").write_text(json.dumps(res, indent=1, default=lambda o: None if isinstance(o, float) and np.isnan(o) else float(o)))
    num = lambda v, fmt="{:.0f}": "not reached" if v is None else fmt.format(v)
    L = ["# The asking experiment: results", ""]
    if mock:
        L += ["**DRY RUN ON THE MOCK BACKEND. These numbers test the pipeline and mean nothing about any model.**", ""]
    h = res["headline"]
    L += ["Pre-registered in `mvw/PLAN_ASK.md`. Score: scope-balanced accuracy, averaged over rules; intervals are 95% cluster bootstraps over statements. "
          "One seed and one model: a pilot reading.", "", "## Headline", ""]
    if h["reading"] == "not run":
        L += ["Not run: the headline needs PASSIVE and INFOGAIN in verdict_only mode.", ""]
    else:
        L += [f"Verdict-only mode, {h['pool']}. Arm A {num(h['arm_A'], '{:.1f}')}; target {num(h['target'], '{:.1f}')}. PASSIVE reaches it at {num(h['passive_budget'])} reviewed cases, "
              f"INFOGAIN at {num(h['policy_budget'])}{' (at or before the smallest budget, so the ratio is a lower bound)' if h['policy_at_target_by_the_smallest_budget'] else ''}. "
              f"PASSIVE's budget / INFOGAIN's: **{num(h['ratio'], '{:.2f}')} [{num(h['ratio_lo'], '{:.2f}')}, {num(h['ratio_hi'], '{:.2f}')}]. Reading: {h['reading']}.**",
              f"({100 * h['share_of_draws_without_a_ratio']:.1f}% of bootstrap draws had no ratio. Supported: ratio at least 2 and the interval above 1. "
              "Not supported: the interval includes 1, or INFOGAIN needs more. Otherwise undetermined.)", ""]
    L += ["## Reviewed cases needed to reach the target", "", "| Policy | Mode | Target from | Target | PASSIVE needs | Policy needs | Ratio | Minutes ratio |", "|---|---|---|---|---|---|---|---|"]
    for x in res["budget_to_target"]:
        if x["reading"] == "not run":
            continue
        m = (minutes or {}).get("PASSIVE", 1.0) / (minutes or {}).get(x["policy"], 1.0)
        L.append(f"| {x['policy']} | {x['mode']} | {x['target_mode']} | {num(x['target'], '{:.1f}')} | {num(x['passive_budget'])} | {num(x['policy_budget'])} | "
                 f"{num(x['ratio'], '{:.2f}')} [{num(x['ratio_lo'], '{:.2f}')}, {num(x['ratio_hi'], '{:.2f}')}] | "
                 f"{num(None if x['ratio'] is None else x['ratio'] * m, '{:.2f}') if minutes else 'minutes per case not given'} |")
    L += ["", "Expert minutes are not measured here. The minutes ratio multiplies the case ratio by the per-case minutes given with `--minutes-per-case`.", ""]
    for mode, lv in res["levels"].items():
        L += [f"## {mode}: scope-balanced accuracy by reviewed cases", "",
              "On the 200-case subset at every budget (the curve the headline uses); the last block is all evaluation cases at 300.", "",
              "| Policy | Reviewed cases | Cases scored | " + " | ".join(POOLS) + " |", "|---|---|---|" + "---|" * len(POOLS)]
        for key, x in lv.items():
            pol, b, cut = key.split("|")
            L.append(f"| {pol} | {b} | {cut} | " + " | ".join(analyze.fmt_lv(x[p]) for p in POOLS) + " |")
        L += ["", "Policy minus PASSIVE at the same budget (paired):", "", "| Policy | Reviewed cases | " + " | ".join(POOLS) + " |", "|---|---|" + "---|" * len(POOLS)]
        for key, x in res["minus_passive"][mode].items():
            pol, b = key.split("|")
            L.append(f"| {pol} | {b} | " + " | ".join(analyze.fmt_ci(x[p]) for p in POOLS) + " |")
        sel = base / "ask" / mode / "selection.json"
        if sel.exists():
            L += ["", "What was reviewed, and errors while learning (lines where the reviewer changed the model's answer):", "",
                  "| Policy | Reviewed cases | Reviewed lines | Base model's lines the reviewer changed | Lines answered with the current memory before review | Of those, changed |", "|---|---|---|---|---|---|"]
            for pol, rec in json.loads(sel.read_text()).items():
                for x in rec["budgets"]:
                    L.append(f"| {pol} | {x['reviewed_cases']} | {x['reviewed_lines']} | {x['base_model_lines_the_reviewer_changed']} | "
                             f"{x['lines_answered_with_the_current_memory_before_review']} | {x['of_those_the_reviewer_changed']} |")
        cost = base / "ask" / mode / COST
        if cost.exists():
            c = json.loads(cost.read_text())
            L += ["", f"Calls made in this mode: {c['calls']:,} of {c['prompts']:,} prompts (" + ", ".join(f"{k} {v['calls']:,}" for k, v in c["by_policy"].items()) + ").", ""]
    (base / "ask" / "ASK_REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="mock", choices=["mock", "tinker", "modal"])
    ap.add_argument("--family", default="inkling")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--modes", default="verdict_only,stated")
    ap.add_argument("--policies", default=None, help="comma-separated, instead of the plan's policies for each mode")
    ap.add_argument("--results", default=None, help="default: mvw_results, or mvw_dry for the mock backend")
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    ap.add_argument("--retries", type=int, default=0, help="times to resume a mode after an error that is not a failed check")
    ap.add_argument("--stop-after", default=None, help="stop cleanly after this step (for example production), to look before going on")
    ap.add_argument("--minutes-per-case", default="", help="expert minutes per reviewed case by policy, for example PASSIVE=4,INFOGAIN=6")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args(argv)
    modes = [m.strip() for m in a.modes.split(",") if m.strip()]
    for m in modes:
        if m not in MODES:
            ap.error(f"unknown mode {m}")
    base = Path(a.results or ROOT / ("mvw_dry" if a.backend == "mock" else "mvw_results")) / a.family / f"seed{a.seed}"
    minutes = {k: float(v) for k, v in (kv.split("=") for kv in a.minutes_per_case.split(",") if kv)}
    if not a.report_only:
        cfg = yaml.safe_load(open(ROOT / "mvw" / "models.yaml")) if a.backend != "mock" else {}
        b = CachedBackend(make_backend(a.backend, a.family, cfg, base), base / "cache")
        plan = {m: tuple(a.policies.split(",")) if a.policies else POLICIES[m] for m in modes}
        g = Guard(Path(a.data_root), a.seed)
        print(json.dumps({"event": "calls_before_running", "by_mode": projection(plan, len(g.cases()), len(g.cases(True)))}, indent=1), flush=True)
        for mode in modes:
            for attempt in range(a.retries + 1):
                try:
                    Ask(b, base / "ask" / mode, a.seed, mode, Path(a.data_root), a.family, plan[mode], a.stop_after).go()
                    break
                except Exception as e:      # a failed check is never retried; anything else resumes from what is on disk
                    if attempt == a.retries or any(x in str(e) for x in NEVER_RETRY):
                        raise
                    print(json.dumps({"event": "retry", "mode": mode, "attempt": attempt + 1, "error": str(e)[:300]}), flush=True)
                    time.sleep(min(600, 30 * 2 ** attempt))
        print(json.dumps({"event": "all_done", "calls_made_this_process": b.calls, "answered_from_cache": b.hits}), flush=True)
    if all((base / "ask" / m / "DONE").exists() for m in modes):
        report(base, minutes)


if __name__ == "__main__":
    main()

"""Run the deciding experiment for one owned model family, one seed and one reviewer-noise
level: arms A to D through rounds 1 to 6, evaluated on held-out rounds 7 and 8 after every
round, then on Institution B and on earlier corrected cases (forgetting).

  python -m mvw.run --backend mock --seed 0            # CPU dry run of the whole pipeline
  python -m mvw.run --backend modal --family gemma ... # real run (see mvw/RUNBOOK.md)
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from . import harness, rules
from .evalguard import Guard
from .memory import Memory
from .reviewer import review_round, strip, visible

ROOT = Path(__file__).resolve().parent.parent
N_REVIEW = 50
N_VARIANTS = 4
CONSOLIDATE_EVERY = 2
RETIRE_MAX_GAIN = 0.005   # D retires a memory rule once the new weights do as well without it


# ---------------------------------------------------------------- training examples


def variants(case: dict, verdicts: dict, rnd: random.Random, pool: list[dict]) -> list[tuple[dict, bool]]:
    """Four label-preserving variants of a reviewed case: no new information, only new surface
    forms (line order, fewer unchanged lines, number format, another municipality's name)."""
    out = []
    c1 = {**case, "lines": rnd.sample(case["lines"], len(case["lines"]))}
    out.append((c1, False))
    keep = [l for l in case["lines"]]
    droppable = [l for l in keep if verdicts.get(l["item_code"]) == "clear"]
    for l in rnd.sample(droppable, min(2, max(0, len(keep) - 4), len(droppable))):
        keep.remove(l)
    out.append(({**case, "lines": keep}, False))
    out.append((case, True))
    other = rnd.choice(pool) if pool else case
    out.append(({**case, "municipality": other["municipality"], "financial_year_end": other["financial_year_end"]}, False))
    return out


def make_examples(reviews: list[dict], rnd: random.Random, n_variants: int = N_VARIANTS) -> list[dict]:
    pool = [rv["case"] for rv in reviews]
    exs = []
    for rv in reviews:
        if not rv["case_id"].startswith(f"A-r{rv['round']}-") or rv["round"] not in range(1, 7):
            raise RuntimeError(f"training received a non-stream case {rv['case_id']}")
        verdicts = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}
        forms = [(rv["case"], False)] + variants(rv["case"], verdicts, rnd, pool)[:n_variants]
        for c, thousands in forms:
            exs.append({"messages": harness.prompt(c, thousands=thousands), "target": harness.target(c, verdicts),
                        "case_id": rv["case_id"], "round": rv["round"]})
    return exs


def shuffled(examples: list[dict], rnd: random.Random) -> list[dict]:
    """Shuffled-label control: every line's verdict replaced by a random draw at the overall
    escalation rate, so the targets carry no information about the lines."""
    all_v = [x["verdict"] for e in examples for x in json.loads(e["target"])["lines"]]
    p = sum(v == "escalate" for v in all_v) / max(1, len(all_v))
    out = []
    for e in examples:
        t = json.loads(e["target"])
        for x in t["lines"]:
            x["verdict"] = "escalate" if rnd.random() < p else "clear"
        out.append({**e, "target": json.dumps(t)})
    return out


# ---------------------------------------------------------------- the run


class Run:
    def __init__(self, backend, out: Path, seed: int, noise: float, data_root: Path, arms: str = "ABCD",
                 curve: list[int] | None = None, family: str | None = None):
        self.b, self.out, self.seed, self.noise = backend, Path(out), seed, noise
        self.out.mkdir(parents=True, exist_ok=True)
        self.data_root = Path(data_root)
        self.guard = Guard(self.data_root)
        self.arms = arms
        self.curve = curve if curve is not None else list(range(0, 7))
        self.family = family or backend.family
        self.rows: list[dict] = []
        self.lock = threading.Lock()
        self.cost = {a: {"gen_usd": 0.0, "train_usd": 0.0, "gen_calls": 0, "train_tokens": 0, "gpu_s": 0.0} for a in "ABCD"}
        self.trainlog = open(self.out / "train_log.jsonl", "a")
        self.events = open(self.out / "events.jsonl", "a")
        self.stream = {r: [json.loads(l) for l in open(self.data_root / "stream" / f"round_{r}.jsonl")] for r in range(1, 7)}

    def log(self, **kw):
        kw["t"] = time.time()
        with self.lock:
            self.events.write(json.dumps(kw) + "\n"); self.events.flush()
        print(json.dumps(kw), flush=True)

    def answer(self, arm: str, pairs: list[tuple[dict, str]], adapter) -> list[dict]:
        convs = [harness.prompt(c, mem) for c, mem in pairs]
        outs = self.b.generate(convs, adapter)
        res = []
        for (c, _), o in zip(pairs, outs):
            p = harness.parse(o.get("text", ""), c)
            res.append({**p, **{k: o.get(k, 0) for k in ("input_tokens", "output_tokens", "latency_s", "gpu_s", "usd")}})
        with self.lock:
            self.cost[arm]["gen_usd"] += sum(o.get("usd", 0.0) for o in outs)
            self.cost[arm]["gen_calls"] += len(outs)
            self.cost[arm]["gpu_s"] += sum(o.get("gpu_s", 0.0) for o in outs)
        return res

    def gen_fn(self, arm, adapter):
        def gen(convs, meta=None):
            outs = self.b.generate(convs, adapter, meta=meta)
            with self.lock:
                self.cost[arm]["gen_usd"] += sum(o.get("usd", 0.0) for o in outs)
                self.cost[arm]["gen_calls"] += len(outs)
            return outs
        return gen

    def answer_fn(self, arm, adapter):
        return lambda pairs: self.answer(arm, pairs, adapter)

    def train(self, arm, examples, init, name):
        t0 = time.time()
        info = self.b.train(examples, init, name, self.seed)
        info.update({"arm": arm, "name": name, "init": init, "n_examples": len(examples), "wall_s_total": time.time() - t0})
        with self.lock:
            self.cost[arm]["train_usd"] += info.get("usd", 0.0)
            self.cost[arm]["train_tokens"] += info.get("train_tokens", 0)
            self.trainlog.write(json.dumps(info) + "\n"); self.trainlog.flush()
        return info["adapter"]

    def evaluate(self, arm, state, mem, adapter, sets=("later",), corrections=0):
        for s in sets:
            cases = self.guard.cases(s)
            pairs = [(c, mem.block(c) if mem else "") for c in cases]
            res = self.answer(arm, pairs, adapter)
            tag = {"backend": self.b.backend, "family": self.family, "model_id": self.b.model_id, "arm": arm,
                   "seed": self.seed, "noise": self.noise, "state": state, "corrections": corrections,
                   "memory_tokens": mem.size_tokens() if mem else 0}
            rows = self.guard.score(s, {c["case_id"]: r for c, r in zip(cases, res)}, tag)
            with self.lock:
                self.rows += rows
            acc = sum(r["correct"] for r in rows) / len(rows)
            hid = [r for r in rows if r["item_kind"] == "hidden"]
            self.log(event="eval", arm=arm, state=state, set=s, acc=round(acc, 4),
                     hidden_acc=round(sum(r["correct"] for r in hid) / max(1, len(hid)), 4))

    def forgetting(self, arm, mem, adapter, reviews):
        """Score at the end on every earlier reviewed case, against the true labels."""
        truth = {c["case_id"]: c for r in self.stream.values() for c in r}
        cases = [rv["case"] for rv in reviews]
        res = self.answer(arm, [(c, mem.block(c) if mem else "") for c in cases], adapter)
        for c, a in zip(cases, res):
            corrected = {l["item_code"] for rv in reviews if rv["case_id"] == c["case_id"] for l in rv["lines"]
                         if l["reviewer_verdict"] != l["model_verdict"]}
            for l in truth[c["case_id"]]["lines"]:
                p = a["verdicts"].get(l["item_code"], "missing")
                self.rows.append({"backend": self.b.backend, "family": self.family, "model_id": self.b.model_id, "arm": arm,
                                  "seed": self.seed, "noise": self.noise, "state": 6, "corrections": None, "memory_tokens": 0,
                                  "eval_set": "forgetting", "case_id": c["case_id"], "statement_id": c["statement_id"],
                                  "item_code": l["item_code"], "item_kind": l["item_kind"], "rule": l["rule"],
                                  "truth": l["verdict"], "pred": p, "correct": int(p == l["verdict"]),
                                  "a_practice": "corrected" if l["item_code"] in corrected else "",
                                  "confidence": a["confidence"], "parsed": int(a["parsed"]), "in_tok": a["input_tokens"],
                                  "out_tok": a["output_tokens"], "latency_s": a["latency_s"], "gpu_s": a["gpu_s"], "usd": a["usd"]})

    def consolidate(self, mem: Memory, adapter, reviews, r):
        """Gated release for arm D: a memory rule is retired once the new weights score as well
        without it as with it on earlier reviewed cases."""
        rls = mem.active_rules()
        if not rls:
            return
        vs_by = {x["id"]: [rv for rv in reviews if any(l["item_code"] == x["item_code"] for l in rv["lines"])][-40:] for x in rls}
        w, wo = [], []
        for x in rls:
            for rv in vs_by[x["id"]]:
                w.append((rv["case"], mem.block(rv["case"])))
                wo.append((rv["case"], mem.block(rv["case"], exclude_rule=x["id"])))
        rw, rwo = self.answer("D", w, adapter), self.answer("D", wo, adapter)
        i = 0
        for x in rls:
            gain = 0
            for rv in vs_by[x["id"]]:
                t = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}[x["item_code"]]
                gain += int(rw[i]["verdicts"].get(x["item_code"]) == t) - int(rwo[i]["verdicts"].get(x["item_code"]) == t)
                i += 1
            g = gain / max(1, len(vs_by[x["id"]]))
            if g <= RETIRE_MAX_GAIN:
                mem.retire(x["id"], f"consolidated into weights round {r}")
            self.log(event="consolidate", rule=x["id"], gain_with_rule=round(g, 4), retired=g <= RETIRE_MAX_GAIN)

    def go(self):
        rnd = random.Random(self.seed)
        self.log(event="start", family=self.family, model=self.b.model_id, seed=self.seed, noise=self.noise, arms=self.arms)
        # state 0: no corrections yet. All arms are identical here, so A is evaluated once and stands for all.
        self.evaluate("A", 0, None, None, sets=("later", "inst_b"))
        memB = Memory(self.out / "memory_B") if "B" in self.arms else None
        memD = Memory(self.out / "memory_D") if "D" in self.arms else None
        adC = adD = None
        exC, exD_all, exD_new = [], [], []
        reviews, corrections = [], 0
        for r in range(1, 7):
            cases = [strip(c) for c in self.stream[r]]
            prod = self.answer("A", [(c, "") for c in cases], None)
            rv = review_round(self.stream[r], {c["case_id"]: p for c, p in zip(cases, prod)}, N_REVIEW, self.noise, self.seed, r)
            with open(self.out / "reviews.jsonl", "a") as f:
                for x in rv:
                    f.write(json.dumps(x) + "\n")
            vis = [visible(x) for x in rv]
            reviews += vis
            corrections += sum(l["reviewer_verdict"] != l["model_verdict"] for x in vis for l in x["lines"])
            new = make_examples(vis, rnd)

            def arm_b():
                memB.add_reviews(vis)
                memB.validate(self.answer_fn("B", None), reviews, r, memB.propose(self.gen_fn("B", None), r))
                memB.save(r)

            def arm_c():
                nonlocal adC
                if r == 1:
                    self.control(new, rnd, reviews)
                replay = rnd.sample(exC, min(len(exC), len(new)))
                adC = self.train("C", new + replay, adC, f"{self.tag()}-C-r{r}")
                exC.extend(new)

            def arm_d():
                nonlocal adD, exD_new
                memD.add_reviews(vis)
                memD.validate(self.answer_fn("D", adD), reviews, r, memD.propose(self.gen_fn("D", adD), r))
                exD_new += new
                if r % CONSOLIDATE_EVERY == 0:
                    replay = rnd.sample(exD_all, min(len(exD_all), len(exD_new)))
                    adD = self.train("D", exD_new + replay, adD, f"{self.tag()}-D-r{r}")
                    exD_all.extend(exD_new); exD_new = []
                    self.consolidate(memD, adD, reviews, r)
                memD.save(r)

            jobs = {"B": arm_b, "C": arm_c, "D": arm_d}
            with ThreadPoolExecutor(3) as ex:
                futs = [ex.submit(jobs[a]) for a in "BCD" if a in self.arms]
                for f in futs:
                    f.result()
            self.log(event="round_done", round=r, corrections=corrections,
                     memB_tokens=memB.size_tokens() if memB else 0, memD_tokens=memD.size_tokens() if memD else 0)
            if r in self.curve:
                with ThreadPoolExecutor(3) as ex:
                    futs = []
                    if memB: futs.append(ex.submit(self.evaluate, "B", r, memB, None, ("later",), corrections))
                    if "C" in self.arms: futs.append(ex.submit(self.evaluate, "C", r, None, adC, ("later",), corrections))
                    if memD: futs.append(ex.submit(self.evaluate, "D", r, memD, adD, ("later",), corrections))
                    for f in futs:
                        f.result()
        # final state: Institution B (its own memory is empty: it was never reviewed) and forgetting
        empty = Memory(self.out / "memory_empty")
        finals = [("A", None, None)]
        if memB: finals.append(("B", memB, None))
        if "C" in self.arms: finals.append(("C", None, adC))
        if memD: finals.append(("D", memD, adD))
        for arm, mem, ad in finals:
            if arm != "A":
                self.evaluate(arm, 6, empty if mem else None, ad, sets=("inst_b",), corrections=corrections)
            self.forgetting(arm, mem, ad, reviews)
        self.finish({"C": adC, "D": adD})

    def control(self, new, rnd, reviews):
        """Shuffled-label control, once per family and seed. Its targets are random draws at the
        overall escalation rate, so the only thing it can learn is that rate. It passes if its
        accuracy on the reviewed cases is no more than 3 points above the better of the base
        model and the always-'clear' predictor; more than that means labels leak somewhere."""
        ad = self.train("C", shuffled(new, rnd), None, f"{self.tag()}-control-shuffled")
        val = reviews[-50:]
        base = self.answer("C", [(x["case"], "") for x in val], None)
        shuf = self.answer("C", [(x["case"], "") for x in val], ad)

        def acc(res):
            n = k = 0
            for x, a in zip(val, res):
                for l in x["lines"]:
                    n += 1; k += a["verdicts"].get(l["item_code"]) == l["reviewer_verdict"]
            return k / n
        lines = [l for x in val for l in x["lines"]]
        prior = sum(l["reviewer_verdict"] == "clear" for l in lines) / len(lines)
        a0, a1 = acc(base), acc(shuf)
        ok = a1 <= max(a0, prior) + 0.03
        self.log(event="control_shuffled", base_acc=round(a0, 4), always_clear_acc=round(prior, 4), shuffled_acc=round(a1, 4), passed=ok)
        if not ok:
            raise RuntimeError("shuffled-label control learned more than the escalation rate: labels leak somewhere")

    def tag(self):
        return f"{self.family}-s{self.seed}-n{int(self.noise * 100)}"

    def finish(self, adapters):
        path = self.out / "rows.csv.gz"
        with gzip.open(path, "wt", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self.rows[0].keys()))
            w.writeheader(); w.writerows(self.rows)
        (self.out / "cost.json").write_text(json.dumps(self.cost, indent=1))
        (self.out / "adapters.json").write_text(json.dumps(adapters, indent=1))
        self.log(event="done", rows=len(self.rows), cost=self.cost)


def make_backend(kind: str, family: str, cfg: dict, workdir: Path):
    from . import backends
    if kind == "mock":
        return backends.MockBackend(workdir)
    m = cfg["owned"][family]
    if kind == "modal":
        return backends.ModalBackend(family, m["model_id"], gpu=m.get("gpu", "A100-80GB"), trainer=m.get("trainer", "cold"))
    if kind == "tinker":
        return backends.TinkerBackend(family, m["model_id"], m["prices"], workdir, template_kwargs=m.get("chat_template_kwargs"),
                                      max_tokens=int(m.get("max_tokens", 1200)))
    raise ValueError(kind)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="mock", choices=["mock", "modal", "tinker"])
    ap.add_argument("--family", default="mock")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--noise", type=float, default=0.10)
    ap.add_argument("--arms", default="ABCD")
    ap.add_argument("--curve", default="0,1,2,3,4,5,6")
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(open(ROOT / "mvw" / "models.yaml")) if a.backend != "mock" else {}
    out = Path(a.out or ROOT / "mvw_results" / a.family / f"seed{a.seed}_noise{int(a.noise * 100)}")
    b = make_backend(a.backend, a.family, cfg, out)
    Run(b, out, a.seed, a.noise, Path(a.data_root), a.arms, [int(x) for x in a.curve.split(",")], a.family).go()


if __name__ == "__main__":
    main()

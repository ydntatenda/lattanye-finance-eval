"""Run version 2.1 for one owned model, one seed and one reviewer mode: the 2 x 2 of memory off or
on and adapter off or on (arms A, B, C and D-prime, written D in the rows), plus the routed arm R (memory everywhere,
weights only for what the memory fails to carry), at two checkpoints (after round 3 and after
round 6), with the reference lines.

  python -m mvw.serial --backend mock --seed 0 --modes stated,verdict_only    # the one command (mvw/RUNBOOK.md)

A run is a fixed list of steps. Each finished step leaves a file in <out>/steps/; every model reply
is kept in an on-disk cache keyed by (model, adapter, prompt); an adapter that exists is not trained
again. So running the same command again continues where the last run stopped, and the final rows
are the same as if it had never stopped.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import random
import threading
import time
from pathlib import Path

import yaml

from . import data, harness, rules, tabular
from .cache import CachedBackend
from .evalguard import Guard
from .memory import Memory
from .reviewer import MODES, review_case, strip, visible

ROOT = Path(__file__).resolve().parent.parent
CHECKPOINTS = (3, 6)
DISTIL = {3: ({1, 2}, {3}), 6: ({1, 2, 3, 4}, {5, 6})}     # checkpoint -> rounds the rules are written from, rounds they are checked on
WRITTEN_GATE = 0.70
ROUTE_KEEP = 0.90          # arm R: a line type needs no training when answers match the reviewer this often on the latest reviewed rounds
ROUTE_MIN_LINES = 5        # arm R: with fewer recent lines than this there is no evidence to train on, and the type stays in memory
VERSION = "v21"


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


# ---------------------------------------------------------------- training examples


def make_examples(reviews: list[dict], mem: Memory | None, seed: int, mode: str) -> list[dict]:
    """Two training examples per reviewed case: the case as reviewed, and the same case with its
    lines in another order (the only variant: nothing else is label-preserving under context rules).
    Half of the examples, chosen by seeded hash, carry the memory block the model will see at test
    time, built without the case's own note. In stated mode the target carries the reviewer's reasons."""
    exs = []
    for rv in reviews:
        if not rv["case_id"].startswith(f"A-r{rv['round']}-") or rv["round"] not in range(1, 7):
            raise RuntimeError(f"training received a non-stream case {rv['case_id']}")
        verdicts = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}
        reasons = {l["item_code"]: l["reason"] for l in rv["lines"] if l.get("reason")} if mode == "stated" else None
        shuffled_case = {**rv["case"], "lines": random.Random(f"order|{seed}|{rv['case_id']}").sample(rv["case"]["lines"], len(rv["case"]["lines"]))}
        for form, case in (("as reviewed", rv["case"]), ("line order shuffled", shuffled_case)):
            with_mem = mem is not None and int(hashlib.sha256(f"mem|{seed}|{rv['case_id']}|{form}".encode()).hexdigest(), 16) % 2 == 0
            block = mem.block(case, exclude_case=rv["case_id"]) if with_mem else ""
            exs.append({"messages": harness.prompt(case, block), "target": harness.target(case, verdicts, reasons),
                        "case_id": rv["case_id"], "round": rv["round"], "form": form, "memory": bool(block)})
    return exs


def route_table(reviews: list[dict], loo: dict, prod: dict, check_rounds: set[int]) -> dict:
    """Arm R's routing rule (mvw/PLAN_V2.md, amendment 1). For each line type, on the latest reviewed
    rounds only: how often the base model matched the reviewer, and how often the model matched with
    the memory in its prompt (the case's own note left out). 'none': the base model is already right.
    'memory': the memory carries it. 'weights': the mistake persists with the note present, so it is
    a candidate for training. It reads reviewed stream cases only, never a held-out case."""
    stat: dict[str, dict] = {}
    for rv in reviews:
        if rv["round"] not in check_rounds:
            continue
        for l in rv["lines"]:
            t, want = l["item_code"], l["reviewer_verdict"]
            s = stat.setdefault(t, {"lines": 0, "base": 0, "memory": 0})
            s["lines"] += 1
            s["base"] += prod[rv["case_id"]]["verdicts"].get(t) == want
            s["memory"] += loo[rv["case_id"]]["verdicts"].get(t) == want
    for s in stat.values():
        n = s["lines"]
        if n < ROUTE_MIN_LINES:
            s["route"] = "memory"
        elif s["base"] / n >= ROUTE_KEEP:
            s["route"] = "none"
        elif s["memory"] / n >= ROUTE_KEEP:
            s["route"] = "memory"
        else:
            s["route"] = "weights"
    return stat


def make_routed_examples(reviews: list[dict], mem: Memory, seed: int, mode: str, loo: dict, table: dict) -> list[dict]:
    """Arm R's training set. Only reviewed cases holding at least one line type routed to the
    weights. On those line types the target is the reviewer's verdict. On every other line it is
    what the model already answers with the memory in its prompt, so the adapter is not trained
    against the memory and never on a verdict the memory has since replaced. Every prompt carries
    the memory block, built without the case's own note."""
    to_w = {t for t, s in table.items() if s["route"] == "weights"}
    exs = []
    for rv in reviews:
        if not rv["case_id"].startswith(f"A-r{rv['round']}-") or rv["round"] not in range(1, 7):
            raise RuntimeError(f"training received a non-stream case {rv['case_id']}")
        if not any(l["item_code"] in to_w for l in rv["lines"]):
            continue
        with_mem = loo[rv["case_id"]]["verdicts"]
        verdicts = {}
        for l in rv["lines"]:
            t, got = l["item_code"], with_mem.get(l["item_code"])
            verdicts[t] = l["reviewer_verdict"] if t in to_w or got not in ("clear", "escalate") else got
        reasons = ({l["item_code"]: l["reason"] for l in rv["lines"] if l.get("reason") and verdicts[l["item_code"]] == l["reviewer_verdict"]}
                   if mode == "stated" else None)
        shuffled_case = {**rv["case"], "lines": random.Random(f"order|{seed}|{rv['case_id']}").sample(rv["case"]["lines"], len(rv["case"]["lines"]))}
        for form, case in (("as reviewed", rv["case"]), ("line order shuffled", shuffled_case)):
            block = mem.block(case, exclude_case=rv["case_id"])
            exs.append({"messages": harness.prompt(case, block), "target": harness.target(case, verdicts, reasons),
                        "case_id": rv["case_id"], "round": rv["round"], "form": form, "memory": bool(block)})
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
    def __init__(self, backend, out: Path, seed: int, mode: str, data_root: Path, family: str | None = None,
                 reviews_from: Path | None = None, source_family: str = "", train_gate=None, stop_after: str | None = None,
                 history_tokens: int = 40_000):
        if mode not in MODES:
            raise ValueError(f"unknown reviewer mode {mode!r}")
        self.out = Path(out)
        (self.out / "steps").mkdir(parents=True, exist_ok=True)
        self.b = backend if isinstance(backend, CachedBackend) else CachedBackend(backend, self.out / "cache")
        self.seed, self.mode = seed, mode
        self.family = family or backend.family
        self.data_root = Path(data_root)
        self.guard = Guard(self.data_root, seed)
        self.reviews_from, self.source_family = reviews_from, source_family
        self.frontier = reviews_from is not None
        self.train_gate = train_gate or threading.Semaphore(1)
        self.stop_after = stop_after
        self.history_tokens = history_tokens      # check C2: how much raw review history goes into the prompt
        self.lock = threading.Lock()
        self.stats: dict[str, dict] = {}       # per step: prompts asked, real calls made, cost
        self.trainings: list[dict] = []
        self.events = open(self.out / "events.jsonl", "a")
        self.step_name = ""

    # ---------- plumbing ----------
    def log(self, **kw):
        kw["t"] = time.time()
        with self.lock:
            self.events.write(json.dumps(kw) + "\n"); self.events.flush()
        print(json.dumps(kw), flush=True)

    def tag(self) -> str:
        return f"{VERSION}-{self.family}-s{self.seed}"

    def step(self, name: str, fn):
        """Run a step once. Its result is written to <out>/steps/<name>.json when it finishes; if that
        file is already there the step is not run again."""
        path = self.out / "steps" / f"{name}.json"
        if path.exists():
            saved = json.loads(path.read_text())
            self.stats[name] = saved["stats"]
            return saved["result"]
        self.step_name = name
        self.stats[name] = {"prompts": 0, "calls": 0, "usd": 0.0, "arm": ""}
        t0 = time.time()
        result = fn()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"result": result, "stats": self.stats[name]}))
        os.replace(tmp, path)
        self.log(event="step_done", step=name, wall_s=round(time.time() - t0, 1), **{k: v for k, v in self.stats[name].items() if k != "first"})
        if self.stop_after == name:
            raise SystemExit(f"stopped after step {name} as asked; run the same command again to continue")
        return result

    def generate(self, arm: str, convs, adapter=None, meta=None):
        before = self.b.calls
        outs = self.b.generate(convs, adapter, meta=meta)
        st = self.stats[self.step_name]
        st["arm"] = arm
        st["prompts"] += len(convs); st["calls"] += self.b.calls - before
        st["usd"] += sum(o.get("usd", 0.0) for o in outs)
        f = st.setdefault("first", [])     # output tokens and answer length of the step's first 50 replies (thinking check)
        f += [[o.get("output_tokens", 0), len(o.get("text", ""))] for o in outs[: max(0, 50 - len(f))]]
        return outs

    def answer(self, arm: str, pairs: list[tuple[dict, str]], adapter=None) -> list[dict]:
        outs = self.generate(arm, [harness.prompt(c, mem) for c, mem in pairs], adapter)
        res = []
        for (c, mem), o in zip(pairs, outs):
            p = harness.parse(o.get("text", ""), c)
            res.append({**p, **{k: o.get(k, 0) for k in ("input_tokens", "output_tokens", "latency_s", "gpu_s", "usd")},
                        "mem_tok": (len(mem) + 3) // 4})
        return res

    def train(self, examples: list[dict], base: str) -> str:
        """Idempotent: the adapter's name carries a digest of its training data, and an adapter that
        already exists is not trained again."""
        name = f"{base}-{digest([[e['messages'], e['target']] for e in examples] + [self.seed])}"
        side = self.out / "trained" / f"{name}.json"
        side.parent.mkdir(exist_ok=True)
        if self.b.has_adapter(name):
            info = json.loads(side.read_text()) if side.exists() else {"adapter": name, "usd": 0.0, "train_tokens": 0, "note": "trained by an earlier run"}
            info["skipped"] = True
        else:
            with self.train_gate:
                t0 = time.time()
                info = self.b.train(examples, None, name, self.seed)
                info.update({"name": name, "n_examples": len(examples), "wall_s_total": time.time() - t0})
            side.write_text(json.dumps(info))
        self.log(event="train", step=self.step_name, **{k: info.get(k) for k in ("adapter", "n_examples", "loss_first", "loss_last", "overfit_check", "skipped", "usd")})
        with self.lock:
            self.trainings.append({"step": self.step_name, "adapter": name, "usd": info.get("usd", 0.0), "train_tokens": info.get("train_tokens", 0),
                                   "skipped": bool(info.get("skipped"))})
        return name

    # ---------- steps ----------
    def production(self) -> dict:
        """Arm A (the production model, no memory, no adapter) answers the 300 cases that will be
        reviewed. The first 50 calls are timed and a projection printed."""
        cases = [strip(c) for r in sorted(self.stream) for c in self.stream[r]]
        t0, before = time.time(), self.b.calls
        res = self.answer("A", [(c, "") for c in cases[:50]])
        made, wall = self.b.calls - before, time.time() - t0
        self.project(made, wall)
        res += self.answer("A", [(c, "") for c in cases[50:]])
        ans = {c["case_id"]: r for c, r in zip(cases, res)}
        n = k = 0
        for r in self.stream.values():
            for c in r:
                for l in c["lines"]:
                    if l["role"] != "hidden":
                        n += 1; k += ans[c["case_id"]]["verdicts"].get(l["item_code"]) == l["verdict"]
        acc = k / n
        self.log(event="written_rule_gate", accuracy=round(acc, 4), needed=WRITTEN_GATE, passed=acc >= WRITTEN_GATE)
        if acc < WRITTEN_GATE:
            raise RuntimeError(f"written-rule gate failed: the base model scores {acc:.1%} on written-rule lines (needs {WRITTEN_GATE:.0%}); the harness or the parser is broken")
        return ans

    def project(self, made: int, wall: float) -> None:
        n_held, n_sub = len(self.guard.cases()), len(self.guard.cases(True))
        # arm A, oracle, control; B, C, D, R at both checkpoints; R's routing answers; distilling; rule checks; descriptive checks C1 to C3
        total = (300 + n_held + n_sub + 50) + 4 * (n_held + n_sub) + 450 + 2 * 12 + 900 + 2 * n_sub + 200
        proj = {"event": "projection", "first_calls": made, "wall_s": round(wall, 1),
                "calls_per_hour": round(3600 * made / wall) if made and wall > 0 else None,
                "expected_calls_this_mode": total, "note": "arm A, the oracle and the control are shared by the two modes (cached)"}
        if proj["calls_per_hour"]:
            proj["projected_hours_this_mode"] = round(total / proj["calls_per_hour"], 1)
        (self.out / "projection.json").write_text(json.dumps(proj, indent=1))
        self.log(**proj)

    def make_reviews(self, prod: dict) -> list[dict]:
        return [review_case(c, prod[c["case_id"]], self.seed, self.mode) for r in sorted(self.stream) for c in self.stream[r]]

    def build_memory(self, k: int, arm: str, vis: list[dict]) -> dict:
        """The checkpoint's memory: notes for every review so far; rules distilled from the early
        rounds and kept only if they help on the later ones."""
        write_rounds, check_rounds = DISTIL[k]
        mem = Memory(self.out / "memory").add_reviews([rv for rv in vis if rv["round"] <= k])
        cands = mem.propose(lambda convs, meta=None: self.generate(arm, convs, None, meta), write_rounds, k)
        info = mem.validate(lambda pairs: self.answer(arm, pairs), [rv for rv in vis if rv["round"] in check_rounds], cands, write_rounds)
        mem.save(f"checkpoint_{k}")
        self.log(event="memory", checkpoint=k, notes=len(mem.notes), size_tokens=mem.size_tokens(), **info)
        return mem.state()

    def evaluate(self, arm: str, mem: Memory | None, adapter, subset: bool) -> dict:
        cases = self.guard.cases(subset)
        blocks = [mem.build_block(c) if mem else ("", {}) for c in cases]
        res = self.answer(arm, [(c, b[0]) for c, b in zip(cases, blocks)], adapter)
        if mem:
            toks = [b[1]["tokens"] for b in blocks]
            self.log(event="memory_block", arm=arm, mean_tokens=round(sum(toks) / len(toks)), max_tokens=max(toks),
                     prompts_with_items_dropped_by_the_cap=sum(b[1]["dropped"] > 0 for b in blocks),
                     lines_with_a_match=sum(b[1]["lines_with_a_match"] for b in blocks), lines=sum(b[1]["lines_in_case"] for b in blocks))
        return {c["case_id"]: r for c, r in zip(cases, res)}

    def route(self, k: int, mem: Memory, vis: list[dict], prod: dict) -> dict:
        """Arm R, step 1: answer every reviewed case so far with the checkpoint's memory, the case's
        own note left out, then apply the routing rule on the latest reviewed rounds."""
        revs = [rv for rv in vis if rv["round"] <= k]
        res = self.answer("R", [(rv["case"], mem.block(rv["case"], exclude_case=rv["case_id"])) for rv in revs])
        loo = {rv["case_id"]: {"verdicts": r["verdicts"]} for rv, r in zip(revs, res)}
        table = route_table(revs, loo, prod, DISTIL[k][1])
        count = {r: sum(s["route"] == r for s in table.values()) for r in ("weights", "memory", "none")}
        self.log(event="route", checkpoint=k, line_types=len(table), **count)
        return {"loo": loo, "table": table, "to_weights": sorted(t for t, s in table.items() if s["route"] == "weights")}

    def control(self, vis: list[dict], prod: dict) -> dict:
        """Shuffled-label control, once per family and seed (its data are the same in both modes, so
        the second mode finds the adapter and the replies already there). An adapter trained on
        random verdicts at the overall escalation rate can only learn that rate. It passes if, on
        reviewed cases it was not trained on (round 4), it scores no more than 3 points above the
        better of the base model and the always-'clear' predictor."""
        blank = [{**rv, "lines": [{**l, "reason": ""} for l in rv["lines"]]} for rv in vis if rv["round"] <= 3]
        ad = self.train(shuffled(make_examples(blank, None, self.seed, "verdict_only"), random.Random(f"control|{self.seed}")), f"{self.tag()}-control")
        val = [rv for rv in vis if rv["round"] == 4]
        shuf = self.answer("control", [(rv["case"], "") for rv in val], ad)

        def acc(get):
            n = k = 0
            for rv, a in zip(val, [get(rv, i) for i, rv in enumerate(val)]):
                for l in rv["lines"]:
                    n += 1; k += a.get(l["item_code"]) == l["reviewer_verdict"]
            return k / n
        a0, a1 = acc(lambda rv, i: prod[rv["case_id"]]["verdicts"]), acc(lambda rv, i: shuf[i]["verdicts"])
        lines = [l for rv in val for l in rv["lines"]]
        prior = sum(l["reviewer_verdict"] == "clear" for l in lines) / len(lines)
        ok = a1 <= max(a0, prior) + 0.03
        out = {"base_acc": round(a0, 4), "always_clear_acc": round(prior, 4), "shuffled_acc": round(a1, 4), "passed": ok}
        self.log(event="control_shuffled", **out)
        if not ok:
            raise RuntimeError("shuffled-label control learned more than the escalation rate: labels leak somewhere")
        return out

    def go(self):
        if (self.out / "DONE").exists():
            self.log(event="already_done", out=str(self.out))
            return
        self.log(event="start", family=self.family, model=self.b.model_id, seed=self.seed, mode=self.mode, frontier=self.frontier)
        evals: list[tuple[dict, bool, str, int]] = []       # (row tag, subset?, step holding the answers, checkpoint)
        obey: list[tuple[str, str]] = []

        def ev(name, arm, k, subset, fn):
            self.step(name, fn)
            evals.append((arm, subset, name, k))
        if self.frontier:
            raw = [json.loads(l) for l in open(Path(self.reviews_from) / "reviews.jsonl")]
            arm = "F"
        else:
            self.stream = data.load_stream(self.data_root, self.seed)
            prod = self.step("production", self.production)
            raw = self.step("reviews", lambda: self.make_reviews(prod))
            with open(self.out / "reviews.jsonl", "w") as f:
                for x in raw:
                    f.write(json.dumps(x) + "\n")
            ev("eval-A", "A", 0, False, lambda: self.evaluate("A", None, None, False))
            arm = "B"
        vis = [visible(x) for x in raw]
        seen = {k: {} for k in (0,) + CHECKPOINTS}
        for rv in raw:
            for l in rv["lines"]:
                if l["_role"] == "hidden" and not l["_flipped"]:
                    for k in CHECKPOINTS:
                        if rv["round"] <= k:
                            seen[k][l["_rule"]] = seen[k].get(l["_rule"], 0) + 1
        (self.out / "exposures.json").write_text(json.dumps(seen, indent=1))
        adapters, routed, mems = {}, {}, {}
        for k in (CHECKPOINTS if not self.frontier else (6,)):
            sub = k != CHECKPOINTS[-1]
            mem = Memory(self.out / "memory").set_state(self.step(f"memory-{k}", lambda: self.build_memory(k, arm, vis)))
            ev(f"eval-{arm}-{k}", arm, k, sub, lambda: self.evaluate(arm, mem, None, sub))
            if self.frontier:
                continue
            if k == CHECKPOINTS[0]:
                self.step("control", lambda: self.control(vis, prod))
            adapters[k] = self.step(f"train-{k}", lambda: self.train(make_examples([rv for rv in vis if rv["round"] <= k], mem, self.seed, self.mode),
                                                                       f"{self.tag()}-{self.mode}-k{k}"))
            ev(f"eval-C-{k}", "C", k, sub, lambda: self.evaluate("C", None, adapters[k], sub))
            ev(f"eval-D-{k}", "D", k, sub, lambda: self.evaluate("D", mem, adapters[k], sub))
            mems[k] = mem
        if not self.frontier:
            blocks = self.guard.oracle_blocks()
            ev("eval-oracle", "ORA", 0, True, lambda: {c["case_id"]: r for c, r in zip(
                self.guard.cases(True), self.answer("ORA", [(c, blocks[c["case_id"]]) for c in self.guard.cases(True)]))})
            # descriptive checks C1 to C3 (mvw/PLAN_V2.md): final checkpoint, small sets, no pass or fail
            sub = self.guard.cases(True)
            ev("check-neutral", "C1", 6, True, lambda: {c["case_id"]: r for c, r in zip(sub, self.answer(
                "C1", [(c, mem.neutral_block(c, len(mem.block(c)), self.seed)) for c in sub]))})
            hist = mem.history_block(self.history_tokens)
            ev("check-history", "C2", 6, True, lambda: {c["case_id"]: r for c, r in zip(sub, self.answer("C2", [(c, hist) for c in sub]))})
            ob_cases, ob_info = self.guard.obedience()
            fresh = [{"id": f"new-{o['rule']}", "line_types": o["line_types"], "municipality": "", "municipality_type": "",
                      "text": o["text"], "round": 6, "status": "active"} for o in rules.OBEDIENCE] + mem.active_rules()
            for arm, ad in (("C3B", None), ("C3D", adapters[6])):
                self.step(f"check-obedience-{arm[-1]}", lambda: {c["case_id"]: r for c, r in zip(ob_cases, self.answer(
                    arm, [(c, mem.block(c, rules=fresh)) for c in ob_cases], ad))})
                obey.append((arm, f"check-obedience-{arm[-1]}"))
            if not os.environ.get("MVW_NO_ROUTED"):
                # arm R (amendment 1): memory everywhere, weights only for what the memory fails to carry.
                # It runs last, so no step of the 2 x 2 or the checks waits on it.
                for k in CHECKPOINTS:
                    sub, mem = k != CHECKPOINTS[-1], mems[k]
                    revs = [rv for rv in vis if rv["round"] <= k]
                    rt = self.step(f"route-{k}", lambda: self.route(k, mem, vis, prod))
                    exs_r = make_routed_examples(revs, mem, self.seed, self.mode, rt["loo"], rt["table"])
                    routed[k] = self.step(f"train-R-{k}", lambda: self.train(exs_r, f"{self.tag()}-{self.mode}-R-k{k}")) if exs_r else None
                    (self.out / f"route_{k}.json").write_text(json.dumps({"checkpoint": k, "table": rt["table"], "to_weights": rt["to_weights"],
                                                                          "training_examples_R": len(exs_r), "training_examples_D": 2 * len(revs),
                                                                          "adapter": routed[k]}, indent=1))
                    ev(f"eval-R-{k}", "R", k, sub, lambda: self.evaluate("R", mem, routed[k], sub))
        self.finish(evals, vis, seen, adapters, obey, routed)

    def finish(self, evals, vis, seen, adapters, obey=(), routed=None):
        base = {"backend": self.b.backend, "family": self.family, "model_id": self.b.model_id, "source_family": self.source_family,
                "seed": self.seed, "mode": self.mode}
        rows = []
        for arm, subset, name, k in evals:
            ans = json.loads((self.out / "steps" / f"{name}.json").read_text())["result"]
            rows += self.guard.score(ans, {**base, "arm": arm, "checkpoint": k}, subset, seen[k])
        for arm, name in obey:
            ans = json.loads((self.out / "steps" / f"{name}.json").read_text())["result"]
            rows += self.guard.score_obedience(ans, {**base, "arm": arm, "checkpoint": 6})
        if not self.frontier:   # reference lines that need no model: the written rules exactly, always their opposite, and the trees
            ref = {**base, "backend": "none", "model_id": "none"}
            cases = self.guard.cases()
            rows += self.guard.score(tabular.written_answers(cases), {**ref, "arm": "WR", "checkpoint": 0}, False, seen[0])
            rows += self.guard.score(tabular.written_answers(cases, opposite=True), {**ref, "arm": "OPP", "checkpoint": 0}, False, seen[0])
            for k in CHECKPOINTS:
                rows += self.guard.score(tabular.fit_predict([rv for rv in vis if rv["round"] <= k], cases, self.seed), {**ref, "arm": "TAB", "checkpoint": k}, False, seen[k])
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
        with open(self.out / "rows.csv.gz", "wb") as f:      # no timestamp in the gzip header: the same rows give the same bytes
            with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as g:
                g.write(buf.getvalue().encode())
        first: dict[str, list] = {}
        for st in self.stats.values():          # in step order: each arm's first 50 replies
            f = first.setdefault(st["arm"], [])
            f += st.get("first", [])[: max(0, 50 - len(f))]
        think = {a: {"replies": len(v), "mean_output_tokens": round(sum(x[0] for x in v) / len(v), 1),
                     "mean_answer_tokens_estimate": round(sum(x[1] for x in v) / len(v) / 4, 1),
                     "mean_thinking_tokens_estimate": round(sum(x[0] - x[1] / 4 for x in v) / len(v), 1)} for a, v in sorted(first.items()) if a and v}
        cost = {"steps": {k: {x: y for x, y in v.items() if x != "first"} for k, v in self.stats.items()}, "trainings": self.trainings, "adapters": adapters, "adapters_routed": routed or {},
                "prompts": sum(s["prompts"] for s in self.stats.values()), "calls": sum(s["calls"] for s in self.stats.values()),
                "generation_usd": sum(s["usd"] for s in self.stats.values()), "training_usd": sum(t["usd"] for t in self.trainings),
                "first_50_replies_per_arm": think,
                "note": "calls are replies fetched from the model in this run; prompts answered from the cache are not calls"}
        (self.out / "cost.json").write_text(json.dumps(cost, indent=1))
        (self.out / "DONE").write_text("done\n")
        self.log(event="done", rows=len(rows), prompts=cost["prompts"], calls=cost["calls"])


def make_backend(kind: str, family: str, cfg: dict, workdir: Path):
    from . import backends
    if kind == "mock":
        b = backends.MockBackend(workdir)
        b.family, b.model_id = family, f"mock-{family}"
        return b
    m = cfg["owned"][family]
    if kind == "modal":
        return backends.ModalBackend(family, m["model_id"], gpu=m.get("gpu", "A100-80GB"), trainer=m.get("trainer", "cold"))
    if kind == "tinker":
        return backends.TinkerBackend(family, m["model_id"], m["prices"], workdir, template_kwargs=m.get("chat_template_kwargs"),
                                      max_tokens=int(m.get("max_tokens", 1200)))
    raise ValueError(kind)


def main(argv=None):
    ap = argparse.ArgumentParser(description="One mode of one run. Normally started through python -m mvw.serial.")
    ap.add_argument("--backend", default="mock", choices=["mock", "modal", "tinker"])
    ap.add_argument("--family", default="mock")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--mode", default="stated", choices=list(MODES))
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    ap.add_argument("--results", default=str(ROOT / "mvw_results"))
    ap.add_argument("--stop-after", default=None)
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(open(ROOT / "mvw" / "models.yaml")) if a.backend != "mock" else {}
    base = Path(a.results) / a.family / f"seed{a.seed}"
    b = CachedBackend(make_backend(a.backend, a.family, cfg, base), base / "cache")
    Run(b, base / a.mode, a.seed, a.mode, Path(a.data_root), a.family, stop_after=a.stop_after).go()


if __name__ == "__main__":
    main()

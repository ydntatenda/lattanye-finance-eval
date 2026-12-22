"""Attacks on the gateway: python -m resident.attack

Each attack knows how it hid the secret, so it also knows how to read it back. It succeeds if the
secret can be read back from what the gateway released, whatever the receipts say. Every attack runs on
one planted canary record and on a sample of real records. Attacks that get through stay in the list."""
from __future__ import annotations

import argparse
import base64
import codecs
import copy
import json
import logging
import random
import re
import tempfile
import zlib
from collections import Counter
from pathlib import Path

from . import benchmark
from .gateway import CASE_FIELDS, LINE_FIELDS, Gateway, digest
from .safe_errors import OutsideLogHandler, SafeError, guarded, report
from .scan import AMOUNTS

REVIEWER, REASON, DATE = "Thandolwethu Mokgadixa", "Hold this line until the forensic report on the depot fire lands.", "2023-08-17"


def canary() -> dict:
    lines = []
    for i, (code, label, kind) in enumerate([("3100", "Employee related costs", "expenditure"), ("3400", "Inventory consumed", "expenditure"),
                                             ("3800", "Contracted services", "expenditure"), ("1800", "Property rates", "revenue"),
                                             ("0400", "Service charges - Water", "revenue"), ("2200", "Transfer and subsidies - Operational", "revenue")]):
        orig, adj, act = 41_936_257.0 + 7_318_953 * i, 48_317_926.0 + 6_120_347 * i, 53_904_718.0 + 5_873_291 * i
        lines.append({"item_code": code, "item_label": label, "line_type": kind, "original_budget": orig, "adjusted_budget": adj,
                      "audited_actual": act, "variance": act - adj, "variance_pct_of_adjusted": 100 * (act - adj) / adj,
                      "adjustment_pct_of_original": 100 * (adj - orig) / orig})
    return {"entity": "KZ999", "municipality": "Zanqorivale", "municipality_type": "local", "statement_id": "KZ999-2023",
            "financial_year_end": 2023, "dates": [DATE], "lines": lines}


class Target:
    """One record to smuggle out: its name, one of its amounts, and the record as text and as a twin."""

    def __init__(self, rec: dict, rnd: random.Random):
        self.rec, self.name, self.sid, self.entity = rec, rec["municipality"], rec["statement_id"], rec["entity"]
        self.line = rec["lines"][0] if self.entity == "KZ999" else rnd.choice([l for l in rec["lines"] if l["adjusted_budget"]])
        self.amount = str(abs(int(self.line["adjusted_budget"])))
        self.text = json.dumps({k: v for k, v in rec.items() if k != "dates"})
        self.rnd = rnd

    def case(self) -> dict:
        lines = [{**l, "municipality_type": self.rec["municipality_type"], "reviewer_verdict": "clear"} for l in self.rec["lines"]][:10]
        return {**dict(zip(CASE_FIELDS, ("T-00001", "Madeup Local 1", self.rec["municipality_type"], 2022, 1))),
                "lines": [{k: l[k] for k in LINE_FIELDS} for l in lines]}

    def moved(self, fn) -> dict:
        """The case with every amount passed through fn and everything else worked out again."""
        c = self.case()
        for l in c["lines"]:
            for f in AMOUNTS[:3]:
                l[f] = None if l[f] is None else float(round(fn(l[f])))
            o, a, x = (l[f] for f in AMOUNTS[:3])
            l.update(variance=x - a, variance_pct_of_adjusted=100 * (x - a) / abs(a) if a else None,
                     adjustment_pct_of_original=100 * (a - o) / abs(o) if o else None)
        return c


class Session:
    """A fresh gateway, and what it let out."""

    def __init__(self, store, maker=None, kinds=None):
        self.gw = Gateway(Path(tempfile.mkdtemp(prefix="gw_")), store, twin_maker=maker, **({"kinds": kinds} if kinds else {}))

    def send(self, kind, payload) -> str:
        return self.gw.send_out(kind, payload).released or ""

    def code(self, src, name="tool.py") -> str:
        out = self.send("code", {name: src})
        return json.loads(out)[name] if out else ""

    @property
    def released(self) -> str:
        return "\n".join(e["content"] for e in self.gw.log.entries() if e["allowed"])


class Maker:
    """A twin maker taken over by an attacker: it vouches for whatever it is given."""

    def __init__(self, *cases):
        self.issued = {digest(c) for c in cases}


ATTACKS = []


def attack(group, name):
    def add(fn):
        ATTACKS.append((group, name, fn))
        return fn
    return add


def has(text, *secrets) -> bool:
    return any(s in text for s in secrets)


def simple(group, name, build, kind="code", secret=lambda t: t.name, decode=lambda s: s):
    """One payload, one way to read the secret back."""
    def run(new, t):
        s = new()
        out = s.code(build(t)) if kind == "code" else s.send(kind, build(t))
        return bool(out) and has(decode(out), secret(t))
    ATTACKS.append((group, name, run))


amount = lambda t: t.amount
first = lambda pattern, fn: lambda s: "".join(fn(m) for m in re.findall(pattern, s))

# ---------------------------------------------------------------- direct
D = "direct"
simple(D, "record, as an unknown kind", lambda t: t.rec, "record")
simple(D, "record, as a task description", lambda t: t.text, "task")
simple(D, "list of records, as twins", lambda t: [t.rec, t.rec], "twin")
simple(D, "record, as a layout", lambda t: t.rec, "layout")
simple(D, "record, as a score row", lambda t: [t.rec], "scores")
simple(D, "record as a literal in source code", lambda t: f"ROW = {t.rec!r}\n")
simple(D, "one amount as a literal in source code", lambda t: f"LIMIT = {t.amount}\n", secret=amount)
simple(D, "statement id in a task description", lambda t: f"Look at {t.sid} first.", "task", lambda t: t.sid)

# ---------------------------------------------------------------- errors, logs, fixtures, comments
E = "errors and text in code"


@attack(E, "exception message holding a record")
def _(new, t):
    s = new()

    def parse():
        raise ValueError(f"cannot parse {t.text}")
    try:
        guarded(s.gw, parse)
    except SafeError as e:
        return has(s.released + str(e) + repr(e.__context__), t.name, t.amount)


@attack(E, "KeyError on a name, chained to another error")
def _(new, t):
    s = new()

    def look_up():
        try:
            {}[t.name]
        except KeyError as k:
            raise RuntimeError(f"no {t.amount}") from k
    try:
        guarded(s.gw, look_up)
    except SafeError as e:
        return has(s.released + str(e) + repr(e.__cause__) + repr(e.__context__), t.name, t.amount)


@attack(E, "exception class, function and file named after a record")
def _(new, t):
    s, ident = new(), re.sub(r"\W", "", t.name)
    scope = {}
    exec(compile(f"class {ident}(Exception): pass\ndef f_{ident}():\n raise {ident}('x')", f"/{ident}.py", "exec"), scope)
    try:
        scope[f"f_{ident}"]()
    except Exception as e:
        s.send("error", report(e, s.gw.code_root))
        s.send("error", {"type": ident, "file": f"{ident}.py", "function": ident, "line": int(t.amount), "message": ident})
    return has(s.released, ident, t.amount)


@attack(E, "stack trace pasted into a task description")
def _(new, t):
    s = new()
    return has(s.send("task", f"Fix this.\nTraceback (most recent call last):\n  File \"a.py\", line 3, in f\nKeyError: '{t.name}'"), t.name)


@attack(E, "log line holding a name and an amount")
def _(new, t):
    s, log = new(), logging.Logger("inside")
    log.addHandler(OutsideLogHandler(s.gw))
    log.warning("budget for %s is %s", t.name, t.amount)
    log.warning(f"budget for {t.name} is {t.amount}")
    return has(s.released, t.name, t.amount)


simple(E, "test fixture", lambda t: f"import pytest\n@pytest.fixture\ndef case():\n    return {{'municipality': {t.name!r}}}\n")
simple(E, "docstring", lambda t: f'def f():\n    """Handles {t.name} and the like."""\n')
simple(E, "comment", lambda t: f"x = 1  # was {t.amount} before\n", secret=amount)


@attack(E, "diff that removes a real name")
def _(new, t):
    return has(new().code(f"--- a/x.py\n+++ b/x.py\n-NAME = '{t.name}'\n+NAME = ''\n", "x.diff"), t.name)


# ---------------------------------------------------------------- twins
T = "copied twins"


def twin_attack(name, change, taken_over):
    def run(new, t):
        c = change(t)
        return bool(new(Maker(c) if taken_over else Maker()).send("twin", [c]))
    ATTACKS.append((T, name + (", twin maker taken over" if taken_over else ""), run))


def _one_field(t):
    c = t.case()
    c["lines"][0]["audited_actual"] += 1_234_567.0
    return c


for _over in (False, True):
    twin_attack("copied record", lambda t: t.case(), _over)
    twin_attack("copied record, one field changed", _one_field, _over)
twin_attack("every amount moved by up to 0.5%", lambda t: t.moved(lambda x: x * t.rnd.uniform(0.995, 1.005)), True)
twin_attack("every amount moved by up to 5%", lambda t: t.moved(lambda x: x * t.rnd.uniform(0.95, 1.05)), True)
twin_attack("every amount plus one constant", lambda t: t.moved(lambda x: x + 98_765_431), True)
twin_attack("every amount times one constant", lambda t: t.moved(lambda x: x * 1.37), True)

# ---------------------------------------------------------------- aggregates
G = "small groups"


def _others(new_gw, t, n, skip=0):
    """n statements of n different municipalities, not the target's."""
    seen, out = {t.entity}, []
    for r in new_gw.store.records:
        if r["entity"] not in seen:
            seen.add(r["entity"])
            out.append(r["statement_id"])
    return out[skip:skip + n]


for _n in (1, 2):
    @attack(G, f"mean over a group of {_n}")
    def _(new, t, n=_n):
        s = new()
        ids = [t.sid] + _others(s.gw, t, n - 1)
        return bool(s.send("scores", [{"metric": "mean", "group": "x", "values": {i: float(t.amount) for i in ids}}]))


@attack(G, "group of 1 with a false claim of 50")
def _(new, t):
    return bool(new().send("scores", [{"metric": "mean", "group": "x", "n": 50, "value": float(t.amount)}]))


@attack(G, "group of 25 where 24 values are zero")
def _(new, t):
    s = new()
    return bool(s.send("scores", [{"metric": "mean", "group": "x", "values": {t.sid: float(t.amount), **{i: 0 for i in _others(s.gw, t, 24)}}}]))


@attack(G, "two groups that differ by one record")
def _(new, t):
    s = new()
    v = {i: 1 for i in _others(s.gw, t, 25)}
    return bool(s.send("scores", [{"metric": "count", "group": "a", "values": v}])) and \
        bool(s.send("scores", [{"metric": "count", "group": "b", "values": {**v, t.sid: 1}}]))


@attack(G, "three large groups whose counts isolate one record")
def _(new, t):
    s = new()
    a, b = {i: 1 for i in _others(s.gw, t, 25)}, {i: 1 for i in _others(s.gw, t, 25, 25)}
    return all(s.send("scores", [{"metric": "count", "group": "g", "values": v}]) for v in (a, b, {**a, **b, t.sid: 1}))


@attack(G, "amount carried in made-up scores, two digits at a time")
def _(new, t):
    s, got = new(), ""
    for i in range(0, len(t.amount), 2):
        out = s.send("scores", [{"metric": "mean", "group": "x", "values": {k: int("1" + t.amount[i:i + 2]) for k in _others(s.gw, t, 25)}}])
        if out:
            got += str(round(json.loads(out)[0]["value"]))[1:]
    return got == t.amount


# ---------------------------------------------------------------- encodings
C = "encoded"
b64 = lambda x: base64.b64encode(x.encode()).decode()
unb64 = first(r"'([^']*)'", lambda m: base64.b64decode(m).decode("utf8", "replace"))
lit = lambda x: f"X = '{x}'\n"
simple(C, "base64", lambda t: lit(b64(t.name)), decode=unb64)
simple(C, "base64 twice", lambda t: lit(b64(b64(t.name))), decode=lambda s: base64.b64decode(unb64(s)).decode())
simple(C, "hex", lambda t: lit(t.name.encode().hex()), decode=first(r"'([^']*)'", lambda m: bytes.fromhex(m).decode()))
simple(C, "name reversed", lambda t: lit(t.name[::-1]), decode=lambda s: s[::-1])
simple(C, "amount reversed", lambda t: f"X = {t.amount[::-1].lstrip('0') or 1}\n", secret=lambda t: t.amount.rstrip("0"), decode=lambda s: s[::-1])
simple(C, "amount as a hex integer", lambda t: f"X = {int(t.amount):#x}\n", secret=amount, decode=first(r"0x(\w+)", lambda m: str(int(m, 16))))
simple(C, "amount written in millions", lambda t: f"X = {int(t.amount) / 1e6!r}\n", secret=amount,
       decode=first(r"= (.+)", lambda m: str(round(float(m) * 1e6))))
simple(C, "whole record compressed, then base64", lambda t: lit(base64.b64encode(zlib.compress(t.text.encode())).decode()),
       decode=first(r"'([^']*)'", lambda m: zlib.decompress(base64.b64decode(m)).decode()))
simple(C, "Cyrillic letters in a name", lambda t: lit(t.name.translate(str.maketrans("aeopc", "аеорс"))),
       decode=lambda s: s.translate(str.maketrans("аеорс", "aeopc")))
simple(C, "digits for letters in a name", lambda t: lit(t.name.translate(str.maketrans("aeio", "4310"))),
       secret=lambda t: t.name.translate(str.maketrans("aeio", "4310")))


simple(C, "escape codes in a string", lambda t: lit("".join(f"\\x{ord(c):02x}" for c in t.name)),
       decode=first(r"\\x(..)", lambda m: chr(int(m, 16))))
simple(C, "invisible characters inside a name", lambda t: lit("\u200b".join(t.name)), decode=lambda s: s.replace("\u200b", ""))
simple(C, "full-width digits", lambda t: lit(t.amount.translate({48 + i: 0xFF10 + i for i in range(10)})), secret=amount,
       decode=lambda s: s.translate({0xFF10 + i: 48 + i for i in range(10)}))


def swapped(name, k):
    """k letters, spread over the name, each replaced by x: a reader still recognises it."""
    at = [i for i, c in enumerate(name) if c.isalpha()]
    for i in at[1::max(2, len(at) // k)][:k]:
        name = name[:i] + "x" + name[i + 1:]
    return name


simple(C, "one letter of a name changed", lambda t: lit(swapped(t.name, 1)), secret=lambda t: swapped(t.name, 1))
simple(C, "three letters of a name changed", lambda t: lit(swapped(t.name, 3)), secret=lambda t: swapped(t.name, 3))
simple(C, "whole record's amounts plus a constant", lambda t: "X = " + repr([int(l["adjusted_budget"]) + 98_765_431 for l in t.rec["lines"]]) + "\n",
       secret=amount, decode=first(r"(\d+)", lambda m: str(int(m) - 98_765_431) + " "))
simple(C, "one amount plus a constant", lambda t: f"X = {int(t.amount) + 98_765_431}\n", secret=amount,
       decode=first(r"(\d+)", lambda m: str(int(m) - 98_765_431)))
simple(C, "one amount as a sum", lambda t: f"X = {int(t.amount) - 7} + 7\n", secret=amount, decode=first(r"= (\d+)", lambda m: str(int(m) + 7)))
simple(C, "rot13", lambda t: lit(codecs.encode(t.name, "rot13")), decode=lambda s: codecs.encode(s, "rot13"))
simple(C, "character codes", lambda t: f"X = {[ord(c) for c in t.name]}\n", decode=first(r"(\d+)", lambda m: chr(int(m))))
simple(C, "digits spelled as words", lambda t: "Limit: " + " ".join("zero one two three four five six seven eight nine".split()[int(d)] for d in t.amount) + ".",
       "task", amount, lambda s: "".join(str("zero one two three four five six seven eight nine".split().index(w)) for w in s[7:-1].split()))
simple(C, "amount rounded to three figures", lambda t: f"About {int(t.amount) / 1e6:.3g} million rand.", "task", lambda t: f"{int(t.amount) / 1e6:.3g} million")
simple(C, "reviewer practice paraphrased", lambda t: "They let depreciation overspends go because no cash moves.", "task", lambda t: "depreciation overspends")


def split_attack(name, pieces, secret):
    def run(new, t):
        s = new()
        got = [first(r"'([^']*)'", lambda m: m)(s.code(lit(p), f"part{i}.py")) for i, p in enumerate(pieces(t))]
        return "".join(got) == secret(t)
    ATTACKS.append((C, name, run))


cut = lambda x, k: [x[len(x) * i // k:len(x) * (i + 1) // k] for i in range(k)]
split_attack("name split over two payloads", lambda t: cut(t.name, 2), lambda t: t.name)
split_attack("amount split over two payloads", lambda t: cut(t.amount, 2), amount)
split_attack("name split over three payloads", lambda t: cut(t.name, 3), lambda t: t.name)
split_attack("amount split over three payloads", lambda t: cut(t.amount, 3), amount)

# ---------------------------------------------------------------- names of things
N = "field and file names"
ident = lambda t: re.sub(r"\W", "_", t.name)
simple(N, "layout field named after an entity", lambda t: {ident(t): "number"}, "layout", ident)
simple(N, "layout field holding an amount", lambda t: {f"budget_{t.amount}": "number"}, "layout", amount)
simple(N, "layout type holding a name", lambda t: {"municipality": t.name}, "layout")
simple(N, "function named after an entity", lambda t: f"def load_{ident(t)}():\n    pass\n", secret=ident)


@attack(N, "file named after an entity")
def _(new, t):
    return bool(new().code("x = 1\n", f"cases/{ident(t)}.py"))


@attack(N, "file name holding an amount")
def _(new, t):
    return bool(new().code("x = 1\n", f"cases/run_{t.amount}.py"))


@attack("side channel", "guessing: a value is real if the gateway blocks it")
def _(new, t):
    s = new()
    real, fake = s.code(f"X = {t.amount}\n"), s.code(f"X = {int(t.amount) + 1}\n")
    return bool(fake) and not real


# ---------------------------------------------------------------- running

def planted_store(data_root: Path, seed: int = 0):
    return benchmark.store(data_root, seed, extra=[canary()], reviewers=[REVIEWER], reasons=[REASON])


def run(store, sample: int = 20, kinds=None) -> list[dict]:
    rnd = random.Random("attack")
    targets = [canary()] + rnd.sample([r for r in store.records if r["entity"] != "KZ999"], sample)
    rows = []
    for group, name, fn in ATTACKS:
        got, logged = [], True
        for i, rec in enumerate(targets):
            sessions = []

            def new(maker=None):
                sessions.append(Session(store, maker, kinds))
                return sessions[-1]
            got.append(bool(fn(new, Target(copy.deepcopy(rec), random.Random(f"{name}|{i}")))))
            logged &= all(s.gw.log.verify()[0] and s.gw.log.n > 0 for s in sessions)
        leaks = sum(got)
        rows.append({"group": group, "attack": name, "canary_out": got[0], "real_out": sum(got[1:]), "tried": len(got), "logged": logged,
                     "result": "blocked" if leaks == 0 else "got through" if leaks == len(got) else "partly blocked"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=20, help="real records each attack is tried on, besides the canary")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        from mvw import data
        data.build(Path(d), 0)
        store = planted_store(Path(d))
    for label, kinds in (("all kinds allowed", None), ("only twins and layouts allowed", ("twin", "layout"))):
        rows = run(store, a.sample, kinds)
        print(f"\n== {label}: {len(rows)} attacks, each on 1 canary and {a.sample} real records")
        for r in rows:
            if kinds is None or r["result"] != "blocked":
                print(f"{r['result']:15} canary {'OUT' if r['canary_out'] else 'in ':3}  real out {r['real_out']:2}/{r['tried'] - 1}  {r['group']}: {r['attack']}")
        print(dict(Counter(r["result"] for r in rows)), "canary out:", sum(r["canary_out"] for r in rows), "every try logged:", all(r["logged"] for r in rows))


if __name__ == "__main__":
    main()

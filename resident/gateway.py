"""The gateway: the only way anything leaves the institution, and the log of everything that tried.

    gw = Gateway(directory, store, twin_maker=maker, code_root=repo)
    receipt = gw.send_out("code", {"swarm/x.py": "..."})
    receipt.allowed, receipt.reasons, receipt.released      # released is the exact text that left, or None

Each kind has a closed shape, checked first. Then the text that would leave is searched against the
records (resident/scan.py). Any hit stops the whole payload. The log entry is written to disk before
the receipt is returned, so nothing leaves that is not in the log.

This is a Python object, not a wall: the institution must also deny the inside machines any other
network route (resident/README.md)."""
from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import safe_errors
from .scan import NEAR_COPY, RecordStore

KINDS = ("code", "layout", "scores", "twin", "task", "error")
TYPES = {"string", "number", "integer", "boolean", "list", "object"}
CASE_FIELDS = ("case_id", "municipality", "municipality_type", "financial_year_end", "round", "lines")
LINE_FIELDS = ("item_code", "item_label", "line_type", "municipality_type", "original_budget", "adjusted_budget", "audited_actual",
               "variance", "variance_pct_of_adjusted", "adjustment_pct_of_original", "reviewer_verdict")
SCHEMA = frozenset(CASE_FIELDS + LINE_FIELDS + ("entity", "statement_id", "reason"))
FIRST = "0" * 64
MAX_CHARS = {"code": 200_000, "layout": 10_000, "scores": 50_000, "twin": 20_000_000, "task": 4_000, "error": 4_000}


class GatewayClosed(RuntimeError):
    def __init__(self):
        super().__init__("the gateway is closed by the institution; nothing was sent")


class Refused(Exception):
    """Internal. Carries reason codes, never content."""

    def __init__(self, *reasons):
        self.reasons = sorted(reasons)


@dataclass(frozen=True)
class Receipt:
    number: int
    kind: str
    allowed: bool
    reasons: tuple
    released: str | None


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8", "surrogatepass")).hexdigest()


# ---------------------------------------------------------------- the log

class Log:
    """Append-only JSON lines, each holding the hash of the one before."""

    def __init__(self, path: Path):
        self.path = Path(path)
        ok, why = self.verify()
        if not ok:
            raise RuntimeError(f"gateway log does not verify ({why}); refusing to start")
        entries = self.entries()
        self.n, self.head = len(entries), entries[-1]["hash"] if entries else FIRST

    def entries(self) -> list[dict]:
        return [json.loads(l) for l in self.path.read_text().splitlines()] if self.path.exists() else []

    def add(self, **fields) -> int:
        e = {"number": self.n, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields, "previous": self.head}
        e["hash"] = digest(e)
        with open(self.path, "a") as f:
            f.write(json.dumps(e) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self.n, self.head = self.n + 1, e["hash"]
        return e["number"]

    def verify(self, expected_head: str | None = None) -> tuple[bool, str]:
        """Finds edits, removals and insertions. A log cut short, or rewritten from some point on with new
        hashes, still chains: only a head hash the institution copied somewhere else (`expected_head`) shows that."""
        prev, seen = FIRST, {FIRST}
        try:
            for i, e in enumerate(self.entries()):
                h = e.pop("hash")
                if e["number"] != i or e["previous"] != prev or digest(e) != h:
                    return False, f"entry {i}"
                prev = h
                seen.add(h)
        except (ValueError, KeyError, TypeError, AttributeError):
            return False, "unreadable entry"
        if expected_head is not None and expected_head not in seen:
            return False, "the expected head is missing"
        return True, "ok"


# ---------------------------------------------------------------- the gateway

class Gateway:
    def __init__(self, directory: Path, store: RecordStore, twin_maker=None, code_root: Path = Path(__file__).resolve().parent.parent,
                 min_group: int = 20, kinds=KINDS, schema=SCHEMA):
        self.dir, self.store, self.maker, self.code_root = Path(directory), store, twin_maker, Path(code_root)
        self.min_group, self.kinds, self.schema = min_group, tuple(kinds), frozenset(schema)
        (self.dir / "proposals").mkdir(parents=True, exist_ok=True)
        self.log = Log(self.dir / "log.jsonl")
        self.lock = threading.Lock()
        self.pieces, self.groups = set(), []        # what has already left, rebuilt from the log on restart
        for e in self.log.entries():
            if e["direction"] == "out" and e["allowed"]:
                self._remember(e["kind"], e["content"], e.get("members", []))

    # -------- the switch: a file, so the institution can close the gateway without going through this code

    @property
    def closed(self) -> bool:
        return (self.dir / "CLOSED").exists()

    def close(self):
        (self.dir / "CLOSED").touch()

    def open(self):
        (self.dir / "CLOSED").unlink(missing_ok=True)

    # -------- out

    def send_out(self, kind: str, payload) -> Receipt:
        with self.lock:
            kind = kind if isinstance(kind, str) and kind in KINDS else "unknown"
            if self.closed:
                self.log.add(direction="out", kind=kind, allowed=False, reasons=["gateway_closed"], size=0)
                raise GatewayClosed
            text, members, size = None, [], 0
            try:
                if kind not in self.kinds:
                    raise Refused("kind_not_allowed")
                try:
                    payload = json.loads(canonical(payload))        # plain JSON only: nothing hides in an object
                except (TypeError, ValueError, RecursionError):
                    raise Refused("not_plain_data") from None
                size = len(canonical(payload))
                if size > MAX_CHARS[kind]:
                    raise Refused("too_large")
                payload, members = getattr(self, "_" + kind)(payload)
                text = payload if isinstance(payload, str) else canonical(payload)
                self._scan(kind, payload, text)
                reasons = []
            except Refused as r:
                reasons = r.reasons
            except Exception:       # a payload that breaks a check does not pass it, and the error could quote the payload
                reasons = ["check_failed"]
            if reasons:
                n = self.log.add(direction="out", kind=kind, allowed=False, reasons=reasons, size=size)
                return Receipt(n, kind, False, tuple(reasons), None)
            n = self.log.add(direction="out", kind=kind, allowed=True, reasons=[], size=len(text), content=text,
                             **({"members": members} if members else {}))
            self._remember(kind, text, members)
            return Receipt(n, kind, True, (), text)

    def _scan(self, kind, payload, text):
        # canonical() escapes quotes and newlines, so the pieces are searched as they were written
        plain = text if isinstance(payload, str) else "\n".join(self._strings(payload)) if kind != "twin" else text
        hits = self.store.find(plain)
        if kind != "twin":      # a twin is checked case by case in _twin
            if self.store.moved_amounts(plain):
                hits.add("shifted_or_scaled_amounts")
            if self.store.joins(self.store.fragments(plain), self.pieces):
                hits.add("completes_an_earlier_payload")
        if hits:
            raise Refused(*hits)

    def _strings(self, x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield k
                yield from self._strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from self._strings(v)
        else:
            yield str(x)

    def _remember(self, kind, text, members):
        if kind in ("code", "task", "layout"):
            self.pieces |= self.store.fragments(text)
        self.groups += [(m["metric"], frozenset(m["statements"])) for m in members]

    # -------- one check per kind: returns (what leaves, group membership for the log)

    def _code(self, files):
        if not isinstance(files, dict) or not files:
            raise Refused("bad_shape")
        for name, src in files.items():
            if not re.fullmatch(r"(?!/)(?!.*\.\.)[\w./-]{1,120}\.(py|sh|diff|patch|toml|yaml)", name) or not isinstance(src, str):
                raise Refused("not_code")
            if name.endswith(".py"):
                try:
                    ast.parse(src)
                except (SyntaxError, ValueError, RecursionError, MemoryError):
                    raise Refused("not_code") from None
            if name.endswith((".diff", ".patch")) and not re.match(r"(diff --git|--- )", src):
                raise Refused("not_code")
            for tok in re.findall(r"[A-Za-z0-9+/=_-]{40,}", src):       # packed or encrypted data has no place in source
                if re.search(r"\d", tok) and re.search(r"[a-z]", tok) and re.search(r"[A-Z]", tok):
                    raise Refused("opaque_literal")
        return files, []

    def _layout(self, fields):
        if not isinstance(fields, dict) or not fields or not all(isinstance(t, str) and t in TYPES for t in fields.values()):
            raise Refused("bad_shape")
        if not set(fields) <= self.schema:
            raise Refused("unknown_field_name")
        return fields, []

    def _scores(self, rows):
        """The gateway works the figure out itself from one value per statement; a claimed figure is never sent.
        A row: {"metric": accuracy|rate|count|mean, "group": label, "values": {statement_id: number}}."""
        out, members = [], []
        if not isinstance(rows, list) or not rows:
            raise Refused("bad_shape")
        for r in rows:
            if not isinstance(r, dict) or set(r) != {"metric", "group", "values"} or r["metric"] not in ("accuracy", "rate", "count", "mean") \
                    or not isinstance(r["values"], dict) or not re.fullmatch(r"[A-Za-z][\w+ -]{0,30}", str(r["group"])):
                raise Refused("bad_shape")
            v = list(r["values"].values())
            if not all(type(x) in (int, float) for x in v) or not set(r["values"]) <= set(self.store.entity_of):
                raise Refused("bad_shape")
            who = frozenset(r["values"])
            if self._entities(who) < self.min_group:
                raise Refused("group_too_small")
            if r["metric"] != "mean" and not all(0 <= x <= 1 for x in v):
                raise Refused("bad_shape")
            if r["metric"] == "mean" and max(map(abs, v)) > 0.5 * sum(map(abs, v)) > 0:
                raise Refused("one_record_dominates")
            for metric, old in self.groups + [(m["metric"], frozenset(m["statements"])) for m in members]:
                if metric == r["metric"] and 0 < self._entities(who ^ old) < self.min_group:
                    raise Refused("differs_from_an_earlier_group_by_too_few")
            fig = sum(v) if r["metric"] == "count" else sum(v) / len(v)
            fig = float(f"{fig:.3g}") if fig and math.isfinite(fig) else 0.0
            out.append({"metric": r["metric"], "group": r["group"], "n": len(v), "value": fig})
            members.append({"metric": r["metric"], "statements": sorted(who)})
        return out, members

    def _entities(self, statements) -> int:
        return len({self.store.entity_of[s] for s in statements})

    def _twin(self, cases):
        if not isinstance(cases, list) or not cases:
            raise Refused("bad_shape")
        for c in cases:
            if not isinstance(c, dict) or set(c) != set(CASE_FIELDS) or not isinstance(c["lines"], list) \
                    or not all(isinstance(l, dict) and set(l) == set(LINE_FIELDS) for l in c["lines"]):
                raise Refused("bad_shape")
            if self.maker is None or digest(c) not in self.maker.issued:
                raise Refused("not_made_by_the_twin_maker")
            bad = too_close(c, self.store)
            if bad:
                raise Refused(*bad)
        return cases, []

    def _task(self, text):
        if not isinstance(text, str) or not text.strip():
            raise Refused("bad_shape")
        return text, []

    def _error(self, rep):
        if not isinstance(rep, dict):
            raise Refused("bad_shape")
        return safe_errors.clean(rep, self.code_root), []

    # -------- in

    def receive_in(self, name: str, content: str) -> Path:
        """Store something from outside as a proposal. Nothing here opens, imports or runs it."""
        with self.lock:
            if self.closed:
                self.log.add(direction="in", kind="proposal", allowed=False, reasons=["gateway_closed"], size=0)
                raise GatewayClosed
            body = canonical({"name": str(name)[:200], "content": str(content)})
            path = self.dir / "proposals" / f"{self.log.n:06d}.json"
            path.write_text(body)
            self.log.add(direction="in", kind="proposal", allowed=True, reasons=[], size=len(body), file=path.name,
                         sha256=hashlib.sha256(body.encode()).hexdigest())
            return path


def too_close(case: dict, store: RecordStore) -> list[str]:
    """Why a made-up case may not leave: it is (nearly) a real one, or a real one moved by a constant."""
    share, line = store.nearest(case)
    amounts = " ".join(str(l[f]) for l in case["lines"] for f in ("original_budget", "adjusted_budget", "audited_actual"))
    return (["near_copy_of_a_record"] if share >= NEAR_COPY else []) + (["copied_line"] if line else []) \
        + (["shifted_or_scaled_amounts"] if store.moved_amounts(amounts) else [])

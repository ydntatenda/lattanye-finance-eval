"""The swarm's record: an append-only, hash-chained ledger, stored as JSON lines.

Every entry carries the hash of the entry before it and its own hash, so `verify()` detects any
edit, insertion, reordering or removal inside the record. Removing entries from the end cannot be
seen from the file alone: keep `head()` somewhere else (the coordinator does) and pass it back.

Entry kinds: contract (the evaluator being pinned), claim, withdraw, evaluation, finding, adopt,
budget, note (the coordinator's remark about an earlier entry, for example that a finding was
accepted under an older rule and awaits a re-score: the way to say so without rewriting anything).
A claim or a withdrawal is an agent's word. Every other kind is the evaluator's word and carries a
MAC made with the evaluator's key (<hub>/sealed/key), so whoever cannot read that key cannot
write one.

Several entries given to one `append` call are written with a single write under a file lock:
either all of them are in the ledger or none is."""
from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path

KINDS = ("contract", "claim", "evaluation", "finding", "adopt", "withdraw", "budget", "note")
SIGNED = tuple(k for k in KINDS if k not in ("claim", "withdraw"))
GENESIS = "0" * 64


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def _hash(entry: dict) -> str:
    return hashlib.sha256(_canon({k: v for k, v in entry.items() if k != "hash"})).hexdigest()


def _mac(key: bytes, entry: dict) -> str:
    return hmac.new(key, _canon({k: v for k, v in entry.items() if k not in ("hash", "mac")}), "sha256").hexdigest()


class Ledger:
    def __init__(self, hub: Path):
        self.file = Path(hub) / "ledger.jsonl"

    def _read(self) -> tuple[list[dict], int]:
        """The complete entries, and the size in bytes of the file up to the last complete line.
        Bytes after that are a write cut short by a crash: never an entry."""
        raw = self.file.read_bytes() if self.file.exists() else b""
        good = raw.rfind(b"\n") + 1
        return [json.loads(l) for l in raw[:good].splitlines()], good

    def entries(self) -> list[dict]:
        return self._read()[0]

    def head(self) -> dict:
        e = self.entries()
        return {"entries": len(e), "hash": e[-1]["hash"] if e else GENESIS}

    def append(self, *items: tuple[str, str, dict], key: bytes | None = None) -> list[dict]:
        """Append entries (kind, agent, body), all or none. Returns them as written."""
        self.file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.file, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            old, good = self._read()
            os.ftruncate(fd, good)                 # drop a write cut short by a crash; complete entries are never touched
            prev, out = old[-1]["hash"] if old else GENESIS, []
            for i, (kind, agent, body) in enumerate(items):
                if kind not in KINDS:
                    raise ValueError(f"unknown entry kind {kind!r}")
                e = {"n": len(old) + i, "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind, "agent": agent,
                     "body": body, "prev": prev}
                if kind in SIGNED:
                    if key is None:
                        raise PermissionError(f"only the evaluator writes {kind} entries")
                    e["mac"] = _mac(key, e)
                prev = e["hash"] = _hash(e)
                out.append(e)
            os.lseek(fd, good, os.SEEK_SET)
            os.write(fd, b"".join(_canon(e) + b"\n" for e in out))
            os.fsync(fd)
            return out
        finally:
            os.close(fd)

    def verify(self, key: bytes | None = None, head: str | None = None) -> list[str]:
        """Every problem found; an empty list means the record is intact. With the evaluator's key
        the MACs are checked as well. `head` is a hash kept elsewhere: the record must still hold it."""
        problems, prev = [], GENESIS
        try:
            entries, good = self._read()
        except ValueError as err:
            return [f"a line is not JSON: {err}"]
        if self.file.exists() and good != self.file.stat().st_size:
            problems.append("the last line is incomplete (a write was cut short); it is not an entry and the next append drops it")
        for i, e in enumerate(entries):
            if e.get("n") != i or e.get("prev") != prev or e.get("hash") != _hash(e) or e.get("kind") not in KINDS:
                problems.append(f"entry {i} was edited, moved or removed")
            if e.get("kind") in SIGNED and (("mac" not in e) or (key is not None and not hmac.compare_digest(e["mac"], _mac(key, e)))):
                problems.append(f"entry {i} ({e.get('kind')}) was not written by the evaluator")
            prev = e.get("hash")
        if head is not None and head != GENESIS and head not in {e.get("hash") for e in entries}:
            problems.append("the record no longer holds the head that was kept: entries were removed or the record was rebuilt")
        return problems

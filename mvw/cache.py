"""On-disk response cache: a generation call with the same model, adapter and prompt is never made
twice. With idempotent training and the step files in mvw/run.py this is what makes a run resume:
re-running the same command replays what is already on disk and calls the model only for the rest.

One JSON line per response in <dir>/responses.jsonl, appended and flushed as each batch of 64
returns, so a crash costs at most the batch in flight. A line cut off by a crash is ignored on
load. Failed calls (an "error" field) are never stored."""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path


def key(model_id: str, adapter, conv: list[dict]) -> str:
    return hashlib.sha256(json.dumps([model_id, adapter or "", conv], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class CachedBackend:
    """Wraps any backend. generate() answers from disk where it can; train() and has_adapter() pass
    through. Counts real calls and cache hits so a run can report what it spent."""

    def __init__(self, backend, cache_dir: Path, chunk: int = 64):
        self.b = backend
        self.backend, self.family, self.model_id = backend.backend, backend.family, backend.model_id
        self.dir = Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "responses.jsonl"
        self.chunk = chunk
        self.lock = threading.Lock()
        self.store: dict[str, dict] = {}
        self.calls = self.hits = 0
        if self.path.exists():
            for line in open(self.path, encoding="utf-8"):
                try:
                    r = json.loads(line)
                    self.store[r["k"]] = r["v"]
                except (json.JSONDecodeError, KeyError):
                    continue    # a line cut off by a crash
        self.f = open(self.path, "a", encoding="utf-8")

    def has_adapter(self, name: str) -> bool:
        return self.b.has_adapter(name)

    def train(self, examples, init_adapter, name, seed):
        return self.b.train(examples, init_adapter, name, seed)

    def generate(self, convs, adapter=None, meta=None):
        keys = [key(self.model_id, adapter, c) for c in convs]
        with self.lock:
            todo = [i for i, k in enumerate(keys) if k not in self.store]
            first = {}
            for i in todo:              # a prompt repeated inside one batch is sent once
                first.setdefault(keys[i], i)
            send = sorted(first.values())
            self.hits += len(convs) - len(send)
        for j in range(0, len(send), self.chunk):
            part = send[j:j + self.chunk]
            outs = self.b.generate([convs[i] for i in part], adapter, meta=[meta[i] for i in part] if meta else None)
            with self.lock:
                self.calls += len(part)
                for i, o in zip(part, outs):
                    if o.get("error"):
                        raise RuntimeError(f"generation failed: {o['error'][:300]}")
                    self.store[keys[i]] = o
                    self.f.write(json.dumps({"k": keys[i], "v": o}, ensure_ascii=False) + "\n")
                self.f.flush()
        with self.lock:
            return [dict(self.store[k]) for k in keys]

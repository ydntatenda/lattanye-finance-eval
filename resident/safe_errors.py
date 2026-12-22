"""Turning an exception or a log line raised inside into something safe to send out.

Rule: nothing from the running program is trusted, only what is already in the source file that raised
it. A word of the message survives only if that word is in the file; every number is removed. The
gateway applies `clean` again itself, so a caller that skips it gains nothing."""
from __future__ import annotations

import builtins
import contextlib
import logging
import re
import traceback
from pathlib import Path

REMOVED = "[removed]"


class SafeError(RuntimeError):
    """Raised in place of an inside exception. Carries a receipt number and nothing else."""


def _source(root: Path, name: str) -> str | None:
    path = (Path(root) / str(name)).resolve()
    ok = path.suffix == ".py" and path.is_file() and path.is_relative_to(Path(root).resolve())
    return path.read_text(errors="replace") if ok else None


def redact(message: str, vocabulary: set[str]) -> str:
    out = [w if w in vocabulary else REMOVED for w in re.findall(r"[^\W\d_]+|[\d_]+|[^\w\s]+", str(message)[:2000]) if re.search(r"\w", w)]
    return re.sub(rf"(?:{re.escape(REMOVED)}\s*)+", REMOVED + " ", " ".join(out)).strip()[:400]


def clean(report: dict, root: Path) -> dict:
    """The only shape an error or log line leaves in. Safe to apply twice."""
    src = _source(root, report.get("file", ""))
    vocab = set(re.findall(r"[^\W\d_]+", src or ""))
    typ, fn, line = str(report.get("type", "")), str(report.get("function", "")), report.get("line")
    named = lambda n: re.search(rf"\b(?:class|def)\s+{re.escape(n)}\b", src or "") is not None
    known = isinstance(getattr(builtins, typ, None), type) or typ in ("LogLine",) or named(typ)
    return {"type": typ if known else "Exception",
            "file": str(report["file"]) if src is not None else REMOVED,
            "function": fn if fn == "<module>" or named(fn) else REMOVED,
            "line": line if type(line) is int and src is not None and 0 < line <= src.count("\n") + 1 else 0,
            "message": redact(str(report.get("message", "")).replace(REMOVED, " 0 "), vocab)}


def report(exc: BaseException, root: Path) -> dict:
    """Type, the deepest frame that is our own code, and the redacted message. No locals, no source line, no cause."""
    root = Path(root).resolve()
    where = {"file": "", "function": "", "line": 0}
    for f in traceback.extract_tb(exc.__traceback__):
        p = Path(f.filename)
        if p.is_absolute() and p.is_relative_to(root):
            where = {"file": str(p.relative_to(root)), "function": f.name, "line": f.lineno}
    return clean({"type": type(exc).__name__, "message": str(exc), **where}, root)


def guarded(gateway, fn, *args, **kwargs):
    """Call inside code. If it raises, the redacted report goes through the gateway and a SafeError is raised instead.

    A plain call, not a `with` block: Python attaches the exception being handled to any new one raised in
    a `with` block's exit (`__context__`), and the original, with its message and local values, would leak."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        failed = report(e, gateway.code_root)
    try:
        note = f"inside error; see gateway log entry {gateway.send_out('error', failed).number}"
    except Exception as e:
        note = f"inside error; no report sent ({type(e).__name__})"
    raise SafeError(note)


class OutsideLogHandler(logging.Handler):
    """Sends log lines out through the gateway, redacted the same way. Never raises into the caller."""

    def __init__(self, gateway):
        super().__init__()
        self.gateway = gateway

    def emit(self, record):
        root, p = Path(self.gateway.code_root).resolve(), Path(record.pathname)
        name = str(p.relative_to(root)) if p.is_absolute() and p.is_relative_to(root) else ""
        with contextlib.suppress(Exception):
            self.gateway.send_out("error", clean({"type": "LogLine", "file": name, "function": record.funcName,
                                                  "line": record.lineno, "message": record.getMessage()}, root))

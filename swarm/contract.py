"""The contract of the method search (contracts/method_search.yaml): which paths an agent may
edit, which are protected, and a hash manifest of the evaluator's own checkout.

The manifest is {path: sha256} for every file of the trusted checkout that is not ignored. It is
pinned in the ledger when the hub is initialised. A candidate is compared against it file by file,
without running git inside the candidate, and only the candidate's methods/*.py ever leave it."""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import stat
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "contracts" / "method_search.yaml"


def load(path: Path = FILE) -> dict:
    return yaml.safe_load(Path(path).read_text())


def matches(path: str, patterns: list[str]) -> bool:
    """`dir/**` matches everything under dir; a pattern without a slash matches any path part;
    anything else is matched against the whole path."""
    for p in patterns:
        if p.endswith("/**"):
            if path.startswith(p[:-2]):
                return True
        elif "/" not in p:
            if any(fnmatch.fnmatch(part, p) for part in path.split("/")):
                return True
        elif fnmatch.fnmatch(path, p) or path.startswith(p + "/"):
            return True
    return False


def editable(path: str, c: dict) -> bool:
    return matches(path, c["editable"]) and not matches(path, c["protected"])


def scan(root: Path, c: dict) -> dict[str, str]:
    """{path: sha256} of every file under root that is not ignored. Links are never followed: a
    symbolic link is recorded by where it points, anything else that is not a regular file by its
    type, so neither can match a file's hash."""
    out = {}

    def walk(d: Path, rel: str):
        for e in sorted(os.scandir(d), key=lambda e: e.name):
            path = rel + e.name
            if matches(path, c["ignored"]):
                continue
            st = e.stat(follow_symlinks=False)
            if stat.S_ISDIR(st.st_mode):
                walk(Path(e.path), path + "/")
            elif stat.S_ISREG(st.st_mode):
                out[path] = hashlib.sha256(Path(e.path).read_bytes()).hexdigest()
            else:
                out[path] = "link:" + os.readlink(e.path) if stat.S_ISLNK(st.st_mode) else "special"
    walk(Path(root), "")
    return out


def regular(entry: str) -> bool:
    """Is this manifest entry a regular file's hash (and not a link or a device)?"""
    return not entry.startswith(("link:", "special"))


def digest(manifest: dict[str, str], c: dict) -> str:
    """One hash naming the evaluator: the contract and every protected file."""
    body = {"contract": c, "files": {p: h for p, h in sorted(manifest.items()) if matches(p, c["protected"])}}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def violations(candidate: Path, manifest: dict[str, str], c: dict) -> list[str]:
    """What a candidate changed outside the editable paths, against the pinned manifest. Empty if
    it kept the contract."""
    got, out = scan(candidate, c), []
    for path, want in manifest.items():
        if not editable(path, c) and got.get(path) != want:
            kind = "protected file" if matches(path, c["protected"]) else "file outside the editable paths"
            out.append(f"{kind} {'deleted' if path not in got else 'changed'}: {path}")
    out += [f"file added outside the editable paths: {p}" for p in got if p not in manifest and not editable(p, c)]
    out += [f"not a regular file: {p}" for p, h in got.items() if editable(p, c) and not regular(h)]
    return sorted(out)


def method_files(candidate: Path, c: dict) -> dict[str, bytes]:
    """The candidate's methods: every .py file under methods/, read without following links, within
    the size limits. This is all of a candidate that the evaluator ever uses."""
    out, lim = {}, c["evaluator"]
    for path, h in scan(Path(candidate) / "methods", {**c, "ignored": ["__pycache__", "*.pyc"]}).items():
        if path.endswith(".py"):
            if not regular(h):
                raise ValueError(f"methods/{path} is not a regular file")
            fd = os.open(Path(candidate) / "methods" / path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as f:
                out["methods/" + path] = f.read()
    if len(out) > lim["method_files"] or sum(map(len, out.values())) > lim["method_bytes"]:
        raise ValueError(f"methods/ holds more than {lim['method_files']} .py files or {lim['method_bytes']} bytes")
    return out


def tree_hash(files: dict[str, bytes]) -> str:
    """One hash for a set of method files: what an evaluation is an evaluation of."""
    h = hashlib.sha256()
    for path in sorted(files):
        h.update(f"{path}\0{hashlib.sha256(files[path]).hexdigest()}\n".encode())
    return h.hexdigest()

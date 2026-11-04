"""Shared helpers: config, paths, JSON I/O, hashing, answer parsing."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
from pathlib import Path
from typing import Any, Iterable

import yaml

ROOT = Path(__file__).resolve().parent.parent
# Tests point LFE_DATA_ROOT at a temporary folder so they never touch real datasets or results.
DATA_ROOT = Path(os.environ.get("LFE_DATA_ROOT", ROOT))
DATASETS = DATA_ROOT / "datasets"
RESULTS = DATA_ROOT / "results"
REVIEW = DATA_ROOT / "review"
RAW = DATA_ROOT / "raw"

# t3_budget replaced t3_procurement on 2026-11-04, before any model ran (eTenders data too thin)
TASK_TYPES = ["t1_uifw", "t2_audit", "t3_budget", "t4_payroll"]


class GateError(RuntimeError):
    """Raised when an automatic check fails. run_all.sh stops on it."""


def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        cfg = yaml.safe_load(f)
    # The GPU actually rented can be set at deploy time without editing config.yaml:
    # LFE_GPU_TYPE and LFE_GPU_USD_PER_HOUR override the defaults, so the report states what ran.
    if os.environ.get("LFE_GPU_TYPE"):
        cfg["models"]["gpu"]["type"] = os.environ["LFE_GPU_TYPE"]
    if os.environ.get("LFE_GPU_USD_PER_HOUR"):
        cfg["models"]["gpu"]["usd_per_hour"] = float(os.environ["LFE_GPU_USD_PER_HOUR"])
    return cfg


def unfilled(cfg: Any, prefix: str = "") -> list[str]:
    """Paths of every config value still set to FILL."""
    out = []
    if isinstance(cfg, dict):
        for k, v in cfg.items():
            out += unfilled(v, f"{prefix}{k}.")
    elif cfg == "FILL":
        out.append(prefix.rstrip("."))
    return out


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def read_jsonl(path: Path) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def stable_hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


SPLIT_SALT = os.environ.get("LFE_SPLIT_SALT") or (yaml.safe_load(open(ROOT / "config.yaml")).get("split_salt") or "lfe-split")


def entity_in_heldout(entity: str, fraction: float, salt: str | None = None) -> bool:
    """Deterministic entity-level split: the same entity always lands on the same side.
    The salt comes from config.yaml (split_salt); v1 used "lfe-split", v2 a new salt, so v2's
    test municipalities are a fresh draw."""
    h = int(stable_hash(f"{salt or SPLIT_SALT}:{entity}")[:8], 16)
    return (h % 10_000) / 10_000 < fraction


def rng(seed: int, *parts: Any) -> random.Random:
    return random.Random(stable_hash(":".join(map(str, (seed, *parts)))))


THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def parse_answer(text: str) -> dict | None:
    """Extract the first JSON object from a model reply. None if there is no valid JSON."""
    if text is None:
        return None
    text = THINK_RE.sub("", text).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        # strict=False accepts literal newlines inside strings, which long "work" fields often contain
        obj = json.loads(text, strict=False)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start : i + 1], strict=False)
                        return obj if isinstance(obj, dict) else None
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None

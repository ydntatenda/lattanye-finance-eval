"""Leakage check: no held-out entity in training, and no near-duplicate input text.

Boilerplate lines (instructions shared by many tasks of a type) are removed before comparing,
then inputs are compared by MinHash over 5-word shingles. Pairs above the threshold are
verified with exact Jaccard similarity. Writes results/leakage.json and fails on any hit.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

import numpy as np

from .common import DATASETS, RESULTS, read_jsonl, stable_hash

NUM_PERM, BANDS, THRESHOLD = 64, 16, 0.8
P = np.uint64((1 << 31) - 1)


def content(rows: list[dict]) -> dict[str, str]:
    by_type = defaultdict(list)
    for r in rows:
        by_type[r["task_type"]].append(r)
    out = {}
    for rs in by_type.values():
        freq = Counter(line for r in rs for line in set(r["messages"][-1]["content"].splitlines()))
        common = {line for line, n in freq.items() if n >= max(3, 0.3 * len(rs))}
        for r in rs:
            out[r["task_id"]] = "\n".join(l for l in r["messages"][-1]["content"].splitlines() if l not in common)
    return out


def shingles(text: str, k: int = 5) -> set[int]:
    w = text.lower().split()
    return {int(stable_hash(" ".join(w[i : i + k]))[:8], 16) for i in range(max(1, len(w) - k + 1))}


def minhash(sh: set[int], a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if not sh:
        return np.full(len(a), P, dtype=np.uint64)
    x = np.fromiter(sh, dtype=np.uint64)
    return ((np.outer(a, x) + b[:, None]) % P).min(axis=1)


def main() -> int:
    train = read_jsonl(DATASETS / "train.jsonl")
    held = read_jsonl(DATASETS / "heldout.jsonl")
    report = {"entity_overlap": [], "near_duplicates": []}

    tr_ent = {(r["task_type"], r["entity"]) for r in train}
    report["entity_overlap"] = sorted({f"{t}:{e}" for t, e in ((r["task_type"], r["entity"]) for r in held) if (t, e) in tr_ent})
    # municipalities are shared between t1 and t2, so check them across both
    muni_train = {r["entity"] for r in train if r["task_type"] in ("t1_uifw", "t2_audit", "t3_budget")}
    report["entity_overlap"] += sorted({f"municipality:{r['entity']}" for r in held
                                        if r["task_type"] in ("t1_uifw", "t2_audit", "t3_budget") and r["entity"] in muni_train})

    texts = content(train + held)
    rs = np.random.RandomState(0)
    a = rs.randint(1, 2**31 - 1, NUM_PERM).astype(np.uint64)
    b = rs.randint(0, 2**31 - 1, NUM_PERM).astype(np.uint64)
    sh = {tid: shingles(t) for tid, t in texts.items()}
    sig = {tid: minhash(s, a, b) for tid, s in sh.items()}
    rows_per = NUM_PERM // BANDS
    buckets = defaultdict(list)
    for r in train:
        s = sig[r["task_id"]]
        for band in range(BANDS):
            buckets[(band, tuple(s[band * rows_per : (band + 1) * rows_per]))].append(r["task_id"])
    for r in held:
        s, cands = sig[r["task_id"]], set()
        for band in range(BANDS):
            cands.update(buckets.get((band, tuple(s[band * rows_per : (band + 1) * rows_per])), []))
        for c in cands:
            x, y = sh[r["task_id"]], sh[c]
            j = len(x & y) / len(x | y) if x | y else 0.0
            if j >= THRESHOLD:
                report["near_duplicates"].append({"heldout": r["task_id"], "train": c, "jaccard": round(j, 3)})

    report["passed"] = not report["entity_overlap"] and not report["near_duplicates"]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "leakage.json").write_text(json.dumps(report, indent=1))
    print(f"leakage check: {'passed' if report['passed'] else 'STOPPED: FAILED'} "
          f"({len(report['entity_overlap'])} entity overlaps, {len(report['near_duplicates'])} near-duplicates)")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

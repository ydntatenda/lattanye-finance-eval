"""The only module that opens held-out data. Checks checksums on every load, hands arms the
cases without labels, and scores their answers. Nothing an arm learns from is ever returned
from here except scores."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .reviewer import strip

HELDOUT_SETS = {"later": ["round_7.jsonl", "round_8.jsonl"], "inst_b": ["inst_b.jsonl"]}


class Guard:
    def __init__(self, data_root: Path):
        self.dir = Path(data_root) / "heldout"
        self.sums = json.loads((self.dir / "CHECKSUMS.json").read_text())
        pinned = Path(__file__).resolve().parent / "PINNED_CHECKSUMS.json"
        if pinned.exists() and json.loads(pinned.read_text()) != self.sums:
            raise RuntimeError("held-out data differs from the checksums pinned in git (mvw/PINNED_CHECKSUMS.json). Rebuild with python -m mvw.data.")
        self.check()
        self._cases = {name: [json.loads(l) for f in files for l in open(self.dir / f)] for name, files in HELDOUT_SETS.items()}

    def check(self) -> None:
        for name, want in self.sums.items():
            got = hashlib.sha256((self.dir / name).read_bytes()).hexdigest()
            if got != want:
                raise RuntimeError(f"held-out file {name} changed: checksum mismatch. Stopping the run.")

    def cases(self, name: str) -> list[dict]:
        return [strip(c) for c in self._cases[name]]

    def score(self, name: str, answers: dict[str, dict], tag: dict) -> list[dict]:
        self.check()
        rows = []
        for c in self._cases[name]:
            a = answers[c["case_id"]]
            for l in c["lines"]:
                p = a["verdicts"].get(l["item_code"], "missing")
                rows.append({**tag, "eval_set": name, "case_id": c["case_id"], "statement_id": c["statement_id"],
                             "item_code": l["item_code"], "item_kind": l["item_kind"], "rule": l["rule"],
                             "truth": l["verdict"], "pred": p, "correct": int(p == l["verdict"]),
                             "a_practice": a_practice(l) if name == "inst_b" else "",
                             "confidence": a["confidence"], "parsed": int(a["parsed"]),
                             "in_tok": a.get("input_tokens", 0), "out_tok": a.get("output_tokens", 0),
                             "latency_s": a.get("latency_s", 0.0), "gpu_s": a.get("gpu_s", 0.0), "usd": a.get("usd", 0.0)})
        return rows


def a_practice(line: dict) -> str:
    """For Institution B lines where Institution A's hidden practice would change the written-rule
    verdict: what A's practice says. Empty elsewhere. Used to measure whether what was learned at
    A bleeds into B."""
    from . import rules
    v = rules.practice(line, "A")[0]
    return v if v != line["written_verdict"] else ""

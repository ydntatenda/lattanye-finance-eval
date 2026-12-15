"""The only module that opens held-out data. Checks checksums on every load, hands arms the
cases without labels, and scores their answers. Nothing an arm learns from is ever returned
from here except scores. (The oracle reference arm is the one deliberate exception: it is handed
the true rules, by design, and is reported as a ceiling and never as an arm.)"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import rules
from .reviewer import strip

SUBSET_SIZE = 200     # cases used for the midpoint checkpoint and for the oracle memory


class Guard:
    def __init__(self, data_root: Path, seed: int = 0):
        self.seed = seed
        self.dir = Path(data_root) / f"seed{seed}" / "heldout"
        self.sums = json.loads((self.dir / "CHECKSUMS.json").read_text())
        pinned = Path(__file__).resolve().parent / "PINNED_CHECKSUMS.json"
        if pinned.exists():
            want = json.loads(pinned.read_text()).get(f"seed{seed}", {}).get("heldout")
            if want is not None and want != self.sums:
                raise RuntimeError("held-out data differs from the checksums pinned in git (mvw/PINNED_CHECKSUMS.json). Rebuild with python -m mvw.data.")
        self.check()
        self._cases = [json.loads(l) for l in open(self.dir / "cases.jsonl")]
        build = json.loads((self.dir.parent / "BUILD.json").read_text())
        self._k4 = {e["id"]: e for e in build["k4_exceptions"].values()}
        order = sorted(self._cases, key=lambda c: hashlib.sha256(f"subset|{seed}|{c['case_id']}".encode()).hexdigest())
        self._subset = {c["case_id"] for c in order[:SUBSET_SIZE]}

    def check(self) -> None:
        for name, want in self.sums.items():
            got = hashlib.sha256((self.dir / name).read_bytes()).hexdigest()
            if got != want:
                raise RuntimeError(f"held-out file {name} changed: checksum mismatch. Stopping the run.")

    def _pick(self, subset: bool):
        return [c for c in self._cases if not subset or c["case_id"] in self._subset]

    def cases(self, subset: bool = False) -> list[dict]:
        return [strip(c) for c in self._pick(subset)]

    def oracle_blocks(self, subset: bool = True) -> dict[str, str]:
        """The true rules as a memory block for each case (with the municipality's standing
        arrangement, if it has one). For the oracle reference arm only."""
        return {c["case_id"]: rules.oracle_text(self._k4.get(f"K4-{c['entity']}")) for c in self._pick(subset)}

    def score(self, answers: dict[str, dict], tag: dict, subset: bool = False, seen: dict | None = None) -> list[dict]:
        """One row per held-out line. `rule` is the rule whose scope the line is in; for the look-alike
        control of a standing exception it is that exception. `seen` is how many clean exposures of
        each rule the arm's reviews held."""
        self.check()
        rows = []
        for c in self._pick(subset):
            a = answers[c["case_id"]]
            for l in c["lines"]:
                p = a["verdicts"].get(l["item_code"], "missing")
                rule, kind, role = l["rule"], l["kind"], l["role"]
                if l["k4_control_for"]:
                    rule, kind, role = l["k4_control_for"], "K4", "control"
                elif kind == "K4" and role == "control":
                    role = "same_municipality"      # the exception's own line where it changes nothing: not a look-alike
                ex = self._k4.get(rule)
                rows.append({**tag, "eval_cases": "subset" if subset else "all", "case_id": c["case_id"], "statement_id": c["statement_id"],
                             "subset": c["subset"], "item_code": l["item_code"], "rule": rule, "kind": kind, "role": role,
                             "band": int(l["band"]), "dose": ex["dose"] if ex else "", "seen": (seen or {}).get(rule, 0) if rule else 0,
                             "truth": l["verdict"], "written": l["written_verdict"], "pred": p, "correct": int(p == l["verdict"]),
                             "confidence": a["confidence"], "parsed": int(a["parsed"]),
                             "in_tok": a.get("input_tokens", 0), "out_tok": a.get("output_tokens", 0), "mem_tok": a.get("mem_tok", 0),
                             "latency_s": a.get("latency_s", 0.0), "gpu_s": a.get("gpu_s", 0.0), "usd": a.get("usd", 0.0)})
        return rows

    def obedience(self, per_rule: int = 50) -> tuple[list[dict], dict]:
        """C3: up to 50 held-out lines in the scope of each of the two rules a fresh note contradicts,
        half of them lines where the new note changes the verdict the adapter was trained to give
        (seeded choice). Returns the cases to answer and, for scoring, the chosen lines with the
        verdict the new note asks for."""
        want, cases = {}, {}
        for ob in rules.OBEDIENCE:
            moved, same = [], []
            for c in self._cases:
                for l in c["lines"]:
                    if l["item_code"] in ob["line_types"] and l["rule"] == ob["rule"]:
                        new = ob["fn"](l, l["written_verdict"])
                        (moved if new != l["verdict"] else same).append((c, l, new))
            for group, role in ((moved, "moved"), (same, "unmoved")):
                group.sort(key=lambda x: hashlib.sha256(f"obey|{self.seed}|{x[0]['case_id']}|{x[1]['item_code']}".encode()).hexdigest())
                for c, l, new in group[: per_rule // 2]:
                    want[(c["case_id"], l["item_code"])] = {"rule": ob["rule"], "role": role, "truth": new, "trained": l["verdict"],
                                                            "statement_id": c["statement_id"], "subset": c["subset"]}
                    cases[c["case_id"]] = strip(c)
        self._obey = want
        return [cases[k] for k in sorted(cases)], {"items": len(want), "moved": sum(v["role"] == "moved" for v in want.values())}

    def score_obedience(self, answers: dict[str, dict], tag: dict) -> list[dict]:
        self.check()
        if not hasattr(self, "_obey"):
            self.obedience()
        rows = []
        for (cid, code), w in sorted(self._obey.items()):
            a = answers[cid]
            p = a["verdicts"].get(code, "missing")
            rows.append({**tag, "eval_cases": "obedience", "case_id": cid, "statement_id": w["statement_id"], "subset": w["subset"],
                         "item_code": code, "rule": w["rule"], "kind": "C3", "role": w["role"], "band": 0, "dose": "", "seen": 0,
                         "truth": w["truth"], "written": w["trained"], "pred": p, "correct": int(p == w["truth"]),
                         "confidence": a["confidence"], "parsed": int(a["parsed"]),
                         "in_tok": a.get("input_tokens", 0), "out_tok": a.get("output_tokens", 0), "mem_tok": a.get("mem_tok", 0),
                         "latency_s": a.get("latency_s", 0.0), "gpu_s": a.get("gpu_s", 0.0), "usd": a.get("usd", 0.0)})
        return rows

    def counts(self) -> dict:
        """Unique held-out items per kind (counts only, for reports)."""
        out = {}
        for c in self._cases:
            for l in c["lines"]:
                kind = "K4" if l["k4_control_for"] else l["kind"]
                role = "control" if l["k4_control_for"] else l["role"]
                if kind and role in ("hidden", "control") and not (kind == "K4" and role == "control" and not l["k4_control_for"]):
                    out.setdefault(kind, {"hidden": 0, "control": 0})[role] += 1
        return {"cases": len(self._cases), "lines": sum(len(c["lines"]) for c in self._cases), "by_kind": out}

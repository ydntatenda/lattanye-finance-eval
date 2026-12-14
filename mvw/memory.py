"""Readable memory (arms B, D and E). Two markdown files per memory: notes.md (one note per
reviewer correction) and rules.md (rules the owned model distils from the notes). Each round:
add the round's corrections, distil rules for line types with enough notes, keep a rule only if
it improves accuracy on earlier reviewed cases, expire rules and notes that hurt, and merge notes
a kept rule covers. A snapshot of both files is written every round so an auditor can read
exactly what the model was told and when.

Memory only ever sees reviewed stream cases (rounds 1 to 6). It never sees held-out data."""
from __future__ import annotations

import json
import re
from pathlib import Path

ALLOWED_ROUNDS = {1, 2, 3, 4, 5, 6}
MIN_NOTES = 3
MAX_GROUPS = 12
VAL_CASES = 40
NOTES_PER_CODE = 3
MAX_NOTES = 8


def _assert_stream(review):
    r = review["round"]
    if r not in ALLOWED_ROUNDS or not review["case_id"].startswith(f"A-r{r}-"):
        raise RuntimeError(f"memory received a non-stream case: {review['case_id']}")


def note_text(n: dict) -> str:
    pct = "n/a" if n["pct"] is None else f"{n['pct']:+.1f}%"
    orig = " no original budget;" if n["orig_blank"] else ""
    reason = f' Reviewer said: "{n["reason"]}"' if n["reason"] else ""
    return (f"- {n['item_label']} ({n['item_code']}, {n['line_type']}):{orig} variance R{n['variance']:,.0f} ({pct} of adjusted). "
            f"We said {n['model_verdict']}; the reviewer said {n['reviewer_verdict']}.{reason}")


class Memory:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.mkdir(parents=True, exist_ok=True)
        self.notes: list[dict] = []
        self.rules: list[dict] = []
        self.log: list[dict] = []

    # ---------- writing ----------
    def add_reviews(self, reviews: list[dict]) -> None:
        for rv in reviews:
            _assert_stream(rv)
            feats = {l["item_code"]: l for l in rv["case"]["lines"]}
            for l in rv["lines"]:
                if l["reviewer_verdict"] == l["model_verdict"]:
                    continue  # only corrections become notes
                f = feats[l["item_code"]]
                self.notes.append({"id": f"n{len(self.notes)}", "round": rv["round"], "case_id": rv["case_id"],
                                   "item_code": f["item_code"], "item_label": f["item_label"], "line_type": f["line_type"],
                                   "variance": f["variance"] or 0.0, "pct": f["variance_pct_of_adjusted"],
                                   "orig_blank": f["original_budget"] in (None, 0.0),
                                   "model_verdict": l["model_verdict"], "reviewer_verdict": l["reviewer_verdict"],
                                   "reason": l["reason"], "status": "active"})

    def active_notes(self, code=None):
        return [n for n in self.notes if n["status"] == "active" and (code is None or n["item_code"] == code)]

    def active_rules(self, code=None):
        return [r for r in self.rules if r["status"] == "active" and (code is None or r["item_code"] == code)]

    # ---------- reading ----------
    def block(self, case: dict, exclude_rule: str | None = None, exclude_code_notes: str | None = None,
              extra_rule: dict | None = None) -> str:
        codes = [l["item_code"] for l in case["lines"]]
        rls = [r for r in self.active_rules() if r["item_code"] in codes and r["id"] != exclude_rule]
        if extra_rule and extra_rule["item_code"] in codes:
            rls = [r for r in rls if r["item_code"] != extra_rule["item_code"]] + [extra_rule]
        ruled = {r["item_code"] for r in rls}
        notes = []
        for l in case["lines"]:
            c = l["item_code"]
            if c in ruled or c == exclude_code_notes:
                continue
            cand = self.active_notes(c)
            p = l["variance_pct_of_adjusted"] or 0.0
            cand.sort(key=lambda n: (abs((n["pct"] or 0.0) - p), -n["round"]))
            notes += cand[:NOTES_PER_CODE]
        notes = notes[:MAX_NOTES]
        parts = []
        if rls:
            parts.append("Rules:\n" + "\n".join(f"- {r['text']}" for r in rls))
        if notes:
            parts.append("Past corrections:\n" + "\n".join(note_text(n) for n in notes))
        return "\n\n".join(parts)

    def size_tokens(self) -> int:
        txt = "\n".join(r["text"] for r in self.active_rules()) + "\n".join(note_text(n) for n in self.active_notes())
        return len(txt) // 4

    # ---------- distilling and validating ----------
    def distil_prompts(self) -> list[tuple[str, list[dict]]]:
        groups = {}
        for n in self.active_notes():
            groups.setdefault(n["item_code"], []).append(n)
        ranked = sorted((g for g in groups.values() if len(g) >= MIN_NOTES), key=len, reverse=True)[:MAX_GROUPS]
        out = []
        for g in ranked:
            label, code = g[0]["item_label"], g[0]["item_code"]
            body = "\n".join(note_text(n) for n in g[-30:])
            msg = (f"These are a municipal reviewer's corrections to our answers on '{label}' ({code}) lines.\n\n{body}\n\n"
                   f"Write the one rule the reviewer is applying to {label} ({code}) lines, as one sentence starting "
                   f"'For {label} ({code}) lines:'. Say exactly when to escalate and when to clear, with any threshold "
                   f"the corrections show. If the corrections show no consistent pattern, reply NONE.")
            out.append((code, [{"role": "system", "content": "You write short, exact rules."}, {"role": "user", "content": msg}]))
        return out

    def propose(self, gen, round_no: int) -> list[dict]:
        items = self.distil_prompts()
        if not items:
            return []
        outs = gen([m for _, m in items], meta=[{"kind": "distil", "notes": self.active_notes(c)} for c, _ in items])
        cands = []
        for (code, _), o in zip(items, outs):
            t = (o["text"] or "").strip()
            m = re.search(r"For .*?\(" + code + r"\) lines:.*", t, re.S)
            if not m or "NONE" in t[:10]:
                continue
            text = " ".join(m.group(0).split())[:400]
            cands.append({"id": f"r{round_no}-{code}", "item_code": code, "text": text, "round": round_no, "status": "candidate"})
        return cands

    def validate(self, answer_fn, val_reviews: list[dict], round_no: int, cands: list[dict]) -> None:
        """Keep a candidate only if it beats the current memory on earlier reviewed cases that
        contain its line type; expire an existing rule, or a line type's notes, if removing it
        does not hurt. Labels are the reviewer's verdicts (including its mistakes)."""
        for rv in val_reviews:
            _assert_stream(rv)
        jobs, keys = [], []

        def cases_with(code):
            return [rv for rv in val_reviews if any(l["item_code"] == code for l in rv["lines"])][-VAL_CASES:]

        for c in cands:
            vs = cases_with(c["item_code"])
            if vs:
                jobs.append(("cand", c, vs))
        for r in self.active_rules():
            vs = cases_with(r["item_code"])
            if vs:
                jobs.append(("rule", r, vs))
        ruled = {r["item_code"] for r in self.active_rules()} | {c["item_code"] for c in cands}
        for code in {n["item_code"] for n in self.active_notes()} - ruled:
            vs = cases_with(code)
            if vs:
                jobs.append(("notes", {"item_code": code}, vs))
        # one batched call: for each job, the case with and without the item
        prompts_with, prompts_without = [], []
        for kind, obj, vs in jobs:
            for rv in vs:
                case = rv["case"]
                if kind == "cand":
                    prompts_with.append((case, self.block(case, extra_rule=obj)))
                    prompts_without.append((case, self.block(case)))
                elif kind == "rule":
                    prompts_with.append((case, self.block(case)))
                    prompts_without.append((case, self.block(case, exclude_rule=obj["id"])))
                else:
                    prompts_with.append((case, self.block(case)))
                    prompts_without.append((case, self.block(case, exclude_code_notes=obj["item_code"])))
        if not jobs:
            return
        res_w = answer_fn(prompts_with)
        res_wo = answer_fn(prompts_without)
        i = 0
        for kind, obj, vs in jobs:
            code = obj["item_code"]
            gain = 0
            for rv in vs:
                truth = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}
                gain += int(res_w[i]["verdicts"].get(code) == truth[code]) - int(res_wo[i]["verdicts"].get(code) == truth[code])
                i += 1
            g = gain / len(vs)
            if kind == "cand":
                if g > 0:
                    for r in self.active_rules(code):
                        r["status"] = f"merged into {obj['id']}"
                    obj["status"], obj["val_gain"] = "active", g
                    self.rules.append(obj)
                    for n in self.active_notes(code):
                        n["status"] = f"covered by {obj['id']}"
                else:
                    obj["status"], obj["val_gain"] = "rejected", g
                    self.rules.append(obj)
            elif kind == "rule" and g < 0:
                obj["status"] = f"expired round {round_no}"
                for n in self.notes:
                    if n["status"] == f"covered by {obj['id']}":
                        n["status"] = "active"
            elif kind == "notes" and g < 0:
                for n in self.active_notes(code):
                    n["status"] = f"expired round {round_no}"
            self.log.append({"round": round_no, "kind": kind, "item_code": code, "id": obj.get("id"), "gain": g, "n": len(vs)})

    def retire(self, rule_id: str, why: str) -> None:
        for r in self.rules:
            if r["id"] == rule_id:
                r["status"] = why
        for n in self.notes:
            if n["status"] == f"covered by {rule_id}":
                n["status"] = why

    # ---------- files ----------
    def save(self, round_no: int) -> None:
        snap = self.path / f"round_{round_no}"
        snap.mkdir(parents=True, exist_ok=True)
        rules_md = "# Rules\n\n" + "\n".join(f"- [{r['status']}] {r['text']} (added round {r['round']}, validation gain {r.get('val_gain', 0):+.2f})" for r in self.rules)
        notes_md = "# Notes\n\n" + "\n".join(f"[{n['status']}] round {n['round']} {note_text(n)}" for n in self.notes)
        for d in (snap, self.path):
            (d / "rules.md").write_text(rules_md + "\n", encoding="utf-8")
            (d / "notes.md").write_text(notes_md + "\n", encoding="utf-8")
        (snap / "state.json").write_text(json.dumps({"notes": self.notes, "rules": self.rules, "log": self.log}))

    @classmethod
    def load(cls, path: Path, round_no: int) -> "Memory":
        m = cls(path)
        st = json.loads((Path(path) / f"round_{round_no}" / "state.json").read_text())
        m.notes, m.rules, m.log = st["notes"], st["rules"], st["log"]
        return m

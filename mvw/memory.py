"""Readable memory (arm B, arm D-prime and the frontier arms). Version 2.1 (mvw/PLAN_V2.md).

  notes       one per reviewed case, holding the whole case as the arm saw it (municipality name
              and type, every line with all calculator columns) and the reviewer's verdict and
              reason for every line. Memory therefore holds every line verdict the adapter
              trains on. A note says what the reviewer's verdict was, never what we answered.
  retrieval   every line of the case being answered gets its own best-matching past line first
              (same line type; then the same municipality; then the nearest variance %); then
              the rules in scope; then second-best past lines while there is room.
  rules       carry a scope: all lines, a line type, a set of line types, a municipality or a
              municipality type. A model distils candidate rules from the notes of the early
              rounds; a candidate is kept only if it improves the answers on at least 2 cases
              (net) of later reviewed rounds that were not used to write it.
  cap         the memory block of one prompt never exceeds 2,000 tokens (characters / 4).

rules.md and notes.md are written at every checkpoint so an auditor can read exactly what the
model was told. Memory only ever sees reviewed stream cases. It never sees held-out data."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import rules as written_rules

ALLOWED_ROUNDS = {1, 2, 3, 4, 5, 6}
MIN_DEVIATIONS = 3       # reviewer verdicts that depart from the written rules on a line type before a rule is distilled
MIN_MUNI_DEVIATIONS = 2  # the same, on one line type of one municipality
MAX_TYPE_PROMPTS = 8
MAX_MUNI_PROMPTS = 4
MIN_GAIN_CASES = 2       # a candidate rule must improve at least this many later cases, net
SLOTS_PER_LINE = 2
TOKEN_CAP = 2000         # hard cap on the memory block of one prompt
CHARS_PER_TOKEN = 4
H_RULES = "What the reviewers do (rules distilled from earlier reviews):"
H_LINES = "Earlier reviewed lines most like the lines of this case:"
DISTIL_SYSTEM = "You write short, exact rules."
FORMAT = ("Reply in exactly this form, or with the single word NONE if the verdicts show no consistent pattern:\n"
          "SCOPE: <the 4-digit line types the rule covers, separated by commas, or all>; MUNICIPALITY: <a municipality's name, or any>; "
          "TYPE: <metro, local, district or any>\nRULE: <one sentence saying exactly when to escalate and when to clear, with any "
          "threshold or condition the verdicts show>")


def tokens(text: str) -> int:
    """Token count used everywhere for memory: characters / 4, rounded up."""
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def _assert_stream(review):
    r = review["round"]
    if r not in ALLOWED_ROUNDS or not review["case_id"].startswith(f"A-r{r}-"):
        raise RuntimeError(f"memory received a non-stream case: {review['case_id']}")


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:+.1f}%"


def _money(x) -> str:
    return "blank" if x is None else f"R{x:,.0f}"


def line_text(note: dict, l: dict) -> str:
    """One past line as the prompt shows it: its municipality, all its calculator columns, the
    reviewer's verdict and reason, and the other lines of its statement in short."""
    others = ", ".join(f"{o['item_code']} {_pct(o['variance_pct_of_adjusted'])}" for o in note["lines"] if o["item_code"] != l["item_code"])
    reason = f' Reason: "{l["reason"]}"' if l["reason"] else ""
    return (f"- {note['municipality']} ({note['municipality_type']}), year {note['financial_year_end']} | {l['item_label']} "
            f"({l['item_code']}, {l['line_type']}): original {_money(l['original_budget'])}, adjusted {_money(l['adjusted_budget'])}, "
            f"actual {_money(l['audited_actual'])}, variance {_money(l['variance'])} ({_pct(l['variance_pct_of_adjusted'])} of adjusted), "
            f"adjustment {_pct(l['adjustment_pct_of_original'])} of original. The reviewer's verdict was {l['reviewer_verdict']}.{reason} "
            f"Same statement: {others}.")


def scope_text(r: dict) -> str:
    parts = []
    if r["line_types"]:
        parts.append("line types " + ", ".join(r["line_types"]))
    if r["municipality"]:
        parts.append(r["municipality"])
    if r["municipality_type"]:
        parts.append(f"{r['municipality_type']} municipalities")
    return "; ".join(parts) or "all lines"


def in_scope(r: dict, case: dict) -> bool:
    return ((not r["line_types"] or any(l["item_code"] in r["line_types"] for l in case["lines"]))
            and (not r["municipality"] or r["municipality"] == case["municipality"])
            and (not r["municipality_type"] or r["municipality_type"] == case["municipality_type"]))


def parse_rule(text: str, rid: str, round_no: int) -> dict | None:
    """A distiller's reply as a scoped rule, or None (NONE, or a reply that is not in the form)."""
    t = (text or "").strip()
    m = re.search(r"SCOPE:\s*(.*?);\s*MUNICIPALITY:\s*(.*?);\s*TYPE:\s*(\w+)\s*\n\s*RULE:\s*(.+)", t, re.S)
    if not m or t[:10].upper().startswith("NONE"):
        return None
    codes = re.findall(r"\b\d{4}\b", m.group(1))
    muni = m.group(2).strip().strip(".")
    mtype = m.group(3).strip().lower()
    return {"id": rid, "line_types": sorted(set(codes)), "municipality": "" if muni.lower() in ("any", "") else muni,
            "municipality_type": mtype if mtype in ("metro", "local", "district") else "",
            "text": " ".join(m.group(4).split())[:400], "round": round_no, "status": "candidate"}


class Memory:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.notes: list[dict] = []     # one per reviewed case
        self.rules: list[dict] = []
        self.log: list[dict] = []
        self._by_code: dict[str, list[tuple[dict, dict]]] = {}

    # ---------- writing ----------
    def add_reviews(self, reviews: list[dict]) -> "Memory":
        for rv in reviews:
            _assert_stream(rv)
            case = rv["case"]
            got = {l["item_code"]: l for l in rv["lines"]}
            note = {"case_id": rv["case_id"], "round": rv["round"], "municipality": case["municipality"],
                    "municipality_type": case["municipality_type"], "financial_year_end": case["financial_year_end"],
                    "lines": [{**l, "reviewer_verdict": got[l["item_code"]]["reviewer_verdict"], "reason": got[l["item_code"]].get("reason", "")}
                              for l in case["lines"]]}
            self.notes.append(note)
            for l in note["lines"]:
                self._by_code.setdefault(l["item_code"], []).append((note, l))
        return self

    def received(self) -> set[tuple[str, str, str]]:
        """Every line verdict this memory has been given: (case, line, reviewer's verdict)."""
        return {(n["case_id"], l["item_code"], l["reviewer_verdict"]) for n in self.notes for l in n["lines"]}

    def active_rules(self) -> list[dict]:
        return [r for r in self.rules if r["status"] == "active"]

    # ---------- reading ----------
    def matches(self, case: dict, line: dict, rounds=None, exclude_case=None) -> list[tuple[dict, dict]]:
        """Past lines of the same line type, best match first: the same municipality, then the nearest
        variance %, then the most recent."""
        p = line["variance_pct_of_adjusted"] or 0.0
        cand = [(n, l) for n, l in self._by_code.get(line["item_code"], [])
                if n["case_id"] != exclude_case and (rounds is None or n["round"] in rounds)]
        cand.sort(key=lambda nl: (nl[0]["municipality"] != case["municipality"], abs((nl[1]["variance_pct_of_adjusted"] or 0.0) - p),
                                  -nl[0]["round"], nl[0]["case_id"]))
        return cand[:SLOTS_PER_LINE]

    def build_block(self, case: dict, rules: list[dict] | None = None, rounds=None, exclude_case: str | None = None) -> tuple[str, dict]:
        """The memory block for one case, never over 2,000 tokens, and what it holds. Priority under
        the cap: every line's best-matching past line; the rules in scope; second-best past lines.
        `rules` replaces the active rules (validation); `rounds` limits the notes to some rounds;
        `exclude_case` leaves one case's own note out (a training prompt must not hold its own answer)."""
        rls = [r for r in (self.active_rules() if rules is None else rules) if in_scope(r, case)]
        per_line = [self.matches(case, l, rounds, exclude_case) for l in case["lines"]]
        budget = TOKEN_CAP * CHARS_PER_TOKEN
        size, seen = 0, set()
        kept_lines, kept_rules, dropped = [], [], 0

        def take(text, bucket, head):
            nonlocal size, dropped
            cost = len(text) + 1 + (len(head) + 2 if not bucket else 0)
            if size + cost > budget:
                dropped += 1
                return
            bucket.append(text); size += cost
        for rank in range(SLOTS_PER_LINE):
            for m in per_line:
                if rank < len(m) and (m[rank][0]["case_id"], m[rank][1]["item_code"]) not in seen:
                    seen.add((m[rank][0]["case_id"], m[rank][1]["item_code"]))
                    take(line_text(*m[rank]), kept_lines, H_LINES)
            if rank == 0:
                for r in rls:
                    take(f"- [{scope_text(r)}] {r['text']}", kept_rules, H_RULES)
        parts = ([H_RULES + "\n" + "\n".join(kept_rules)] if kept_rules else []) + ([H_LINES + "\n" + "\n".join(kept_lines)] if kept_lines else [])
        text = "\n\n".join(parts)
        assert tokens(text) <= TOKEN_CAP
        first = sum(1 for m in per_line if m)
        return text, {"tokens": tokens(text), "rules": len(kept_rules), "lines": len(kept_lines), "dropped": dropped,
                      "lines_with_a_match": first, "lines_in_case": len(case["lines"])}

    def block(self, case: dict, **kw) -> str:
        return self.build_block(case, **kw)[0]

    def size_tokens(self) -> int:
        """Size of everything the memory holds (one prompt gets at most the cap)."""
        return tokens("\n".join(r["text"] for r in self.active_rules()) + "\n".join(line_text(n, l) for n in self.notes for l in n["lines"]))

    # ---------- descriptive checks (mvw/PLAN_V2.md, C1 and C2) ----------
    def neutral_block(self, case: dict, chars: int, seed: int) -> str:
        """C1: notes of about the same length as the real block, drawn (seeded) from reviewed lines of
        line types the case does not have and of other municipalities, and no rules. What is left
        of memory's gain with these is the gain from having extra text, not from what the notes say."""
        import hashlib
        codes = {l["item_code"] for l in case["lines"]}
        cand = [(n, l) for n in self.notes if n["municipality"] != case["municipality"] for l in n["lines"] if l["item_code"] not in codes]
        cand.sort(key=lambda nl: hashlib.sha256(f"neutral|{seed}|{case['case_id']}|{nl[0]['case_id']}|{nl[1]['item_code']}".encode()).hexdigest())
        out, size = [], len(H_LINES) + 1
        for n, l in cand:
            t = line_text(n, l)
            if size + len(t) + 1 > min(chars, TOKEN_CAP * CHARS_PER_TOKEN):
                break
            out.append(t); size += len(t) + 1
        return H_LINES + "\n" + "\n".join(out) if out else ""

    def history_block(self, max_tokens: int = 40_000) -> str:
        """C2: no rules and no retrieval. The most recent reviewed cases in full, newest first, up
        to max_tokens (characters / 4). This reference is deliberately not held to the 2,000-token cap."""
        parts, size = [], 0
        for n in sorted(self.notes, key=lambda n: (-n["round"], n["case_id"]), reverse=False):
            rows = [f"Reviewed case: {n['municipality']} ({n['municipality_type']}), year {n['financial_year_end']}. Columns: item_code|item_label|line_type|"
                    f"original_budget|adjusted_budget|audited_actual|variance|variance_pct_of_adjusted|adjustment_pct_of_original|reviewer's verdict|reason"]
            for l in n["lines"]:
                rows.append("|".join([l["item_code"], l["item_label"], l["line_type"], _money(l["original_budget"]), _money(l["adjusted_budget"]),
                                      _money(l["audited_actual"]), _money(l["variance"]), _pct(l["variance_pct_of_adjusted"]),
                                      _pct(l["adjustment_pct_of_original"]), l["reviewer_verdict"], l["reason"]]))
            t = "\n".join(rows)
            if size + len(t) + 2 > max_tokens * CHARS_PER_TOKEN:
                break
            parts.append(t); size += len(t) + 2
        return "\n\n".join(parts)

    # ---------- distilling ----------
    def distil_prompts(self, rounds: set[int], max_types: int = MAX_TYPE_PROMPTS, max_munis: int = MAX_MUNI_PROMPTS) -> list[dict]:
        """One prompt for each line type where the reviewer most often departed from the written
        rules, and one for each municipality with repeated departures on one line type. Only the
        notes of `rounds` are shown: the later rounds are kept back to check the rules on."""
        dev: dict[str, list] = {}
        same: dict[str, list] = {}
        muni: dict[tuple[str, str], list] = {}
        for n in self.notes:
            if n["round"] not in rounds:
                continue
            for l in n["lines"]:
                if l["reviewer_verdict"] != written_rules.written(l)[0]:
                    dev.setdefault(l["item_code"], []).append((n, l))
                    muni.setdefault((n["municipality"], l["item_code"]), []).append((n, l))
                else:
                    same.setdefault(l["item_code"], []).append((n, l))
        out = []
        for code, g in sorted((kv for kv in dev.items() if len(kv[1]) >= MIN_DEVIATIONS), key=lambda kv: (-len(kv[1]), kv[0]))[:max_types]:
            label = g[0][1]["item_label"]
            body = ("Verdicts that depart from the written rules:\n" + "\n".join(line_text(n, l) for n, l in g[-16:]) +
                    "\n\nVerdicts that follow the written rules:\n" + "\n".join(line_text(n, l) for n, l in same.get(code, [])[-8:]))
            msg = (f"These are a municipal reviewer's verdicts on '{label}' ({code}) lines. The written rules are:\n\n"
                   f"{written_rules.WRITTEN_RULES_TEXT}\n{body}\n\nWrite the one rule the reviewer is applying on top of the written rules. "
                   f"It may depend on the municipality type, on the adjustment, or on another line of the same statement, and it may cover "
                   f"more line types than this one. Some verdicts may be mistakes.\n{FORMAT}")
            out.append({"key": f"type-{code}", "label": label, "kind": "type", "code": code, "deviations": [l for _, l in g],
                        "messages": [{"role": "system", "content": DISTIL_SYSTEM}, {"role": "user", "content": msg}]})
        ranked = sorted((kv for kv in muni.items() if len(kv[1]) >= MIN_MUNI_DEVIATIONS), key=lambda kv: (-len(kv[1]), kv[0]))[:max_munis]
        for (name, code), g in ranked:
            label = g[0][1]["item_label"]
            msg = (f"These are a municipal reviewer's verdicts on '{label}' ({code}) lines of {name} that depart from the written rules:\n\n"
                   + "\n".join(line_text(n, l) for n, l in g[-8:]) +
                   f"\n\nIf the reviewer treats this line differently for {name}, write that as one rule.\n{FORMAT}")
            out.append({"key": f"muni-{code}-{name}", "label": label, "kind": "muni", "code": code, "municipality": name,
                        "deviations": [l for _, l in g],
                        "messages": [{"role": "system", "content": DISTIL_SYSTEM}, {"role": "user", "content": msg}]})
        return out

    def propose(self, gen, rounds: set[int], round_no: int, **kw) -> list[dict]:
        items = self.distil_prompts(rounds, **kw)
        if not items:
            return []
        outs = gen([it["messages"] for it in items],
                   meta=[{"kind": "distil", "about": it["kind"], **{k: it[k] for k in ("key", "label", "code", "deviations")},
                          "municipality": it.get("municipality", "")} for it in items])
        cands = []
        for i, (it, o) in enumerate(zip(items, outs)):
            r = parse_rule(o.get("text", ""), f"c{round_no}-{i:02d}", round_no)
            if r:
                cands.append(r)
        return cands

    # ---------- validating ----------
    def validate(self, answer_fn, val_reviews: list[dict], cands: list[dict], note_rounds: set[int], min_gain: int = MIN_GAIN_CASES) -> dict:
        """Out-of-sample check. Each candidate is tried on the later reviewed cases in its scope,
        which were not used to write it and whose notes are not in the prompt: the same prompt with
        and without the rule. It is kept only if it improves at least `min_gain` cases, net (a case
        improves when more of its lines match the reviewer's verdicts). Identical prompts are sent once."""
        for rv in val_reviews:
            _assert_stream(rv)
        index, pairs = {}, []

        def ask(case, text):
            k = (case["case_id"], text)
            if k not in index:
                index[k] = len(pairs); pairs.append((case, text))
            return index[k]
        plan = []
        for c in cands:
            for rv in val_reviews:
                if in_scope(c, rv["case"]):
                    plan.append((c["id"], rv, ask(rv["case"], self.block(rv["case"], rules=[c], rounds=note_rounds)),
                                 ask(rv["case"], self.block(rv["case"], rules=[], rounds=note_rounds))))
        res = answer_fn(pairs) if pairs else []
        gain = {c["id"]: [0, 0, 0] for c in cands}      # improved, worsened, cases tried
        for cid, rv, iw, io in plan:
            truth = {l["item_code"]: l["reviewer_verdict"] for l in rv["lines"]}
            w = sum(res[iw]["verdicts"].get(k) == v for k, v in truth.items())
            o = sum(res[io]["verdicts"].get(k) == v for k, v in truth.items())
            gain[cid][0] += w > o; gain[cid][1] += w < o; gain[cid][2] += 1
        for c in cands:
            up, down, n = gain[c["id"]]
            c["val_improved"], c["val_worsened"], c["val_cases"] = up, down, n
            c["status"] = "active" if up - down >= min_gain else "rejected"
            self.rules.append(c)
            self.log.append({"id": c["id"], "scope": scope_text(c), "improved": up, "worsened": down, "cases": n, "kept": c["status"] == "active"})
        return {"candidates": len(cands), "kept": sum(c["status"] == "active" for c in cands), "prompts": len(pairs)}

    # ---------- files ----------
    def state(self) -> dict:
        return {"notes": self.notes, "rules": self.rules, "log": self.log}

    def set_state(self, st: dict) -> "Memory":
        self.notes, self.rules, self.log = st["notes"], st["rules"], st["log"]
        self._by_code = {}
        for n in self.notes:
            for l in n["lines"]:
                self._by_code.setdefault(l["item_code"], []).append((n, l))
        return self

    def save(self, name: str) -> None:
        d = self.path / name
        d.mkdir(parents=True, exist_ok=True)
        rules_md = "# Rules\n\n" + "\n".join(
            f"- [{r['status']}] [{scope_text(r)}] {r['text']} (improved {r.get('val_improved', 0)} later cases, worsened "
            f"{r.get('val_worsened', 0)}, of {r.get('val_cases', 0)} tried)" for r in self.rules)
        notes_md = "# Notes\n\n" + "\n\n".join(f"## {n['case_id']} (round {n['round']})\n" + "\n".join(line_text(n, l) for l in n["lines"]) for n in self.notes)
        (d / "rules.md").write_text(rules_md + "\n", encoding="utf-8")
        (d / "notes.md").write_text(notes_md + "\n", encoding="utf-8")
        (d / "state.json").write_text(json.dumps(self.state()))

    @classmethod
    def load(cls, path: Path, name: str) -> "Memory":
        return cls(path).set_state(json.loads((Path(path) / name / "state.json").read_text()))

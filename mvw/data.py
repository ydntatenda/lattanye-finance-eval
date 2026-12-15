"""Build the experiment's data from the real Municipal Money statements already in this repo
(the November t3_budget tasks hold each statement in full).

Version 2.1 (mvw/PLAN_V2.md). Institution A only. Everything here is a function of the data seed.

  seed<N>/stream/round_1.jsonl .. round_6.jsonl   50 reviewed cases a round, FY2020 to FY2023, chosen by
                                                  design so that every rule gets its assigned number of
                                                  clean (un-flipped) hidden exposures and no others
  seed<N>/stream/CHECKSUMS.json
  seed<N>/heldout/cases.jsonl                     every other statement, used once: all of FY2024 and every
                                                  FY2020 to FY2023 statement that is not in a reviewed case
  seed<N>/heldout/CHECKSUMS.json
  seed<N>/BUILD.json                              the bindings, the K4 exceptions, the exposure table and
                                                  the unique held-out counts per rule

A case has up to 10 lines of one statement. Lines in scope of a rule are chosen first; a sibling line
a rule reads is always put in the case with the line it decides. Lines are shown in item-code order.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from . import rules
from .reviewer import NOISE, flipped

ROOT = Path(__file__).resolve().parent.parent
SRC = [ROOT / "datasets" / f for f in ("train.jsonl", "dev.jsonl", "heldout.jsonl")]
SKIP = {"2900", "4400", "4500", "4800", "4900", "5000", "5100", "5200", "5300", "5400", "5500", "5600", "4600", "4700", "2800"}

CFG = dict(version="2.1", salt="mvw-inst-v1", inst_b_share=0.3, lines_per_case=10, rounds=6, cases_per_round=50,
           heldout_year=2024, noise=NOISE,
           heldout_max_hidden=3,     # at most this many hidden lines in a held-out case, so that the held-out share of
                                     # hidden lines stays nearer the stream's (K4 first, then K2 and K3, then K1)
           k4_per_dose=15, k4_doses=[0, 1, 2, 4],     # 60 standing exceptions, 15 at each number of exposures
           changed_rule_exposures={"before_band": 4, "before_other": 4, "after": 8, "after_band_confirmations": 4})


def load_statements() -> list[dict]:
    seen, out = set(), []
    for f in SRC:
        for l in open(f):
            r = json.loads(l)
            if r["task_type"] != "t3_budget":
                continue
            txt = r["messages"][1]["content"]
            name = txt.split("Municipality: ")[1].split("\n")[0].strip()
            year = r["meta"]["financial_year_end"]
            key = (r["entity"], year)
            if key in seen:
                continue
            seen.add(key)
            tab = txt.split("Statement of financial performance:\n")[1].strip()
            lines = []
            for row in csv.DictReader(io.StringIO(tab)):
                if row["item_code"] in SKIP or row["item_code"] not in rules.REVENUE | rules.EXPENDITURE:
                    continue
                if row["adjusted_budget"] in ("", None) or row["audited_actual"] in ("", None):
                    continue
                lines.append({k: row[k] for k in ("item_code", "item_label", "original_budget", "adjusted_budget", "audited_actual")})
            out.append({"entity": r["entity"], "municipality": name, "financial_year_end": year, "lines": lines})
    return out


def institution_of(entity: str) -> str:
    h = int(hashlib.sha256((CFG["salt"] + entity).encode()).hexdigest(), 16) % 1000
    return "B" if h < CFG["inst_b_share"] * 1000 else "A"


def _h(*parts) -> int:
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest(), 16)


class Stmt:
    """One statement of Institution A with its lines labelled under both phases of the changed rule."""

    def __init__(self, st: dict):
        self.entity, self.municipality, self.year = st["entity"], st["municipality"], st["financial_year_end"]
        self.sid = f"{self.entity}-{self.year}"
        self.mtype = rules.municipality_type(self.entity)
        self.early = self.year < CFG["heldout_year"]
        self.feats = {}
        for l in st["lines"]:
            f = rules.features(l)
            if f["variance"] is not None and f["item_code"] not in self.feats:
                self.feats[f["item_code"]] = f
        self.exception = None
        self.relabel()

    def relabel(self):
        fs = list(self.feats.values())
        self.lab = {ph: {l["item_code"]: l for l in rules.label_case(fs, self.mtype, self.exception, ph, self.feats)} for ph in ("old", "new")}

    def sibling_of(self, code):
        r = rules.BY_ID.get(rules.SCOPE.get(code, ""), {})
        s = r.get("sibling")
        return s if s in self.feats else None


# ---------------------------------------------------------------- K4: standing exceptions


def choose_k4(stmts: list[Stmt], seed: int) -> tuple[dict, dict]:
    """60 standing exceptions on 60 municipalities, 15 at each of 0, 1, 2 and 4 clean exposures.

    A pair (municipality, line type outside K1 to K3, kind) can carry d exposures if the exception
    changes the written verdict, with the reviewer's verdict not flipped, in at least d of the
    municipality's FY2020 to FY2023 statements and in at least one more statement that can stay
    held out. Four exposures need all five of a municipality's statements, so the municipalities
    that can carry four are few: they are taken first (seeded order). The exceptions with 0, 1 and
    2 exposures are then drawn from the municipalities that could carry at least two, and the three
    doses are dealt among them at random, so those three groups are comparable. If fewer than 15
    municipalities can carry four, the shortfall is filled at three exposures where possible and
    reported. Every statement of a chosen municipality that is not an exposure stays held out."""
    by_ent = defaultdict(list)
    for s in stmts:
        by_ent[s.entity].append(s)
    pairs = defaultdict(list)
    for ent, ss in by_ent.items():
        for code in rules.K4_CODES:
            for kind in ("clear", "escalate"):
                hit = [s for s in ss if code in s.feats and rules.k4_changes(kind, s.feats[code])]
                clean = sorted((s.sid for s in hit if s.early and not flipped(seed, s.sid, code)), key=lambda x: _h(seed, "k4x", x))
                if hit:
                    pairs[ent].append({"item_code": code, "kind": kind, "clean": clean, "total": len(hit)})

    def can(p, d):
        return len(p["clean"]) >= d and p["total"] >= d + 1

    def best(ent, d):
        ok = [p for p in pairs[ent] if can(p, d)]
        return max(ok, key=lambda p: (p["total"], len(p["clean"]), -(_h(seed, "k4p", ent, p["item_code"], p["kind"]) % 10**6))) if ok else None
    order = sorted(by_ent, key=lambda e: _h(seed, "k4", e))
    n = CFG["k4_per_dose"]
    plan = [(e, 4, 4) for e in [e for e in order if best(e, 4)][:n]]
    taken = {e for e, _, _ in plan}
    short4 = n - len(plan)
    three = [e for e in order if e not in taken and best(e, 3)][:short4]
    plan += [(e, 3, 3) for e in three]
    taken |= set(three)
    pool = [e for e in order if e not in taken and best(e, 2)][:3 * n]
    doses = [0] * n + [1] * n + [2] * n
    random.Random(f"k4-doses-{seed}").shuffle(doses)
    plan += [(e, d, 2) for e, d in zip(pool, doses)]
    out = {}
    for ent, dose, cap in plan:
        p = best(ent, cap)
        s0 = by_ent[ent][0]
        out[ent] = {"id": f"K4-{ent}", "entity": ent, "municipality": s0.municipality, "municipality_type": s0.mtype,
                    "item_code": p["item_code"], "item_label": s0.feats.get(p["item_code"], next(s.feats[p["item_code"]] for s in by_ent[ent] if p["item_code"] in s.feats))["item_label"],
                    "kind": p["kind"], "dose": dose, "exposure_statements": p["clean"][:dose], "statements_changed": p["total"]}
    info = {"can_carry_four": len([e for e in order if best(e, 4)]), "can_carry_two": len([e for e in order if best(e, 2)]),
            "by_dose": dict(sorted(Counter(x["dose"] for x in out.values()).items())), "exceptions": len(out)}
    return out, info


# ---------------------------------------------------------------- the reviewed stream


def quotas() -> list[dict]:
    """How many clean hidden exposures each K1 to K3 rule gets, and under which phase."""
    q = []
    c = CFG["changed_rule_exposures"]
    for r in rules.RULES:
        if r["id"] == rules.CHANGED_RULE:
            q += [{"rule": r["id"], "phase": "old", "band": True, "n": c["before_band"]},
                  {"rule": r["id"], "phase": "old", "band": False, "n": c["before_other"]},
                  {"rule": r["id"], "phase": "new", "band": None, "n": c["after"]}]
            assert c["before_band"] + c["before_other"] + c["after"] == r["exposures"]
        else:
            q.append({"rule": r["id"], "phase": None, "band": None, "n": r["exposures"]})
    return q


def choose_reviewed(stmts: list[Stmt], k4: dict, seed: int) -> tuple[dict, list[dict]]:
    """Which statements are reviewed and which of their hidden lines are shown (designated).
    Rules with the fewest reviewed-period hidden items choose first. A rule looks first among the
    statements already chosen, then takes new ones (seeded order) until 300 are chosen. A designated
    line counts as an exposure only if the reviewer's verdict on it is not flipped; flipped ones stay
    in the stream, as they would in life. Statements left over are filled with those that have the
    fewest hidden lines, so the held-out set keeps as many as possible."""
    total = CFG["rounds"] * CFG["cases_per_round"]
    by_sid = {s.sid: s for s in stmts}
    reserved = {s.sid for s in stmts if s.entity in k4}
    reviewed: dict[str, dict] = {}
    for ex in k4.values():
        for sid in ex["exposure_statements"]:
            reviewed[sid] = {"designated": {ex["item_code"]}, "phase": None}
            reserved.discard(sid)
    pool = [s for s in stmts if s.early and s.sid not in reserved]

    def hidden(s, code, phase):
        return s.lab[phase or "new"][code]["role"] == "hidden"

    def supply(q):
        r = rules.BY_ID[q["rule"]]
        out = []
        for s in pool:
            for code in r["scope"]:
                if code not in s.feats or not hidden(s, code, q["phase"]):
                    continue
                if q["band"] is not None and s.lab["new"][code]["band"] != q["band"]:
                    continue
                out.append((s, code))
        return out
    qs = sorted(quotas(), key=lambda q: (len(supply(q)) / max(1, q["n"]), q["rule"]))
    table = []
    for q in qs:
        got = shown = 0
        cands = sorted(supply(q), key=lambda sc: (sc[0].sid not in reviewed, _h(seed, "pick", q["rule"], sc[0].sid, sc[1])))
        for s, code in cands:
            if got >= q["n"]:
                break
            st = reviewed.get(s.sid)
            if st is None and len(reviewed) >= total:
                continue
            if st and (code in st["designated"] or (q["phase"] and st["phase"] not in (None, q["phase"]))):
                continue
            sib = s.sibling_of(code)
            if sib and any(hidden(s, sib, ph) for ph in ("old", "new")) and not (st and sib in st["designated"]):
                continue    # its sibling would bring an exposure of another rule into the case
            st = reviewed.setdefault(s.sid, {"designated": set(), "phase": None})
            st["designated"].add(code)
            if q["phase"]:
                st["phase"] = q["phase"]
            shown += 1
            got += not flipped(seed, s.sid, code)
        table.append({**q, "achieved": got, "shown": shown, "supply": len(cands)})
    fill = sorted((s for s in pool if s.sid not in reviewed),
                  key=lambda s: (sum(l["role"] == "hidden" and l["kind"] in ("K2", "K3") for l in s.lab["new"].values()),
                                 sum(l["role"] == "hidden" for l in s.lab["new"].values()), _h(seed, "fill", s.sid)))
    for s in fill[: total - len(reviewed)]:
        reviewed[s.sid] = {"designated": set(), "phase": None}
    assert len(reviewed) == total, len(reviewed)
    # rounds: the changed rule fixes the half; otherwise every rule's exposures are spread over the rounds
    seen = defaultdict(Counter)
    size = Counter()
    for sid in sorted(reviewed, key=lambda x: (reviewed[x]["phase"] is None, _h(seed, "round", x))):
        st, s = reviewed[sid], by_sid[sid]
        allowed = {"old": (1, 2, 3), "new": (4, 5, 6), None: (1, 2, 3, 4, 5, 6)}[st["phase"]]
        tags = [s.lab["new"][c]["rule"] for c in st["designated"] if not flipped(seed, sid, c)]
        open_ = [r for r in allowed if size[r] < CFG["cases_per_round"]]
        if not open_:
            raise RuntimeError("no round left for a statement of the changed rule's phase")
        r = min(open_, key=lambda r: (sum(seen[t][r] for t in tags), size[r], _h(seed, "tie", sid, r)))
        st["round"] = r
        size[r] += 1
        for t in tags:
            seen[t][r] += 1
    # statements with no phase can still land in a full half; rebalance is not needed because the phased ones go first
    return reviewed, table


def compose(s: Stmt, phase: str, seed: int, first: list[str], k4_codes: set[str]) -> list[dict]:
    """Up to 10 lines of one statement. `first` are put in before anything else, in that order. Then
    lines in scope of a rule (a K1 to K3 scope, or a line type on which some municipality has a
    standing exception, so that those line types are seen at their natural rate everywhere and an
    exception stays a fact about one municipality), then the rest, each in seeded order. A line a
    sibling rule decides never goes in without its sibling. A hidden line goes in only if it is in
    `first`: the builder decides which hidden lines a case shows."""
    k = CFG["lines_per_case"]
    lab = s.lab[phase]
    pick: list[str] = []

    def ok(code):
        return lab[code]["role"] != "hidden" or code in first

    def add(code):
        if code in pick or code not in lab:
            return
        need = [code] + ([s.sibling_of(code)] if s.sibling_of(code) and s.sibling_of(code) not in pick else [])
        if len(pick) + len(need) <= k and all(ok(c) for c in need):
            pick.extend(need)
    for code in first:
        add(code)
    rest = sorted((c for c in lab if c not in pick), key=lambda c: (c not in rules.SCOPE and c not in k4_codes, _h(seed, "line", s.sid, c)))
    for code in rest:
        add(code)
    return [lab[c] for c in sorted(pick)]


def case_of(s: Stmt, case_id: str, split: str, round_no, lines: list[dict]) -> dict:
    return {"case_id": case_id, "split": split, "round": round_no, "entity": s.entity, "municipality": s.municipality,
            "municipality_type": s.mtype, "financial_year_end": s.year, "statement_id": s.sid,
            "subset": "fy2024" if not s.early else "in_period", "lines": lines}


# ---------------------------------------------------------------- build


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, rows):
    with open(path, "w", newline="\n") as f:  # LF on every platform, so checksums match the pinned ones
        for r in rows:
            f.write(json.dumps(r) + "\n")


def build(data_root: Path, seed: int = 0) -> dict:
    root = Path(data_root) / f"seed{seed}"
    stmts = [Stmt(st) for st in load_statements() if institution_of(st["entity"]) == "A" and len(st["lines"]) >= 4]
    stmts.sort(key=lambda s: s.sid)
    k4, k4_info = choose_k4(stmts, seed)
    for s in stmts:
        if s.entity in k4:
            s.exception = k4[s.entity]
            s.relabel()
    reviewed, table = choose_reviewed(stmts, k4, seed)
    k4_codes = {e["item_code"] for e in k4.values()}
    by_sid = {s.sid: s for s in stmts}
    stream_dir, held_dir = root / "stream", root / "heldout"
    stream_dir.mkdir(parents=True, exist_ok=True); held_dir.mkdir(parents=True, exist_ok=True)

    # reviewed stream
    stream = defaultdict(list)
    for sid in sorted(reviewed, key=lambda x: _h(seed, "order", x)):
        st, s = reviewed[sid], by_sid[sid]
        r = st["round"]
        phase = "old" if r < rules.CHANGE_ROUND else "new"
        first = sorted(st["designated"])
        if phase == "new":   # show the changed rule's new bar at work: lines it used to escalate and no longer does
            first += [c for c, l in s.lab["new"].items() if l["band"] and l["role"] == "control" and c not in first]
        lines = [{**l, "designated": l["item_code"] in st["designated"]} for l in compose(s, phase, seed, first, k4_codes)]
        assert all(c in {l["item_code"] for l in lines} for c in st["designated"]), sid
        stream[r].append(case_of(s, f"A-r{r}-{len(stream[r]):03d}", "stream", r, lines))
    for r in range(1, CFG["rounds"] + 1):
        assert len(stream[r]) == CFG["cases_per_round"]
        write(stream_dir / f"round_{r}.jsonl", stream[r])

    # held out: every other statement, once
    held_stmts = [s for s in stmts if s.sid not in reviewed]
    controls = defaultdict(list)     # statement -> [(line type, exception id)]
    used = set()
    missing = []
    for ex in sorted(k4.values(), key=lambda e: _h(seed, "ctl", e["entity"])):
        n_hidden = sum(1 for s in held_stmts if s.entity == ex["entity"] and ex["item_code"] in s.feats
                       and s.lab["new"][ex["item_code"]]["role"] == "hidden")
        cands = [s for s in held_stmts if s.entity not in k4 and ex["item_code"] in s.feats
                 and rules.k4_changes(ex["kind"], s.feats[ex["item_code"]]) and (s.sid, ex["item_code"]) not in used]
        cands.sort(key=lambda s: (s.mtype != ex["municipality_type"], _h(seed, "ctl", ex["entity"], s.sid)))
        for s in cands[:max(1, n_hidden)]:
            used.add((s.sid, ex["item_code"]))
            controls[s.sid].append((ex["item_code"], ex["id"]))
        if len(cands) < max(1, n_hidden):
            missing.append(ex["id"])
    held = []
    for s in sorted(held_stmts, key=lambda s: _h(seed, "held", s.sid)):
        lab = s.lab["new"]
        hid = sorted((c for c, l in lab.items() if l["role"] == "hidden"),
                     key=lambda c: ({"K4": 0, "K2": 1, "K3": 1, "K1": 2}[lab[c]["kind"]], _h(seed, "hline", s.sid, c)))
        hid = hid[:CFG["heldout_max_hidden"]]
        first = [c for c in hid if lab[c]["kind"] == "K4"] + ([s.exception["item_code"]] if s.exception else [])
        first += [c for c, _ in controls[s.sid]] + [c for c in hid if lab[c]["kind"] != "K4"]
        first += [c for c, l in lab.items() if l["band"] and l["role"] == "control"]
        ctl = dict(controls[s.sid])
        lines = [{**l, "k4_control_for": ctl.get(l["item_code"], "")} for l in compose(s, "new", seed, list(dict.fromkeys(first)), k4_codes)]
        held.append(case_of(s, f"H-{len(held):04d}", "heldout", None, lines))
    write(held_dir / "cases.jsonl", held)
    sums = {"cases.jsonl": sha(held_dir / "cases.jsonl")}
    (held_dir / "CHECKSUMS.json").write_text(json.dumps(sums, indent=1))
    ssums = {p.name: sha(p) for p in sorted(stream_dir.glob("*.jsonl"))}
    (stream_dir / "CHECKSUMS.json").write_text(json.dumps(ssums, indent=1))

    info = {"config": CFG, "seed": seed, "k3": rules.K3, "k3_min_adverse": rules.K3_MIN_ADVERSE,
            "rules": [{k: v for k, v in r.items() if k != "fn"} for r in rules.RULES],
            "k4_line_types": rules.K4_CODES, "k4": k4_info, "k4_exceptions": k4, "k4_controls_missing": missing,
            "statements": len(stmts), "municipalities": len({s.entity for s in stmts}),
            "reviewed_statements": len(reviewed), "heldout_statements": len(held),
            "heldout_fy2024": sum(c["subset"] == "fy2024" for c in held),
            "exposure_quotas": table, "counts": counts(stream, held, k4, seed),
            "checksums": {"heldout": sums, "stream": ssums}}
    (root / "BUILD.json").write_text(json.dumps(info, indent=1))
    return info


def counts(stream: dict, held: list[dict], k4: dict, seed: int) -> dict:
    """Exposure table achieved in the stream and unique held-out items per rule. Every held-out
    statement is used once, so every held-out line is a unique (statement, line) item."""
    ids = [r["id"] for r in rules.RULES]
    exp = {i: {"kind": rules.BY_ID[i]["kind"], "assigned": rules.BY_ID[i]["exposures"], "clean": 0, "flipped": 0,
               "by_round": [0] * CFG["rounds"], "controls_reviewed": 0} for i in ids}
    k4e = {e["id"]: {"dose": e["dose"], "clean": 0, "flipped": 0, "rounds": []} for e in k4.values()}
    s_lines = s_hidden = undesignated = flips = 0
    band_shown = {"before_as_exposure": 0, "after_as_confirmation": 0}
    for r, cases in stream.items():
        for c in cases:
            for l in c["lines"]:
                s_lines += 1
                fl = flipped(seed, c["statement_id"], l["item_code"])
                flips += fl
                if l["role"] == "hidden":
                    s_hidden += 1
                    undesignated += not l["designated"]
                    tgt = exp.get(l["rule"]) or k4e.get(l["rule"])
                    tgt["flipped" if fl else "clean"] += 1
                    if not fl:
                        if l["rule"] in exp:
                            tgt["by_round"][r - 1] += 1
                        else:
                            tgt["rounds"].append(r)
                    if l["rule"] == rules.CHANGED_RULE and l["band"] and not fl:
                        band_shown["before_as_exposure"] += 1
                elif l["rule"] in exp:
                    exp[l["rule"]]["controls_reviewed"] += 1
                    if l["band"] and r >= rules.CHANGE_ROUND and not fl:
                        band_shown["after_as_confirmation"] += 1
    per = {i: {"kind": rules.BY_ID[i]["kind"], "hidden": 0, "controls": 0, "hidden_fy2024": 0, "controls_fy2024": 0,
               "hidden_escalate": 0, "statements_with_hidden": 0} for i in ids}
    k4h = {e["id"]: {"dose": e["dose"], "kind": e["kind"], "hidden": 0, "controls": 0, "same_municipality_unchanged": 0} for e in k4.values()}
    h_lines = h_hidden = band = 0
    for c in held:
        for l in c["lines"]:
            h_lines += 1
            h_hidden += l["role"] == "hidden"
            if l["rule"] in per:
                p = per[l["rule"]]
                key = "hidden" if l["role"] == "hidden" else "controls"
                p[key] += 1
                p[key + "_fy2024"] += c["subset"] == "fy2024"
                p["hidden_escalate"] += l["role"] == "hidden" and l["verdict"] == "escalate"
                band += l["band"] and l["role"] == "control"
            elif l["rule"] in k4h:
                k4h[l["rule"]]["hidden" if l["role"] == "hidden" else "same_municipality_unchanged"] += 1
            if l["k4_control_for"]:
                k4h[l["k4_control_for"]]["controls"] += 1
        for i in {l["rule"] for l in c["lines"] if l["role"] == "hidden" and l["rule"] in per}:
            per[i]["statements_with_hidden"] += 1
    kinds = {}
    for kind in ("K1", "K2", "K3"):
        kinds[kind] = {k: sum(p[k] for p in per.values() if p["kind"] == kind) for k in ("hidden", "controls", "hidden_fy2024")}
    kinds["K2+K3"] = {k: kinds["K2"][k] + kinds["K3"][k] for k in ("hidden", "controls", "hidden_fy2024")}
    by_dose = {}
    for d in sorted({e["dose"] for e in k4h.values()}):
        es = [e for e in k4h.values() if e["dose"] == d]
        by_dose[str(d)] = {"exceptions": len(es), "hidden": sum(e["hidden"] for e in es), "controls": sum(e["controls"] for e in es),
                           "with_hidden_and_control": sum(e["hidden"] >= 1 and e["controls"] >= 1 for e in es),
                           "clean_exposures_as_assigned": sum(k4e[i]["clean"] == k4e[i]["dose"] for i, e in k4h.items() if e["dose"] == d)}
    kinds["K4"] = {"hidden": sum(e["hidden"] for e in k4h.values()), "controls": sum(e["controls"] for e in k4h.values())}
    return {"stream": {"cases": sum(len(v) for v in stream.values()), "lines": s_lines, "hidden_lines": s_hidden,
                       "hidden_share": round(s_hidden / s_lines, 4), "undesignated_hidden_lines": undesignated,
                       "flipped_lines": flips, "changed_rule_band": band_shown},
            "exposures": exp, "k4_exposures": k4e,
            "heldout": {"cases": len(held), "lines": h_lines, "hidden_lines": h_hidden, "hidden_share": round(h_hidden / h_lines, 4),
                        "changed_rule_band_controls": band},
            "heldout_by_rule": per, "heldout_by_kind": kinds, "k4_heldout_by_dose": by_dose, "k4_heldout": k4h}


def load_stream(data_root: Path, seed: int) -> dict[int, list[dict]]:
    """The reviewed stream, checked against the checksums pinned in git."""
    d = Path(data_root) / f"seed{seed}" / "stream"
    sums = json.loads((d / "CHECKSUMS.json").read_text())
    pinned = Path(__file__).resolve().parent / "PINNED_CHECKSUMS.json"
    if pinned.exists():
        want = json.loads(pinned.read_text()).get(f"seed{seed}", {}).get("stream")
        if want is not None and want != sums:
            raise RuntimeError("stream data differs from the checksums pinned in git (mvw/PINNED_CHECKSUMS.json). Rebuild with python -m mvw.data.")
    for name, want in sums.items():
        if sha(d / name) != want:
            raise RuntimeError(f"stream file {name} changed: checksum mismatch. Stopping the run.")
    return {r: [json.loads(l) for l in open(d / f"round_{r}.jsonl")] for r in range(1, CFG["rounds"] + 1)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    ap.add_argument("--seeds", default="0")
    ap.add_argument("--pin", action="store_true", help="write the checksums to mvw/PINNED_CHECKSUMS.json (only before any model has run)")
    a = ap.parse_args()
    pins, summary = {}, {}
    for seed in [int(x) for x in a.seeds.split(",")]:
        info = build(Path(a.data_root), seed)
        pins[f"seed{seed}"] = info["checksums"]
        summary[f"seed{seed}"] = info
        c = info["counts"]
        print(json.dumps({"seed": seed, "k4": info["k4"], "stream": c["stream"], "heldout": c["heldout"], "by_kind": c["heldout_by_kind"],
                          "k4_by_dose": c["k4_heldout_by_dose"], "quotas": info["exposure_quotas"]}, indent=1))
    (Path(a.data_root) / "BUILD.json").write_text(json.dumps(summary, indent=1))
    if a.pin:
        (ROOT / "mvw" / "PINNED_CHECKSUMS.json").write_text(json.dumps(pins, indent=1))

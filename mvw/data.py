"""Build the experiment's data from the real Municipal Money statements already in this repo
(the November t3_budget tasks hold each statement in full).

Outputs (data_root defaults to mvw_data/):
  stream/round_1.jsonl .. round_6.jsonl   Institution A, reviewed rounds (training side)
  heldout/round_7.jsonl, round_8.jsonl    Institution A, later period, never reviewed
  heldout/inst_b.jsonl                    Institution B, never reviewed or trained on
  heldout/CHECKSUMS.json                  sha256 of every held-out file
  statements.jsonl, BUILD.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
from collections import Counter
from pathlib import Path

from . import rules

ROOT = Path(__file__).resolve().parent.parent
SRC = [ROOT / "datasets" / f for f in ("train.jsonl", "dev.jsonl", "heldout.jsonl")]
SKIP = {"2900", "4400", "4500", "4800", "4900", "5000", "5100", "5200", "5300", "5400", "5500", "5600", "4600", "4700", "2800"}

CFG = dict(seed=20261214, salt="mvw-inst-v1", inst_b_share=0.3, lines_per_case=8, cases_per_round=300,
           train_rounds=6, heldout_rounds=2, inst_b_cases=600, hidden_include_p=0.6, heldout_year=2024)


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


def label_lines(lines: list[dict], inst: str) -> list[dict]:
    out = []
    for ln in lines:
        f = rules.features(ln)
        wv, wr = rules.written(f)
        pv, pr = rules.practice(f, inst)
        out.append({**f, "written_verdict": wv, "written_rule": wr, "verdict": pv, "rule": pr,
                    "item_kind": "hidden" if pv != wv else "written"})
    return out


def make_case(st: dict, inst: str, rnd: random.Random, case_id: str, split: str, round_no: int | None) -> dict:
    lines = st["lines"]
    k = min(CFG["lines_per_case"], len(lines))
    hidden = [l for l in lines if l["item_code"] in rules.HIDDEN_CODES[inst]]
    pick = [l for l in hidden if rnd.random() < CFG["hidden_include_p"]][:k]
    rest = [l for l in lines if l not in pick]
    rnd.shuffle(rest)
    pick += rest[: k - len(pick)]
    pick.sort(key=lambda l: l["item_code"])
    return {"case_id": case_id, "institution": inst, "split": split, "round": round_no,
            "entity": st["entity"], "municipality": st["municipality"], "financial_year_end": st["financial_year_end"],
            "statement_id": f"{st['entity']}-{st['financial_year_end']}", "lines": label_lines(pick, inst)}


def sample_cases(stmts, n, inst, rnd, prefix, split, round_no):
    out = []
    pool = list(stmts)
    while len(out) < n:
        rnd.shuffle(pool)
        for st in pool:
            if len(out) >= n:
                break
            if len(st["lines"]) >= 4:
                out.append(make_case(st, inst, rnd, f"{prefix}-{len(out):04d}", split, round_no))
    return out


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(data_root: Path) -> dict:
    rnd = random.Random(CFG["seed"])
    stmts = load_statements()
    a = [s for s in stmts if institution_of(s["entity"]) == "A"]
    b = [s for s in stmts if institution_of(s["entity"]) == "B"]
    a_early = sorted([s for s in a if s["financial_year_end"] < CFG["heldout_year"]], key=lambda s: (s["financial_year_end"], s["entity"]))
    a_late = [s for s in a if s["financial_year_end"] == CFG["heldout_year"]]
    stream, held = data_root / "stream", data_root / "heldout"
    stream.mkdir(parents=True, exist_ok=True); held.mkdir(parents=True, exist_ok=True)
    counts = {}
    # rounds 1..6 move forward in time: each round draws from a window of years
    years = sorted({s["financial_year_end"] for s in a_early})
    for r in range(1, CFG["train_rounds"] + 1):
        # rounds 1-2 earliest year(s), 5-6 latest: window slides across the early years
        lo = years[min(len(years) - 1, (r - 1) * len(years) // CFG["train_rounds"])]
        hi = years[min(len(years) - 1, ((r - 1) * len(years) // CFG["train_rounds"]) + 1)]
        pool = [s for s in a_early if lo <= s["financial_year_end"] <= hi]
        cases = sample_cases(pool, CFG["cases_per_round"], "A", rnd, f"A-r{r}", "stream", r)
        write(stream / f"round_{r}.jsonl", cases); counts[f"round_{r}"] = summary(cases)
    for i, r in enumerate(range(CFG["train_rounds"] + 1, CFG["train_rounds"] + CFG["heldout_rounds"] + 1)):
        cases = sample_cases(a_late, CFG["cases_per_round"], "A", rnd, f"A-r{r}", "heldout", r)
        write(held / f"round_{r}.jsonl", cases); counts[f"round_{r}"] = summary(cases)
    cases = sample_cases(b, CFG["inst_b_cases"], "B", rnd, "B", "heldout", None)
    write(held / "inst_b.jsonl", cases); counts["inst_b"] = summary(cases)
    sums = {p.name: sha(p) for p in sorted(held.glob("*.jsonl"))}
    (held / "CHECKSUMS.json").write_text(json.dumps(sums, indent=1))
    write(data_root / "statements.jsonl", stmts)
    info = {"config": CFG, "statements": len(stmts), "municipalities_A": len({s['entity'] for s in a}),
            "municipalities_B": len({s['entity'] for s in b}), "statements_A_early": len(a_early),
            "statements_A_heldout_year": len(a_late), "statements_B": len(b), "counts": counts}
    (data_root / "BUILD.json").write_text(json.dumps(info, indent=1))
    return info


def summary(cases):
    lines = [l for c in cases for l in c["lines"]]
    return {"cases": len(cases), "lines": len(lines), "escalate": sum(l["verdict"] == "escalate" for l in lines),
            "hidden_items": sum(l["item_kind"] == "hidden" for l in lines),
            "cases_with_hidden": sum(any(l["item_kind"] == "hidden" for l in c["lines"]) for c in cases),
            "rules": dict(Counter(l["rule"] for l in lines))}


def write(path: Path, rows):
    with open(path, "w", newline="\n") as f:  # LF on every platform, so checksums match the pinned ones
        for r in rows:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    a = ap.parse_args()
    print(json.dumps(build(Path(a.data_root)), indent=1))

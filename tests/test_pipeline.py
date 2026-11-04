"""Offline tests. Every record here is made up for testing only and never reaches datasets/."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lfe import graders  # noqa: E402
from lfe.common import parse_answer  # noqa: E402
from lfe.tasks import t1_uifw, t2_audit, t3_procurement, t4_payroll  # noqa: E402

TRAIN = {"employees": [60, 90], "anomaly_rate": [0.03, 0.05], "id_format": "plain",
         "account_format": "plain", "date_format": "iso", "departments": "set_a"}
HELD = {"employees": [120, 160], "anomaly_rate": [0.02, 0.08], "id_format": "spaced",
        "account_format": "dashed", "date_format": "dmy", "departments": "set_b", "shuffle_columns": True}


# ---------- t4 payroll ----------

def test_ids_have_valid_luhn_digit():
    import random
    r = random.Random(1)
    for _ in range(200):
        i = t4_payroll.make_id(r)
        assert len(i) == 13 and t4_payroll.luhn_check_digit(i[:12]) == i[12]


def test_payroll_labels_match_the_data():
    for k in range(30):
        case = t4_payroll.generate(1234, k, TRAIN)
        hr = {l.split(",")[0]: l.split(",") for l in case["hr_csv"].splitlines()[1:]}
        pay = [l.split(",") for l in case["payroll_csv"].splitlines()[1:]]
        for p in case["labels"]["ghost_employees"]:
            assert p not in hr
        for p in pay:
            if p[0] not in hr:
                assert p[0] in case["labels"]["ghost_employees"]
        ids = {}
        for p in pay:
            ids.setdefault(t4_payroll.digits(p[1]), []).append(p[0])
        dup = sorted(x for v in ids.values() if len(v) > 1 for x in v)
        assert dup == case["labels"]["duplicate_id_numbers"]
        assert sum(len(v) for v in case["labels"].values()) > 0


def test_heldout_generator_differs_from_training():
    a = t4_payroll.generate(1234, 0, TRAIN)
    b = t4_payroll.generate(1234, 0, HELD)
    assert a["department"] != b["department"]
    assert "/" in b["payroll_csv"] and "-" in b["payroll_csv"].splitlines()[1]
    assert " " in b["hr_csv"].splitlines()[1]


# ---------- t3 procurement ----------

RULES = {"threshold_zar": 1_000_000, "split_window_days": 30, "repeat_min_awards": 3, "min_tender_days": 7}


def rel(ocid, sup, start, close, award, value, buyer="B1"):
    return {"ocid": ocid, "buyer": {"id": buyer, "name": "Test Buyer"},
            "tender": {"tenderPeriod": {"startDate": start, "endDate": close}},
            "awards": [{"date": award, "value": {"amount": value}, "suppliers": [{"id": sup, "name": sup}]}]}


def test_procurement_rules():
    rels = [
        rel("o1", "S1", "2024-01-01", "2024-01-20", "2024-02-01", 600_000),   # split with o2
        rel("o2", "S1", "2024-01-01", "2024-01-20", "2024-02-20", 500_000),
        rel("o3", "S1", "2024-01-01", "2024-01-20", "2024-06-20", 500_000),   # too late to join the split
        rel("o4", "S2", "2024-01-01", "2024-01-30", "2024-02-01", 2_000_000),
        rel("o5", "S2", "2024-02-01", "2024-02-28", "2024-03-01", 3_000_000),
        rel("o6", "S2", "2024-03-01", "2024-03-30", "2024-04-01", 4_000_000),  # S2 repeat x3
        rel("o7", "S3", "2024-05-01", "2024-05-20", "2024-05-10", 100_000),   # awarded before close
        rel("o8", "S4", "2024-05-01", "2024-05-04", "2024-05-10", 1_500_000),  # open 3 days, large
        rel("o9", "S5", "2024-05-01", "2024-05-04", "2024-05-10", 50_000),    # short but small: not flagged
    ]
    rows = [r for x in rels for r in t3_procurement.flatten_release(x)]
    f = t3_procurement.compute_flags(rows, RULES)
    assert f["split_contracts"] == ["o1#0", "o2#0"]
    assert f["repeat_supplier_above_threshold"] == ["o4#0", "o5#0", "o6#0"]
    assert f["award_deadline_anomaly"] == ["o7#0", "o8#0"]


def test_incomplete_release_is_dropped():
    bad = rel("x", "S1", None, "2024-01-20", "2024-02-01", 600_000)
    assert t3_procurement.flatten_release(bad) == []


# ---------- t1 / t2 ----------

def test_t1_questions_have_unique_answers():
    import random
    facts = [{"financial_year_end.year": y, "item.code": c, "item.label": l, "amount_type.label": "Audited", "amount": v}
             for y in (2021, 2022, 2023) for c, l, v in [("01", "Irregular expenditure", 1000.0 * y), ("02", "Fruitless and wasteful", 7.0 * y)]]
    rows = t1_uifw.normalise_rows(facts, "amount")
    qs = t1_uifw.make_questions("Test Municipality", rows, random.Random(0), 50)
    assert qs
    for prompt, ans, _ in qs:
        if "change" in prompt:
            assert ans["value"] in {1000.0, 2000.0, 7.0, 14.0}
        else:
            assert ans["value"] % 7 == 0 or ans["value"] % 1000 == 0
    assert "2022/23" in qs[0][0] or "2021/22" in qs[0][0] or "2020/21" in qs[0][0]


def test_t2_masks_outcome_words():
    text = "Report of the auditor-general. Qualified opinion. Basis for qualified opinion. A disclaimer was not issued. Unqualified elsewhere."
    m = t2_audit.mask(text)
    for w in ["Qualified", "qualified", "disclaimer", "Unqualified"]:
        assert w not in m


# ---------- graders ----------

def test_parse_answer():
    assert parse_answer('<think>x</think>```json\n{"value": 5}\n```') == {"value": 5}
    assert parse_answer('Sure: {"a": [1, {"b": 2}]} done') == {"a": [1, {"b": 2}]}
    assert parse_answer("no json") is None


def test_t1_grader_tolerance():
    assert graders.grade_t1({"value": 1004}, {"value": 1000})["score"] == 1.0
    g = graders.grade_t1({"value": 1010}, {"value": 1000})
    assert g["score"] == 0.0 and g["serious_error"]
    assert graders.grade_t1(None, {"value": 1})["serious_error_type"] == "invalid_json"


def test_t2_grader_serious_only_across_boundary():
    gold = {"opinion": "Qualified"}
    assert graders.grade_t2({"opinion": "Unqualified - No findings"}, gold)["serious_error"]
    assert not graders.grade_t2({"opinion": "Adverse"}, gold)["serious_error"]


def test_flag_grader():
    gold = {k: [] for k in t4_payroll.ANOMALY_KEYS}
    gold["ghost_employees"] = ["11111111"]
    valid = {"11111111", "22222222"}
    perfect = graders.grade_t4({**gold}, gold, valid)
    assert perfect["score"] == 1.0 and not perfect["serious_error"]
    miss = graders.grade_t4({k: [] for k in gold}, gold, valid)
    assert miss["serious_error"] and "missed_flag" in miss["serious_error_type"]
    fp = graders.grade_t4({**gold, "duplicate_id_numbers": ["22222222"]}, gold, valid)
    assert "clean_record_flagged" in fp["serious_error_type"]
    hall = graders.grade_t4({**gold, "duplicate_id_numbers": ["99999999"]}, gold, valid)
    assert "nonexistent_record_cited" in hall["serious_error_type"]


# ---------- end-to-end dry run with mock models ----------

def test_dry_run_end_to_end(tmp_path):
    import random

    env = {**os.environ, "LFE_DATA_ROOT": str(tmp_path), "PYTHONPATH": str(ROOT)}
    from lfe.build_datasets import record
    from lfe.common import write_jsonl

    recs = {"train": [], "heldout": []}
    for split, settings, n in [("train", TRAIN, 40), ("heldout", HELD, 12)]:
        for i in range(n):
            c = t4_payroll.generate(1, i, settings)
            p, a, why = t4_payroll.to_task(c)
            ids = [l.split(",")[0] for l in c["payroll_csv"].splitlines()[1:]]
            recs[split].append(record("t4_payroll", split, c["entity"], i, p, a, why, {"persal_nos": ids}))
        for i in range(n):
            facts = [{"financial_year_end.year": y, "item.code": "01", "item.label": "Irregular expenditure",
                      "amount": float(random.Random(f"{split}{i}{y}").randint(1, 10**7))} for y in (2022, 2023)]
            q = t1_uifw.make_questions(f"Test Muni {split} {i}", t1_uifw.normalise_rows(facts, "amount"), random.Random(i), 1)[0]
            recs[split].append(record("t1_uifw", split, f"TST{split}{i}", i, *q))
    (tmp_path / "datasets").mkdir()
    write_jsonl(tmp_path / "datasets" / "train.jsonl", recs["train"])
    write_jsonl(tmp_path / "datasets" / "heldout.jsonl", recs["heldout"])

    def run(*args):
        r = subprocess.run([sys.executable, "-m", *args], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout

    assert "passed" in run("lfe.leakage")
    for m in ["base", "adapted", "frontier", "frontier_fewshot"]:
        run("lfe.run_eval", "--model", m, "--dry-run")
    run("lfe.report", "--dry-run")
    report = (tmp_path / "results_dryrun" / "REPORT.md").read_text()
    assert report.startswith("# DRY RUN")
    assert "Where the adapted model loses" in report
    summary = (tmp_path / "results_dryrun" / "summary.csv").read_text()
    assert "qwen3.5-4b-lattanye-lora" in summary and "gpt-5.5-3shot" in summary
    assert (tmp_path / "results_dryrun" / "cost_vs_score.png").exists()
    # rerunning a finished setting is a no-op
    assert "already complete" in run("lfe.run_eval", "--model", "base", "--dry-run")

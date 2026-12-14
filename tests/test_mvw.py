"""Offline tests for the memory-vs-weights experiment (mvw/). Run: pytest tests/test_mvw.py -q"""
import json
import re
import random
from pathlib import Path

import pytest

from mvw import data, harness, rules
from mvw.memory import Memory
from mvw.reviewer import review_round, strip, visible
from mvw.run import make_examples, shuffled

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("mvw_data")
    info = data.build(d)
    return d, info


def line(code, orig, adj, act, label="x"):
    return rules.features({"item_code": code, "item_label": label, "original_budget": orig, "adjusted_budget": adj, "audited_actual": act})


def test_written_rules():
    assert rules.written(line("3800", 10e6, 10e6, 12e6))[0] == "escalate"          # R1
    assert rules.written(line("3800", 10e6, 10e6, 10.9e6))[0] == "clear"           # under 10%
    assert rules.written(line("0300", 10e6, 10e6, 8e6))[0] == "escalate"           # R2
    assert rules.written(line("0300", 10e6, 10e6, 8.6e6))[0] == "clear"            # 14% short
    assert rules.written(line("4100", None, 0.5e6, 1.2e6))[1] == "R3"


def test_hidden_practice_differs_by_institution():
    dep = line("3600", 10e6, 10e6, 12e6)
    assert rules.practice(dep, "A")[0] == "clear" and rules.practice(dep, "B")[0] == "escalate"
    staff = line("3100", 100e6, 100e6, 105e6)
    assert rules.written(staff)[0] == "clear" and rules.practice(staff, "A")[0] == "escalate"
    sc = line("0400", 10e6, 10e6, 8e6)   # 20% short: written escalates, B's practice clears
    assert rules.practice(sc, "A")[0] == "escalate" and rules.practice(sc, "B")[0] == "clear"


def test_build_is_deterministic_and_checksummed(built, tmp_path):
    d, info = built
    info2 = data.build(tmp_path)
    assert info["counts"] == info2["counts"]
    sums = json.loads((d / "heldout" / "CHECKSUMS.json").read_text())
    assert set(sums) == {"round_7.jsonl", "round_8.jsonl", "inst_b.jsonl"}
    for r in range(1, 7):
        assert info["counts"][f"round_{r}"]["cases"] == 300
        assert info["counts"][f"round_{r}"]["hidden_items"] > 100   # enough hidden practice to learn from


def test_institutions_and_years_are_separate(built):
    d, _ = built
    load = lambda p: [json.loads(l) for l in open(p)]
    a_ents = {c["entity"] for r in range(1, 7) for c in load(d / "stream" / f"round_{r}.jsonl")}
    b_ents = {c["entity"] for c in load(d / "heldout" / "inst_b.jsonl")}
    assert not a_ents & b_ents
    assert all(c["financial_year_end"] < 2024 for r in range(1, 7) for c in load(d / "stream" / f"round_{r}.jsonl"))
    assert all(c["financial_year_end"] == 2024 for r in (7, 8) for c in load(d / "heldout" / f"round_{r}.jsonl"))


def test_only_evalguard_reads_heldout():
    for p in (ROOT / "mvw").glob("*.py"):
        if p.name in ("evalguard.py", "data.py"):
            continue
        assert "heldout" not in p.read_text(), f"{p.name} mentions held-out data"


def test_reviewer_noise_and_hidden_flag(built):
    d, _ = built
    cases = [json.loads(l) for l in open(d / "stream" / "round_1.jsonl")]
    answers = {c["case_id"]: {"verdicts": {l["item_code"]: rules.written(l)[0] for l in c["lines"]}} for c in cases}
    rv = review_round(cases, answers, 300, 0.10, 0, 1)
    flips = [l["_flipped"] for x in rv for l in x["lines"]]
    assert 0.08 < sum(flips) / len(flips) < 0.12
    vis = [visible(x) for x in rv]
    assert not any(k.startswith("_") for x in vis for l in x["lines"] for k in l)
    assert not any(k in l for x in vis for l in x["case"]["lines"] for k in ("verdict", "rule", "item_kind"))


def test_memory_and_training_refuse_non_stream_cases(built, tmp_path):
    d, _ = built
    c = json.loads(open(d / "heldout" / "round_7.jsonl").readline())
    fake = {"case_id": c["case_id"], "round": 7, "case": strip(c), "lines": []}
    with pytest.raises(RuntimeError):
        Memory(tmp_path).add_reviews([fake])
    with pytest.raises(RuntimeError):
        make_examples([fake], random.Random(0))


def test_parse_normalises():
    case = {"lines": [{"item_code": "0300"}, {"item_code": "3100"}]}
    p = harness.parse('blah {"lines":[{"item_code":"300","verdict":"Escalate"},{"item_code":"3100","verdict":"maybe"}],"confidence":"0.7"}', case)
    assert p["verdicts"] == {"0300": "escalate", "3100": "missing"} and p["confidence"] == 0.7
    assert harness.parse("not json", case)["verdicts"]["0300"] == "missing"


def test_examples_preserve_labels(built):
    d, _ = built
    cases = [json.loads(l) for l in open(d / "stream" / "round_1.jsonl")][:20]
    answers = {c["case_id"]: {"verdicts": {l["item_code"]: "clear" for l in c["lines"]}} for c in cases}
    vis = [visible(x) for x in review_round(cases, answers, 20, 0.0, 0, 1)]
    exs = make_examples(vis, random.Random(0))
    assert len(exs) == 20 * 5
    truth = {x["case_id"]: {l["item_code"]: l["reviewer_verdict"] for l in x["lines"]} for x in vis}
    for e in exs:
        for it in json.loads(e["target"])["lines"]:
            assert truth[e["case_id"]][it["item_code"]] == it["verdict"]
    sh = shuffled(exs, random.Random(0))
    assert [json.loads(e["target"])["lines"][0]["item_code"] for e in sh] == [json.loads(e["target"])["lines"][0]["item_code"] for e in exs]


def test_prompt_has_no_labels(built):
    d, _ = built
    c = json.loads(open(d / "stream" / "round_1.jsonl").readline())
    txt = harness.prompt(strip(c))[1]["content"]
    for hid in ("HA1", "HA2", "HA3", "HB1", "non-cash", "Council watches"):
        assert hid not in txt

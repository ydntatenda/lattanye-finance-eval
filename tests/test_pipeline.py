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
    fake_adapter(tmp_path, "adapter_smoke")
    fake_adapter(tmp_path, "adapter")
    run("lfe.run_eval", "--model", "adapted", "--adapter-path", "adapter_smoke", "--probe", "5", "--dry-run")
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


# ---------- change 1: t2 drops the Opinion and Basis sections ----------

FAKE_REPORT = """Report of the auditor-general to the Free State Provincial Legislature and the council on Test Local Municipality
Report on the audit of the financial statements
Qualified opinion
I have audited the financial statements. In my opinion, except for the possible effects of the matter described,
the financial statements present fairly, in all material respects, the financial position.
Basis for qualified opinion
Property, plant and equipment
I was unable to obtain sufficient appropriate audit evidence for infrastructure assets.
Emphasis of matters
I draw attention to the matters below. My opinion is not modified in respect of these matters.
Material losses
Water losses of R12 million were incurred.
Report on the audit of compliance with legislation
Irregular expenditure of R40 million was not prevented, as required by section 62(1)(d) of the MFMA.
"""


def test_t2_excerpt_drops_opinion_and_basis_sections():
    ex = t2_audit.findings_excerpt(FAKE_REPORT)
    assert ex is not None and ex.startswith("Emphasis of matters")
    for leak in ["Qualified opinion", "Basis for", "except for", "present fairly", "unable to obtain"]:
        assert leak not in ex
    masked = t2_audit.mask(ex)
    assert "Irregular expenditure of R40 million" in masked


def test_t2_skips_report_when_sections_not_found():
    assert t2_audit.findings_excerpt("Some unrelated document text " * 50) is None
    no_next = FAKE_REPORT.split("Emphasis of matters")[0]
    assert t2_audit.findings_excerpt(no_next) is None
    assert t2_audit.to_task(no_next, "Qualified", ["Qualified"], "Test", 2023) is None


def test_t2_unqualified_heading_wording_also_removed():
    clean = FAKE_REPORT.replace("Qualified opinion\n", "Opinion\n").replace("Basis for qualified opinion", "Basis for opinion")
    ex = t2_audit.findings_excerpt(clean)
    assert ex is not None and ex.startswith("Emphasis of matters") and "Basis for" not in ex


def test_t2_samples_file_written(tmp_path, monkeypatch):
    from lfe import build_datasets
    monkeypatch.setattr(build_datasets, "DATASETS", tmp_path / "datasets")
    from lfe.build_datasets import record
    p, a, why = t2_audit.to_task(FAKE_REPORT, "Qualified", ["Qualified", "Unqualified - No findings"], "Test", 2023)
    rec = record("t2_audit", "heldout", "TST", 0, p, a, why, {"report_url": "https://example.test/r.pdf"})
    build_datasets.write_t2_samples({"heldout": [rec], "train": []})
    text = (tmp_path / "datasets" / "review" / "t2_samples.md").read_text()
    assert "label Qualified" in text and "Emphasis of matters" in text and "except for" not in text


# ---------- change 2: GPT-5.5 settings, finish_reason and truncation ----------

class _FakeCompletions:
    def __init__(self, finish="stop", reject_effort=False):
        self.calls, self.finish, self.reject = [], finish, reject_effort

    async def create(self, **kw):
        self.calls.append(kw)
        if self.reject:
            raise RuntimeError("Unsupported parameter: 'reasoning_effort'")
        from types import SimpleNamespace as NS
        return NS(usage=NS(prompt_tokens=100, completion_tokens=50),
                  choices=[NS(finish_reason=self.finish, message=NS(content='{"value": 1'))])


def _fake_backend(tmp_path, monkeypatch, **kw):
    from types import SimpleNamespace as NS
    from lfe import models
    monkeypatch.setattr(models, "RESULTS", tmp_path)
    b = models.OpenAIBackend.__new__(models.OpenAIBackend)
    b.cfg = {"eval": {"temperature": 0, "frontier_reasoning_effort": "medium"}, "budget": {"max_openai_usd": 100}}
    b.model, b.p_in, b.p_out = "gpt-5.5", 5 / 1e6, 30 / 1e6
    b.temperature_supported, b.reasoning_effort = True, "medium"
    b.spend_path = tmp_path / "openai_spend.json"
    comp = _FakeCompletions(**kw)
    b.client = NS(chat=NS(completions=comp))
    return b, comp


def test_frontier_sends_reasoning_effort_and_16k_limit(tmp_path, monkeypatch):
    b, comp = _fake_backend(tmp_path, monkeypatch, finish="length")
    task = {"task_id": "t1_uifw-heldout-00000", "task_type": "t1_uifw",
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}], "answer": {"value": 1.0}}
    rep = b.run([task])[0]
    assert comp.calls[0]["reasoning_effort"] == "medium"
    assert comp.calls[0]["max_completion_tokens"] == 16000
    assert rep["finish_reason"] == "length"
    from lfe.run_eval import make_row
    row = make_row("gpt-5.5-zeroshot", "gpt-5.5", "zero-shot", "full", task, rep, "")
    assert row["truncated"] == 1 and row["invalid_json"] == 0 and row["score"] == 0


def test_frontier_refuses_to_drop_reasoning_effort(tmp_path, monkeypatch):
    import pytest
    from lfe.common import GateError
    b, _ = _fake_backend(tmp_path, monkeypatch, reject_effort=True)
    task = {"task_id": "x", "task_type": "t1_uifw", "messages": [{"role": "system", "content": "s"},
                                                                {"role": "user", "content": "q"}]}
    with pytest.raises(GateError):
        b.run([task])


def test_invalid_json_without_truncation_is_counted_as_invalid():
    from lfe.run_eval import make_row
    task = {"task_id": "x", "task_type": "t1_uifw", "answer": {"value": 1.0}, "meta": {}}
    rep = {"text": "not json", "finish_reason": "stop", "input_tokens": 1, "output_tokens": 1,
           "latency_s": 0, "latency_note": "", "cost_usd": 0, "error": ""}
    row = make_row("m", "v", "s", "full", task, rep, "")
    assert row["invalid_json"] == 1 and row["truncated"] == 0


# ---------- change 3: adapter serving probe and text-only LoRA targets ----------

def test_lora_targets_exclude_non_text_modules():
    import re
    from lfe.train_lora import TARGET_MODULES
    assert re.fullmatch(TARGET_MODULES, "model.layers.3.self_attn.q_proj")
    assert re.fullmatch(TARGET_MODULES, "model.language_model.layers.5.mlp.down_proj")
    for n in ["model.visual.blocks.0.mlp.down_proj", "model.vision_tower.layers.0.self_attn.q_proj",
              "model.multi_modal_projector.linear_1", "lm_head",
              "model.language_model.layers.0.linear_attn.in_proj_qkvz", "model.language_model.layers.0.linear_attn.out_proj",
              "mtp.layers.0.self_attn.q_proj", "mtp.layers.0.mlp.up_proj", "model.visual.merger.mlp.gate_proj"]:
        assert not re.fullmatch(TARGET_MODULES, n), n


def test_lora_targets_on_qwen35_layout():
    """8 repeats of (3 DeltaNet + FFN, then 1 gated attention + FFN), plus a vision tower and MTP head."""
    from lfe.train_lora import selected_modules
    names = []
    for i in range(32):
        p = f"model.language_model.layers.{i}"
        if i % 4 == 3:
            names += [f"{p}.self_attn.{x}" for x in ("q_proj", "k_proj", "v_proj", "o_proj", "q_norm")]
        else:
            names += [f"{p}.linear_attn.{x}" for x in ("in_proj_qkvz", "in_proj_ba", "out_proj", "conv1d")]
        names += [f"{p}.mlp.{x}" for x in ("gate_proj", "up_proj", "down_proj")]
    names += [f"model.visual.blocks.{j}.attn.qkv" for j in range(4)] + [f"model.visual.blocks.{j}.mlp.up_proj" for j in range(4)]
    names += ["mtp.layers.0.self_attn.q_proj", "mtp.layers.0.mlp.down_proj", "lm_head"]
    sel = selected_modules(names)
    assert sum(".self_attn." in n for n in sel) == 8 * 4
    assert sum(".mlp." in n for n in sel) == 32 * 3
    assert not any(k in n for n in sel for k in ("linear_attn", "visual", "mtp", "lm_head"))


def test_vllm_runs_language_model_only(monkeypatch):
    import types
    calls = []

    class FakeLLM:
        def __init__(self, **kw):
            if "language_model_only" in kw and fake.reject:
                raise TypeError("__init__() got an unexpected keyword argument 'language_model_only'")
            calls.append(kw)

        def get_tokenizer(self):
            return None

    fake = types.SimpleNamespace(reject=False)
    vllm = types.ModuleType("vllm")
    vllm.LLM, vllm.SamplingParams = FakeLLM, lambda **kw: kw
    lora = types.ModuleType("vllm.lora.request")
    lora.LoRARequest = lambda *a: a
    monkeypatch.setitem(sys.modules, "vllm", vllm)
    monkeypatch.setitem(sys.modules, "vllm.lora", types.ModuleType("vllm.lora"))
    monkeypatch.setitem(sys.modules, "vllm.lora.request", lora)
    from lfe.common import load_config
    from lfe.models import VLLMBackend
    b = VLLMBackend(load_config(), "adapter_smoke")
    assert calls[-1]["language_model_only"] is True and calls[-1]["enable_lora"] and b.mode == "language-model-only"
    fake.reject = True
    b = VLLMBackend(load_config(), None)
    assert calls[-1]["limit_mm_per_prompt"] == {"image": 0, "video": 0} and "disabled" in b.mode


def test_forward_check_runs_before_smoke_training():
    s = (ROOT / "run_all.sh").read_text()
    assert s.index("--forward-check") < s.index("train_lora --smoke") < s.index("serve_smoke") < s.index("step train ")


def test_verify_flags_unsupported_model(monkeypatch):
    import types
    tf = types.ModuleType("transformers")
    tf.__version__ = "0.0-test"
    tf.AutoConfig = types.SimpleNamespace(from_pretrained=lambda _id: types.SimpleNamespace(model_type="qwen3", architectures=["X"]))
    monkeypatch.setitem(sys.modules, "transformers", tf)
    vl = types.ModuleType("vllm")
    vl.__version__ = "0.0-test"
    vl.ModelRegistry = types.SimpleNamespace(get_supported_archs=lambda: ["Y"])
    monkeypatch.setitem(sys.modules, "vllm", vl)
    from lfe.verify import model_support
    problems = model_support("Qwen/Qwen3.5-4B")
    assert any("expected qwen3_5" in p for p in problems)
    assert any("multimodal model loader" in p for p in problems)
    assert any("does not support" in p for p in problems)


def fake_adapter(root, name):
    """Stand-in adapter folder for dry runs (no weights)."""
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "adapter_config.json").write_text("{}")
    (d / "PROVENANCE.json").write_text(json.dumps({"hub_repo": "ydntatenda/test", "hub_commit": "abc123"}))


def test_probe_writes_nothing(tmp_path):
    env = {**os.environ, "LFE_DATA_ROOT": str(tmp_path), "PYTHONPATH": str(ROOT)}
    from lfe.build_datasets import record
    from lfe.common import write_jsonl
    rows = []
    for i in range(6):
        c = t4_payroll.generate(1, i, HELD)
        p, a, why = t4_payroll.to_task(c)
        ids = [l.split(",")[0] for l in c["payroll_csv"].splitlines()[1:]]
        rows.append(record("t4_payroll", "heldout", c["entity"], i, p, a, why, {"persal_nos": ids}))
    write_jsonl(tmp_path / "datasets" / "heldout.jsonl", rows)
    fake_adapter(tmp_path, "adapter")
    r = subprocess.run([sys.executable, "-m", "lfe.run_eval", "--model", "adapted", "--dry-run", "--probe", "5"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "probe passed" in r.stdout and r.stdout.count("score ") == 5
    assert not (tmp_path / "results_dryrun" / "runs").exists()
    assert "serve_smoke" in (ROOT / "run_all.sh").read_text().split("step train ")[0]


# ---------- change 4: environment provenance ----------

def test_env_snapshot(tmp_path):
    env = {**os.environ, "LFE_DATA_ROOT": str(tmp_path), "PYTHONPATH": str(ROOT)}
    subprocess.run([sys.executable, "-m", "lfe.env_snapshot"], cwd=ROOT, env=env, check=True, capture_output=True)
    text = (tmp_path / "results" / "environment.txt").read_text()
    assert "## nvidia-smi" in text and "## pip freeze" in text and "pyyaml" in text.lower()
    assert "pyyaml" in (tmp_path / "requirements.lock.txt").read_text().lower()
    setup = (ROOT / "setup.sh").read_text()
    assert "lfe.env_snapshot" in setup and "git commit" in setup


# ---------- change 5: config values ----------

def test_config_values(monkeypatch):
    # deploy-time GPU overrides are tested separately; this test checks config.yaml itself
    monkeypatch.delenv("LFE_GPU_TYPE", raising=False)
    monkeypatch.delenv("LFE_GPU_USD_PER_HOUR", raising=False)
    from lfe.common import load_config, unfilled
    cfg = load_config()
    assert not unfilled(cfg)
    f, g = cfg["models"]["frontier"], cfg["models"]["gpu"]
    assert (f["usd_per_1m_input_tokens"], f["usd_per_1m_output_tokens"]) == (5, 30)
    assert (g["type"], g["usd_per_hour"]) == ("H100 SXM 80GB", 4.014)
    assert cfg["hub"]["hf_adapter_repo"] == "ydntatenda/lattanye-finance-qwen-lora-v3"
    assert cfg["eval"]["frontier_reasoning_effort"] == "medium"
    assert cfg["budget"]["max_openai_usd"] == 250


# ---------- serving fallback: merge the adapter if vLLM cannot load it as LoRA ----------

def _setup_serving(tmp_path):
    from lfe.build_datasets import record
    from lfe.common import write_jsonl
    rows = []
    for split, settings in [("train", TRAIN), ("heldout", HELD)]:
        for i in range(6):
            c = t4_payroll.generate(2, i, settings)
            p, a, why = t4_payroll.to_task(c)
            ids = [l.split(",")[0] for l in c["payroll_csv"].splitlines()[1:]]
            rows.append(record("t4_payroll", split, c["entity"], i, p, a, why, {"persal_nos": ids}))
    write_jsonl(tmp_path / "datasets" / "train.jsonl", [r for r in rows if r["split"] == "train"])
    write_jsonl(tmp_path / "datasets" / "heldout.jsonl", [r for r in rows if r["split"] == "heldout"])
    fake_adapter(tmp_path, "adapter_smoke")
    fake_adapter(tmp_path, "adapter")


def _run(tmp_path, *args, fail_lora=False):
    env = {**os.environ, "LFE_DATA_ROOT": str(tmp_path), "PYTHONPATH": str(ROOT)}
    if fail_lora:
        env["LFE_FAKE_LORA_FAIL"] = "1"
    r = subprocess.run([sys.executable, "-m", *args], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_serving_falls_back_to_merged_weights(tmp_path):
    _setup_serving(tmp_path)
    out = _run(tmp_path, "lfe.run_eval", "--model", "adapted", "--adapter-path", "adapter_smoke",
               "--probe", "5", "--dry-run", fail_lora=True)
    assert "falling back to merged weights" in out
    sp = json.loads((tmp_path / "results_dryrun" / "serving_path.json").read_text())
    assert sp["path"] == "merged" and "cannot load LoRA" in sp["lora_error"]
    assert (tmp_path / "merged" / "adapter_smoke" / "MERGED.json").exists()
    # eval_adapted follows the same path, merging the full adapter
    _run(tmp_path, "lfe.run_eval", "--model", "adapted", "--dry-run", fail_lora=True)
    assert (tmp_path / "merged" / "adapter" / "MERGED.json").exists()
    rows = (tmp_path / "results_dryrun" / "runs" / "qwen3.5-4b-lattanye-lora.csv").read_text()
    assert "merge_and_unload" in rows
    prov = json.loads((tmp_path / "adapter" / "PROVENANCE.json").read_text())
    assert prov["serving_path"] == "merged" and prov["hub_commit"] == "abc123"
    for m in ["base", "frontier", "frontier_fewshot"]:
        _run(tmp_path, "lfe.run_eval", "--model", m, "--dry-run")
    _run(tmp_path, "lfe.report", "--dry-run")
    report = (tmp_path / "results_dryrun" / "REPORT.md").read_text()
    assert "Serving path for the adapted model: adapter merged into the base weights" in report


def test_serving_uses_lora_when_it_works(tmp_path):
    _setup_serving(tmp_path)
    _run(tmp_path, "lfe.run_eval", "--model", "adapted", "--adapter-path", "adapter_smoke", "--probe", "5", "--dry-run")
    assert json.loads((tmp_path / "results_dryrun" / "serving_path.json").read_text())["path"] == "lora"
    assert not (tmp_path / "merged").exists()
    _run(tmp_path, "lfe.run_eval", "--model", "adapted", "--dry-run")
    assert json.loads((tmp_path / "adapter" / "PROVENANCE.json").read_text())["serving_path"] == "lora"


def test_merged_weights_are_never_pushed():
    assert "merged/" in (ROOT / ".gitignore").read_text()
    train = (ROOT / "lfe" / "train_lora.py").read_text()
    assert "upload_folder(folder_path=str(out_dir)" in train and "merged" not in train
    merge = (ROOT / "lfe" / "merge_adapter.py").read_text()
    assert "upload" not in merge.replace("never uploaded", "").replace('"uploaded": False', "")


# ---------- pre-registered rule: drop t2_audit if it falls short ----------

def _built(n_t2_heldout):
    mk = lambda tt, n: [{"task_type": tt, "entity": f"{tt}{i}"} for i in range(n)]
    return {"t1_uifw": {"train": mk("t1_uifw", 5), "heldout": mk("t1_uifw", 5)},
            "t2_audit": {"train": mk("t2_audit", 5), "heldout": mk("t2_audit", n_t2_heldout)}}


def test_audit_task_dropped_below_threshold(tmp_path, monkeypatch):
    from lfe import build_datasets
    from lfe.common import load_config
    monkeypatch.setattr(build_datasets, "DATASETS", tmp_path)
    cfg = load_config()
    assert cfg["tasks"]["t2_drop_if_heldout_below"] == 80
    built = _built(79)
    d = build_datasets.apply_audit_rule(cfg, built)
    assert d["t2_audit"] == "dropped" and "t2_audit" not in built
    assert json.loads((tmp_path / "decisions.json").read_text())["t2_heldout_reports"] == 79


def test_audit_task_kept_at_threshold(tmp_path, monkeypatch):
    from lfe import build_datasets
    from lfe.common import load_config
    monkeypatch.setattr(build_datasets, "DATASETS", tmp_path)
    built = _built(80)
    assert build_datasets.apply_audit_rule(load_config(), built)["t2_audit"] == "kept" and "t2_audit" in built


def test_audit_task_dropped_when_build_fails(tmp_path, monkeypatch):
    from lfe import build_datasets
    from lfe.common import load_config
    monkeypatch.setattr(build_datasets, "DATASETS", tmp_path)
    built = {"t1_uifw": _built(0)["t1_uifw"]}
    d = build_datasets.apply_audit_rule(load_config(), built, t2_error="no report PDFs reachable")
    assert d["t2_audit"] == "dropped" and d["t2_build_error"] == "no report PDFs reachable"


def test_three_task_suite_still_meets_300():
    from lfe.common import load_config
    t = load_config()["tasks"]
    assert t["t1_uifw"]["heldout"] + t["t3_budget"]["heldout"] + t["t4_payroll"]["heldout"] >= 300


def test_hf_cache_on_the_volume():
    for f in ["setup.sh", "run_all.sh"]:
        assert 'export HF_HOME="${HF_HOME:-$PWD/.hf_cache}"' in (ROOT / f).read_text()


# ---------- shorter run: background GPT-5.5, per-model CSVs, training time guard ----------

def test_frontier_runs_in_background_and_is_awaited():
    s = (ROOT / "run_all.sh").read_text()
    bg = s.index("--model frontier_fewshot )")
    assert s.index("&\nFRONTIER_PID=$!") > bg
    assert bg < s.index("step eval_base") < s.index('wait "$FRONTIER_PID"') < s.index("step report")


def test_report_combines_per_model_csvs(tmp_path):
    env = {**os.environ, "LFE_DATA_ROOT": str(tmp_path), "PYTHONPATH": str(ROOT)}
    _setup_serving(tmp_path)
    for args in (["lfe.run_eval", "--model", "adapted", "--adapter-path", "adapter_smoke", "--probe", "3", "--dry-run"],
                 ["lfe.run_eval", "--model", "base", "--dry-run"], ["lfe.run_eval", "--model", "frontier", "--dry-run"],
                 ["lfe.run_eval", "--model", "adapted", "--dry-run"], ["lfe.report", "--dry-run"]):
        r = subprocess.run([sys.executable, "-m", *args], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    d = tmp_path / "results_dryrun"
    assert len(list((d / "runs").glob("*.csv"))) == 3
    combined = (d / "results.csv").read_text().splitlines()
    per_model = sum(len(p.read_text().splitlines()) - 1 for p in (d / "runs").glob("*.csv"))
    assert len(combined) - 1 == per_model


def test_training_time_guard_and_kernels_configured():
    from lfe.common import load_config
    assert load_config()["train"]["max_hours"] == 8   # v3: raised from 6, see PLAN_V3.md
    setup = (ROOT / "setup.sh").read_text()
    assert "flash-linear-attention" in setup and "causal-conv1d" in setup
    train = (ROOT / "lfe" / "train_lora.py").read_text()
    assert "estimated_hours" in train and "max_hours" in train


def test_gpu_can_be_set_at_deploy_time(monkeypatch):
    from lfe.common import load_config
    monkeypatch.setenv("LFE_GPU_TYPE", "A100 PCIe 80GB")
    monkeypatch.setenv("LFE_GPU_USD_PER_HOUR", "1.79")
    g = load_config()["models"]["gpu"]
    assert (g["type"], g["usd_per_hour"]) == ("A100 PCIe 80GB", 1.79)


# ---------- GPU work can start before the OpenAI key is in place ----------

def test_skip_frontier_does_not_require_openai_key(monkeypatch):
    from lfe import verify
    monkeypatch.delenv("LFE_SKIP_FRONTIER", raising=False)
    assert verify.required_env() == ["OPENAI_API_KEY", "HF_TOKEN"]
    monkeypatch.setenv("LFE_SKIP_FRONTIER", "1")
    assert verify.required_env() == ["HF_TOKEN"]


def test_openai_check_rejects_anthropic_key(monkeypatch):
    from lfe import verify
    from lfe.common import load_config
    monkeypatch.setenv("OPENAI_API_KEY", "sk-ant-api03-not-a-real-key")
    problems = verify.openai_check(load_config())
    assert problems and "Anthropic key" in problems[0]
    monkeypatch.delenv("OPENAI_API_KEY")
    assert "not set" in verify.openai_check(load_config())[0]


def test_skip_frontier_mode_and_run_frontier_script():
    s = (ROOT / "run_all.sh").read_text()
    assert 'if [[ "${LFE_SKIP_FRONTIER:-0}" == "1" ]]; then' in s
    # the report only runs once both GPT-5.5 baselines have finished
    assert s.index("-f .state/eval_frontier && -f .state/eval_frontier_fewshot") < s.index("step report")
    f = (ROOT / "run_frontier.sh").read_text()
    assert f.index("lfe.verify --openai-only") < f.index("--model frontier\n") < f.index("--model frontier_fewshot") < f.index("lfe.report")
    assert "datasets/heldout.jsonl" in f      # never builds a new suite; uses the one from phase 1
    assert "build_datasets" not in f and "train_lora" not in f
    for script in ["run_all.sh", "run_frontier.sh"]:
        assert subprocess.run(["bash", "-n", str(ROOT / script)]).returncode == 0


# ---------- eTenders OCDS returns HTTP 500 for large requests ----------

def test_ocds_splits_failing_windows_and_records_failed_days(tmp_path, monkeypatch):
    from datetime import date
    from lfe.sources import ocds
    monkeypatch.setattr(ocds, "RAW", tmp_path)
    monkeypatch.setattr(ocds.time, "sleep", lambda s: None)
    calls = []

    def fake_get(api, params):
        calls.append(params)
        a, b, size = params["dateFrom"], params["dateTo"], params["PageSize"]
        if a != b:
            raise ocds.RequestFailed("500")            # any multi-day window fails
        if a == "2024-01-03":
            raise ocds.RequestFailed("500")            # this day fails at every size
        if a == "2024-01-05" and size > 50:
            raise ocds.RequestFailed("500")            # this day works only with small pages
        return [{"ocid": f"{a}-{size}"}]

    monkeypatch.setattr(ocds, "_get", fake_get)
    failed = []
    rels = ocds.window("api", date(2024, 1, 1), date(2024, 1, 7), failed)
    assert failed == ["2024-01-03"]
    assert len(rels) == 6 and {"ocid": "2024-01-05-50"} in rels
    # too many failed days stops the build instead of quietly shrinking the dataset
    monkeypatch.setattr(ocds, "MAX_FAILED_DAY_SHARE", 0.0)
    import pytest
    from lfe.common import GateError
    with pytest.raises(GateError):
        ocds.releases("api", "2024-01-01", "2024-01-07")
    assert json.loads((tmp_path / "ocds" / "failed_days.json").read_text())["failed"] == ["2024-01-03"]


def test_ocds_registry_bulk_files_filtered_by_award_date(tmp_path, monkeypatch):
    import gzip
    from lfe.sources import ocds
    from lfe.tasks.t3_procurement import flatten_release
    monkeypatch.setattr(ocds, "RAW", tmp_path)
    rel = lambda ocid, d: {"ocid": ocid, "date": "2026-01-01T00:00:00Z", "buyer": {"id": "B1", "name": "Dept"},
                           "tender": {"tenderPeriod": {"startDate": "2023-05-01", "endDate": "2023-05-20"}},
                           "awards": [{"date": d, "value": {"amount": 500000}, "suppliers": [{"id": "S1", "name": "Co"}]}],
                           "parties": [{"big": "x" * 100}]}
    (tmp_path / "ocds_registry").mkdir()
    with gzip.open(tmp_path / "ocds_registry" / "2023.jsonl.gz", "wt") as f:
        f.write(json.dumps(rel("ocds-a", "2023-06-01T00:00:00Z")) + "\n")
        f.write(json.dumps(rel("ocds-b", "2022-12-01T00:00:00Z")) + "\n")      # before the window
        f.write(json.dumps({"releases": [rel("ocds-c", "2024-02-01")]}) + "\n")  # package form
    monkeypatch.setattr(ocds, "_download", lambda url, path: None)            # file already cached
    src = {"etenders_source": "registry", "ocds_registry_url": "u{period}", "ocds_registry_periods": [2023],
           "ocds_date_from": "2023-04-01", "ocds_date_to": "2025-03-31"}
    rels = ocds.load_releases(src)
    assert [r["ocid"] for r in rels] == ["ocds-a", "ocds-c"]
    assert "parties" not in rels[0]                                            # only the fields the task needs are kept
    assert len(flatten_release(rels[0])) == 1


# ---------- t3_budget replaced t3_procurement (2026-11-04, before any model ran) ----------

BUDGET_RULES = {"pct": 10, "min_zar": 1_000_000}


def _budget_cells():
    def c(code, label, atype, v):
        return {"item.code": code, "item.label": label, "amount_type.code": atype, "amount_type.label": "", "amount.sum": v}
    return [
        c("0200", "Property rates", "ADJB", 100e6), c("0200", "Property rates", "AUDA", 80e6),      # below by 20%
        c("2000", "Employee costs", "ADJB", 50e6), c("2000", "Employee costs", "AUDA", 60e6),       # above by 20%
        c("2100", "Bulk purchases", "ADJB", 5e6), c("2100", "Bulk purchases", "AUDA", 5.9e6),       # 18% but R0.9m: not flagged
        c("2200", "Repairs", "ADJB", 40e6), c("2200", "Repairs", "AUDA", 43e6),                     # 7.5%: not flagged
        c("2300", "Grants paid", "ADJB", 0.0), c("2300", "Grants paid", "AUDA", 2e6),               # zero budget, R2m spent: above
        c("2400", "Other", "AUDA", 9e6),                                                            # no adjusted budget: cannot be flagged
        c("2000", "Employee costs", "ORGB", 45e6),
    ]


def test_budget_variance_rules():
    from lfe.tasks import t3_budget
    rows = t3_budget.pivot(_budget_cells())
    assert rows["2000"]["original_budget"] == 45e6 and rows["2400"]["adjusted_budget"] is None
    assert t3_budget.compute_flags(rows, BUDGET_RULES) == {"above_budget": ["2000", "2300"], "below_budget": ["0200"]}
    prompt, ans, _ = t3_budget.to_task("Test Muni", 2024, rows, BUDGET_RULES)
    assert "2023/24" in prompt and "R1,000,000" in prompt and "10%" in prompt
    assert ans == t3_budget.compute_flags(rows, BUDGET_RULES)


def test_budget_amount_types_by_label_or_code():
    from lfe.tasks.t3_budget import amount_type_role
    assert amount_type_role("AUDA", "") == "audited_actual"
    assert amount_type_role("X", "Audited Actual") == "audited_actual"
    assert amount_type_role("X", "Adjusted Budget") == "adjusted_budget"
    assert amount_type_role("PAUD", "Pre-audit outcome") is None       # pre-audit figures are not the audited actual


def test_budget_grader_serious_errors():
    from lfe.graders import grade
    task = {"task_type": "t3_budget", "answer": {"above_budget": ["2000"], "below_budget": []},
            "meta": {"item_codes": ["0200", "2000", "2100"]}}
    assert grade(task, '{"above_budget": ["2000"], "below_budget": []}')["serious_error"] is False
    assert "missed_flag" in grade(task, '{"above_budget": [], "below_budget": []}')["serious_error_type"]
    assert "clean_record_flagged" in grade(task, '{"above_budget": ["2000", "2100"], "below_budget": []}')["serious_error_type"]
    assert "nonexistent_record_cited" in grade(task, '{"above_budget": ["2000", "9999"], "below_budget": []}')["serious_error_type"]


def test_t3_budget_builds_from_aggregates(tmp_path, monkeypatch):
    from lfe import build_datasets
    from lfe.common import load_config
    cfg = load_config()
    cfg["tasks"]["t3_budget"].update(train=3, heldout=1)
    cfg["tasks"]["heldout_fraction_of_entities"] = 0.3

    class FakeMM:
        def aggregate(self, cube, drilldown, cut=None, aggregates="amount.sum", pagesize=10_000):
            if drilldown == ["period_length.length"]:
                return [{"period_length.length": "month"}, {"period_length.length": "year"}]
            if drilldown == ["financial_year_end.year"]:
                assert cut == {"period_length.length": "year"}
                return [{"financial_year_end.year": 2023}, {"financial_year_end.year": 2024}]
            out = []
            for m in range(12):
                for k in range(12):
                    for at, v in [("ADJB", 10e6), ("AUDA", 10e6 + (k % 3 - 1) * 3e6)]:
                        out.append({"demarcation.code": f"M{m:02d}", "demarcation.label": f"Muni {m}", "amount_type.code": at,
                                    "amount_type.label": "", "item.code": f"{k:04d}", "item.label": f"Item {k}", "amount.sum": v})
            return out

    built = build_datasets.build_t3_budget(cfg, FakeMM())
    assert len(built["train"]) == 3 and len(built["heldout"]) == 1
    assert not {r["entity"] for r in built["train"]} & {r["entity"] for r in built["heldout"]}
    r = built["heldout"][0]
    assert r["task_type"] == "t3_budget" and len(r["meta"]["item_codes"]) == 12
    assert r["answer"]["above_budget"] and r["answer"]["below_budget"]


def test_task_types_after_replacement():
    from lfe.common import TASK_TYPES
    assert TASK_TYPES == ["t1_uifw", "t2_audit", "t3_budget", "t4_payroll"]
    assert "etenders" not in (ROOT / "lfe" / "check_sources.py").read_text().lower()
    assert "t3_budget" in (ROOT / "SERIOUS_ERRORS.md").read_text()


def test_verify_never_prints_token_in_remote():
    import re
    s = (ROOT / "lfe" / "verify.py").read_text()
    assert "re.sub(r'//[^/@]+@', '//', remote)" in s
    assert re.sub(r'//[^/@]+@', '//', "https://x-access-token:github_pat_ABC@github.com/o/r.git") == "https://github.com/o/r.git"


def test_sft_config_uses_integer_warmup_steps_and_names_unknown_args():
    import dataclasses
    import pytest
    from lfe.common import GateError, load_config
    from lfe.train_lora import make_sft_config, sft_kwargs
    tc = load_config()["train"]
    kw = sft_kwargs(tc, False, 2880, 1234)
    assert "warmup_ratio" not in kw
    # 2880 examples / (1 x 16) = 180 steps per epoch, times the configured epochs, 3% of that
    assert kw["warmup_steps"] == round(0.03 * 180 * tc["epochs"]) and isinstance(kw["warmup_steps"], int)
    assert sft_kwargs(tc, True, 2880, 1234)["warmup_steps"] == 1

    @dataclasses.dataclass
    class FakeSFTConfig:     # a release that dropped two of our arguments
        output_dir: str = ""
    with pytest.raises(GateError) as e:
        make_sft_config(FakeSFTConfig, kw)
    assert "warmup_steps" in str(e.value) and "eval_strategy" in str(e.value)


def test_report_reprices_qwen_rows_at_the_billed_gpu_price():
    from lfe.report import reprice_gpu
    rows = [{"model": "qwen3.5-4b-base", "latency_note": "batch wall time / tasks", "latency_s": "0.676", "cost_usd": 0.000749},
            {"model": "gpt-5.5-zeroshot", "latency_note": "per request", "latency_s": "9.0", "cost_usd": 0.02}]
    reprice_gpu(rows, 4.014)
    assert abs(rows[0]["cost_usd"] - 0.676 * 4.014 / 3600) < 1e-12
    assert rows[1]["cost_usd"] == 0.02



# ---------- v2: worked answers, format variety, fresh split, dev set ----------

def test_v3_config_is_a_fresh_draw():
    from lfe.common import SPLIT_SALT, load_config
    cfg = load_config()
    assert cfg["seed"] not in (1234, 20261105) and SPLIT_SALT == "lfe-split-v3" and cfg["experiment"]["worked_answers"]
    assert cfg["eval"]["qwen_max_tokens"] == 16000 and cfg["eval"]["max_model_len"] >= 16000 + 32000
    tr, he = cfg["payroll_generator"]["train"], cfg["payroll_generator"]["heldout"]
    for k in ("id_format", "account_format", "date_format"):
        assert isinstance(tr[k], list) and he[k] not in tr[k]      # held-out formats never seen in training
    assert "t2_audit" not in cfg["tasks"]["build"]


def test_budget_work_lines_agree_with_labels():
    from lfe.tasks import t3_budget
    rows = t3_budget.pivot(_budget_cells())
    prompt, ans, _, work = t3_budget.to_task("Test Muni", 2024, rows, BUDGET_RULES, with_work=True)
    said = {k: sorted(l.split(":")[0] for l in work.splitlines() if l.endswith(f"; {k}.")) for k in t3_budget.FLAG_KEYS}
    assert said == ans
    assert '"work": "...", "above_budget"' in prompt


def test_payroll_work_lines_agree_with_labels():
    import re
    settings = {**HELD, "id_format": "dotted", "account_format": "dotted", "date_format": "long"}
    for i in range(30):
        c = t4_payroll.generate(7, i, settings)
        p, ans, _, work = t4_payroll.to_task(c, with_work=True)
        flagged = sorted(l.split()[0] for l in work.splitlines() if l.endswith(": flag."))
        assert flagged == ans["paid_after_termination"]
        for pn in ans["ghost_employees"]:
            assert pn in work.splitlines()[1]
        assert "." in c["payroll_csv"].splitlines()[1]                 # dotted formats really used
        assert re.search(r"\d{1,2} [A-Z][a-z]+ \d{4}", c["payroll_csv"])  # long dates really used
        assert not re.search(r"\d{6}\.\d{4}\.\d{3}", work)              # work shows digits only


def test_payroll_training_formats_vary():
    from lfe.common import load_config
    tr = load_config()["payroll_generator"]["train"]
    seen = {t4_payroll.generate(5, i, tr)["formats"]["date"] for i in range(40)}
    assert seen == set(tr["date_format"])


def test_target_puts_work_first():
    from lfe.build_datasets import record
    r = record("t3_budget", "train", "M1", 0, "p", {"above_budget": ["1"], "below_budget": []}, "why", work="1: ...")
    assert list(json.loads(r["target"]))[:2] == ["work", "above_budget"]
    r = record("t3_budget", "train", "M1", 0, "p", {"above_budget": []}, "why")
    assert "work" not in json.loads(r["target"])


def test_dev_split_takes_training_entities_only():
    from lfe import build_datasets
    from lfe.common import load_config
    cfg = load_config()
    mk = lambda split, e: {"task_id": f"t1_uifw-{split}-{e}", "task_type": "t1_uifw", "entity": e, "split": split}
    built = {"t1_uifw": {"train": [mk("train", f"M{i}") for i in range(200)], "heldout": [mk("heldout", "H1")]}}
    dev = build_datasets.split_dev(cfg, built)
    assert 5 < len(dev) < 40
    assert not {r["entity"] for r in dev} & {r["entity"] for r in built["t1_uifw"]["train"]}
    assert all("-dev-" in r["task_id"] for r in dev) and built["t1_uifw"]["heldout"] == [mk("heldout", "H1")]



def test_parse_answer_accepts_newlines_inside_work():
    from lfe.common import parse_answer
    assert parse_answer('{"work": "0200: a\nb", "above_budget": ["0200"]}')["above_budget"] == ["0200"]


def test_api_errors_are_retried_and_never_scored(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv("LFE_DATA_ROOT", str(tmp_path))
    from lfe import common
    importlib.reload(common)
    from lfe import run_eval
    importlib.reload(run_eval)
    from lfe.build_datasets import record
    from lfe.common import write_jsonl
    ds = tmp_path / "datasets"
    write_jsonl(ds / "heldout.jsonl", [record("t1_uifw", "heldout", f"M{i}", i, "q", {"value": 1.0}, "r") for i in range(4)])
    calls = {"n": 0}

    class Flaky:
        def run(self, tasks, shots=None):
            calls["n"] += 1
            return [{"task_id": t["task_id"], "text": '{"value": 1}', "input_tokens": 1, "output_tokens": 1,
                     "latency_s": 0.1, "latency_note": "per request", "cost_usd": 0.0, "finish_reason": "stop",
                     "error": "Error code: 429 - Rate limit" if calls["n"] == 1 and t["task_id"].endswith("0") else ""}
                    for t in tasks]

    monkeypatch.setattr(run_eval, "backend", lambda *a, **k: (Flaky(), "gpt-5.5"))
    monkeypatch.setattr(run_eval.time, "sleep", lambda s: None)
    monkeypatch.setattr(run_eval, "fewshot_examples", lambda cfg: None)
    assert run_eval.main(["--model", "frontier"]) == 0
    import csv as _csv
    rows = list(_csv.DictReader(open(tmp_path / "results" / "runs" / "gpt-5.5-zeroshot.csv")))
    assert rows and all(r["error"] == "" and r["score"] == "1.0" for r in rows)

    class Broken(Flaky):
        def run(self, tasks, shots=None):
            return [{**r, "error": "Error code: 429"} for r in super().run(tasks, shots)]
    monkeypatch.setattr(run_eval, "backend", lambda *a, **k: (Broken(), "gpt-5.5"))
    import pytest
    from lfe.common import GateError
    with pytest.raises(GateError):
        run_eval.main(["--model", "frontier_fewshot"])
    assert not (tmp_path / "results" / "runs" / "gpt-5.5-3shot.csv").read_text().strip().splitlines()[1:]
    monkeypatch.delenv("LFE_DATA_ROOT")
    importlib.reload(common)
    importlib.reload(run_eval)



def test_dropped_share_counts_training_plus_validation():
    s = (ROOT / "lfe" / "train_lora.py").read_text()
    assert "n_all = len(train_rows) + len(val_rows)" in s and "MAX_DROPPED_SHARE * n_all" in s
    assert 148 <= 0.05 * (2880 + 320)        # the v2 case: 148 of 3,200 is 4.6%



def test_training_checkpoints_and_safe_attention():
    from lfe.common import load_config
    from lfe.train_lora import sft_kwargs
    tc = load_config()["train"]
    full, smoke = sft_kwargs(tc, False, 2752, 1), sft_kwargs(tc, True, 2752, 1)
    assert full["per_device_eval_batch_size"] == 1 and full["save_strategy"] == "steps" and full["save_steps"] == 50
    assert smoke["save_strategy"] == "no"
    s = (ROOT / "lfe" / "train_lora.py").read_text()
    assert "enable_cudnn_sdp(False)" in s and "resume_from_checkpoint" in s



def test_v3_payroll_work_lists_every_id_and_account_sorted():
    settings = {**HELD, "id_format": "dotted", "account_format": "dotted", "date_format": "long", "work_sorted_lists": True}
    for i in range(10):
        c = t4_payroll.generate(11, i, settings)
        p, ans, _, work = t4_payroll.to_task(c, with_work=True)
        lines = work.splitlines()
        ids = lines[2].split(": ", 1)[1].rstrip(".").split(", ")
        accts = lines[3].split(": ", 1)[1].rstrip(".").split(", ")
        assert lines[2].startswith("All paid ID numbers") and len(ids) == c["n_employees"] and ids == sorted(ids)
        assert lines[3].startswith("All paid account numbers") and len(accts) == c["n_employees"] and accts == sorted(accts)
        # every repeated ID in the sorted list is exactly a reported duplicate group
        rep = {x for j, x in enumerate(ids[1:]) if x == ids[j]}
        assert rep == {g.split(" paid to ")[0] for g in lines[4].split(": ", 1)[1].rstrip(".").split("; ") if " paid to " in g}
        assert "in sorted order" in p

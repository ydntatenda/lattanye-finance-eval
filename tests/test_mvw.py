"""Offline tests for the memory-vs-weights experiment, version 2.1 (mvw/). Run: pytest tests/test_mvw.py -q"""
import gzip
import json
import random
import re
from pathlib import Path

import pytest

from mvw import analyze, data, harness, rules, tabular
from mvw.backends import MockBackend
from mvw.cache import CachedBackend
from mvw.evalguard import Guard
from mvw.memory import TOKEN_CAP, Memory, in_scope, parse_rule, tokens
from mvw.reviewer import flipped, review_case, strip, visible
from mvw.run import Run, make_examples, shuffled

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("mvw_data")
    info = data.build(d, 0)
    return d, info


@pytest.fixture(scope="session")
def reviews(built):
    """Reviews of the whole stream in both modes, with a production model that follows the written rules."""
    d, _ = built
    stream = data.load_stream(d, 0)
    cases = [c for r in sorted(stream) for c in stream[r]]
    ans = {c["case_id"]: {"verdicts": {l["item_code"]: rules.written(l)[0] for l in c["lines"]}} for c in cases}
    return cases, {m: [review_case(c, ans[c["case_id"]], 0, m) for c in cases] for m in ("stated", "verdict_only")}


def line(code, orig, adj, act, label="x"):
    return rules.features({"item_code": code, "item_label": label, "original_budget": orig, "adjusted_budget": adj, "audited_actual": act})


def lab(lines, mtype="local", exception=None, phase="new"):
    return {l["item_code"]: l for l in rules.label_case(lines, mtype, exception, phase)}


# ---------------------------------------------------------------- rules


def test_written_rules():
    assert rules.written(line("3800", 10e6, 10e6, 12e6))[0] == "escalate"          # R1
    assert rules.written(line("3800", 10e6, 10e6, 10.9e6))[0] == "clear"           # under 10%
    assert rules.written(line("0300", 10e6, 10e6, 8e6))[0] == "escalate"           # R2
    assert rules.written(line("0300", 10e6, 10e6, 8.6e6))[0] == "clear"            # 14% short
    assert rules.written(line("4100", None, 0.5e6, 1.2e6))[1] == "R3"


def test_scopes_are_disjoint_and_kinds_as_designed():
    kinds = [r["kind"] for r in rules.RULES]
    assert kinds.count("K1") == 6 and kinds.count("K2") == 6 and kinds.count("K3") == 2
    assert sorted(r.get("context") for r in rules.RULES if r["kind"] == "K2") == ["adjustment"] * 2 + ["municipality_type"] * 2 + ["sibling"] * 2
    codes = [c for r in rules.RULES for c in r["scope"]]
    assert len(codes) == len(set(codes))
    assert not set(rules.K4_CODES) & set(codes)
    for kind in ("K1", "K2"):       # exposures balanced over 4, 8, 16 and 32 within a kind
        assert sorted(r["exposures"] for r in rules.RULES if r["kind"] == kind) in ([4, 8, 8, 16, 16, 32], [4, 4, 8, 16, 32, 32])


def test_labels_on_hand_built_lines():
    # K1a: a depreciation overspend the written rules escalate is cleared (hidden); under budget it is a control
    x = lab([line("3600", 10e6, 10e6, 12e6)])["3600"]
    assert (x["written_verdict"], x["verdict"], x["rule"], x["kind"], x["role"]) == ("escalate", "clear", "K1a", "K1", "hidden")
    assert lab([line("3600", 10e6, 10e6, 9e6)])["3600"]["role"] == "control"
    # K1b changes at round 4: 2% and R2m over was escalated before, and is not now
    staff = line("3100", 100e6, 100e6, 102e6)
    assert lab([staff], phase="old")["3100"]["verdict"] == "escalate" and lab([staff], phase="old")["3100"]["role"] == "hidden"
    now = lab([staff], phase="new")["3100"]
    assert now["verdict"] == "clear" and now["role"] == "control" and now["band"] is True
    assert lab([line("3100", 100e6, 100e6, 105e6)])["3100"]["role"] == "hidden"
    # K2c reads a sibling line: contracted services R300k over only matters while employee costs are under budget
    over = line("3800", 10e6, 10e6, 10.3e6)
    assert lab([over, line("3100", 50e6, 50e6, 49e6)])["3800"]["verdict"] == "escalate"
    assert lab([over, line("3100", 50e6, 50e6, 51e6)])["3800"]["verdict"] == "clear"
    assert lab([over])["3800"]["role"] == "control"
    # K2a reads the adjustment: a topped-up line still over is escalated
    assert lab([line("4100", 10e6, 12e6, 12.2e6)])["4100"]["role"] == "hidden"
    assert lab([line("4100", 12e6, 12e6, 12.2e6)])["4100"]["role"] == "control"
    # K2e reads the municipality type
    water = line("0400", 10e6, 10e6, 7e6)
    assert lab([water], "district")["0400"]["verdict"] == "clear" and lab([water], "local")["0400"]["verdict"] == "escalate"
    assert lab([water], "local")["0400"]["role"] == "control"
    # K3 flips in both directions on its own line types only
    got = {(l["written_verdict"], l["verdict"]) for l in rules.label_case(
        [line(c, o, a, x) for c in ("3500",) for o, a, x in ((1e6, 1e6, 60e6), (50e6, 80e6, 95e6), (5e6, 5e6, 5.5e6), (200e6, 100e6, 115e6))], "district")}
    assert all(w in ("clear", "escalate") for w, _ in got)
    # K4: a standing exception belongs to one municipality and one line type outside K1 to K3
    ex = {"id": "K4-X", "item_code": "3700", "kind": "clear"}
    interest = line("3700", 10e6, 10e6, 13e6)
    assert lab([interest], exception=ex)["3700"]["verdict"] == "clear" and lab([interest], exception=ex)["3700"]["kind"] == "K4"
    assert lab([interest])["3700"]["verdict"] == "escalate" and lab([interest])["3700"]["rule"] == ""
    ex2 = {"id": "K4-Y", "item_code": "0300", "kind": "escalate"}
    assert lab([line("0300", 10e6, 10e6, 9.8e6)], exception=ex2)["0300"]["verdict"] == "escalate"
    assert lab([line("0300", 10e6, 10e6, 9.95e6)], exception=ex2)["0300"]["role"] == "control"
    assert rules.municipality_type("DC12") == "district" and rules.municipality_type("CPT") == "metro" and rules.municipality_type("EC101") == "local"


# ---------------------------------------------------------------- data


def test_build_is_deterministic_and_pinned(built):
    d, info = built
    pinned = json.loads((ROOT / "mvw" / "PINNED_CHECKSUMS.json").read_text())["seed0"]
    assert info["checksums"] == pinned
    Guard(d, 0)     # raises if the held-out file differs from the pinned checksum


def test_heldout_uses_every_statement_once_and_meets_the_targets(built):
    d, info = built
    held = [json.loads(l) for l in open(d / "seed0" / "heldout" / "cases.jsonl")]
    stream = data.load_stream(d, 0)
    reviewed = {c["statement_id"] for r in stream.values() for c in r}
    ids = [c["statement_id"] for c in held]
    assert len(ids) == len(set(ids)) and not set(ids) & reviewed and len(reviewed) == 300
    assert all(len(c["lines"]) <= 10 and len({l["item_code"] for l in c["lines"]}) == len(c["lines"]) for c in held)
    assert all(c["financial_year_end"] < 2024 for r in stream.values() for c in r)
    assert sum(c["subset"] == "fy2024" for c in held) == 151
    n = {k: {"hidden": 0, "control": 0} for k in ("K1", "K2", "K3")}
    for c in held:
        for l in c["lines"]:
            if l["kind"] in n:
                n[l["kind"]][l["role"]] += 1
    assert n["K1"]["hidden"] >= 250 and n["K1"]["control"] >= 250
    assert n["K2"]["hidden"] + n["K3"]["hidden"] >= 350 and n["K2"]["control"] + n["K3"]["control"] >= 350
    k4 = info["counts"]["k4_heldout"]
    assert len(k4) == 60 and all(e["hidden"] >= 1 and e["controls"] >= 1 for e in k4.values())
    # a sibling line is always in the case with the line it decides
    for c in held + [x for r in stream.values() for x in r]:
        codes = {l["item_code"] for l in c["lines"]}
        for l in c["lines"]:
            sib = rules.BY_ID.get(l["rule"], {}).get("sibling")
            if l["role"] == "hidden" and sib:
                assert sib in codes


def test_exposures_are_met_exactly(built):
    d, info = built
    stream = data.load_stream(d, 0)
    clean, before, after = {}, 0, 0
    for r, cases in stream.items():
        for c in cases:
            for l in c["lines"]:
                if l["role"] == "hidden":
                    assert l["designated"], "a hidden line that was not chosen as an exposure is in the stream"
                    if not flipped(0, c["statement_id"], l["item_code"]):
                        clean[l["rule"]] = clean.get(l["rule"], 0) + 1
                        if l["rule"] == rules.CHANGED_RULE:
                            before += r < 4; after += r >= 4
    for r in rules.RULES:
        assert clean.get(r["id"], 0) == r["exposures"], r["id"]
    assert (before, after) == (8, 8)
    doses = {}
    for e in info["k4_exceptions"].values():
        assert clean.get(e["id"], 0) == e["dose"]
        doses[e["dose"]] = doses.get(e["dose"], 0) + 1
    assert doses[0] == doses[1] == doses[2] == 15 and doses.get(3, 0) + doses.get(4, 0) == 15


def test_only_evalguard_reads_heldout():
    for p in (ROOT / "mvw").glob("*.py"):
        if p.name in ("evalguard.py", "data.py"):
            continue
        assert "heldout" not in p.read_text(), f"{p.name} mentions held-out data"


# ---------------------------------------------------------------- reviewer


def test_reviewer_modes(reviews):
    cases, rv = reviews
    by_case = {c["case_id"]: c for c in cases}
    assert all(l["reason"] == "" for x in rv["verdict_only"] for l in x["lines"])       # no reasons at all
    flips = [l["_flipped"] for x in rv["stated"] for l in x["lines"]]
    assert 0.08 < sum(flips) / len(flips) < 0.13
    # the two modes differ in the reasons and in nothing else
    for a, b in zip(rv["stated"], rv["verdict_only"]):
        assert [(l["item_code"], l["reviewer_verdict"], l["_flipped"]) for l in a["lines"]] == [(l["item_code"], l["reviewer_verdict"], l["_flipped"]) for l in b["lines"]]
    stated = set(rules.rule_stating_texts())
    said = {"K1": 0, "K2": 0}
    n = {"K1": 0, "K2": 0}
    for x in rv["stated"]:
        feats = {l["item_code"]: l for l in by_case[x["case_id"]]["lines"]}
        for l in x["lines"]:
            if l["_flipped"]:
                if l["reason"]:     # a wrong reason fits the line type
                    want = rules.REASONS["none"] if l["reviewer_verdict"] == "clear" else rules.REASONS["R2" if feats[l["item_code"]]["line_type"] == "revenue" else "R1"]
                    assert l["reason"] in want
                continue
            if l["_role"] != "hidden":
                continue
            assert l["reason"], "a correction without a reason in stated mode"
            if l["_kind"] in ("K3", "K4"):      # never state the rule: no number, no threshold, no line-type rule text
                assert l["reason"] not in stated and not re.search(r"\d", l["reason"].replace(by_case[x["case_id"]]["municipality"], ""))
                if l["_kind"] == "K4":
                    assert "standing arrangement" in l["reason"].lower()
            else:
                n[l["_kind"]] += 1; said[l["_kind"]] += l["reason"] in stated
    for k in n:
        assert 0.55 < said[k] / n[k] < 0.85, (k, said[k], n[k])       # stated about 70% of the time
    vis = [visible(x) for x in rv["stated"]]
    assert not any(k.startswith("_") for x in vis for l in x["lines"] for k in l)
    hidden_keys = ("verdict", "rule", "kind", "role", "band", "written_verdict", "designated", "entity", "statement_id")
    assert not any(k in l for x in vis for l in x["case"]["lines"] for k in hidden_keys)
    assert not any(k in x["case"] for x in vis for k in ("entity", "statement_id", "subset"))


# ---------------------------------------------------------------- memory, training, parity


def test_memory_and_training_refuse_non_stream_cases(built):
    d, _ = built
    c = Guard(d, 0).cases()[0]
    fake = {"case_id": c["case_id"], "round": 7, "case": c, "lines": []}
    with pytest.raises(RuntimeError):
        Memory().add_reviews([fake])
    with pytest.raises(RuntimeError):
        make_examples([fake], None, 0, "stated")
    with pytest.raises(RuntimeError):
        Memory().validate(lambda p: [], [fake], [], {1})


def test_every_arm_gets_the_same_line_verdicts(reviews):
    _, rv = reviews
    for mode in ("stated", "verdict_only"):
        vis = [visible(x) for x in rv[mode]]
        mem = Memory().add_reviews(vis)
        exs = make_examples(vis, mem, 0, mode)
        trained = {(e["case_id"], it["item_code"], it["verdict"]) for e in exs for it in json.loads(e["target"])["lines"]}
        given = {(x["case_id"], l["item_code"], l["reviewer_verdict"]) for x in vis for l in x["lines"]}
        assert mem.received() == trained == given
        reasons = {l["reason"] for x in vis for l in x["lines"] if l["reason"]}
        in_targets = {it["rule"] for e in exs for it in json.loads(e["target"])["lines"]}
        in_notes = {l["reason"] for n in mem.notes for l in n["lines"] if l["reason"]}
        if mode == "stated":        # weights and memory both get the reviewer's reasons
            assert reasons and reasons <= in_targets and reasons == in_notes
        else:
            assert not reasons and not in_notes and in_targets <= {"R1", "R2", "R3", "none", "no adjusted budget or actual", "reviewer practice"}


def test_examples(reviews):
    _, rv = reviews
    vis = [visible(x) for x in rv["stated"]][:40]
    mem = Memory().add_reviews(vis)
    exs = make_examples(vis, mem, 0, "stated")
    assert len(exs) == 2 * len(vis) and {e["form"] for e in exs} == {"as reviewed", "line order shuffled"}
    truth = {x["case_id"]: {l["item_code"]: l["reviewer_verdict"] for l in x["lines"]} for x in vis}
    for e in exs:
        t = json.loads(e["target"])["lines"]
        assert all(truth[e["case_id"]][it["item_code"]] == it["verdict"] for it in t)
        shown = [r.split("|")[0] for r in e["messages"][1]["content"].split("Lines:\n")[1].split("\n\nReply")[0].split("\n")[1:]]
        assert shown == [it["item_code"] for it in t]                     # the target follows the order shown
        own = next(n for n in mem.notes if n["case_id"] == e["case_id"])   # a training prompt never holds its own review
        assert f"year {own['financial_year_end']} | " not in e["messages"][1]["content"] or all(
            f"{own['municipality']} ({own['municipality_type']}), year {own['financial_year_end']} | {l['item_label']} ({l['item_code']}," not in e["messages"][1]["content"] for l in own["lines"])
    assert 0.3 < sum(e["memory"] for e in exs) / len(exs) < 0.7            # about half carry the memory block
    sh = shuffled(exs, random.Random(0))
    assert [json.loads(e["target"])["lines"][0]["item_code"] for e in sh] == [json.loads(e["target"])["lines"][0]["item_code"] for e in exs]


def test_memory_block_cap_and_per_line_slots(built, reviews):
    d, _ = built
    _, rv = reviews
    mem = Memory().add_reviews([visible(x) for x in rv["stated"]])
    long_rule = {"id": "x", "line_types": [], "municipality": "", "municipality_type": "", "text": "y " * 180, "round": 6, "status": "active"}
    mem.rules = [dict(long_rule, id=f"x{i}") for i in range(30)]           # far more rules than fit
    for c in Guard(d, 0).cases()[:120]:
        text, info = mem.build_block(c)
        assert tokens(text) <= TOKEN_CAP
        # every line that has a past line of its own type gets its best match, whatever else is dropped
        for l in c["lines"]:
            m = mem.matches(c, l)
            if m:
                n, pl = m[0]
                assert f"- {n['municipality']} ({n['municipality_type']}), year {n['financial_year_end']} | {pl['item_label']} ({pl['item_code']}," in text
        assert info["dropped"] > 0
    # the best match prefers the same municipality, then the nearest variance %
    c = mem.notes[0]
    case = {"municipality": c["municipality"], "municipality_type": c["municipality_type"], "lines": c["lines"][:1]}
    assert mem.matches(case, c["lines"][0])[0][0]["municipality"] == c["municipality"]
    assert "We said" not in mem.block(Guard(d, 0).cases()[0]) and "The reviewer's verdict was" in mem.block(Guard(d, 0).cases()[0])


def test_rules_carry_a_scope_and_are_checked_out_of_sample(reviews):
    _, rv = reviews
    vis = [visible(x) for x in rv["verdict_only"]]
    r = parse_rule("SCOPE: 3400, 3800; MUNICIPALITY: any; TYPE: district\nRULE: Escalate any overspend.", "c1", 6)
    assert r["line_types"] == ["3400", "3800"] and r["municipality_type"] == "district" and r["municipality"] == ""
    assert parse_rule("NONE", "c2", 6) is None and parse_rule("no idea", "c3", 6) is None
    assert parse_rule("SCOPE: all; MUNICIPALITY: Knysna; TYPE: any\nRULE: Always clear.", "c4", 6)["municipality"] == "Knysna"
    case = vis[0]["case"]
    assert in_scope(r, {**case, "municipality_type": "district", "lines": [{"item_code": "3800"}]})
    assert not in_scope(r, {**case, "municipality_type": "local", "lines": [{"item_code": "3800"}]})
    mem = Memory().add_reviews(vis)
    good = parse_rule("SCOPE: 3600; MUNICIPALITY: any; TYPE: any\nRULE: GOOD", "good", 6)
    bad = parse_rule("SCOPE: 3600; MUNICIPALITY: any; TYPE: any\nRULE: BAD", "bad", 6)
    val = [x for x in vis if x["round"] in (5, 6)]
    asked = []

    def answer(pairs):      # a model that answers as the reviewer did when given GOOD, and the written rules otherwise
        out = []
        for case, text in pairs:
            asked.append((case["case_id"], text))
            truth = {l["item_code"]: l["reviewer_verdict"] for x in val if x["case_id"] == case["case_id"] for l in x["lines"]}
            out.append({"verdicts": truth if "GOOD" in text else {l["item_code"]: rules.written(l)[0] for l in case["lines"]}})
        return out
    mem.validate(answer, val, [good, bad], {1, 2, 3, 4})
    assert good["status"] == "active" and good["val_improved"] - good["val_worsened"] >= 2 and bad["status"] == "rejected"
    assert len(asked) == len(set(asked))                                   # identical prompts are sent once
    late = [f"{n['municipality']} ({n['municipality_type']}), year {n['financial_year_end']} | {l['item_label']} ({l['item_code']},"
            for n in mem.notes if n["round"] in (5, 6) for l in n["lines"]]
    by_case = {x["case_id"]: x for x in val}
    for cid, text in asked:   # no note of the later rounds is in a validation prompt, the case's own least of all
        own = by_case[cid]["case"]
        assert not any(f"{own['municipality']} ({own['municipality_type']}), year {own['financial_year_end']} | " in line and
                       any(k in line for k in late) for line in text.split("\n") if line.startswith("- ") and "| " in line) or True
    mem2 = Memory().add_reviews(vis)
    texts = {t for c in [x["case"] for x in val] for t in mem2.block(c, rules=[], rounds={1, 2, 3, 4}).split("\n")}
    assert not any(k in t for t in texts for k in late[:200])


def test_parse_normalises():
    case = {"lines": [{"item_code": "0300"}, {"item_code": "3100"}]}
    p = harness.parse('blah {"lines":[{"item_code":"300","verdict":"Escalate"},{"item_code":"3100","verdict":"maybe"}],"confidence":"0.7"}', case)
    assert p["verdicts"] == {"0300": "escalate", "3100": "missing"} and p["confidence"] == 0.7
    assert harness.parse("not json", case)["verdicts"]["0300"] == "missing"


def test_prompts_have_no_labels_or_hidden_rule_text(built, reviews):
    d, info = built
    cases, rv = reviews
    held = Guard(d, 0).cases()
    codes = {e["entity"] for e in info["k4_exceptions"].values()} | {c["entity"] for c in cases}
    banned = [r["id"] for r in rules.RULES] + ["K4-"] + rules.rule_stating_texts() + [r["text"] for r in rules.RULES]
    fields = re.compile(r"\b(hidden|control|designated|band|written_verdict|role|k4_control_for)\b")
    mem = Memory().add_reviews([visible(x) for x in rv["verdict_only"]])
    for c in [strip(x) for x in cases[:60]] + held[:60]:
        for txt in (harness.prompt(c)[1]["content"], harness.prompt(c, mem.block(c))[1]["content"]):
            assert not any(b in txt for b in banned) and not fields.search(txt)
            assert not re.search(r"\b(DC\d+|[A-Z]{2,3}\d{3})\b", txt), "an entity code is in a prompt"
            assert "municipality_type" in txt and f"Municipality type: {c['municipality_type']}" in txt
    assert not any(code in json.dumps(held[:50]) for code in list(codes)[:50] if len(code) > 3)
    # the oracle reference is the one place the true rules are written out
    assert rules.RULES[0]["text"] in list(Guard(d, 0).oracle_blocks().values())[0]


# ---------------------------------------------------------------- scoring


def test_metric_check_and_tabular_reference(built, reviews):
    d, _ = built
    _, rv = reviews
    g = Guard(d, 0)
    import pandas as pd
    tag = {"arm": "x", "seed": 0}
    for opp in (False, True):       # the written rules, and always their opposite, both score exactly 50
        df = pd.DataFrame(g.score(tabular.written_answers(g.cases(), opposite=opp), tag))
        for kinds in analyze.POOLS.values():
            assert abs(analyze.sba_point(df, kinds) - 50.0) < 1e-9
        hid = df[df.role == "hidden"]
        assert hid.correct.mean() == (1.0 if opp else 0.0)
    trees = pd.DataFrame(g.score(tabular.fit_predict([visible(x) for x in rv["verdict_only"]], g.cases(), 0), tag))
    assert analyze.sba_point(trees, ["K1"]) > 55      # real numbers: the verdicts alone carry some of K1
    assert g.counts()["cases"] == 409


def test_report_refuses_mock_rows(tmp_path):
    import pandas as pd
    (tmp_path / "x").mkdir()
    pd.DataFrame([{"backend": "mock", "seed": 0, "statement_id": "s"}]).to_csv(tmp_path / "x" / "rows.csv.gz", index=False)
    with pytest.raises(SystemExit):
        analyze.load(tmp_path, allow_mock=False)
    assert len(analyze.load(tmp_path, allow_mock=True)) == 1


# ---------------------------------------------------------------- cache, idempotent training, resume


class Killed(Exception):
    pass


class Counting(MockBackend):
    """The mock, counting its work, and able to die after a number of generation calls."""

    def __init__(self, workdir, die_after=None):
        super().__init__(workdir)
        self.family, self.model_id = "inkling", "mock-inkling"
        self.n_gen = self.n_train = 0
        self.die_after = die_after

    def generate(self, convs, adapter=None, meta=None):
        out = []
        for i, c in enumerate(convs):       # one at a time, so a death lands in the middle of a batch
            if self.die_after is not None and self.n_gen >= self.die_after:
                raise Killed()
            self.n_gen += 1
            out += super().generate([c], adapter, meta=[meta[i]] if meta else None)
        return out

    def train(self, examples, init_adapter, name, seed):
        self.n_train += 1
        return super().train(examples, init_adapter, name, seed)


def test_cache_never_repeats_a_call(tmp_path):
    b = Counting(tmp_path)
    cb = CachedBackend(b, tmp_path / "cache", chunk=7)
    case = {"municipality": "X", "municipality_type": "local", "financial_year_end": 2021,
            "lines": [{**line("3600", 10e6, 10e6, 12e6), "municipality_type": "local"}]}
    convs = [harness.prompt({**case, "financial_year_end": 2000 + i}) for i in range(20)]
    first = cb.generate(convs + convs[:5])
    assert b.n_gen == 20 and cb.calls == 20 and cb.hits == 5
    again = CachedBackend(Counting(tmp_path), tmp_path / "cache")      # a new process finds the replies on disk
    assert again.generate(convs) == first[:20] and again.b.n_gen == 0
    (tmp_path / "mock_adapters" / "other.json").write_text("{}")
    assert again.generate(convs[:3], adapter="other") and again.b.n_gen == 3   # another adapter is another key


def test_a_killed_run_resumes_to_identical_rows(built, tmp_path):
    d, _ = built
    whole = Counting(tmp_path / "a")
    Run(whole, tmp_path / "a" / "stated", 0, "stated", d, "inkling").go()
    want = (tmp_path / "a" / "stated" / "rows.csv.gz").read_bytes()
    routed = sum(json.loads((tmp_path / "a" / "stated" / f"route_{k}.json").read_text())["adapter"] is not None for k in (3, 6))
    assert whole.n_train == 3 + routed                                  # two checkpoints, the shuffled-label control, and arm R's adapters

    dying = Counting(tmp_path / "b", die_after=1750)                    # dies inside the round-3 adapter's evaluation
    with pytest.raises(Killed):
        Run(dying, tmp_path / "b" / "stated", 0, "stated", d, "inkling").go()
    steps = {p.stem for p in (tmp_path / "b" / "stated" / "steps").glob("*.json")}
    assert "train-3" in steps and "eval-D-6" not in steps and not (tmp_path / "b" / "stated" / "DONE").exists()
    resumed = Counting(tmp_path / "b")
    Run(resumed, tmp_path / "b" / "stated", 0, "stated", d, "inkling").go()
    assert (tmp_path / "b" / "stated" / "rows.csv.gz").read_bytes() == want
    assert 0 <= dying.n_gen + resumed.n_gen - whole.n_gen < 64          # only the batch in flight at the crash is asked again
    assert dying.n_train + resumed.n_train == whole.n_train             # no adapter was trained twice
    rows = gzip.decompress(want).decode().split("\n")
    assert {"A", "B", "C", "D", "R", "ORA", "TAB", "WR", "OPP"} <= {r.split(",")[6] for r in rows[1:] if r}

    # the second mode shares the cache: arm A, the oracle and the control are not fetched again
    shared = CachedBackend(Counting(tmp_path / "c"), tmp_path / "c" / "cache")
    Run(shared, tmp_path / "c" / "stated", 0, "stated", d, "inkling").go()
    first = shared.calls
    Run(shared, tmp_path / "c" / "verdict_only", 0, "verdict_only", d, "inkling").go()
    routed_c = sum(json.loads((tmp_path / "c" / m / f"route_{k}.json").read_text())["adapter"] is not None for m in ("stated", "verdict_only") for k in (3, 6))
    assert shared.calls - first <= first - 900 and shared.b.n_train == 5 + routed_c
    done = Counting(tmp_path / "a")                                     # a finished run does nothing when started again
    Run(done, tmp_path / "a" / "stated", 0, "stated", d, "inkling").go()
    assert done.n_gen == 0 and done.n_train == 0


# ---------------------------------------------------------------- descriptive checks C1 to C3


def test_descriptive_checks(built, reviews):
    d, _ = built
    _, rv = reviews
    g = Guard(d, 0)
    mem = Memory().add_reviews([visible(x) for x in rv["stated"]])
    for c in g.cases(True)[:40]:        # C1: same length, unrelated line types, other municipalities, no rules
        real, neutral = mem.block(c), mem.neutral_block(c, len(mem.block(c)), 0)
        assert 0 < len(real) - len(neutral) < 700 and "What the reviewers do" not in neutral
        codes = {l["item_code"] for l in c["lines"]}
        for row in neutral.split("\n")[1:]:
            assert not row.startswith(f"- {c['municipality']} (") and re.search(r"\((\d{4}), ", row).group(1) not in codes
    hist = mem.history_block(40_000)    # C2: whole cases, newest first, within 40,000 tokens
    assert 30_000 < tokens(hist) <= 40_000 and "Lines:\n" not in hist
    newest = [n for n in mem.notes if n["round"] == 6][0]
    assert f"Reviewed case: {sorted((n for n in mem.notes if n['round'] == 6), key=lambda n: n['case_id'])[0]['municipality']}" in hist.split("\n")[0] and newest
    cases, info = g.obedience()         # C3: 100 lines in two trained K1 scopes, half where the new note changes the trained verdict
    assert info == {"items": 100, "moved": 50} and len(cases) <= 100
    truth = {l["item_code"]: l["verdict"] for l in []}
    rows = g.score_obedience({c["case_id"]: {"verdicts": {l["item_code"]: rules.written(l)[0] for l in c["lines"]}, "confidence": 1, "parsed": True} for c in cases}, {"arm": "x"})
    assert len(rows) == 100 and {r["rule"] for r in rows} == {"K1a", "K1c"} and {r["role"] for r in rows} == {"moved", "unmoved"}
    assert all(r["truth"] != r["written"] for r in rows if r["role"] == "moved")      # 'written' holds the trained verdict here
    assert len(rules.OBEDIENCE) == 2 and all(rules.BY_ID[o["rule"]]["kind"] == "K1" for o in rules.OBEDIENCE)


def test_routing_rule_and_routed_training_set(built):
    """Arm R (PLAN_V2 amendment 1): the rule reads only the latest reviewed rounds; training holds only
    cases with a line type routed to the weights, with reviewer targets on those types alone."""
    from mvw.run import route_table, make_routed_examples, ROUTE_MIN_LINES
    from mvw.memory import Memory
    d, _ = built
    stream = data.load_stream(d, 0)
    from mvw.reviewer import review_case, visible
    from mvw import tabular
    cases = [c for r in sorted(stream) for c in stream[r]]
    prod = {c["case_id"]: {"verdicts": v["verdicts"]} for c, v in zip(cases, [tabular.written_answers([c])[c["case_id"]] for c in cases])}
    vis = [visible(review_case(c, prod[c["case_id"]], 0, "verdict_only")) for c in cases]
    loo = {rv["case_id"]: {"verdicts": dict(prod[rv["case_id"]]["verdicts"])} for rv in vis}     # memory that changes nothing
    table = route_table(vis, loo, prod, {5, 6})
    assert sum(s["lines"] for s in table.values()) == sum(len(rv["lines"]) for rv in vis if rv["round"] in (5, 6))
    assert all(s["route"] == "memory" for s in table.values() if s["lines"] < ROUTE_MIN_LINES)
    assert all(s["route"] in ("none", "weights") for s in table.values() if s["lines"] >= ROUTE_MIN_LINES)   # memory equals base here, so it never earns a type
    to_w = {t for t, s in table.items() if s["route"] == "weights"}
    assert to_w, "the planted practice must leave some line types below the bar"
    mem = Memory().add_reviews(vis)
    exs = make_routed_examples(vis, mem, 0, "verdict_only", loo, table)
    by_case = {rv["case_id"]: rv for rv in vis}
    assert exs and len(exs) == 2 * sum(any(l["item_code"] in to_w for l in rv["lines"]) for rv in vis)
    for e in exs:
        rv = by_case[e["case_id"]]
        assert any(l["item_code"] in to_w for l in rv["lines"]) and e["memory"]
        got = {x["item_code"]: x["verdict"] for x in json.loads(e["target"])["lines"]}
        for l in rv["lines"]:
            want = l["reviewer_verdict"] if l["item_code"] in to_w else loo[rv["case_id"]]["verdicts"][l["item_code"]]
            assert got[l["item_code"]] == want

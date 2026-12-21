"""Offline tests for the asking experiment (mvw/ask.py, mvw/ask_ideal.py, mvw/PLAN_ASK.md).
Run: pytest tests/test_ask.py -q"""
import ast
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mvw import analyze, ask, ask_ideal, data, evalguard, rules
from mvw.ask_ideal import CUM, OVERALL, ROUNDS, Learner, budget_to, fixed_order, infogain_order, pools, reviewed_at
from mvw.reviewer import review_case, visible
from mvw.run import Run
from test_mvw import Counting, Killed, built  # noqa: F401  (built is a fixture)

ROOT = Path(__file__).resolve().parent.parent
LABEL_KEYS = ("verdict", "rule", "kind", "role", "band", "written_verdict", "designated", "entity", "statement_id", "subset")


@pytest.fixture(scope="session")
def pool_and_reviews(built):
    d, _ = built
    stream = data.load_stream(d, 0)
    raw = {c["case_id"]: review_case(c, {"verdicts": {}}, 0, "verdict_only") for r in sorted(stream) for c in stream[r]}
    return stream, pools(stream), raw


@pytest.fixture(scope="session")
def whole(built, tmp_path_factory):
    """One uninterrupted mock run of the headline mode with all four policies."""
    d, _ = built
    base = tmp_path_factory.mktemp("ask_whole")
    b = Counting(base)
    ask.Ask(b, base / "ask" / "verdict_only", 0, "verdict_only", d, "inkling").go()
    return d, base, b


# ---------------------------------------------------------------- what a policy may read


def test_selection_reads_only_the_pool_columns_and_reviews_of_chosen_cases(pool_and_reviews, monkeypatch):
    _, pool, raw = pool_and_reviews
    for cases in pool.values():        # the pool a policy sees holds the calculator's columns and nothing else
        assert not any(k in c for c in cases for k in LABEL_KEYS) and not any(k in l for c in cases for l in c["lines"] for k in LABEL_KEYS)

    def bomb(*a, **k):
        raise AssertionError("selection opened the evaluation cases")
    monkeypatch.setattr(evalguard.Guard, "__init__", bomb)
    asked = []

    def reveal(cid):
        asked.append(cid)
        rv = visible(raw[cid])
        assert not any(k.startswith("_") for l in rv["lines"] for k in l)
        return rv
    order = infogain_order(pool, reveal)
    assert asked == order[1] + order[2]                 # a review is handed over only for the case just chosen, once
    assert fixed_order("PASSIVE", pool, 0) and fixed_order("RANDOM", pool, 0) and len(asked) == 300     # these two never ask for a review

    # reviews the policy has not chosen cannot move its choices: corrupt every review outside the first selection round
    first = set(order[1][:ROUNDS[0]])

    def lying(cid):
        rv = visible(raw[cid])
        if cid in first:
            return rv
        return {**rv, "lines": [{**l, "reviewer_verdict": "clear" if l["reviewer_verdict"] == "escalate" else "escalate"} for l in rv["lines"]]}
    other = infogain_order(pool, lying)
    assert other[1][:ROUNDS[0] + 1] == order[1][:ROUNDS[0] + 1] and other[1] != order[1]
    # a phase 2 choice in selection round 1 reads phase 1 round 1 only: corrupting later phase 1 reviews leaves it alone
    assert other[2][0] == order[2][0]


def test_only_the_written_rules_reach_the_template_learner():
    """INFOGAIN's templates hold no planted constant and never look up which line types carry a rule."""
    tree = ast.parse((ROOT / "mvw" / "ask_ideal.py").read_text())
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "rules"}
    assert used == {"written"}, used
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not names & {"RULES", "SCOPE", "BY_ID", "K3", "K4_CODES", "HIDDEN_REASONS", "CHANGED_RULE", "label_case", "k3_score", "oracle_text"}
    src = (ROOT / "mvw" / "ask.py").read_text()
    assert "rules" not in {n.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Name)}


def test_infogain_templates_contain_no_planted_constants(pool_and_reviews):
    _, pool, _ = pool_and_reviews
    planted = {abs(float(n.value)) for n in ast.walk(ast.parse((ROOT / "mvw" / "rules.py").read_text()))
               if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool) and n.value != 0}
    assert {1.0, 3.0, 5.0, 10.0, 100_000.0, 250_000.0, 500_000.0, 1_000_000.0, 1.4, 1.6} <= planted
    learner = Learner(pool)
    bars = set()
    for T in learner.types.values():
        tpl = T["tpl"]
        bars |= {abs(x) for s in (1, -1) for part in tpl["bars"][s] for x in part} | {abs(x) for s in (1, -1) for x in tpl["adj"][s]}
    bars -= {0.0, math.inf}                 # 'no bar' on each column
    assert len(bars) > 500
    assert not any(math.isclose(b, p, rel_tol=1e-6) for b in bars for p in planted)
    # the same families for every line type: a type inside a planted rule's scope and one outside are built by the same call
    for t in ("3600", "0300"):
        T = learner.types[t]
        assert set(T["tpl"]) == {"bars", "adj", "siblings"} and t not in T["tpl"]["siblings"] and abs(np.exp(T["logp"]).sum() - 1) < 1e-9


# ---------------------------------------------------------------- the learner


def test_the_learner_learns_a_template_rule_and_asks_where_it_is_unsure(pool_and_reviews):
    stream, pool, raw = pool_and_reviews
    learner = Learner(pool)
    g0 = learner.gains(1)
    assert g0.min() >= -1e-9 and g0.max() > 0
    order = learner.run(lambda cid: visible(raw[cid]), fixed_order("PASSIVE", pool, 0))
    assert order == fixed_order("PASSIVE", pool, 0)
    # after every pool case is reviewed, the learner answers the pool's own depreciation lines (K1a: never escalate an
    # overspend, a rule inside the template families) as the practice has them, far better than the written rules do
    cases = pool[1] + pool[2]
    ans = learner.answers(cases, len(ROUNDS) - 1)
    truth = {(c["case_id"], l["item_code"]): (l["verdict"], l["written_verdict"]) for r in stream.values() for c in r for l in c["lines"]}
    hit = [(ans[c["case_id"]]["verdicts"]["3600"] == truth[(c["case_id"], "3600")][0], truth[(c["case_id"], "3600")][1] == truth[(c["case_id"], "3600")][0])
           for c in cases if any(l["item_code"] == "3600" for l in c["lines"])]
    assert np.mean([h for h, _ in hit]) > 0.95 > np.mean([w for _, w in hit])
    assert all(set(a["verdicts"].values()) <= {"escalate", "clear"} for a in ans.values())
    # once every case is reviewed nothing is left to gain from asking again about a settled line type
    assert learner.gains(2).sum() < g0.sum()


def test_the_posterior_matches_a_direct_calculation(pool_and_reviews):
    """Merging candidates, the phase-change step and the answers are checked against the same
    calculation done the long way, candidate by candidate, on two line types."""
    stream, pool, raw = pool_and_reviews
    learner = Learner(pool)
    order = learner.run(lambda cid: visible(raw[cid]), fixed_order("RANDOM", pool, 0))
    cases = pool[1] + pool[2]
    j = 1
    seen = {ph: set(order[ph][:CUM[j]]) for ph in (1, 2)}
    pred = learner.predictive(cases, j)
    for t in ("4200", "3500"):
        a = ask_ideal.columns(cases)[t]
        m, w = ask_ideal.predictions(learner.types[t]["tpl"], a)
        assert abs(w.sum() - 1) < 1e-9 and m.shape[0] == len(w) > 3000
        ll = {1: np.zeros(len(w)), 2: np.zeros(len(w))}
        for col, i in enumerate(a["case"]):
            cid = cases[i]["case_id"]
            ph = 1 if i < len(pool[1]) else 2
            if cid in seen[ph]:
                said = next(l["reviewer_verdict"] for l in raw[cid]["lines"] if l["item_code"] == t) == "escalate"
                ll[ph] += np.where(m[:, col] == said, math.log(0.9), math.log(0.1))
        p1 = w * np.exp(ll[1])
        p2 = (0.9 * p1 / p1.sum() + 0.1 * w) * np.exp(ll[2])
        direct = (p2 / p2.sum()) @ m
        assert np.array_equal(pred[t][0], a["case"]) and np.allclose(pred[t][1], direct, atol=1e-9)


def test_budget_to_target_and_the_three_readings():
    assert np.allclose(budget_to(60, [50, 55, 65, 70]), math.exp((math.log(60) + math.log(120)) / 2))      # halfway between 60 and 120 on log budget
    assert np.allclose(budget_to(40, [50, 55, 65, 70]), 30)                                                   # already there at the smallest budget
    assert np.isnan(budget_to(80, [50, 55, 65, 70])[0])                                                       # not reached
    assert np.allclose(budget_to(60, [50, 62, 55, 70]), budget_to(60, [50, 62, 62, 70]))                      # the first crossing counts
    two = budget_to(np.array([60.0, 80.0]), np.array([[50, 50], [55, 55], [65, 65], [70, 70]]))
    assert two[0] > 60 and np.isnan(two[1])
    assert ask.reading(2.5, 1.2, 4.0, 0.0) == "supported"
    assert ask.reading(2.5, 0.9, 4.0, 0.0) == "not supported"          # the interval includes 1
    assert ask.reading(0.8, 0.5, 0.95, 0.0) == "not supported"         # INFOGAIN needs more
    assert ask.reading(1.5, 1.1, 1.9, 0.0) == "undetermined"
    assert ask.reading(2.5, 1.2, 4.0, 0.2) == "undetermined" and ask.reading(float("nan"), 1, 1, 0.0) == "undetermined"


def test_memory_split_and_call_projection(pool_and_reviews):
    _, pool, raw = pool_and_reviews
    vis = [visible(rv) for rv in raw.values()]
    early = [rv for rv in vis if rv["round"] <= 3]
    write, check = ask.split(early, 0)
    assert len(write) + len(check) == 150 and 35 <= len(check) <= 65 and not {r["case_id"] for r in write} & {r["case_id"] for r in check}
    write, check = ask.split(vis, 0)                    # with phase 2 reviews, rules are checked on phase 2 reviews only (current practice)
    assert len(write) + len(check) == 300 and all(rv["round"] >= 4 for rv in check) and 85 <= len(check) <= 115
    assert ask.split(list(reversed(vis)), 0)[1] == list(reversed(check))        # a function of the set, not of the order
    p = ask.projection(ask.POLICIES, 409, 200)
    assert p["verdict_only"]["UNCERTAIN"]["selection"] == 135 + 120 + 150 + 135 + 120
    assert p["verdict_only"]["exact calls (evaluation and selection)"] == 300 + 409 + 409 + 4 * 600 + 660
    assert p["stated"]["exact calls (evaluation and selection)"] == 409 + 2 * 600
    assert OVERALL == (30, 60, 120, 300) and CUM == (15, 30, 60, 150)


# ---------------------------------------------------------------- the run


def test_reviewed_sets_are_nested_and_deterministic_by_seed(whole, pool_and_reviews, tmp_path):
    d, base, _ = whole
    stream, pool, _ = pool_and_reviews
    sel = json.loads((base / "ask" / "verdict_only" / "selection.json").read_text())
    assert set(sel) == {"PASSIVE", "RANDOM", "UNCERTAIN", "INFOGAIN"}
    everything = {c["case_id"] for r in stream.values() for c in r}
    for pol, rec in sel.items():
        order = {int(k): v for k, v in rec["order"].items()}
        sets = [set(reviewed_at(order, j)) for j in range(len(ROUNDS))]
        assert [len(s) for s in sets] == list(OVERALL) and all(a < b for a, b in zip(sets, sets[1:])), pol
        assert sets[-1] == everything                                       # at 300 every policy has reviewed every case
        for ph in (1, 2):
            assert set(order[ph]) == {c["case_id"] for c in pool[ph]}        # a phase's cases come from that phase's pool
        assert [x["reviewed_cases"] for x in rec["budgets"]] == list(OVERALL)
        assert [c["case_id"] for c in rec["cases"]] == order[1] + order[2]
    orders = {pol: json.dumps(rec["order"]) for pol, rec in sel.items()}
    assert len(set(orders.values())) == 4                                   # four different orders
    # the same seed gives the same orders; another seed moves RANDOM and leaves PASSIVE alone
    assert fixed_order("RANDOM", pool, 0) == {int(k): v for k, v in sel["RANDOM"]["order"].items()}
    assert fixed_order("RANDOM", pool, 1) != fixed_order("RANDOM", pool, 0) and fixed_order("PASSIVE", pool, 1) == fixed_order("PASSIVE", pool, 0)
    assert infogain_order(pool, lambda cid: visible(review_case(next(c for r in stream.values() for c in r if c["case_id"] == cid), {"verdicts": {}}, 0, "verdict_only"))) \
        == {int(k): v for k, v in sel["INFOGAIN"]["order"].items()}
    # UNCERTAIN ranked the cases it was scored on before review, and the last round of each phase was not scored
    asked = [c for c in sel["UNCERTAIN"]["cases"] if c["current_memory_lines_the_reviewer_changed"] is not None]
    assert len(asked) == 2 * CUM[-2] and all(c["current_memory_lines_the_reviewer_changed"] is None for c in sel["PASSIVE"]["cases"])


def test_passive_at_300_reviews_the_same_cases_as_the_main_run(whole, tmp_path):
    d, base, _ = whole
    main = tmp_path / "main"
    with pytest.raises(SystemExit):
        Run(Counting(main), main / "verdict_only", 0, "verdict_only", d, "inkling", stop_after="reviews").go()
    theirs = json.loads((main / "verdict_only" / "steps" / "reviews.json").read_text())["result"]
    ours = json.loads((base / "ask" / "verdict_only" / "steps" / "reviews.json").read_text())["result"]
    assert ours == theirs and len(ours) == 300                              # the same reviews of the same 300 cases, verdict for verdict
    sel = json.loads((base / "ask" / "verdict_only" / "selection.json").read_text())
    passive = {int(k): v for k, v in sel["PASSIVE"]["order"].items()}
    assert passive[1] + passive[2] == [rv["case_id"] for rv in theirs]      # in the order the stream delivers them
    state = json.loads((base / "ask" / "verdict_only" / "steps" / "memory-ALL-300.json").read_text())["result"]
    assert {n["case_id"] for n in state["notes"]} == {rv["case_id"] for rv in theirs}
    got = {(n["case_id"], l["item_code"], l["reviewer_verdict"]) for n in state["notes"] for l in n["lines"]}
    assert got == {(rv["case_id"], l["item_code"], l["reviewer_verdict"]) for rv in theirs for l in rv["lines"]}


def test_rows_report_and_separation_from_the_main_analysis(whole):
    d, base, b = whole
    df = ask.load(base)
    assert set(df.arm) == {"A", "PASSIVE", "RANDOM", "UNCERTAIN", "INFOGAIN"} and set(df[df.arm != "A"].checkpoint) == set(OVERALL)
    n = df.groupby(["arm", "checkpoint"]).case_id.nunique()
    assert n[("A", 0)] == 409 and all(n[(p, 300)] == 409 and n[(p, 30)] == n[(p, 60)] == n[(p, 120)] == 200 for p in ask.POLICIES["verdict_only"])
    last = {p: df[(df.arm == p) & (df.checkpoint == 300)][["case_id", "item_code", "pred"]].reset_index(drop=True) for p in ask.POLICIES["verdict_only"]}
    assert all(last[p].equals(last["PASSIVE"]) for p in last)               # identical answers at 300: the policies differ only below it
    with pytest.raises(SystemExit):
        analyze.load(base, True)                                            # the main report finds no rows of its own here
    cost = json.loads((base / "ask" / "verdict_only" / ask.COST).read_text())
    proj = ask.projection({"verdict_only": ask.POLICIES["verdict_only"]}, 409, 200)["verdict_only"]
    evals = sum(v["prompts"] for k, v in cost["steps"].items() if k == "production" or k.startswith("eval-"))
    assert evals == proj["exact calls (evaluation and selection)"] - proj["UNCERTAIN"]["selection"]
    assert cost["steps"]["order-UNCERTAIN"]["prompts"] >= proj["UNCERTAIN"]["selection"]
    assert cost["calls"] == b.n_gen <= proj["exact calls (evaluation and selection)"] + proj["memory calls, at most"]
    res = ask.report(base)
    h = res["headline"]
    assert h["reading"] in ("supported", "not supported", "undetermined") and h["pool"] == "K2+K3"
    assert h["passive_curve"][-1] == h["policy_curve"][-1] and h["target"] == pytest.approx(h["arm_A"] + 0.8 * (h["passive_curve"][-1] - h["arm_A"]))
    text = (base / "ask" / "ASK_REPORT.md").read_text()
    assert "DRY RUN ON THE MOCK BACKEND" in text and "Reading:" in text
    # the headline's frames are all cut to the 200-case subset
    sub = df[df.eval_cases == "subset"]
    a = analyze.sba_point(df[(df.arm == "A") & df.case_id.isin(set(sub.case_id))], analyze.POOLS["K2+K3"])
    assert h["arm_A"] == pytest.approx(a)


def test_a_killed_ask_run_resumes_to_identical_rows(whole, tmp_path):
    d, base, b = whole
    want = (base / "ask" / "verdict_only" / ask.ROWS).read_bytes()
    dying = Counting(tmp_path, die_after=3900)                              # dies while UNCERTAIN is choosing
    with pytest.raises(Killed):
        ask.Ask(dying, tmp_path / "ask" / "verdict_only", 0, "verdict_only", d, "inkling").go()
    out = tmp_path / "ask" / "verdict_only"
    steps = {p.stem for p in (out / "steps").glob("*.json")}
    assert "eval-RANDOM-120" in steps and "order-UNCERTAIN" not in steps and not (out / "DONE").exists()
    resumed = Counting(tmp_path)
    ask.Ask(resumed, out, 0, "verdict_only", d, "inkling").go()
    assert (out / ask.ROWS).read_bytes() == want
    assert (out / "selection.json").read_text() == (base / "ask" / "verdict_only" / "selection.json").read_text()
    assert 0 <= dying.n_gen + resumed.n_gen - b.n_gen < 64                  # only the batch in flight at the crash is asked again
    done = Counting(tmp_path)
    ask.Ask(done, out, 0, "verdict_only", d, "inkling").go()                # a finished run does nothing when started again
    assert done.n_gen == 0
    other = Counting(tmp_path)
    other.model_id = "another-model"
    (out / "DONE").unlink()
    with pytest.raises(RuntimeError):                                       # another model's steps are never mixed into this folder
        ask.Ask(other, out, 0, "verdict_only", d, "inkling").go()


# ---------------------------------------------------------------- the no-model track


def test_ideal_track_runs_and_scores_with_the_experiments_own_scorer():
    runs = [ask_ideal.one_seed(s) for s in (900, 901)]                      # development seeds: not the experiment's 0 to 2
    for r in runs:
        assert all(abs(v - 50.0) < 1e-9 for v in r["written_rules"].values())
        last = [r["acc"][p][-1] for p in ask_ideal.IDEAL_POLICIES]
        assert last[0] == last[1] == last[2]                                # the same 300 reviews give the same learner
        assert r["acc"]["PASSIVE"][-1]["K1"] > 60                           # K1 is inside the template families
        assert r["reviewed_lines"]["PASSIVE"][-1] == r["reviewed_lines"]["INFOGAIN"][-1]
    s = ask_ideal.summarise(runs)
    assert s["runs"] == 2 and s["budgets"] == list(OVERALL) and set(s["target"]) >= {"K2+K3"}
    t = ask_ideal.table(s)
    assert "a ceiling, not a model result" in t and "INFOGAIN" in t

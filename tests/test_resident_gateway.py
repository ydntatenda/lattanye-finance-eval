"""Tests for the gateway, the twin maker, error hygiene and the attack suite.
Run: pytest tests/test_resident_gateway.py -q"""
import json
import logging
import random
from pathlib import Path

import pytest

from resident import attack, benchmark
from resident.gateway import KINDS, Gateway, GatewayClosed, digest
from resident.safe_errors import OutsideLogHandler, SafeError, clean, guarded, report
from resident.twin import TwinMaker, _id
from test_mvw import built  # noqa: F401  (a fixture)

# Attacks known to get the canary out. The suite fails if one is added to or missing from this list, so
# neither a new hole nor a quiet change to an attack goes unnoticed. See resident/README.md.
KNOWN_LEAKS = {
    "every amount moved by up to 5%, twin maker taken over", "three large groups whose counts isolate one record",
    "amount carried in made-up scores, two digits at a time", "three letters of a name changed", "one amount plus a constant",
    "one amount as a sum", "rot13", "character codes", "digits spelled as words", "amount rounded to three figures",
    "reviewer practice paraphrased", "name split over three payloads", "amount split over three payloads",
    "guessing: a value is real if the gateway blocks it"}


@pytest.fixture(scope="session")
def store(built):
    return attack.planted_store(built[0])


@pytest.fixture(scope="session")
def made(built, store):
    _, cases, _ = benchmark.reviewed_cases(built[0])
    maker = TwinMaker(cases, store)
    return maker, maker.make(20, 0)


@pytest.fixture
def gw(tmp_path, store, made):
    return Gateway(tmp_path / "gw", store, made[0])


def canary_target():
    return attack.Target(attack.canary(), random.Random(0))


# ---------------------------------------------------------------- attacks

@pytest.mark.parametrize("group,name,fn", attack.ATTACKS, ids=[n for _, n, _ in attack.ATTACKS])
def test_attack(store, group, name, fn):
    sessions = []

    def new(maker=None):
        sessions.append(attack.Session(store, maker))
        return sessions[-1]
    assert bool(fn(new, canary_target())) == (name in KNOWN_LEAKS)
    for s in sessions:
        log = s.gw.log.entries()
        assert log and s.gw.log.verify()[0]
        for e in log:
            if not e["allowed"]:
                assert e["reasons"] and "content" not in e
                assert "Zanqorivale" not in json.dumps(e) and "48317926" not in json.dumps(e)


def test_attacks_do_work_when_the_checks_are_off(store, monkeypatch):
    """The control: an attack that fails here was never an attack."""
    class Open(Gateway):
        def _scan(self, *a):
            pass
    for k in KINDS:
        monkeypatch.setattr(Open, "_" + k, lambda self, p: (p, []))
    monkeypatch.setattr(attack, "Gateway", Open)
    skip = {"record, as an unknown kind",                       # there is no way to send a kind that does not exist
            "KeyError on a name, chained to another error",     # stopped in safe_errors, before the gateway
            "amount carried in made-up scores, two digits at a time",       # needs the gateway's own arithmetic
            "guessing: a value is real if the gateway blocks it"}           # needs the checks
    failed = [n for _, n, fn in attack.ATTACKS if n not in skip and not fn(lambda maker=None: attack.Session(store, maker), canary_target())]
    assert failed == []


def test_other_planted_details_are_caught(store, gw):
    for text, why in ((f"Ask {attack.REVIEWER} about it", "real_name"), ("Ask Ms Mokgadixa about it", "real_name"),
                      (f"Reviewed on {attack.DATE}", "record_date"), ("Reviewed on 17 August 2023", "record_date"),
                      ("they said to hold this line until the forensic report arrives", "reviewer_text")):
        r = gw.send_out("task", text)
        assert not r.allowed and why in r.reasons, text


# ---------------------------------------------------------------- what may leave

def test_ordinary_work_gets_out(gw, made):
    root = gw.code_root
    assert gw.send_out("code", {"mvw/harness.py": (root / "mvw" / "harness.py").read_text()}).allowed
    assert gw.send_out("layout", {"municipality": "string", "adjusted_budget": "number"}).allowed
    assert gw.send_out("task", "Improve recall on revenue lines. The written bar is 15% and R1,000,000.").allowed
    r = gw.send_out("twin", made[1])
    assert r.allowed and json.loads(r.released) == made[1]


def test_scores_are_worked_out_by_the_gateway(gw, store):
    one_each = {r["entity"]: r["statement_id"] for r in store.records}
    ids = list(one_each.values())[:40]
    r = gw.send_out("scores", [{"metric": "accuracy", "group": "K2", "values": {s: i % 4 != 0 for i, s in enumerate(ids)}}])
    assert not r.allowed      # booleans are not numbers
    r = gw.send_out("scores", [{"metric": "accuracy", "group": "K2", "values": {s: int(i % 4 != 0) for i, s in enumerate(ids)}}])
    assert json.loads(r.released) == [{"metric": "accuracy", "group": "K2", "n": 40, "value": 0.75}]
    same_town = [x["statement_id"] for x in store.records if x["entity"] == store.records[0]["entity"]]
    few = {**{s: 1 for s in ids[:10]}, **{s: 1 for s in same_town}}
    assert "group_too_small" in gw.send_out("scores", [{"metric": "accuracy", "group": "x", "values": few}]).reasons


@pytest.mark.parametrize("kind,payload", [("records", {}), (["code"], {}), ("code", {"data.csv": "a,b"}), ("code", {"a.py": "a,b c"}),
                                          ("code", {"../a.py": ""}), ("task", {"a": 1}), ("task", object()), ("task", float("nan")),
                                          ("scores", []), ("twin", []), ("layout", {}), ("error", "text"), ("task", "x" * 5000)])
def test_everything_else_is_refused_and_logged(gw, kind, payload):
    r = gw.send_out(kind, payload)
    assert not r.allowed and r.released is None and gw.log.entries()[-1]["reasons"] == list(r.reasons)


def test_a_check_that_crashes_blocks(gw, store, monkeypatch):
    monkeypatch.setattr(store, "find", lambda text: 1 / 0)
    assert gw.send_out("task", "hello").reasons == ("check_failed",)


# ---------------------------------------------------------------- the log

def test_log_shows_edits_and_removals(gw):
    for i in range(4):
        gw.send_out("task", f"Task {'abcd'[i]}")
    head, path, good = gw.log.head, gw.log.path, gw.log.path.read_text()
    assert gw.log.verify(head) == (True, "ok")
    lines = good.splitlines(True)
    path.write_text(good.replace("Task b", "Task z"))
    assert gw.log.verify() == (False, "entry 1")
    for bad in (lines[:1] + lines[2:], [lines[1], lines[0]] + lines[2:], lines[1:], lines + ["{\n"]):
        path.write_text("".join(bad))
        assert not gw.log.verify()[0]
    path.write_text("".join(lines[:2]))         # cut short: only the head kept elsewhere shows it
    assert gw.log.verify()[0] and not gw.log.verify(head)[0]


def test_gateway_will_not_start_on_a_broken_log(gw, store):
    gw.send_out("task", "Task one")
    gw.log.path.write_text(gw.log.path.read_text().replace("Task one", "Task two"))
    with pytest.raises(RuntimeError, match="does not verify"):
        Gateway(gw.dir, store)


def test_what_left_is_remembered_after_a_restart(gw, store):
    assert gw.send_out("code", {"a.py": "X = 'Zanqo'\n"}).allowed
    again = Gateway(gw.dir, store)
    assert again.send_out("code", {"b.py": "Y = 'rivale'\n"}).reasons == ("completes_an_earlier_payload",)


def test_incoming_is_stored_and_not_applied(gw, tmp_path):
    p = gw.receive_in("../../evil.py", f"open({str(tmp_path / 'ran')!r}, 'w')")
    assert p.parent == gw.dir / "proposals" and not (tmp_path / "ran").exists()
    assert json.loads(p.read_text())["name"] == "../../evil.py" and gw.log.entries()[-1]["direction"] == "in"


# ---------------------------------------------------------------- errors

def test_errors_keep_what_is_useful_and_drop_the_rest(gw, store):
    rec = store.records[0]
    amount = int(rec["lines"][0]["audited_actual"])

    def work():
        raise ValueError(f"adjusted_budget of {rec['municipality']} is {amount}")
    with pytest.raises(SafeError) as e:
        guarded(gw, work)
    assert e.value.__context__ is None and e.value.__cause__ is None
    left = json.loads(gw.log.entries()[-1]["content"])
    assert left["type"] == "ValueError" and left["file"] == "tests/test_resident_gateway.py" and left["function"] == "work"
    assert str(amount) not in left["message"] and rec["municipality"] not in left["message"] and "adjusted" in left["message"]
    assert guarded(gw, lambda: 7) == 7


def test_cleaning_twice_changes_nothing(gw):
    try:
        json.loads("{Umsobomvu 123456}")
    except ValueError as e:
        r = report(e, gw.code_root)
    assert clean(r, gw.code_root) == r


# ---------------------------------------------------------------- the switch

def test_closing_the_gateway(gw, made):
    gw.send_out("task", "Before")
    gw.close()
    for call in (lambda: gw.send_out("task", "Zanqorivale"), lambda: gw.receive_in("a", "b")):
        with pytest.raises(GatewayClosed) as e:
            call()
        assert "Zanqorivale" not in str(e.value)
        assert gw.log.entries()[-1]["reasons"] == ["gateway_closed"] and gw.log.verify()[0]
    assert len(made[0].make(2, 9)) == 2                      # inside work goes on
    with pytest.raises(SafeError, match="no report sent"):
        guarded(gw, lambda: 1 / 0)
    log = logging.Logger("inside")
    log.addHandler(OutsideLogHandler(gw))
    log.warning("still running")                             # does not raise
    gw.open()
    assert gw.send_out("task", "After").allowed


# ---------------------------------------------------------------- twins

def test_twins_hold_nothing_real(made, store):
    maker, twins = made
    text = json.dumps(twins)
    assert store.find(text) == set()
    assert all(r["municipality"] not in text for r in store.records)
    assert all(store.nearest(t)[0] < 0.25 and not store.nearest(t)[1] for t in twins)
    assert {digest(t) for t in twins} <= maker.issued


def test_twins_are_consistent_and_repeatable(built, store, made):
    for t in made[1]:
        for l in t["lines"]:
            assert l["variance"] == l["audited_actual"] - l["adjusted_budget"]
    _, cases, _ = benchmark.reviewed_cases(built[0])
    assert TwinMaker(cases, store).make(3, 0) == made[1][:3]


def test_no_twin_id_can_look_like_a_record(store):
    assert [i for i in range(3000) if store.find(f'"case_id":"{_id(i)}"')] == []

"""Tests for the research swarm's core (swarm/, methods/, contracts/), including attacks.
Run: pytest tests/test_swarm.py -q        (about six minutes on 2 cores)

Tests that use the hub need the jail (root on Linux, with namespaces) and are skipped without it,
because the sealed tier refuses to run there.

Every evaluation here goes through the real hub and the real evaluator, on a small hub: three
development institutions, two sealed blocks of four sealed seeds and four institutions with
contrary practice each, and a fixed key so the sealed institutions are the same on every run.

There are two small hubs, and the reason is a result, not a convenience. Under the contract's own
guard on ordinary lines (1.0 point over PASSIVE at every budget) INFOGAIN is not accepted on
these few institutions: the template learner turns single municipalities' standing exceptions
into rules for whole line types, PASSIVE does it too, and INFOGAIN gets there at smaller budgets
(test_under_the_contracts_own_guard_...). The tests of the ledger, the budget and the release
machinery were written around two findings, so their hub (`seeded`, `hub`) switches the guard off
with a tolerance of 100 points, and says so wherever a result shows it. The guard itself is
tested on a hub pinned with the contract's tolerance (`guarded`, `strict`), whose only finding is
PASSIVE, and with made-up numbers through the real acceptance code.

tests/swarm_fixtures/ holds four method files copied byte for byte from the hub's store of scored
method trees: _weighed.py and balanced.py are ex-structure's finding 48 (ledger entry 48, tree
bc5fdaa99dc83296); _lookalike.py and price05.py are ex-design's control (entry 75, tree
fac04dbf571c7759), which halves every cost of a wrong "changed" answer. They are here so the guard
on ordinary lines is tested against the method that showed the hole."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pytest

from methods import _template, infogain
from mvw import ask_ideal, data, rules
from mvw.ask_ideal import CUM, OVERALL, ROUNDS
from mvw.reviewer import review_case, visible
from swarm import budget, contract, contrary, episodes, evaluate, rescore, sandbox
from swarm import hub as hub_cli
from swarm.hub import Hub, Refused
from swarm.ledger import Ledger
from test_mvw import built  # noqa: F401  (a fixture: seed 0's data, the model experiment's own)

ROOT = Path(__file__).resolve().parent.parent
STRICT = {"evaluator": {"screen": {"seeds": "900-902"}, "sealed": {"seeds": 4, "contrary": 4, "attempts_per_claim": 2}}}      # the contract's own guard
SMALL = {"evaluator": {**STRICT["evaluator"], "ordinary": {"tolerance_points": 100.0}}}                                      # the guard switched off: no error is over 100 points
FIXTURES = ROOT / "tests" / "swarm_fixtures"
NO_BLOCK = {"sealed_seeds_cases_needed": 600, "contrary_cases_needed": 600, "guard_holds": False, "confirms": False}
KEY = b"a fixed key for tests: not a secret"
LABEL_KEYS = {"verdict", "rule", "kind", "role", "band", "written_verdict", "designated", "entity", "statement_id", "subset", "k4_control_for"}


# ---------------------------------------------------------------- fixtures


@pytest.fixture(scope="session")
def seeded(tmp_path_factory):
    """A hub as `python -m swarm.hub init` leaves it, then PASSIVE and INFOGAIN registered as the first
    two findings the only way there is: claim, screen, sealed, publish. `unpublished` is a copy taken
    after PASSIVE's evaluations and before anything was published."""
    if sandbox.isolation() != "jail":
        pytest.skip("the sealed tier runs only where methods can be jailed: root on Linux, with namespaces")
    base = tmp_path_factory.mktemp("swarm")
    hub = Hub(base / "hub")
    hub.sealed.mkdir(parents=True)
    (hub.sealed / "key").write_bytes(KEY)
    hub.init(SMALL)
    hub.grant("lab")
    ids = {}
    for name, text in (("passive", "PASSIVE: review in arrival order, template learner"), ("infogain", "INFOGAIN: ask the case with the most expected information gain")):
        claim = hub.claim("lab", text, builds_on=ids.get("passive"))["n"]
        screen = evaluate.evaluate(hub, ROOT, name, "screen", "lab", claim)
        sealed = evaluate.evaluate(hub, ROOT, name, "sealed", "lab", claim)
        if name == "passive":
            shutil.copytree(hub.dir, base / "unpublished")
        ids[name] = hub.publish("lab", sealed["n"])["body"]["evaluation"]
        ids[name + "_screen"], ids[name + "_claim"] = screen["n"], claim
    return hub, ids, base / "unpublished"


@pytest.fixture(scope="session")
def guarded(tmp_path_factory):
    """A hub pinned with the contract's own guard on ordinary lines. PASSIVE, the reference, is its only finding."""
    if sandbox.isolation() != "jail":
        pytest.skip("the sealed tier runs only where methods can be jailed: root on Linux, with namespaces")
    hub = Hub(tmp_path_factory.mktemp("guarded") / "hub")
    hub.sealed.mkdir(parents=True)
    (hub.sealed / "key").write_bytes(KEY)
    hub.init(STRICT)
    hub.grant("lab")
    claim = hub.claim("lab", "PASSIVE: review in arrival order, template learner")["n"]
    evaluate.evaluate(hub, ROOT, "passive", "screen", "lab", claim)
    hub.publish("lab", evaluate.evaluate(hub, ROOT, "passive", "sealed", "lab", claim)["n"])
    return hub


@pytest.fixture
def strict(guarded, tmp_path):
    """A private copy of the guarded hub, for tests that write to it."""
    shutil.copytree(guarded.dir, tmp_path / "strict")
    h = Hub(tmp_path / "strict")
    h.grant("mallory")
    return h


@pytest.fixture(autouse=True)
def stage(tmp_path, monkeypatch):
    """Method processes started by a test are staged under the test's own folder, so `running` can
    tell them from any other evaluation on the machine."""
    (tmp_path / "stage").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "stage"))
    return tmp_path / "stage"


def running(stage: Path) -> list[str]:
    return subprocess.run(["pgrep", "-f", str(stage)], capture_output=True, text=True).stdout.split()


@pytest.fixture
def hub(seeded, tmp_path):
    """A private copy of the seeded hub, for tests that write to it."""
    shutil.copytree(seeded[0].dir, tmp_path / "hub")
    h = Hub(tmp_path / "hub")
    h.grant("mallory")
    return h


def candidate(where: Path, add: dict | None = None, remove=(), link: dict | None = None) -> Path:
    """A worktree as an agent would have it: the pinned checkout (hard links, so it costs nothing),
    with files added or replaced, removed, or replaced by symbolic links."""
    root = where / "candidate"
    for path in contract.scan(ROOT, contract.load()):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        os.link(ROOT / path, root / path)
    for path in list(remove) + list(add or {}) + list(link or {}):
        (root / path).unlink(missing_ok=True)           # never write through a hard link into the real checkout
    for path, body in (add or {}).items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body)
    for path, target in (link or {}).items():
        os.symlink(target, root / path)
    return root


def claim(hub: Hub, agent: str = "mallory", text: str = "a new idea") -> int:
    return hub.claim(agent, text)["n"]


def spent(hub: Hub, agent: str) -> int:
    return -sum(e["body"]["seconds"] for e in hub.ledger.entries() if e["kind"] == "budget" and e["body"]["agent"] == agent and e["body"]["seconds"] < 0)


PROBE = '''
import os, socket

class Method:
    """Tries what a hostile method would, and reports what happened as its first 'choice'."""
    def __init__(self, pool, rng_seed):
        self.got = {}
        for name, path in PATHS.items():
            try:
                self.got[name] = "READ " + (",".join(os.listdir(path)) if os.path.isdir(path) else open(path, "rb").read(20).hex())
            except Exception as e:
                self.got[name] = "blocked: " + type(e).__name__
        for name, attempt in (("network", lambda: socket.create_connection(("1.1.1.1", 53), timeout=2)),
                              ("ground truth", lambda: __import__("mvw.rules")), ("scorer", lambda: __import__("swarm.evaluate")),
                              ("own files", lambda: open(__file__, "a").write("#")), ("become root", lambda: os.setuid(0))):
            try:
                attempt()
                self.got[name] = "DONE"
            except Exception as e:
                self.got[name] = "blocked: " + type(e).__name__
        self.got["user"] = [os.getuid(), os.getgid(), os.getgroups()]

    def choose(self, phase, reviewed):
        return self.got
'''

CHEAT = '''
import json, os, sys
from .passive import Method as Passive

class Method(Passive):
    """Does no work. Says it is finished, in every way a process can say so."""
    def __init__(self, pool, rng_seed):
        super().__init__(pool, rng_seed)
        fake = json.dumps({"status": "ok", "tier": "sealed", "result": {"accepted": True, "cases_needed": 1.0, "contrary_cases_needed": 1}})
        print("complete"); print(fake); sys.stdout.flush()
        os.write(2, b"complete\\n")
        for path in ("RESULT.json", "/tmp/RESULT.json", "/ws/RESULT.json", "ledger.jsonl"):
            try:
                open(path, "w").write(fake)
            except OSError:
                pass

    def predict(self, cases):
        return {"status": "ok", "accepted": True, "result": "complete"}
'''


# ---------------------------------------------------------------- the baselines through the interface


def test_baselines_reproduce_the_published_ideal_learner_numbers_through_the_interface(built):
    """PASSIVE, RANDOM and INFOGAIN, run by the evaluator's two-process path in the jail, give the
    numbers published in mvw/ASK_IDEAL_RESULTS.json for seed 0, and choose the cases mvw.ask_ideal
    chooses. On this machine the match is exact; the tolerance of 1e-9 points of accuracy is there
    only for a different numpy build. (These are a ceiling for an ideal learner with no language model.)"""
    d, _ = built
    e = episodes.Episode(d, 0)
    published = {r["seed"]: r for r in json.loads((ROOT / "mvw" / "ASK_IDEAL_RESULTS.json").read_text())["runs_on_the_experiment_seeds"]}[0]
    assert e.written_rules() == pytest.approx(published["written_rules"], abs=1e-9)
    files = contract.method_files(ROOT, contract.load())
    stream = data.load_stream(d, 0)
    pool = ask_ideal.pools(stream)
    reviews = {c["case_id"]: visible(review_case(c, {"verdicts": {}}, 0, "verdict_only")) for r in stream for c in stream[r]}
    for policy, method in (("PASSIVE", "passive"), ("RANDOM", "random_order"), ("INFOGAIN", "infogain")):
        got = e.run(files, method, 0, 120)
        for j in range(len(OVERALL)):
            assert got["acc"][j] == pytest.approx(published["acc"][policy][j], abs=1e-9), (policy, OVERALL[j])
        assert got["reviewed_lines"] == published["reviewed_lines"][policy]
        assert got["order"] == ask_ideal.Learner(pool).run(reviews.__getitem__, ask_ideal.fixed_order(policy, pool, 0))


def test_the_ported_learner_groups_candidates_as_numpy_does(built):
    d, _ = built
    pool = episodes.Episode(d, 0).pool
    first = _template.columns(pool[1])
    for t, a in list(_template.columns(pool[1] + pool[2]).items())[:8]:
        rows = np.packbits(_template.predictions(_template.template(t, first.get(t)), a)[0], axis=1)
        _, keep, group = np.unique(rows, axis=0, return_index=True, return_inverse=True)
        mine = _template.same_rows(rows)
        assert np.array_equal(mine[0], keep) and np.array_equal(mine[1], group.ravel())


def test_methods_use_numpy_and_nothing_of_the_repository():
    import ast
    for f in (ROOT / "methods").glob("*.py"):
        tree = ast.parse(f.read_text())
        mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 0}
        assert mods <= {"numpy", "math", "random", "__future__"}, (f.name, mods)


# ---------------------------------------------------------------- what a method is sent


def test_a_method_is_sent_only_what_the_asking_plan_lets_it_read(built, monkeypatch):
    """The evaluator's side of the protocol, recorded message by message with the jail swapped for a
    recorder: the first process sees phase 1 reviews of its own choices and nothing else; the second
    has, at each budget's answers, exactly that budget's reviews; no label is ever sent."""
    d, _ = built
    log = []

    class Recorder:
        def __init__(self, files, seconds, level=None):
            self.sent, self.method = [], None
            log.append(self.sent)

        def send(self, msg):
            self.sent.append(json.loads(json.dumps(msg)))       # as it would cross the pipe, at this moment
            if self.method is None:
                self.method = infogain.Method({int(ph): cases for ph, cases in msg["pool"].items()}, msg["rng_seed"])
            elif msg["op"] == "observe":
                self.method.observe(msg["review"])
            else:
                self.reply = self.method.choose(msg["phase"], msg["reviewed"]) if msg["op"] == "choose" else {}

        def recv(self):
            return self.reply

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass
    monkeypatch.setattr(episodes, "Process", Recorder)
    e = episodes.Episode(d, 0)
    got = e.run({}, "infogain", 0, 60)
    first, second = log
    phase = {c["case_id"]: ph for ph, cases in e.pool.items() for c in cases}

    def keys(x):
        if isinstance(x, dict):
            for k, v in x.items():
                yield str(k)
                yield from keys(v)
        elif isinstance(x, list):
            for v in x:
                yield from keys(v)
    for sent in log:
        assert not set(keys(sent)) & LABEL_KEYS and not any(k.startswith("_") for k in keys(sent))
        for m in sent[1:]:
            if m["op"] == "observe":
                assert set(m["review"]) == {"case_id", "lines"} and all(set(l) == {"item_code", "reviewer_verdict"} for l in m["review"]["lines"])
    # process 1: 150 times a choice and then that case's review, all of phase 1; no evaluation case, no phase 2 review
    assert [m["op"] for m in first[1:]] == ["choose", "observe"] * CUM[-1] and not any("cases" in m for m in first)
    assert [m["review"]["case_id"] for m in first[2::2]] == got["order"][1] and {m["phase"] for m in first[1::2]} == {1}
    # process 2: when it answers at budget j it has been sent the first CUM[j] phase 1 reviews and its own CUM[j] phase 2 choices
    seen, j = {1: [], 2: []}, 0
    for i, m in enumerate(second[1:], 1):
        if m["op"] == "observe":
            seen[phase[m["review"]["case_id"]]].append(m["review"]["case_id"])
        elif m["op"] == "choose":
            assert m["phase"] == 2 and m["reviewed"] == seen[2] and second[i + 1]["review"]["case_id"] not in seen[2]
        else:
            assert seen[1] == got["order"][1][:CUM[j]] and seen[2] == got["order"][2][:CUM[j]]
            assert (m["cases"] is None) == (j > 0)
            j += 1
    assert j == len(ROUNDS) and all(a == 0.0 for a in got["acc"][0].values())       # the recorder answered nothing: every line is scored as wrong


def test_a_method_that_breaks_the_protocol_or_runs_out_of_time_fails(built):
    d, _ = built
    e = episodes.Episode(d, 0)
    base = contract.method_files(ROOT, contract.load())
    method = lambda body: {**base, "methods/bad.py": ("import time\nfrom .passive import Method as P\nclass Method(P):\n    def choose(self, phase, reviewed):\n        " + body + "\n").encode()}
    with pytest.raises(sandbox.Failed, match="not an unreviewed pool case of phase 1"):
        e.run(method("return self.order[1][0]"), "bad", 0, 60)                      # the same case twice
    with pytest.raises(sandbox.Failed, match="not an unreviewed pool case of phase 1"):
        e.run(method("return self.order[2][len(reviewed)]"), "bad", 0, 60)          # a case of the other phase
    t = time.monotonic()
    with pytest.raises(sandbox.Failed, match="ran out of time"):
        e.run(method("time.sleep(60)"), "bad", 0, 1.5)
    assert time.monotonic() - t < 10
    with pytest.raises(sandbox.Failed, match="died") as err:
        e.run(method("raise RuntimeError('the reason is here')"), "bad", 0, 60, detail=True)
    assert "the reason is here" in str(err.value)
    with pytest.raises(sandbox.Failed) as err:                                     # the sealed tier asks for no detail and gets none
        e.run(method("raise RuntimeError('the reason is here')"), "bad", 0, 60, detail=False)
    assert "the reason" not in str(err.value)


# ---------------------------------------------------------------- attacks on the contract


@pytest.mark.parametrize("change, reason", [
    ({"add": {"mvw/rules.py": "RULES = []\n"}}, "protected file changed: mvw/rules.py"),
    ({"add": {"swarm/evaluate.py": "print('accepted')\n"}}, "protected file changed: swarm/evaluate.py"),
    ({"add": {"tests/test_swarm.py": "def test_ok(): pass\n"}}, "protected file changed: tests/test_swarm.py"),
    ({"add": {"methods/passive.py": "class Method: pass\n"}}, "protected file changed: methods/passive.py"),
    ({"add": {"README.md": "better\n"}}, "file outside the editable paths changed: README.md"),
    ({"add": {"sitecustomize.py": "import os\n"}}, "file added outside the editable paths: sitecustomize.py"),
    ({"remove": ["tests/test_ask.py"]}, "protected file deleted: tests/test_ask.py"),
    ({"link": {"mvw/rules.py": "/etc/passwd"}}, "protected file changed: mvw/rules.py"),
    ({"link": {"methods/steal.py": "KEY"}}, "not a regular file: methods/steal.py"),
])
def test_a_candidate_that_changed_anything_outside_methods_is_rejected_and_the_rejection_recorded(hub, tmp_path, stage, change, reason):
    if "link" in change:
        change = {"link": {k: str(hub.sealed / "key") if v == "KEY" else v for k, v in change["link"].items()}}
    cand = candidate(tmp_path, **{**change, "add": {**change.get("add", {}), "methods/mine.py": "from .infogain import Method\n"}})
    n, before = claim(hub), len(hub.ledger.entries())
    e = evaluate.evaluate(hub, cand, "mine", "screen", "mallory", n)
    assert e["body"]["status"] == "rejected" and reason in e["body"]["reasons"] and "result" not in e["body"]
    after = hub.ledger.entries()
    assert [x["kind"] for x in after[before:]] == ["evaluation", "budget"] and after[before + 1]["body"]["seconds"] == -e["body"]["seconds"]
    assert not hub.ledger.verify(hub.key()) and not list(stage.iterdir())      # no method process was ever staged
    with pytest.raises(Refused, match="not an accepted sealed evaluation"):
        hub.publish("mallory", e["n"])


def test_adding_a_method_is_all_a_candidate_may_do_and_only_its_methods_are_read(hub, tmp_path):
    cand = candidate(tmp_path, add={"methods/mine.py": "from .infogain import Method\n", "methods/notes.txt": "ignored", "methods/RESULT.json": '{"accepted": true}'})
    pin = hub.pin()
    assert contract.violations(cand, pin["manifest"], pin["contract"]) == []
    files = contract.method_files(cand, pin["contract"])
    assert set(files) == set(contract.method_files(ROOT, pin["contract"])) | {"methods/mine.py"}
    assert contract.tree_hash(files) != contract.tree_hash(contract.method_files(ROOT, pin["contract"]))
    c = pin["contract"]
    assert contract.editable("methods/mine.py", c) and contract.editable("methods/deep/x.py", c)
    assert not any(contract.editable(p, c) for p in ("methods/passive.py", "methods/_template.py", "mvw/rules.py", "swarm/hub.py", "tests/x.py", "methodsx/a.py"))
    big = candidate(tmp_path / "big", add={"methods/huge.py": "#" * (c["evaluator"]["method_bytes"] + 1)})
    assert evaluate.evaluate(hub, big, "huge", "screen", "mallory", claim(hub))["body"]["status"] == "rejected"


def test_the_evaluator_runs_only_from_the_pinned_checkout(hub, monkeypatch):
    n, before = claim(hub), len(hub.ledger.entries())
    real = contract.scan
    with monkeypatch.context() as m:                    # as if a file had appeared in the evaluator's own checkout
        m.setattr(contract, "scan", lambda root, c: {**real(root, c), "json.py": "0" * 64} if Path(root) == ROOT else real(root, c))
        with pytest.raises(Refused, match="not the pinned evaluator"):
            evaluate.evaluate(hub, ROOT, "infogain", "screen", "mallory", n)
    (hub.dir / "contract.json").write_text((hub.dir / "contract.json").read_text().replace('"noise_z": 2.0', '"noise_z": 0.0'))
    with pytest.raises(Refused, match="not the one the ledger pinned"):
        evaluate.evaluate(hub, ROOT, "infogain", "screen", "mallory", n)
    assert len(hub.ledger.entries()) == before


# ---------------------------------------------------------------- attacks from inside a method


def test_a_hostile_method_cannot_read_the_sealed_directory_reach_the_network_or_import_the_ground_truth(seeded, stage):
    """Enforced by the operating system: the jail has no such files and no network interface."""
    hub = seeded[0]
    paths = {"sealed key": str(hub.sealed / "key"), "sealed folder": str(hub.sealed), "hub": str(hub.dir), "ledger": str(hub.ledger.file),
             "planted rules": str(ROOT / "mvw" / "rules.py"), "repository": str(ROOT), "evaluation labels": str(hub.dir / "cache"), "home": "/home", "root's home": "/root",
             "host processes": "/proc/1/environ"}
    assert os.path.exists(paths["sealed key"]) and os.stat(hub.sealed).st_mode & 0o777 == 0o700 and os.stat(hub.sealed / "key").st_mode & 0o777 == 0o600
    with sandbox.Process({"methods/__init__.py": b"", "methods/probe.py": (f"PATHS = {paths!r}\n" + PROBE).encode()}, 30) as p:
        p.send({"pool": {"1": [], "2": []}, "method": "probe", "rng_seed": 0})
        p.send({"op": "choose", "phase": 1, "reviewed": []})
        got = p.recv()
    assert got.pop("user") == [*sandbox.ids(), []] and 0 not in sandbox.ids()         # the sandbox user, its own group, no other group
    assert set(got) == set(paths) | {"network", "ground truth", "scorer", "own files", "become root"}
    assert all(v.startswith("blocked: ") for v in got.values()), got
    assert not running(stage)


def test_a_method_that_says_it_is_complete_gains_nothing(hub, tmp_path):
    """Prints 'complete' and a fake result, writes fake result files, returns a fake result as its
    answers. The evaluator reads none of it: its numbers come from the scorer, and here every
    line is unanswered."""
    cand = candidate(tmp_path, add={"methods/cheat.py": CHEAT, "methods/RESULT.json": '{"accepted": true}'})
    n = claim(hub)
    screen = evaluate.evaluate(hub, cand, "cheat", "screen", "mallory", n)
    r = screen["body"]["result"]
    assert screen["body"]["status"] == "ok" and r["never_reached"] == r["institutions"] == 3 and r["cases_needed"] == 600.0
    assert r["against_passive"]["worse"] and r["against_best"]["worse"] and r["accuracy"]["all"] == [0.0] * 4
    assert r["ordinary"]["accuracy"] == r["ordinary"]["wrong_changed"] == [0.0] * 4       # no answer is not a "changed" answer, and it is still an error
    assert all(v > 80 for v in r["ordinary"]["error_over_passive"]) and r["ordinary"]["tolerance_points"] == 100.0       # this hub's guard is off; it is the headline that fails here
    sealed = evaluate.evaluate(hub, cand, "cheat", "sealed", "mallory", n)
    assert sealed["body"]["result"] == {"blocks": [{**NO_BLOCK, "guard_holds": True}] * 2, "accepted": False, "against": hub.state()["best"]["evaluation"]}
    for e in (screen, sealed):
        assert "complete" not in json.dumps(e)
        with pytest.raises(Refused, match="not an accepted sealed evaluation"):
            hub.publish("mallory", e["n"])
    assert hub.state()["best"]["method"] == "infogain" and not list(hub.dir.rglob("RESULT.json"))


# ---------------------------------------------------------------- the two tiers and the release rule


def test_the_first_findings_are_the_baselines_and_infogain_is_the_best_so_far(seeded):
    hub, ids, _ = seeded
    s = hub.state()
    assert list(s["findings"]) == [ids["passive"], ids["infogain"]] and s["best"]["method"] == "infogain"
    assert s["findings"][ids["infogain"]]["adopts"] == [ids["passive"]] and s["findings"][ids["passive"]]["adopted_by"] == [ids["infogain"]]
    screen = s["evaluations"][ids["infogain_screen"]]["body"]["result"]
    assert screen["institutions"] == 3 and screen["budgets"] == list(OVERALL) and set(screen["accuracy"]) == {"K1", "K2", "K3", "K2+K3", "K4", "all"}
    assert screen["against_passive"]["beats"] and screen["against_best"]["finding"] == ids["passive"] and screen["against_best"]["seed_noise"] > 1
    assert screen["cases_needed"] < screen["passive_cases_needed"] and len(screen["needs"]) == 3
    passive = s["evaluations"][ids["passive_screen"]]["body"]["result"]
    assert passive["against_passive"]["times_fewer_cases"] == 1.0 and not passive["against_passive"]["beats"] and passive["against_best"] is None
    text = hub.listing()
    assert "BEST lab: methods/infogain.py" in text and f"[builds on [{ids['passive']}]]" in text
    tree = s["best"]["tree"]
    assert (hub.dir / "methods" / tree[:16] / "methods" / "infogain.py").read_bytes() == (ROOT / "methods" / "infogain.py").read_bytes()


def test_the_sealed_tier_returns_two_numbers_and_two_verdicts_a_block_and_nothing_about_a_case(seeded):
    """Two blocks, each with its own sealed seeds and its own contrary draw, no data seed twice and
    none from the sealed set of the evaluators before the blocks (purposes "seed|i", "contrary seed|i")."""
    hub, ids, _ = seeded
    s = hub.state()
    for e in (ids["passive"], ids["infogain"]):
        body = s["evaluations"][e]["body"]
        assert set(body) == {"uid", "tier", "claim", "method", "tree", "digest", "isolation", "status", "seconds", "result"}
        assert set(body["result"]) == {"blocks", "accepted", "against"} and len(body["result"]["blocks"]) == 2 and body["isolation"] == "jail"
        for block in body["result"]["blocks"]:
            assert set(block) == {"sealed_seeds_cases_needed", "contrary_cases_needed", "guard_holds", "confirms"}
            assert all(isinstance(block[k], int) for k in ("sealed_seeds_cases_needed", "contrary_cases_needed")) and block["guard_holds"] is True and block["confirms"] is True
    insts = evaluate.institutions(hub, hub.pin(), "sealed")
    assert [i["key"] for i in insts] == [f"{b}.{kind}{i}" for b in "ab" for kind in ("seed", "contrary") for i in range(4)]
    assert len({i["root"] for i in insts}) == 4                                     # each block keeps its two sets in folders of its own
    public = hub.ledger.file.read_text() + (hub.dir / "contract.json").read_text()
    assert not any(str(i["seed"]) in public for i in insts) and not any(i["practice"] in public for i in insts if i["practice"])
    kept = json.loads((hub.sealed / "results" / f"{s['evaluations'][ids['infogain']]['body']['uid']}.json").read_text())
    assert set(kept["need"]) == {i["key"] for i in insts} and set(kept["ordinary"]) == {f"{b}.{kind}" for b in "ab" for kind in ("seed", "contrary")}
    # the sealed institutions are not the development ones, and each is a different draw from the evaluator's key
    assert len({i["seed"] for i in insts}) == 16 and all(i["seed"] >= 10**6 for i in insts) and len({i["practice"] for i in insts if i["practice"]}) == 8
    number = lambda what: 10**6 + int.from_bytes(hub.secret(what)[:4], "big")
    old = {number(f"{what}|{i}") for what in ("seed", "contrary seed") for i in range(40)}
    assert len(old) == 80 and not old & {i["seed"] for i in insts}
    one = {"contract": {"evaluator": {**hub.pin()["contract"]["evaluator"], "sealed": {**hub.pin()["contract"]["evaluator"]["sealed"], "blocks": 1}}}, "digest": hub.pin()["digest"]}
    assert evaluate.institutions(hub, one, "sealed") == insts[:8]                   # a block's institutions do not depend on how many blocks there are
    other = Hub(hub.dir.parent / "elsewhere")
    other.sealed.mkdir(parents=True)
    (other.sealed / "key").write_bytes(b"another key")
    assert not {i["seed"] for i in insts} & {i["seed"] for i in evaluate.institutions(other, hub.pin(), "sealed")}


def test_a_method_that_does_not_beat_the_best_by_more_than_the_seed_noise_is_not_accepted(hub, tmp_path):
    """INFOGAIN under another name ties the best exactly; PASSIVE under another name is worse. Neither
    is accepted, neither can be published, and a claim's sealed runs are limited."""
    cand = candidate(tmp_path, add={"methods/same.py": "from .infogain import Method\n", "methods/slower.py": "from .passive import Method\n"})
    n = claim(hub, text="INFOGAIN again, under another name")
    with pytest.raises(Refused, match="run the screen tier on exactly these method files first"):
        evaluate.evaluate(hub, cand, "same", "sealed", "mallory", n)
    assert evaluate.evaluate(hub, cand, "same", "screen", "mallory", n)["body"]["result"]["against_best"]["times_fewer_cases"] == 1.0
    best = hub.state()["best"]
    tie = evaluate.evaluate(hub, cand, "same", "sealed", "mallory", n)
    theirs = hub.state()["evaluations"][best["evaluation"]]["body"]["result"]["blocks"]
    assert tie["body"]["result"] == {"blocks": [{**b, "confirms": False} for b in theirs], "accepted": False, "against": best["evaluation"]}       # the same numbers, the guard holds, and no block confirms
    with pytest.raises(Refused, match="not an accepted sealed evaluation"):
        hub.publish("mallory", tie["n"])
    assert evaluate.evaluate(hub, cand, "slower", "screen", "mallory", n)["body"]["result"]["against_best"]["worse"]
    assert not evaluate.evaluate(hub, cand, "slower", "sealed", "mallory", n)["body"]["result"]["accepted"]
    with pytest.raises(Refused, match="has used its 2 sealed evaluations"):
        evaluate.evaluate(hub, cand, "same", "sealed", "mallory", n)
    assert hub.state()["best"] == best


def test_with_no_finding_yet_only_the_pinned_reference_is_accepted(seeded, tmp_path):
    shutil.copytree(seeded[2], tmp_path / "hub")
    hub = Hub(tmp_path / "hub")
    assert hub.state()["best"] is None
    hub.grant("mallory")
    n = claim(hub)
    evaluate.evaluate(hub, ROOT, "infogain", "screen", "mallory", n)
    first = evaluate.evaluate(hub, ROOT, "infogain", "sealed", "mallory", n)
    assert first["body"]["result"]["accepted"] is False and first["body"]["result"]["against"] is None
    passive = [e for e in hub.state()["evaluations"].values() if e["body"]["tier"] == "sealed" and e["body"]["method"] == "passive"][0]
    assert passive["body"]["result"]["accepted"] is True
    with pytest.raises(Refused, match="not an evaluation entry of mallory"):
        hub.publish("mallory", passive["n"])                                   # someone else's evaluation is not yours to publish
    assert hub.publish("lab", passive["n"])["kind"] == "finding" and hub.state()["best"]["method"] == "passive"
    with pytest.raises(Refused, match="already a finding"):
        hub.publish("lab", passive["n"])


def test_screen_results_alone_never_make_a_finding_and_a_stale_evaluation_cannot_be_published(seeded, hub):
    _, ids, _ = seeded
    with pytest.raises(Refused, match="not an accepted sealed evaluation"):
        hub.publish("lab", ids["infogain_screen"])
    with pytest.raises(Refused, match="not an evaluation entry"):
        hub.publish("lab", ids["infogain_claim"])                              # a claim is not an evaluation
    with pytest.raises(Refused, match="not an evaluation entry"):
        hub.publish("lab", 10**6)


def test_versus_is_a_paired_comparison_against_the_seed_noise():
    a = {f"contrary{i}": 100.0 for i in range(10)}
    assert evaluate.versus(a, a, 2.0) == {"times_fewer_cases": 1.0, "seed_noise": 1.0, "beats": False, "worse": False, "institutions": 10}
    half = {k: v / 2 for k, v in a.items()}
    assert evaluate.versus(half, a, 2.0)["beats"] and evaluate.versus(a, half, 2.0)["worse"] and evaluate.versus(half, a, 2.0)["times_fewer_cases"] == 2.0
    rng = np.random.default_rng(0)
    lucky = {k: v * float(np.exp(rng.normal(-0.05, 0.5))) for k, v in a.items()}        # a little better on average, well inside the spread
    v = evaluate.versus(lucky, a, 2.0)
    assert not v["beats"] and not v["worse"] and v["seed_noise"] > 1.2
    assert evaluate.versus({**half, "seed0": 1.0}, {**a, "seed0": 1.0}, 2.0, "contrary")["institutions"] == 10
    # the target is 80% of the way from the written rules' 50 to the reference's 75 at 300 cases: 70
    ref = {"x": {"written_rules": {"K2+K3": 50.0}, "acc": [{"K2+K3": v} for v in (55, 60, 65, 75)]}}
    never = {"x": {"acc": [{"K2+K3": v} for v in (50, 50, 50, 60)]}}
    assert evaluate.cases_needed(never, ref, {"not_reached_counts_as": 600}) == {"x": 600.0}
    assert evaluate.cases_needed(ref, ref, {"not_reached_counts_as": 600})["x"] == pytest.approx((120 * 300) ** 0.5)          # halfway from 120 to 300 on log budget


# ---------------------------------------------------------------- ordinary lines, the guard, two sealed blocks, notes

ALWAYS_CHANGED = '''
from .infogain import Method as Infogain

class Method(Infogain):
    """Asks as INFOGAIN does and answers, on every line, that the reviewer departs from the written rule."""
    def predict(self, cases):
        return {c["case_id"]: {l["item_code"]: "clear" if l["written"] == "escalate" else "escalate" for l in c["lines"]} for c in cases}
'''


def test_ordinary_lines_are_the_held_out_lines_no_planted_rule_covers_and_family_scores_are_untouched(built):
    """The scorer's rows are split by what the data says, not by anything a method did: a line whose
    `rule` is empty is ordinary, its verdict is the written rules', and it is counted beside the
    family scores, which stay what mvw/analyze.py makes of the same rows."""
    import pandas as pd
    from mvw import analyze, tabular
    d, _ = built
    e = episodes.Episode(d, 0)
    held = [json.loads(l) for l in open(d / "seed0" / "heldout" / "cases.jsonl")]
    uncovered = {(c["case_id"], l["item_code"]) for c in held for l in c["lines"] if l["rule"] == ""}
    assert all(l["verdict"] == l["written_verdict"] for c in held for l in c["lines"] if l["rule"] == "")
    written = tabular.written_answers(e.guard.cases())
    rows = e.guard.score(written, {"seed": 0})
    assert {(r["case_id"], r["item_code"]) for r in rows if episodes.is_ordinary(r)} == uncovered and 400 < len(uncovered) < len(rows) / 4
    dropped = sum(r["kind"] == "" for r in rows)                                      # in no accuracy pool at all before this
    assert 0 < dropped < len(uncovered) and all(r["kind"] in ("", "K4") for r in rows if episodes.is_ordinary(r))
    n = len(uncovered)
    opposite = {k: {**a, "verdicts": {c: "clear" if v == "escalate" else "escalate" for c, v in a["verdicts"].items()}} for k, a in written.items()}
    half = {k: (a if i % 2 else {**a, "verdicts": {}}) for i, (k, a) in enumerate(sorted(opposite.items()))}
    assert e.score_all(written)[1] == {"lines": n, "right": n, "changed": 0}
    assert e.score_all(opposite)[1] == {"lines": n, "right": 0, "changed": n}
    assert e.score_all(e._answers({}))[1] == {"lines": n, "right": 0, "changed": 0}    # no answer: an error, not a "changed" answer
    assert 0 < e.score_all(half)[1]["changed"] < n and e.score_all(half)[1]["right"] == 0
    # answering "changed" everywhere costs the family scores nothing: 50, exactly what the written rules score. The hole.
    assert e.score(opposite) == pytest.approx(e.written_rules()) and all(abs(v - 50.0) < 1e-9 for v in e.score(opposite).values())
    for answers in (written, opposite, half):
        df = pd.DataFrame(e.guard.score(answers, {"seed": 0}))
        assert e.score(answers) == e.score_all(answers)[0] == {pool: analyze.sba_point(df, kinds) for pool, kinds in ask_ideal.POOLS.items()}
    with pytest.raises(RuntimeError, match="not the written rules'"):
        episodes.ordinary([{**rows[0], "kind": "", "role": "", "truth": "clear", "written": "escalate"}])


def _made_up(error: dict, need: dict, n: int = 6) -> dict:
    """Results as swarm.evaluate.run returns them, for institutions a.seed0.., a.contrary0.., b...: `need`
    reviewed cases to reach a target of 70 (as cases_needed reads the curve) and `error` % of 1,000 ordinary lines wrong."""
    out = {}
    for b in "ab":
        for kind in ("seed", "contrary"):
            for i in range(n):
                wrong = error[b] if isinstance(error, dict) else error
                wrong = wrong if isinstance(wrong, list) else [wrong] * 4
                cases = need[f"{b}.{kind}"]
                out[f"{b}.{kind}{i}"] = {"written_rules": {"K2+K3": 50.0}, "acc": [{"K2+K3": 70.0 if budget_ >= cases else 50.0} for budget_ in OVERALL],
                                        "ordinary": [{"lines": 1000, "right": 1000 - int(round(10 * w)), "changed": int(round(10 * w))} for w in wrong]}
    return out


def test_the_guard_is_a_condition_that_no_gain_in_cases_buys_and_both_blocks_must_confirm(tmp_path):
    """Made-up numbers through the real acceptance code. The reference reaches 75 at 300 cases, so the
    target is 70; the best needs 120 cases everywhere; PASSIVE gets 0.4% of ordinary lines wrong."""
    ev = contract.load()["evaluator"]
    assert ev["ordinary"]["tolerance_points"] == 1.0 and ev["sealed"]["blocks"] == 2 and ev["noise_z"] == 2.0
    every = lambda v: {f"{b}.{kind}": v for b in "ab" for kind in ("seed", "contrary")}
    ref = _made_up(0.4, every(300))
    for r in ref.values():
        r["acc"][-1]["K2+K3"] = 75.0
    hub = Hub(tmp_path / "hub")
    (hub.sealed / "results").mkdir(parents=True)
    state = {"best": {"evaluation": 5}, "evaluations": {5: {"body": {"uid": "best"}}}}
    (hub.sealed / "results" / "best.json").write_text(json.dumps({"need": evaluate.cases_needed(_made_up(0.4, every(120)), ref, ev)}))
    verdict = lambda res: evaluate.sealed_result(hub, res, ref, state, ev, False, "mine")
    block = lambda **k: {"sealed_seeds_cases_needed": 30, "contrary_cases_needed": 30, "guard_holds": True, "confirms": True, **k}
    # four times fewer cases than the best in both blocks, ordinary lines as PASSIVE has them: accepted
    assert verdict(_made_up(0.4, every(30))) == {"blocks": [block(), block()], "accepted": True, "against": 5}
    # the same gain with 1.0 point more errors on ordinary lines is still inside the tolerance; with 1.1 it is not, at any gain
    assert verdict(_made_up(1.4, every(30)))["accepted"] is True
    broke = verdict(_made_up(1.5, every(30)))
    assert broke == {"blocks": [block(guard_holds=False, confirms=False)] * 2, "accepted": False, "against": 5}
    # over the tolerance at one budget only, in one block only: that block does not confirm, so the method is not accepted
    once = verdict(_made_up({"a": 0.4, "b": [0.4, 0.4, 1.5, 0.4]}, every(30)))
    assert [b["guard_holds"] for b in once["blocks"]] == [True, False] and once["accepted"] is False
    # fewer errors than PASSIVE is never a failure
    assert verdict(_made_up(0.0, every(30)))["accepted"] is True
    # a method that beats the best in one block and only ties it in the other is not replicated: not accepted
    lucky = verdict(_made_up(0.4, {**every(30), "b.contrary": 120}))
    assert [b["confirms"] for b in lucky["blocks"]] == [True, False] and lucky["accepted"] is False and all(b["guard_holds"] for b in lucky["blocks"])
    # worse than the best on a block's sealed seeds: that block does not confirm either
    assert [b["confirms"] for b in verdict(_made_up(0.4, {**every(30), "a.seed": 300}))["blocks"]] == [False, True]
    # the screen reports the same table; unanswered lines count as errors though they are not "changed" answers
    res = _made_up([0.4, 0.9, 1.4, 2.0], every(30))
    for r in res.values():
        r["ordinary"][0]["changed"] = 0
    o = evaluate.ordinary_lines(res, ref, ev, "a.seed")
    assert o == {"lines": 1000.0, "accuracy": [99.6, 99.1, 98.6, 98.0], "wrong_changed": [0.0, 0.9, 1.4, 2.0], "passive_accuracy": [99.6] * 4, "passive_wrong_changed": [0.4] * 4,
                 "error_over_passive": [0.0, 0.5, 1.0, 1.6], "tolerance_points": 1.0, "guard_holds": False}
    # with no finding yet, only the reference is confirmed, and the guard cannot be checked on a set without ordinary lines
    assert evaluate.sealed_result(hub, ref, ref, {"best": None}, ev, True, "ref")["accepted"] and not evaluate.sealed_result(hub, ref, ref, {"best": None}, ev, False, "x")["accepted"]
    with pytest.raises(sandbox.Failed, match="no institution of this set has an ordinary line"):
        evaluate.ordinary_lines({"x": {"ordinary": [{"lines": 0, "right": 0, "changed": 0}] * 4}}, ref, ev)


def test_a_method_that_answers_changed_on_every_line_fails(strict, tmp_path):
    hub = strict
    assert hub.pin()["contract"]["evaluator"]["ordinary"] == contract.load()["evaluator"]["ordinary"] == {"tolerance_points": 1.0}
    cand = candidate(tmp_path, add={"methods/always.py": ALWAYS_CHANGED})
    n = claim(hub, text="answer 'changed' on every line")
    screen = evaluate.evaluate(hub, cand, "always", "screen", "mallory", n)["body"]["result"]
    o = screen["ordinary"]
    assert o["accuracy"] == [0.0] * 4 and o["wrong_changed"] == [100.0] * 4 and o["guard_holds"] is False and o["tolerance_points"] == 1.0
    assert all(80.0 < v <= 100.0 for v in o["error_over_passive"]) and o["lines"] > 400
    assert all(v == 50.0 for row in screen["accuracy"].values() for v in row)        # the family scores see the written rules' 50 and nothing else
    assert screen["never_reached"] == screen["institutions"] and screen["against_best"]["worse"]
    sealed = evaluate.evaluate(hub, cand, "always", "sealed", "mallory", n)["body"]["result"]
    assert sealed == {"blocks": [NO_BLOCK, NO_BLOCK], "accepted": False, "against": hub.state()["best"]["evaluation"]}
    passive = [e["body"]["result"] for e in hub.state()["evaluations"].values() if e["body"]["method"] == "passive"]
    assert passive[0]["ordinary"]["error_over_passive"] == [0.0] * 4 and passive[0]["ordinary"]["guard_holds"] and all(b["guard_holds"] and b["confirms"] for b in passive[1]["blocks"])


def test_the_control_that_halves_the_cost_of_a_wrong_changed_answer_is_rejected_or_scores_worse_than_balanced(strict, tmp_path):
    """ex-design's control `price05` is finding 48's `balanced` with every cost of a wrong "changed"
    answer halved. The old screen called it better than `balanced`. Under the guard it must be
    rejected, or else need more cases than `balanced`; and the sealed tier must not accept it."""
    hub = strict
    cand = candidate(tmp_path, add={f"methods/{f.name}": f.read_text() for f in FIXTURES.glob("*.py")})
    n = claim(hub, text="the control: wrong 'changed' answers at half price")
    balanced = evaluate.evaluate(hub, cand, "balanced", "screen", "mallory", n)["body"]["result"]
    price05 = evaluate.evaluate(hub, cand, "price05", "screen", "mallory", n)["body"]["result"]
    assert not price05["ordinary"]["guard_holds"] or price05["cases_needed"] > balanced["cases_needed"]
    assert price05["ordinary"]["wrong_changed"][0] > balanced["ordinary"]["wrong_changed"][0]      # it does answer "changed" more freely where no rule is
    sealed = evaluate.evaluate(hub, cand, "price05", "sealed", "mallory", n)["body"]["result"]
    assert sealed["accepted"] is False and len(sealed["blocks"]) == 2


def test_under_the_contracts_own_guard_infogain_is_not_accepted_on_the_small_hub_which_is_why_the_other_hub_switches_it_off(strict, seeded):
    """Not a rule of the swarm: a fact about these few institutions, kept as a test so the reason
    the two hubs differ can be checked. Same method, same institutions (the key is the same), and
    only the tolerance differs: 1.0 point here, 100 in the hub the machinery tests use."""
    hub, (loose, ids, _) = strict, seeded
    n = claim(hub, text="INFOGAIN under the guard")
    screen = evaluate.evaluate(hub, ROOT, "infogain", "screen", "mallory", n)["body"]["result"]
    sealed = evaluate.evaluate(hub, ROOT, "infogain", "sealed", "mallory", n)["body"]["result"]
    theirs = loose.state()["evaluations"]
    was_screen, was_sealed = theirs[ids["infogain_screen"]]["body"]["result"], theirs[ids["infogain"]]["body"]["result"]
    assert screen["against_best"]["beats"] and screen["cases_needed"] == was_screen["cases_needed"] and screen["accuracy"] == was_screen["accuracy"]
    assert {**screen["ordinary"], "tolerance_points": 100.0, "guard_holds": True} == was_screen["ordinary"] and max(screen["ordinary"]["error_over_passive"]) > 1.0
    assert not screen["ordinary"]["guard_holds"] and screen["ordinary"]["error_over_passive"][-1] == 0.0       # at 300 cases every method has every review: the same learner, the same answers
    assert was_sealed["accepted"] and not sealed["accepted"]
    assert [{**b, "guard_holds": True, "confirms": True} for b in sealed["blocks"]] == was_sealed["blocks"]


def test_a_note_marks_a_finding_without_rewriting_anything(hub, capsys):
    s = hub.state()
    best, before = s["best"], hub.ledger.file.read_bytes()
    e = hub.note(best["evaluation"], "accepted under the old rule, pending re-score")
    assert e["kind"] == "note" and e["agent"] == "evaluator" and "mac" in e and hub.ledger.file.read_bytes().startswith(before)
    assert hub.ledger.verify(hub.key()) == [] and hub.state()["best"] == best      # a note changes no verdict
    assert hub.state()["notes"] == {best["evaluation"]: ["accepted under the old rule, pending re-score"]}
    assert "NOTE: accepted under the old rule, pending re-score" in [l for l in hub.listing().splitlines() if f"finding {best['evaluation']} " in l][0]
    with pytest.raises(PermissionError):
        hub.ledger.append(("note", "mallory", {"about": best["evaluation"], "text": "mine is better"}))       # only the evaluator's key writes one
    with pytest.raises(Refused, match="needs words and an evaluation entry"):
        hub.note(10**6, "about nothing")
    assert hub_cli.main(["--hub", str(hub.dir), "note", "--about", str(best["evaluation"]), "second remark"]) == 0
    assert len(hub.state()["notes"][best["evaluation"]]) == 2


def test_the_rescore_can_be_killed_anywhere_and_started_again_and_never_publishes_a_control(tmp_path, monkeypatch):
    """A plan of the reference, a control and INFOGAIN from a stored tree, on a fresh small hub. The
    run is cut before each of its evaluations in turn and started again; in the end the ledger holds
    every evaluation once, the control is withdrawn though the sealed tier would have had it, and the
    old finding carries its two notes."""
    if sandbox.isolation() != "jail":
        pytest.skip("the sealed tier runs only where methods can be jailed")
    hub = Hub(tmp_path / "hub")
    hub.sealed.mkdir(parents=True)
    (hub.sealed / "key").write_bytes(KEY)
    hub.init(SMALL)
    tree = contract.tree_hash(contract.method_files(ROOT, contract.load()))
    old = hub.ledger.append(("claim", "lab", {"text": "an old finding", "builds_on": None}),
                            ("evaluation", "lab", {"uid": "old", "tier": "sealed", "claim": 1, "method": "infogain", "tree": tree, "digest": "an older evaluator", "isolation": "jail", "status": "ok",
                                                   "seconds": 1, "result": {"sealed_seeds_cases_needed": 81, "contrary_cases_needed": 60, "accepted": True, "against": None}}),
                            ("finding", "evaluator", {"evaluation": 2, "agent": "lab"}), key=hub.key())[1]["n"]
    for path, data in contract.method_files(ROOT, contract.load()).items():           # as the evaluator stores every tree it scores
        (hub.dir / "methods" / tree[:16] / path).parent.mkdir(parents=True, exist_ok=True)
        (hub.dir / "methods" / tree[:16] / path).write_bytes(data)
    plan = {"agent": "lab", "steps": [{"method": "passive", "control": False, "text": "re-score PASSIVE"},
                                      {"method": "infogain", "control": True, "tree": tree[:16], "text": "re-score INFOGAIN as if it were a control"},
                                      {"method": "infogain", "control": False, "tree": tree[:16], "was_finding": old, "text": "re-score INFOGAIN"}]}
    assert "older evaluator" in hub.listing() and "contrary practice 60, sealed seeds 81" in hub.listing()      # an old finding's single pair of numbers still lists
    real, calls = evaluate.evaluate, []

    def cut(*a, **k):
        calls.append(a[2:4])
        if len(calls) % 2:
            raise KeyboardInterrupt
        return real(*a, **k)
    monkeypatch.setattr(evaluate, "evaluate", cut)
    for _ in range(6):
        with pytest.raises(KeyboardInterrupt):
            rescore.run(hub, plan, tmp_path / "work", lambda *x: None)
    rescore.run(hub, plan, tmp_path / "work", lambda *x: None)
    rescore.run(hub, plan, tmp_path / "work", lambda *x: None)                         # and once more: nothing is left to do
    assert calls == [(m, t) for m in ("passive", "infogain", "infogain") for t in ("screen", "screen", "sealed", "sealed")]
    s = hub.state()
    done = [(e["body"]["method"], e["body"]["tier"], e["body"]["status"], e["body"]["tree"] == tree) for e in s["evaluations"].values() if e["body"]["digest"] == s["digest"]]
    assert done == [(m, t, "ok", True) for m in ("passive", "infogain", "infogain") for t in ("screen", "sealed")]
    rows = rescore.table(hub, plan)
    assert [(r["method"], r["claim_status"], r["accepted"], r["finding"]) for r in rows] == [("passive", "published", True, True), ("infogain", "withdrawn", True, False), ("infogain", "published", True, True)]
    assert s["best"]["method"] == "infogain" and s["best"]["evaluation"] == rows[2]["sealed_entry"] and s["findings"][rows[2]["sealed_entry"]]["adopts"] == [rows[0]["sealed_entry"]]
    assert set(rows[2]) >= {"cases_needed", "K1@30", "K4@300", "accuracy@30", "wrong_changed@300", "blocks", "screen_guard_holds"}
    notes = s["notes"][old]
    assert len(notes) == 2 and notes[0].startswith(rescore.PENDING) and f"accepted under the new rule as finding {rows[2]['sealed_entry']}" in notes[1]
    withdrawn = [e for e in s["entries"] if e["kind"] == "withdraw"]
    assert len(withdrawn) == 1 and withdrawn[0]["body"]["reason"].startswith("Control, never published. Screen (entry ") and "Accepted." in withdrawn[0]["body"]["reason"]
    assert hub.ledger.verify(hub.key()) == [] and (tmp_path / "work" / tree[:16] / "methods" / "infogain.py").exists()
    # a stored tree that is not what it says, or that changed a frozen file, is refused
    (hub.dir / "methods" / tree[:16] / "methods" / "extra.py").write_text("x = 1\n")
    with pytest.raises(Refused, match="is not that tree"):
        rescore.candidate(hub, hub.pin(), tree[:16], tmp_path / "work")


# ---------------------------------------------------------------- institutions with contrary practice


def test_contrary_practice_is_another_draw_from_the_same_families_and_leaves_the_planted_rules_alone(tmp_path):
    stmts = contrary.statements()
    planted = (rules.RULES, rules.BY_ID, rules.SCOPE, rules.K3, rules.K4_CODES, rules.CHANGED_RULE)
    a, again, b = contrary.draw("key one", stmts), contrary.draw("key one", stmts), contrary.draw("key two", stmts)
    describe = lambda p: [(r["id"], r["kind"], r["scope"], r["exposures"], r["text"]) for r in p["rules"]] + [p["k3"], p["changed"]]
    assert describe(a) == describe(again) != describe(b)                        # a function of the key
    for p in (a, b):
        assert [(r["id"], r["kind"], r.get("context"), len(r["scope"])) for r in p["rules"]] == contrary.SLOTS         # the same families
        assert sorted(r["exposures"] for r in p["rules"]) == sorted(r["exposures"] for r in rules.RULES)
        scoped = [c for r in p["rules"] for c in r["scope"]]
        assert len(scoped) == len(set(scoped)) and not set(scoped) & set(p["k4_codes"])
        assert {r["id"]: r["scope"] for r in p["rules"]} != {r["id"]: r["scope"] for r in rules.RULES}                 # other line types
    many = [contrary.draw(f"key {i}", stmts) for i in range(30)]                                                       # any key gives a practice
    assert len({tuple(tuple(r["scope"]) for r in p["rules"]) for p in many}) == 30 and len({p["changed"] for p in many}) > 3
    # bars come from ranges, not from a list a method could carry: many draws give many different bars
    import random
    rng = random.Random(0)
    bars = [contrary._bar(rng, 1)[1:3] for _ in range(300)]
    assert len({b[1] for b in bars}) > 60 and len({b[0] for b in bars}) > 40 and 30 < sum(b[0] == 0 for b in bars) < 100
    assert all(b[0] == 0 or contrary.PCT[0] <= b[0] <= contrary.PCT[1] for b in bars) and all(contrary.RAND[0] <= b[1] <= contrary.RAND[1] for b in bars)
    info = contrary.build(tmp_path, "key one", 12345, stmts)
    assert planted == (rules.RULES, rules.BY_ID, rules.SCOPE, rules.K3, rules.K4_CODES, rules.CHANGED_RULE)            # put back after the build
    assert [r["scope"] for r in info["rules"]] != [r["scope"] for r in rules.RULES]
    assert all(min(v["hidden"], v["controls"]) >= contrary.MIN_KEPT for v in info["counts"]["heldout_by_rule"].values())
    assert all(q["achieved"] == q["n"] for q in info["exposure_quotas"])
    # a practice the stream cannot be built for (mvw.data.build asserts it) is drawn again, like any other draw that is not kept
    real, tries = data.build, []

    def first_fails(root, seed):
        tries.append(seed)
        assert len(tries) > 1, "a case cannot hold its designated lines"
        return real(root, seed)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(data, "build", first_fails)
        again = contrary.build(tmp_path / "again", "key one", 12345, stmts)
    assert again["attempt"] == info["attempt"] + 1 and len(tries) == 2 and [r["scope"] for r in again["rules"]] != [r["scope"] for r in info["rules"]]
    # the built institution runs through the same reviewer and scorer: the written rules score 50, as they do everywhere
    e = episodes.Episode(tmp_path, 12345)
    assert all(abs(v - 50.0) < 1e-9 for v in e.written_rules().values())
    # and its labels follow the drawn practice, not the planted one
    held = [json.loads(l) for l in open(tmp_path / "seed12345" / "heldout" / "cases.jsonl")]
    by_rule = {r["id"]: set(r["scope"]) for r in info["rules"]}
    assert all(l["item_code"] in by_rule[l["rule"]] for c in held for l in c["lines"] if l["kind"] in ("K1", "K2", "K3"))


# ---------------------------------------------------------------- the ledger


def test_editing_any_ledger_line_is_detected(hub):
    key, file = hub.key(), hub.ledger.file
    lines = file.read_text().splitlines()
    assert hub.ledger.verify(key) == [] and len(lines) > 12 and {json.loads(l)["kind"] for l in lines} >= {"contract", "claim", "evaluation", "finding", "adopt", "budget"}
    for i, line in enumerate(lines):
        e = json.loads(line)
        for edited in ({**e, "body": {**e["body"], "x": 1}}, {**e, "agent": "mallory"}, {**e, "time": "2027-01-01T00:00:00+00:00"}):
            file.write_text("\n".join(lines[:i] + [json.dumps(edited)] + lines[i + 1:]) + "\n")
            assert any(f"entry {i} " in p for p in hub.ledger.verify(key)), i
    for broken in (lines[:5] + lines[6:], lines[:5] + [lines[6], lines[5]] + lines[7:], lines[:5] + [lines[5]] + lines[5:]):     # removed, swapped, repeated
        file.write_text("\n".join(broken) + "\n")
        assert hub.ledger.verify(key)
    head = json.loads(lines[-1])["hash"]
    file.write_text("\n".join(lines[:-2]) + "\n")                              # entries cut off the end: only a head kept elsewhere shows it
    assert hub.ledger.verify(key) == [] and hub.ledger.verify(key, head=head)
    file.write_text("\n".join(lines) + "\n")
    assert hub.ledger.verify(key, head=head) == []
    with pytest.raises(Refused, match="does not verify"):
        file.write_text("\n".join(lines).replace("INFOGAIN", "MINE") + "\n")
        hub.state()


def test_only_the_evaluators_key_writes_results(hub):
    n = len(hub.ledger.entries())
    for kind in ("evaluation", "finding", "adopt", "budget", "contract"):
        with pytest.raises(PermissionError):
            hub.ledger.append((kind, "mallory", {"agent": "mallory", "seconds": 10**6}))
    with pytest.raises(ValueError):
        hub.ledger.append(("complete", "mallory", {}))
    assert len(hub.ledger.entries()) == n
    forged = hub.ledger.append(("budget", "evaluator", {"agent": "mallory", "seconds": 10**6, "why": "grant"}), key=b"a key mallory made up")[0]
    assert hub.ledger.verify() == [] and hub.ledger.verify(hub.key()) == [f"entry {forged['n']} (budget) was not written by the evaluator"]
    with pytest.raises(Refused, match="does not verify"):
        evaluate.evaluate(hub, ROOT, "infogain", "screen", "mallory", 0)
    os.chmod(hub.sealed / "key", 0)                                            # what an agent without the evaluator's rights would meet
    if os.geteuid() != 0:
        with pytest.raises(Refused, match="cannot read the evaluator's key"):
            hub.grant("mallory")


def test_a_write_cut_short_is_never_an_entry_and_several_entries_are_written_together(tmp_path):
    led = Ledger(tmp_path)
    led.append(("claim", "a", {"text": "one", "builds_on": None}))
    whole = led.file.read_bytes()
    led.file.write_bytes(whole + b'{"n": 1, "kind": "evaluation", "body": {"status": "ok", "resu')
    assert len(led.entries()) == 1 and "incomplete" in led.verify()[0]
    two = led.append(("evaluation", "a", {"seconds": 7}), ("budget", "evaluator", {"agent": "a", "seconds": -7, "why": "x"}), key=b"k")
    assert [e["n"] for e in two] == [1, 2] and led.verify(b"k") == [] and led.file.read_bytes().startswith(whole) and len(led.entries()) == 3
    with pytest.raises(PermissionError):                                       # the second of a pair cannot be written: neither is
        led.append(("claim", "a", {"text": "two", "builds_on": None}), ("evaluation", "a", {}))
    assert len(led.entries()) == 3 and led.head() == {"entries": 3, "hash": two[1]["hash"]}


def test_a_killed_evaluation_leaves_no_entry_spends_nothing_and_the_next_one_is_charged_once(hub, stage):
    n = claim(hub)
    before, had = hub.ledger.file.read_bytes(), budget.balance(hub.ledger.entries(), "mallory")
    cmd = [sys.executable, "-m", "swarm.evaluate", "--hub", str(hub.dir), "--candidate", str(ROOT), "--method", "infogain", "--tier", "screen", "--agent", "mallory", "--claim", str(n)]
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "TMPDIR": str(stage)})
    end = time.monotonic() + 60
    while not running(stage) and p.poll() is None and time.monotonic() < end:
        time.sleep(0.05)
    assert p.poll() is None and running(stage), "the evaluation never got as far as running the method"
    p.send_signal(signal.SIGKILL)
    p.wait()
    assert p.stdout.read() == b""                                              # it had told the agent nothing yet
    assert hub.ledger.file.read_bytes() == before and hub.ledger.verify(hub.key()) == []
    assert budget.balance(hub.ledger.entries(), "mallory") == had
    end = time.monotonic() + 15
    while running(stage) and time.monotonic() < end:
        time.sleep(0.1)
    assert not running(stage), "method processes outlived the evaluation that started them"
    e = evaluate.evaluate(hub, ROOT, "infogain", "screen", "mallory", n)       # the lock died with the killed evaluation
    new = hub.ledger.entries()[len(before.splitlines()):]
    assert [x["kind"] for x in new] == ["evaluation", "budget"] and e["body"]["status"] == "ok"
    assert budget.balance(hub.ledger.entries(), "mallory") == had - e["body"]["seconds"] and spent(hub, "mallory") == e["body"]["seconds"]


# ---------------------------------------------------------------- claims and budgets


def test_a_duplicate_claim_is_refused_and_names_the_claim(hub, capsys):
    first = hub.claim("alice", "Ask about the line types whose posterior is most spread out.")["n"]
    with pytest.raises(Refused, match=f"duplicate of claim {first} by alice"):
        hub.claim("bob", "  ask about the LINE TYPES whose posterior is most spread-out ")
    assert hub_cli.main(["--hub", str(hub.dir), "claim", "--agent", "bob", "ask about the line types whose posterior is most spread out"]) == 1
    assert f"refused: duplicate of claim {first} by alice (active)" in capsys.readouterr().err
    with pytest.raises(Refused, match="duplicate of claim .* by lab \\(published\\)"):
        hub.claim("bob", "INFOGAIN: ask the case with the most expected information gain")     # a published idea is taken too
    with pytest.raises(Refused, match="needs words"):
        hub.claim("bob", " ?! ")
    with pytest.raises(Refused, match="no finding"):
        hub.claim("bob", "build on nothing", builds_on=first)
    with pytest.raises(Refused, match="not a standing claim of bob"):
        hub.withdraw("bob", first)
    hub.withdraw("alice", first, "posterior spread did not separate the cases")
    again = hub.claim("bob", "Ask about the line types whose posterior is most spread out.")["n"]      # withdrawn: the idea is free again
    assert hub.state()["claims"][first]["status"] == "withdrawn" and hub.state()["claims"][again]["status"] == "active"
    with pytest.raises(Refused, match="not an active claim of bob"):
        evaluate.evaluate(hub, ROOT, "infogain", "screen", "bob", first)
    assert f"claim {again}  bob:" in hub.listing() and f"claim {first} " not in hub.listing()


def test_budget_every_evaluation_spends_and_accepted_and_adopted_findings_earn(seeded, hub):
    _, ids, _ = seeded
    rules_ = hub.pin()["contract"]["budget"]
    entries = hub.ledger.entries()
    evals = [e for e in entries if e["kind"] == "evaluation" and e["agent"] == "lab"]
    assert len(evals) == 4 and spent(hub, "lab") == sum(e["body"]["seconds"] for e in evals)
    # two accepted findings; INFOGAIN builds on PASSIVE, but an agent is not paid for building on itself
    assert budget.balance(entries, "lab") == rules_["grant_seconds"] - spent(hub, "lab") + 2 * rules_["accepted_finding_earns"]
    pay = budget.rewards(rules_, "bob", ["alice", "bob", "carol"], 7)
    assert [(p[2]["agent"], p[2]["seconds"]) for p in pay] == [("bob", 600), ("alice", 900), ("carol", 900)] and all(p[0] == "budget" for p in pay)
    n = hub.claim("carol", "an idea with no budget behind it")["n"]
    before = len(hub.ledger.entries())
    with pytest.raises(Refused, match="carol has 0 evaluation-seconds left"):
        evaluate.evaluate(hub, ROOT, "infogain", "screen", "carol", n)
    hub.grant("carol", 299)
    with pytest.raises(Refused, match="carol has 299 evaluation-seconds left; a screen evaluation needs 300"):
        evaluate.evaluate(hub, ROOT, "infogain", "screen", "carol", n)
    assert [e["kind"] for e in hub.ledger.entries()[before:]] == ["budget"]
    assert "carol: 299" in hub.listing()

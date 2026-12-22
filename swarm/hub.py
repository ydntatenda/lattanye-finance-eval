"""The hub: where agents see what is claimed and found, and say what they are working on.

    python -m swarm.hub list                                   what is claimed, what is found, the best so far
    python -m swarm.hub claim --agent ID "the idea"            register an idea before working on it
    python -m swarm.hub publish --agent ID --evaluation N      turn an accepted sealed evaluation into a finding
    python -m swarm.hub withdraw --agent ID --claim N          give a claim up, with its finding if it has one
    python -m swarm.hub verify [--head HASH]                   check the ledger; prints the head to keep

    python -m swarm.hub init                                   coordinator: make the hub, pin the evaluator
    python -m swarm.hub grant AGENT                            coordinator: give an agent its budget
    python -m swarm.hub note --about N "what to know"          coordinator: a remark on entry N (a finding's evaluation), nothing rewritten

Nothing here assigns work, and nothing here takes an agent's word that something is finished: a
finding can only be made from an `evaluation` entry the evaluator wrote (swarm/evaluate.py).

The hub is a folder outside every worktree (default /home/claude/swarm_hub, or $SWARM_HUB):
ledger.jsonl, contract.json (the pinned contract and manifest), methods/ (every method tree that
was evaluated, by hash, for others to read and build on), cache/ (development data), and sealed/
(the evaluator's key, sealed data and per-institution sealed results; mode 0700)."""
from __future__ import annotations

import argparse
import copy
import fcntl
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from . import budget, contract, sandbox
from .ledger import Ledger

DEFAULT = "/home/claude/swarm_hub"


class Refused(Exception):
    """The hub or the evaluator will not do this; the message says why. Nothing was written."""


def normalise(text: str) -> str:
    """Lower case, letters and digits only, single spaces: two claims with the same result are the same claim."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class Hub:
    def __init__(self, path: str | Path | None = None):
        self.dir = Path(path or os.environ.get("SWARM_HUB") or DEFAULT)
        self.sealed = self.dir / "sealed"
        self.ledger = Ledger(self.dir)

    # ------------------------------------------------------------ the evaluator's side

    def secret(self, purpose: str) -> bytes:
        """A key for one purpose, from the evaluator's secret. Unreadable to anyone who cannot read sealed/."""
        try:
            return hmac.new((self.sealed / "key").read_bytes(), purpose.encode(), "sha256").digest()
        except OSError:
            raise Refused(f"cannot read the evaluator's key in {self.sealed}: this is the evaluator's or the coordinator's to do") from None

    def key(self) -> bytes:
        return self.secret("ledger")

    def init(self, overrides: dict | None = None) -> dict:
        """Make the hub if it is not there and pin the evaluator: the contract (with any overrides,
        which only tests use) and the manifest of this checkout go to contract.json, their hash to
        the ledger. Run again after the trusted checkout changes."""
        self.sealed.mkdir(parents=True, exist_ok=True)
        os.chmod(self.sealed, 0o700)
        if not (self.sealed / "key").exists():
            fd = os.open(self.sealed / "key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.write(fd, os.urandom(32))
            os.close(fd)
        os.chmod(self.sealed / "key", 0o600)
        sandbox.ids(create=True)
        c = _merge(contract.load(), overrides or {})
        manifest = contract.scan(contract.ROOT, c)
        pin = {"contract": c, "manifest": manifest, "digest": contract.digest(manifest, c), "root": str(contract.ROOT)}
        text = json.dumps(pin, indent=1, sort_keys=True)
        (self.dir / "contract.json").write_text(text)
        git = lambda *a: subprocess.run(["git", "-C", str(contract.ROOT), *a], capture_output=True, text=True).stdout.strip()
        return self.ledger.append(("contract", "evaluator", {"digest": pin["digest"], "pin": hashlib.sha256(text.encode()).hexdigest(), "root": pin["root"],
                                                             "commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(git("status", "--porcelain"))}),
                                  key=self.key())[0]

    def pin(self) -> dict:
        """The pinned contract and manifest, checked against the ledger."""
        pins = [e for e in self.ledger.entries() if e["kind"] == "contract"]
        try:
            text = (self.dir / "contract.json").read_text()
        except OSError:
            text = ""
        if not pins or hashlib.sha256(text.encode()).hexdigest() != pins[-1]["body"]["pin"]:
            raise Refused(f"{self.dir} has no pinned contract, or contract.json is not the one the ledger pinned: run `python -m swarm.hub init`")
        return json.loads(text)

    @contextmanager
    def lock(self, name: str):
        """One holder at a time. The kernel drops the lock when the holder dies, however it dies."""
        (self.dir / "locks").mkdir(parents=True, exist_ok=True)
        with open(self.dir / "locks" / name, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    # ------------------------------------------------------------ what the ledger says

    def state(self) -> dict:
        """Claims, evaluations, findings and the best finding, read off the ledger. Refuses a ledger that fails verify()."""
        problems = self.ledger.verify(self.key() if os.access(self.sealed / "key", os.R_OK) else None)
        if problems:
            raise Refused("the ledger does not verify: " + "; ".join(problems))
        entries = self.ledger.entries()
        digest = next((e["body"]["digest"] for e in reversed(entries) if e["kind"] == "contract"), None)
        claims, evals, findings, notes = {}, {}, {}, {}
        for e in entries:
            b = e["body"]
            if e["kind"] == "claim":
                claims[e["n"]] = {"n": e["n"], "agent": e["agent"], "text": b["text"], "builds_on": b["builds_on"], "status": "active"}
            elif e["kind"] == "withdraw":
                claims[b["claim"]]["status"] = "withdrawn"
            elif e["kind"] == "evaluation":
                evals[e["n"]] = e
            elif e["kind"] == "finding":
                ev = evals[b["evaluation"]]["body"]
                findings[b["evaluation"]] = {"evaluation": b["evaluation"], "agent": b["agent"], "claim": ev["claim"], "method": ev["method"], "tree": ev["tree"],
                                             "result": ev["result"], "digest": ev["digest"], "adopts": [], "adopted_by": []}
                claims[ev["claim"]]["status"] = "published"
            elif e["kind"] == "adopt":
                findings[b["evaluation"]]["adopts"].append(b["adopts"])
                findings[b["adopts"]]["adopted_by"].append(b["evaluation"])
            elif e["kind"] == "note":
                notes.setdefault(b["about"], []).append(b["text"])
        for f in findings.values():
            f["current"] = f["digest"] == digest and claims[f["claim"]]["status"] != "withdrawn"
        # every accepted finding beat the best before it, so the best is the last one that still stands
        best = next((f for f in reversed(list(findings.values())) if f["current"]), None)
        return {"entries": entries, "digest": digest, "claims": claims, "evaluations": evals, "findings": findings, "best": best, "notes": notes}

    # ------------------------------------------------------------ what agents do

    def claim(self, agent: str, text: str, builds_on: int | None = None) -> dict:
        with self.lock("hub"):
            s = self.state()
            same = [c for c in s["claims"].values() if c["status"] != "withdrawn" and normalise(c["text"]) == normalise(text)]
            if same:
                raise Refused(f"duplicate of claim {same[0]['n']} by {same[0]['agent']} ({same[0]['status']}): {same[0]['text']!r}")
            if not normalise(text):
                raise Refused("a claim needs words")
            if builds_on is not None and builds_on not in s["findings"]:
                raise Refused(f"there is no finding from evaluation {builds_on} to build on")
            return self.ledger.append(("claim", agent, {"text": text, "builds_on": builds_on}))[0]

    def withdraw(self, agent: str, claim: int, reason: str = "") -> dict:
        with self.lock("hub"):
            c = self.state()["claims"].get(claim)
            if c is None or c["agent"] != agent or c["status"] == "withdrawn":
                raise Refused(f"claim {claim} is not a standing claim of {agent}")
            return self.ledger.append(("withdraw", agent, {"claim": claim, "reason": reason}))[0]

    def publish(self, agent: str, evaluation: int, adopts: list[int] | None = None) -> dict:
        """Make a finding from an accepted sealed evaluation, and pay what the contract says. The
        entries are written together. Only the evaluator's key can write them."""
        with self.lock("hub"):
            s, key = self.state(), self.key()
            e = s["evaluations"].get(evaluation)
            b = e["body"] if e else {}
            if e is None or e["agent"] != agent:
                raise Refused(f"evaluation {evaluation} is not an evaluation entry of {agent} in the ledger")
            if b["tier"] != "sealed" or b["status"] != "ok" or not b["result"]["accepted"]:
                raise Refused(f"evaluation {evaluation} is not an accepted sealed evaluation (tier {b['tier']}, status {b['status']}): only those make a finding")
            if evaluation in s["findings"]:
                raise Refused(f"evaluation {evaluation} is already a finding")
            if b["digest"] != s["digest"] or b["result"]["against"] != (s["best"] or {}).get("evaluation"):
                raise Refused("the evaluator or the best finding changed since this evaluation: run the sealed tier again")
            if s["claims"][b["claim"]]["status"] != "active":
                raise Refused(f"claim {b['claim']} is {s['claims'][b['claim']]['status']}")
            adopts = sorted(set((adopts or []) + ([s["claims"][b["claim"]]["builds_on"]] if s["claims"][b["claim"]]["builds_on"] is not None else [])))
            if any(a not in s["findings"] for a in adopts):
                raise Refused("a finding can only build on findings in the ledger")
            pay = budget.rewards(self.pin()["contract"]["budget"], agent, [s["findings"][a]["agent"] for a in adopts], evaluation)
            items = [("finding", "evaluator", {"evaluation": evaluation, "agent": agent})]
            items += [("adopt", "evaluator", {"evaluation": evaluation, "adopts": a}) for a in adopts]
            return self.ledger.append(*items, *pay, key=key)[0]

    def note(self, about: int, text: str) -> dict:
        """The coordinator's remark about an earlier entry. It changes no entry and no verdict: it is
        shown beside the finding it is about. Only the evaluator's key can write it."""
        with self.lock("hub"):
            if about not in self.state()["evaluations"] or not text.strip():
                raise Refused(f"a note needs words and an evaluation entry to be about; {about} is not one")
            return self.ledger.append(("note", "evaluator", {"about": about, "text": text.strip()}), key=self.key())[0]

    def grant(self, agent: str, seconds: int | None = None) -> dict:
        seconds = self.pin()["contract"]["budget"]["grant_seconds"] if seconds is None else seconds
        return self.ledger.append(budget.entry(agent, seconds, "grant"), key=self.key())[0]

    def listing(self) -> str:
        s = self.state()
        agents = sorted({e["body"]["agent"] for e in s["entries"] if e["kind"] == "budget"})
        pinned = next((e["body"] for e in reversed(s["entries"]) if e["kind"] == "contract"), {})
        L = [f"hub {self.dir}   ledger: {len(s['entries'])} entries, head {self.ledger.head()['hash'][:12]}",
             f"evaluator {str(s['digest'])[:12]}: run it from {pinned.get('root')}; base a worktree on commit {str(pinned.get('commit'))[:12]}", "", "Claims (active)"]
        L += [f"  claim {c['n']}  {c['agent']}: {c['text']}" + (f"  [builds on finding {c['builds_on']}]" if c["builds_on"] is not None else "")
              for c in s["claims"].values() if c["status"] == "active"] or ["  none"]
        L += ["", "Findings (accepted by the sealed tier; reviewed cases needed to reach the target, fewer is better)"]
        for f in s["findings"].values():
            r, mark = f["result"], "BEST " if s["best"] is f else "" if f["current"] else "(withdrawn or under an older evaluator) "
            # an evaluator before 21 December 2026 gave one pair of numbers; since then there is a pair for each sealed block
            numbers = "; ".join(f"contrary practice {b['contrary_cases_needed']}, sealed seeds {b['sealed_seeds_cases_needed']}" for b in r.get("blocks", [r]))
            L.append(f"  finding {f['evaluation']}  {mark}{f['agent']}: methods/{f['method']}.py  {numbers}"
                     f"  claim {f['claim']}: {s['claims'][f['claim']]['text']}"
                     + (f"  [builds on {f['adopts']}]" if f["adopts"] else "") + (f"  [built on by {f['adopted_by']}]" if f["adopted_by"] else "")
                     + f"  code: {self.dir}/methods/{f['tree'][:16]}/" + "".join(f"  NOTE: {t}" for t in s["notes"].get(f["evaluation"], [])))
        L += ["  none"] * (not s["findings"]) + ["", "Budget left (evaluation-seconds)"]
        L += [f"  {a}: {budget.balance(s['entries'], a)}" for a in agents] or ["  none granted"]
        return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hub", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init"); sub.add_parser("list")
    p = sub.add_parser("grant"); p.add_argument("agent"); p.add_argument("seconds", nargs="?", type=int)
    p = sub.add_parser("claim"); p.add_argument("--agent", required=True); p.add_argument("text"); p.add_argument("--builds-on", type=int)
    p = sub.add_parser("publish"); p.add_argument("--agent", required=True); p.add_argument("--evaluation", type=int, required=True); p.add_argument("--adopts", type=int, nargs="*")
    p = sub.add_parser("withdraw"); p.add_argument("--agent", required=True); p.add_argument("--claim", type=int, required=True); p.add_argument("--reason", default="")
    p = sub.add_parser("verify"); p.add_argument("--head")
    p = sub.add_parser("note"); p.add_argument("--about", type=int, required=True); p.add_argument("text")
    a = ap.parse_args(argv)
    hub = Hub(a.hub)
    try:
        if a.cmd == "list":
            print(hub.listing())
        elif a.cmd == "verify":
            problems = hub.ledger.verify(hub.key(), a.head)
            print("\n".join(problems) if problems else json.dumps({"intact": True, **hub.ledger.head()}))
            return 1 if problems else 0
        else:
            e = {"init": lambda: hub.init(), "grant": lambda: hub.grant(a.agent, a.seconds), "claim": lambda: hub.claim(a.agent, a.text, a.builds_on), "note": lambda: hub.note(a.about, a.text),
                 "publish": lambda: hub.publish(a.agent, a.evaluation, a.adopts), "withdraw": lambda: hub.withdraw(a.agent, a.claim, a.reason)}[a.cmd]()
            print(json.dumps({"entry": e["n"], "kind": e["kind"], **e["body"]}))
    except Refused as err:
        print(f"refused: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

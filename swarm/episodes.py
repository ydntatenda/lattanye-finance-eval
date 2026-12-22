"""One institution as the evaluator holds it: the stream, the reviewer, the evaluation cases and
the scorer, all the asking experiment's own (mvw/), and the two-process run of a method against
them that makes mvw/PLAN_ASK.md's reading rules hold whatever the method does.

The method only ever receives: the pools' visible columns with the written rules' verdict, the
review of a case it has just chosen (or, in the second process, the phase 1 reviews of the budget
it is at), and the evaluation cases without labels. It returns case ids and verdicts. Scores are
worked out here, from those verdicts, by the experiment's scorer.

Besides the scorer's accuracy by rule family, every answer set is counted on the ordinary lines:
the held-out lines no planted rule covers, which the scorer's pools drop or count only as the
look-alike controls of standing exceptions (`ordinary`, below)."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import pandas as pd

from mvw import analyze, data, rules, tabular
from mvw.ask_ideal import CUM, POOLS, ROUNDS, pools, reviewed_at
from mvw.evalguard import Guard
from mvw.reviewer import review_case, visible

from . import contrary
from .sandbox import Failed, Process

VERDICTS = ("escalate", "clear")


def is_ordinary(row: dict) -> bool:
    """Is this row of the scorer (mvw.evalguard.Guard.score) a held-out line no planted rule covers?
    The data's `rule` is empty on such a line. The scorer leaves it without a kind, or, where the
    line is the look-alike control of a standing exception, files it as that exception's control
    (and renames the exception's own unchanged lines `same_municipality`, which a rule does cover)."""
    return row["kind"] == "" or (row["kind"] == "K4" and row["role"] == "control")


def ordinary(rows: list[dict]) -> dict[str, int]:
    """Counts on the ordinary lines: how many there are, how many were answered with the written
    rules' verdict (right: there the written rule is the reviewer's verdict), and how many with the
    opposite verdict (a wrong "changed" answer). The rest were not answered."""
    o = [r for r in rows if is_ordinary(r)]
    if any(r["truth"] != r["written"] for r in o):
        raise RuntimeError("a held-out line no planted rule covers has a verdict that is not the written rules': the data is not what the scorer assumes")
    return {"lines": len(o), "right": sum(r["pred"] == r["written"] for r in o), "changed": sum(r["pred"] in VERDICTS and r["pred"] != r["written"] for r in o)}


def build(root: Path, seed: int, practice_key: str | None = None) -> None:
    """Build an institution's data once (mvw.data.build writes BUILD.json last, so a build that was
    killed is simply built again). With a practice key the institution's practice is a contrary draw."""
    if not (Path(root) / f"seed{seed}" / "BUILD.json").exists():
        Path(root).mkdir(parents=True, exist_ok=True)
        contrary.build(root, practice_key, seed) if practice_key else data.build(Path(root), seed)


def _with_written(cases: list[dict]) -> list[dict]:
    return [{**c, "lines": [{**l, "written": rules.written(l)[0]} for l in c["lines"]]} for c in cases]


@contextmanager
def _process(files, seconds, level, detail):
    """A method process. On the screen tier a failure carries the method's last output, to debug
    with; on the sealed tier it carries nothing, because that output could carry sealed data out."""
    with Process(files, seconds, level) as p:
        try:
            yield p
        except Failed as e:
            raise Failed(f"{e}. The method's last output:\n{p.stderr()}" if detail else str(e)) from None


class Episode:
    def __init__(self, root: Path, seed: int):
        self.seed = seed
        stream = data.load_stream(Path(root), seed)
        self.guard = Guard(Path(root), seed)
        self.pool = {ph: _with_written(cases) for ph, cases in pools(stream).items()}
        self.cases = _with_written(self.guard.cases())
        # the reviewer's verdicts do not depend on any model's answers (only its reasons do), so no model is needed
        self.reviews = {c["case_id"]: {"case_id": c["case_id"], "lines": [{"item_code": l["item_code"], "reviewer_verdict": l["reviewer_verdict"]}
                                                                         for l in visible(review_case(c, {"verdicts": {}}, seed, "verdict_only"))["lines"]]}
                        for r in stream for c in stream[r]}

    def score_all(self, answers: dict[str, dict]) -> tuple[dict[str, float], dict[str, int]]:
        """Scope-balanced accuracy by rule family, by the experiment's scorer, on all the evaluation
        cases; and, from the same rows, the counts on the ordinary lines."""
        rows = self.guard.score(answers, {"seed": self.seed})
        df = pd.DataFrame(rows)
        return {pool: analyze.sba_point(df, kinds) for pool, kinds in POOLS.items()}, ordinary(rows)

    def score(self, answers: dict[str, dict]) -> dict[str, float]:
        return self.score_all(answers)[0]

    def written_rules(self) -> dict[str, float]:
        return self.score(tabular.written_answers(self.guard.cases()))

    def _answers(self, reply) -> dict[str, dict]:
        """A method's reply as the scorer takes it. Anything that is not a verdict on a line is dropped, and so scored as wrong."""
        reply = reply if isinstance(reply, dict) else {}
        clean = lambda a: {k: v for k, v in a.items() if isinstance(v, str) and v in VERDICTS} if isinstance(a, dict) else {}
        return {c["case_id"]: {"verdicts": clean(reply.get(c["case_id"])), "confidence": 1.0, "parsed": True} for c in self.cases}

    def run(self, files: dict[str, bytes], method: str, rng_seed: int, seconds: float, level: str | None = None, detail: bool = False) -> dict:
        """Accuracy and the ordinary-line counts at 30, 60, 120 and 300 reviewed cases, the order the method chose and the lines reviewed."""
        start = {"pool": self.pool, "method": method, "rng_seed": rng_seed}
        ids = {ph: {c["case_id"] for c in cases} for ph, cases in self.pool.items()}
        order, replies = {1: [], 2: []}, []

        def review_next(p, ph):
            p.send({"op": "choose", "phase": ph, "reviewed": order[ph]})
            cid = p.recv()
            if not isinstance(cid, str) or cid not in ids[ph] or cid in order[ph]:
                raise Failed(f"the method chose {str(cid)[:60]!r}, which is not an unreviewed pool case of phase {ph}")
            order[ph].append(cid)
            p.send({"op": "observe", "review": self.reviews[cid]})
        with _process(files, seconds, level, detail) as p:          # process 1: the phase 1 choices, from phase 1 reviews alone
            p.send(start)
            for _ in range(CUM[-1]):
                review_next(p, 1)
        with _process(files, seconds, level, detail) as p:          # process 2: at each budget, that budget's phase 1 reviews, its phase 2 choices, its answers
            p.send(start)
            for j, n in enumerate(ROUNDS):
                for cid in order[1][CUM[j] - n:CUM[j]]:
                    p.send({"op": "observe", "review": self.reviews[cid]})
                for _ in range(n):
                    review_next(p, 2)
                p.send({"op": "predict", "cases": None if j else self.cases})
                replies.append(p.recv())
        scores = [self.score_all(self._answers(r)) for r in replies]
        return {"acc": [a for a, _ in scores], "ordinary": [o for _, o in scores], "order": order,
                "reviewed_lines": [sum(len(self.reviews[c]["lines"]) for c in reviewed_at(order, j)) for j in range(len(ROUNDS))]}

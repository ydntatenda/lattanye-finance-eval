"""Learning methods: the only folder an agent of the research swarm may edit (swarm/README.md).

A method is one module here that defines a class `Method` with four members. The evaluator
(swarm/evaluate.py) calls them; nothing else in the repository reads a method.

    class Method:
        def __init__(self, pool, rng_seed): ...
        def choose(self, phase, reviewed): ...
        def observe(self, review): ...
        def predict(self, cases): ...

    pool       {1: [case, ...], 2: [case, ...]}: the cases the expert could review, before (1) and
               after (2) the point where practice may have changed, in the order they arrived.
    rng_seed   an integer for the method's own randomness. A method must be deterministic given it.
    choose     the next case of `phase` to send to the expert: the case_id of a pool case of that
               phase that is not in `reviewed` (the ids of that phase already reviewed, in order).
    observe    one review, {"case_id": ..., "lines": [{"item_code": ..., "reviewer_verdict":
               "escalate" or "clear"}, ...]}. About one verdict in ten is wrong.
    predict    answers for cases the expert has not reviewed: {case_id: {item_code: "escalate" or
               "clear"}}. A line left out, or given any other value, is scored as wrong.

A case is {"case_id", "municipality", "municipality_type", "financial_year_end", "round", "lines"}.
A line has the calculator's columns (item_code, item_label, line_type, municipality_type,
original_budget, adjusted_budget, audited_actual, variance, variance_pct_of_adjusted,
adjustment_pct_of_original) and "written": the verdict of the written rules, which everyone has.

How a method is run. For each institution the evaluator starts two fresh processes, so the rules
of the asking experiment (mvw/PLAN_ASK.md) hold whatever the method does:

  1. One process chooses the 150 phase 1 cases, one at a time, observing each review before the
     next choice. It sees no phase 2 review and no evaluation case.
  2. A second process is replayed those phase 1 reviews in rounds of 15, 15, 30 and 90. After
     each round it chooses that many phase 2 cases, one at a time, and then answers the
     evaluation cases. So the answers at 30, 60, 120 and 300 reviewed cases rest only on reviews
     that budget paid for.

A method never sees a review of a case that was not chosen, a label, or a score.

Rules. Pure Python with numpy only. No network, no file access, no import from outside this
folder and the standard library. A method may import other modules of this folder (for example
`from ._template import Learner`). Modules whose names start with an underscore are shared code,
not methods. The baselines (passive.py, random_order.py, infogain.py, _template.py) are frozen:
build on them in a new module.
"""

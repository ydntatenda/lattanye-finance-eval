# The asking experiment (experiment 2): pre-registration

Frozen on 21 December 2026. **This plan was written and committed before any real-model result
exists, for this experiment or for the main one (`mvw/PLAN_V2.md`), and before the no-model track
was run on any seed the experiment uses.** What had been seen when it was committed: mock-backend
runs, whose numbers mean nothing, and the no-model track on four development seeds (900 to 903),
which are not experiment seeds. Anything changed after the first real run goes at the bottom with
its date and reason. Nothing above that section changes.

Source: `ASK_SPEC.md` (21 December 2026) and the five reviews it answers. Code: `mvw/ask.py` (the
run), `mvw/ask_ideal.py` (the template learner and the no-model track), `tests/test_ask.py`.

## The question

With the same model and the same memory code, does choosing which case the expert reviews cut the
number of reviewed cases needed to reach a fixed accuracy on the evaluation cases, against ordinary
review? Nothing in this experiment is tuned to results on the evaluation cases.

## Design

One owned model (stage: Inkling 2 Mini on Tinker's free tier, seed 0). No adapter is trained. The
reviewer, the stream, the evaluation cases, the prompt, the parser and the scoring are the main
experiment's, unchanged. Only the choice of case differs between policies.

**Pools.** Institution A's stream for the seed. Phase 1 pool: rounds 1 to 3 (150 cases). Phase 2
pool: rounds 4 to 6 (150 cases). The planted rule change (K1b) sits between them.

**Budgets.** In each phase a policy picks cases in four selection rounds of 15, 15, 30 and 90. The
experiment is read at four budgets: 30, 60, 120 and 300 reviewed cases, each split evenly between
the phases (15, 30, 60 and 150 from each pool). Reviewed sets are nested.

**What a choice may read.** A phase 1 choice reads the phase 1 reviews made before it. A phase 2
choice in selection round j reads the phase 1 reviews of rounds 1 to j and the phase 2 reviews made
before it. So the cases reviewed at each budget were chosen using only reviews that budget also
pays for, no phase 1 choice reads a phase 2 verdict, and the sets stay nested. A policy sees the
pool cases as an arm sees them (the calculator's columns, no labels) and gets the visible part of a
review only for a case it has just chosen.

**Policies.**

| Policy | How it picks | Model calls to pick |
|---|---|---|
| PASSIVE | The order the cases arrive in the stream | none |
| RANDOM | Uniform from the phase pool, seeded | none |
| UNCERTAIN | At the start of each selection round, the model answers the cases left in the phase pool with the memory built on what the round may read; the round takes the cases with the lowest stated confidence, ties by case id | 660, plus the small memories those rounds read |
| INFOGAIN | A template learner (below) picks the case with the highest expected information gain summed over its lines, one case at a time, updating after each review | none |

PASSIVE and INFOGAIN run in both reviewer modes. RANDOM and UNCERTAIN run in verdict_only.
INFOGAIN reads verdicts only, never reasons, so it picks the same cases in both modes.

UNCERTAIN details: confidence is the single number the answer schema asks for, one per case. An
answer that fails to parse has confidence 0 and is picked first. Before any review the answers are
arm A's. The last selection round of a phase takes every case left, so nothing is asked for it.

**Memory.** Built by the existing `Memory` code on the reviewed set, arm B style: a note for every
reviewed case, rules distilled from part of the reviews and kept only if they improve at least 2
cases, net, on reviews that were not used to write them. One change from arm B, forced by the
design: arm B writes from the early stream rounds and checks on the late ones, and PASSIVE reviews
in round order, so at small budgets PASSIVE would have no check cases and no rules while every other
policy had some. Here the check set is a seeded third instead: with phase 2 reviews in the set, two
in three of the phase 2 reviews (so rules are checked on current practice, as arm B's are at its
final checkpoint); with phase 1 reviews only, one in three. The memory is a function of which cases
were reviewed, not of the order.

**At 300 cases every policy has reviewed every case.** That follows from the pools and budgets. One
memory and one evaluation serve all policies in a mode at 300, and their answers there are
identical. The policies differ only at 30, 60 and 120.

**Evaluation.** At each budget the model answers evaluation cases with that memory: all 409 at
budget 300, the existing 200-case subset at the smaller budgets. Scope-balanced accuracy for K1, K2,
K3 and K4 separately, for K2 + K3 and for all, with the existing paired cluster bootstrap over
statements (2,000 draws). The curve, the target and the headline use the 200-case subset at every
budget, with the budget 300 answers and arm A's cut to those cases, so no point on a curve comes
from different cases than another. The all-cases numbers at 300 are reported beside them.

**Errors while learning.** Recorded where it costs no model call: for every chosen case, the lines
on which the reviewer changed arm A's answer (all policies); for UNCERTAIN, also the lines on which
the reviewer changed the answer given with the current memory just before review (selection rounds
1 to 3 of each phase). Reviewed cases and reviewed lines are recorded at every budget.

## INFOGAIN's template learner

Stated plainly: **this learner is template-informed, so INFOGAIN is an upper-end case.** It is told
the shape of rule a reviewer might be applying. It is not told which line types carry a rule or any
planted constant, and a test checks both against `mvw/rules.py`.

For every line type it keeps a posterior over candidate rules and updates it from each reviewer
verdict under an assumed 10% verdict error. A candidate is "no rule" (the written rules decide),
or one context with one action. Where the context does not hold or the action does not fire, the
written rules decide.

| Part | Family | Members |
|---|---|---|
| Context | none | always holds |
| Context | municipality type | metro, local or district |
| Context | adjustment share | the adjusted budget was raised at all, cut at all, raised by at least a bar, or cut by at least a bar |
| Context | sibling line | a named other line of the same case is over budget, or under budget; any line type seen in the same cases |
| Action | sign | clear the line when it is over budget; clear it when it is under |
| Action | bars | escalate the line when it is over (or under) budget by more than a bar on variance % and by at least a bar on absolute variance; either bar may be absent |

Every bar is read off the phase 1 pool's own visible columns for that line type: deciles of the
variance % and of the absolute variance on each side of the budget, quartiles of the adjustment
share in each direction. No bar is a constant written in the code.

Prior: one half on "no rule"; the other half spread equally over the four context families, equally
within a family, equally over the two signs, half on "clear" and half spread equally over the bars.
Candidates that give the same verdicts on every pool line are merged.

Between the phases, each line type's practice is assumed to have been redrawn from the prior with
probability 0.10, and otherwise to be as phase 1 left it. This is the learner's only knowledge that
practice can change. The value was fixed here, not fitted.

Expected information gain of a case: summed over its lines, the entropy of the verdict the learner
expects minus the entropy any verdict has from reviewer error. Ties by case id.

K3 (a score over six features) and K4 (one municipality's standing exception) are outside these
families on purpose: the spec lists the families, and a learner handed the form of every planted
rule would tell us nothing. Their accuracy is reported separately. On K4 this learner has no way to
ask well.

## Headline, fixed before data

Verdict-only mode, K2 + K3, 200-case subset.

- **Target** T = arm A's level plus 80% of the gain PASSIVE shows at budget 300.
- **Budget to T** for a policy: the first budget at which its curve is at or above T, interpolated
  on log budget between the two budgets around the crossing. A curve already at T at 30 cases is
  reported as 30 ("at or before the smallest budget"). A curve that never reaches T is reported as
  "not reached".
- **Headline** = PASSIVE's budget divided by INFOGAIN's, with a 95% interval from the paired
  bootstrap. T and both budgets are worked out again inside every draw.

Readings:

- **Supported:** INFOGAIN needs at most half PASSIVE's budget (ratio at least 2) and the interval
  excludes 1.
- **Not supported:** the interval includes 1, or INFOGAIN needs more than PASSIVE.
- **Undetermined:** anything else. This includes more than 5% of bootstrap draws having no ratio,
  which happens when PASSIVE shows no gain at 300 and there is no target to reach.

Counting INFOGAIN as 30 when it is already at T at 30 can only understate its advantage, so it
cannot produce "supported" by itself.

What the reading decides. Supported: asking is worth building out (seeds 1 and 2, a second model
family, then a timed real reviewer). Not supported: with this memory and this model, choosing the
case by this learner does not beat ordinary review, and the claim is dropped or the method changed,
with the change recorded here. Undetermined: seeds 1 and 2 before anything else.

Secondary, estimates with intervals and no pass or fail: the same ratio for RANDOM and UNCERTAIN;
the same construction in stated mode with its own target; stated-mode policies against the
verdict-only target (what stating reasons buys in reviewed cases); every policy minus PASSIVE at
each budget and pool; K1, K2, K3 and K4 separately; errors while learning.

**Expert time.** This experiment counts reviewed cases and reviewed lines. Expert minutes are left
to the real-reviewer test. `--minutes-per-case PASSIVE=4,INFOGAIN=6` multiplies the case ratio by
the per-case minutes given; no value is assumed here.

A result on one seed and one model is a pilot reading.

Claude's predictions before any run: supported 20%, not supported 55%, undetermined 25%. Reasons:
a ratio of two interpolated budgets on 200 cases will have a wide interval, and a small model with a
retrieval memory may not turn better-chosen cases into accuracy the way an ideal learner does.

## The no-model track

`python -m mvw.ask_ideal --seeds 0-199`: the same template learner, used as the learner as well as
the asker. It answers each evaluation line from its posterior (the verdict with more than even
odds). PASSIVE, RANDOM and INFOGAIN are compared on the same pools with the programmatic reviewer
and its 10% wrong verdicts, which are fixed by statement and line, so nothing is asked twice. A
seeded run is one data seed: its own stream, evaluation cases, standing exceptions and wrong
verdicts, built by `mvw.data`. All evaluation cases are scored at every budget, by the experiment's
scorer. The target is set per run as above, from the written rules' score (50) and PASSIVE at 300.

**These numbers are a ceiling for an ideal learner that knows the template families. They are not a
language-model result,** and they say nothing about whether a model with a memory can use the same
cases. Seeds 0 to 2 are the experiment's own data; the track reads their evaluation cases only to
score the template learner, and nothing in the model run is set from those scores.

The theory reviewer's script (`bet_review/theory/b_planted.py`) was checked and not reused: its
candidate bars are a fixed grid that contains the planted constants, it groups lines by the planted
rules' scopes, its score family copies the planted K3 form, it reads the evaluation file directly,
and it asks about single lines, not cases.

## Baselines not yet included

- **A trained note-writer** (a model trained to write the memory). Needs training compute this
  stage does not have.
- **Pairwise-choice questions** ("which of these two decisions would you make?"). A programmatic
  reviewer cannot answer a pairwise question meaningfully: it would only replay the planted rule.
  This belongs to the real-reviewer test, with timing.
- **A frontier model as the learner,** given the same reviews. Needs API credits; it is the main
  experiment's stage after stage 0.

## Calls

Exact, both modes on seed 0: 5,787 calls for arm A, selection and evaluation (verdict_only 4,178,
of which 709 are arm A's and are already in the cache if stage 0 ran; stated 1,609). Memory
building adds calls that depend on how many rules the model proposes: at most 13,548, and 3,019 on
the mock (mock total 8,806: 6,060 verdict_only, 2,746 stated). The command prints the projection
before it runs and, after the first 50 calls, calls per hour and projected hours.

| Mode | Policy | Evaluation | Selection | Memories, on the mock |
|---|---|---|---|---|
| verdict_only | shared: arm A (709), evaluation at 300 (409), memory at 300 | 1,118 | 0 | 497 |
| verdict_only | PASSIVE | 600 | 0 | 326 |
| verdict_only | RANDOM | 600 | 0 | 307 |
| verdict_only | UNCERTAIN | 600 | 660 | 419 |
| verdict_only | INFOGAIN | 600 | 0 | 333 |
| stated | shared: evaluation at 300 (409), memory at 300 | 409 | 0 | 486 |
| stated | PASSIVE | 600 | 0 | 319 |
| stated | INFOGAIN | 600 | 0 | 332 |

Order of work: after stage 0 of the main experiment has finished, never before. Free tier only.

## Where this departs from the spec, and why

1. **Which reviews a choice may read** (above). The spec gives overall budgets of 30, 60, 120 and
   300 and asks for nested sets. If a phase 2 choice read all 150 phase 1 reviews, the "30 case"
   point would rest on 165 reviews. The rule above is the nearest design that is nested and honest.
2. **INFOGAIN updates after every review, not once per selection round.** It needs no model call,
   so there is no reason to batch it, and batching by single-case gain picks near-duplicates.
3. **The memory's check set is a seeded third, not stream rounds** (above). So PASSIVE at 300 has
   arm B's notes but not necessarily arm B's rules.
4. **The headline curve uses the 200-case subset at every budget,** including 300. The spec scores
   all cases at 300; that is done and reported, but mixing case sets along one curve would put
   sampling differences into the budget.
5. **Errors while learning under the current memory exist only for UNCERTAIN.** For the other
   policies they would cost a call per chosen case. Arm A's errors on each chosen case are recorded
   for all.
6. **A phase-change assumption (0.10) was added to the template learner.** The spec does not say how
   the posterior crosses the rule change. Without it the learner would have no way to follow one.
7. **Bars are quantiles of the pool's own columns,** not a grid, so the templates cannot contain a
   planted constant.
8. **No-model track: 200 data seeds, all evaluation cases at every budget.** The spec says "at least
   200 seeded runs"; with one data seed PASSIVE and INFOGAIN are deterministic.
9. **Housekeeping.** Rows are written to `ask_rows.csv.gz` and costs to `ask_cost.json`, so the main
   report cannot pick them up. The mock writes to `mvw_dry/` unless `--results` is given. A results
   folder refuses steps from a different model.

## Known limits

Stated now so they are not found later as excuses.

- The pool is the builder's stream: 300 cases chosen to carry set numbers of hidden lines (11.5% of
  lines), with one case per statement. An asker can only reorder them. A natural pool would be
  larger and would hold many more uninformative cases, which favours asking; it would also hold
  hidden lines the stream leaves out.
- All policies meet at 300 by construction, so the budget to T is an interpolation over at most
  three informative points, the last gap being 120 to 300.
- INFOGAIN knows the rule families, the error rate and where the phase boundary is. A real
  institution's practice need not fit any template.
- INFOGAIN picks for its own learner, not for the model's memory. What helps a Bayesian learner may
  not be what retrieval over notes needs.
- UNCERTAIN ranks on one self-reported confidence number per case from a small model.
- PASSIVE is the stream order, which the builder balanced by rule across rounds. It is not a real
  arrival order, and it should behave like RANDOM.
- The reviewer is programmatic. No question takes longer than another, so cases stand in for time.
- One seed, one model, 200 evaluation cases on the curve.

## Results of the no-model track

Added on 21 December 2026, after the commit that froze everything above (2a1436a). Command:
`python -m mvw.ask_ideal --seeds 0-199 --procs 2` (6 minutes on 2 cores; the same numbers on a
second run of seeds 0 to 3). Summary and the three experiment seeds' runs: `mvw/ASK_IDEAL_RESULTS.json`.

**Read these as a ceiling for an ideal learner that knows the template families. No language model
was involved.**

Ideal template learner, no language model: a ceiling, not a model result. 200 seeded runs. Scope-balanced accuracy (%), mean over runs [central 95% of runs]. 50 is what the written rules score.

| Rule family | Policy | 30 cases | 60 cases | 120 cases | 300 cases |
|---|---|---|---|---|---|
| K1 | PASSIVE | 61.2 [50.0, 73.8] | 70.1 [58.3, 84.1] | 83.7 [72.6, 93.9] | 94.0 [86.4, 98.5] |
| K1 | RANDOM | 60.8 [50.0, 73.9] | 69.7 [58.3, 81.9] | 81.8 [68.9, 94.1] | 94.0 [86.4, 98.5] |
| K1 | INFOGAIN | 80.5 [65.9, 93.7] | 87.9 [76.8, 97.1] | 92.5 [85.6, 98.4] | 94.0 [86.4, 98.5] |
| K2 | PASSIVE | 55.1 [50.0, 64.6] | 60.3 [51.9, 70.4] | 68.1 [60.4, 77.7] | 81.3 [75.6, 87.8] |
| K2 | RANDOM | 55.2 [50.0, 64.2] | 60.8 [53.0, 70.1] | 67.6 [59.5, 78.8] | 81.3 [75.6, 87.8] |
| K2 | INFOGAIN | 63.2 [55.2, 73.8] | 70.8 [60.7, 79.6] | 78.9 [71.5, 85.0] | 81.3 [75.6, 87.8] |
| K3 | PASSIVE | 53.0 [50.0, 63.4] | 55.7 [49.9, 65.3] | 57.9 [50.0, 66.5] | 62.2 [54.3, 71.3] |
| K3 | RANDOM | 52.3 [50.0, 61.1] | 54.6 [50.0, 65.9] | 57.7 [50.0, 68.3] | 62.2 [54.3, 71.3] |
| K3 | INFOGAIN | 56.7 [50.0, 67.1] | 60.0 [50.2, 72.4] | 61.6 [51.6, 71.8] | 62.2 [54.3, 71.3] |
| K2+K3 | PASSIVE | 54.6 [50.0, 61.4] | 59.2 [52.8, 66.8] | 65.6 [59.1, 73.4] | 76.5 [72.1, 81.9] |
| K2+K3 | RANDOM | 54.5 [50.0, 61.2] | 59.2 [52.3, 67.0] | 65.2 [58.6, 73.5] | 76.5 [72.1, 81.9] |
| K2+K3 | INFOGAIN | 61.6 [55.0, 70.0] | 68.1 [60.3, 76.3] | 74.6 [68.5, 79.6] | 76.5 [72.1, 81.9] |
| K4 | PASSIVE | 49.9 [47.6, 51.3] | 49.9 [46.9, 52.0] | 50.1 [47.1, 53.0] | 51.0 [47.1, 54.7] |
| K4 | RANDOM | 50.0 [48.5, 52.2] | 50.0 [47.7, 52.2] | 50.2 [47.0, 53.1] | 51.0 [47.1, 54.7] |
| K4 | INFOGAIN | 50.2 [47.4, 52.9] | 50.5 [47.8, 53.4] | 50.9 [47.8, 54.3] | 51.0 [47.1, 54.7] |
| all | PASSIVE | 51.3 [49.2, 53.2] | 52.6 [50.4, 54.6] | 54.5 [51.8, 57.2] | 57.3 [54.0, 60.2] |
| all | RANDOM | 51.4 [50.0, 53.2] | 52.6 [50.2, 55.0] | 54.4 [51.2, 57.0] | 57.3 [54.0, 60.2] |
| all | INFOGAIN | 53.9 [51.5, 56.5] | 55.4 [52.6, 58.0] | 56.8 [53.9, 59.7] | 57.3 [54.0, 60.2] |

Reviewed cases needed to reach the target (the written rules' score plus 80% of PASSIVE's gain at 300 cases, set per run), interpolated on log budget. Median over runs [central 95%]. A run already at the target at 30 cases counts as 30.

| Rule family | Policy | Cases needed | PASSIVE's cases / this policy's | Same ratio on the mean curves | Runs needing fewer / at most half / more than PASSIVE | Runs at the target by 30 cases | Not reached |
|---|---|---|---|---|---|---|---|
| K2+K3 | PASSIVE | 194 [101, 229] | 1.00 [1.00, 1.00] | 1.00 | 0 / 0 / 0 | 0 | 0 |
| K2+K3 | RANDOM | 197 [97, 230] | 0.98 [0.51, 1.88] | 0.98 | 93 / 4 / 107 | 0 | 0 |
| K2+K3 | INFOGAIN | 83 [32, 152] | 2.26 [1.05, 5.04] | 2.31 | 195 / 132 / 5 | 5 | 0 |
| K1 | PASSIVE | 131 [64, 204] | 1.00 [1.00, 1.00] | 1.00 | 0 / 0 / 0 | 1 | 0 |
| K1 | RANDOM | 155 [80, 218] | 0.91 [0.50, 2.02] | 0.89 | 77 / 6 / 122 | 0 | 0 |
| K1 | INFOGAIN | 44 [30, 102] | 3.02 [0.96, 6.09] | 2.95 | 191 / 155 / 9 | 54 | 0 |
| K2 | PASSIVE | 198 [99, 228] | 1.00 [1.00, 1.00] | 1.00 | 0 / 0 / 0 | 0 | 0 |
| K2 | RANDOM | 199 [98, 231] | 0.99 [0.51, 1.90] | 0.98 | 95 / 3 / 105 | 0 | 0 |
| K2 | INFOGAIN | 85 [30, 161] | 2.22 [0.93, 5.26] | 2.26 | 194 / 134 / 6 | 8 | 0 |
| K3 | PASSIVE | 136 [30, 250] | 1.00 [1.00, 1.00] | 1.00 | 0 / 0 / 0 | 29 | 0 |
| K3 | RANDOM | 167 [30, 250] | 1.00 [0.12, 5.70] | 0.98 | 93 / 37 / 100 | 19 | 0 |
| K3 | INFOGAIN | 52 [30, 231] | 1.79 [0.17, 7.39] | 3.16 | 145 / 86 / 46 | 56 | 0 |

The experiment's own three seeds, K2 + K3 (seed 0 is the pool the model run uses):

| Seed | Policy | 30 cases | 60 cases | 120 cases | 300 cases | Target | Cases needed | PASSIVE's / this policy's |
|---|---|---|---|---|---|---|---|---|
| 0 | PASSIVE | 52.1 | 54.9 | 67.3 | 74.8 | 69.8 | 164 | 1.00 |
| 0 | RANDOM | 57.3 | 60.7 | 74.4 | 74.8 | 69.8 | 95 | 1.73 |
| 0 | INFOGAIN | 63.4 | 71.6 | 76.4 | 74.8 | 69.8 | 52 | 3.18 |
| 1 | PASSIVE | 50.1 | 55.2 | 64.1 | 73.9 | 69.1 | 192 | 1.00 |
| 1 | RANDOM | 53.6 | 69.7 | 70.5 | 73.9 | 69.1 | 59 | 3.27 |
| 1 | INFOGAIN | 65.7 | 72.2 | 72.4 | 73.9 | 69.1 | 44 | 4.41 |
| 2 | PASSIVE | 54.8 | 57.6 | 63.5 | 74.7 | 69.7 | 200 | 1.00 |
| 2 | RANDOM | 53.9 | 59.0 | 64.2 | 74.7 | 69.7 | 195 | 1.02 |
| 2 | INFOGAIN | 63.3 | 71.3 | 70.5 | 74.7 | 69.7 | 52 | 3.81 |

What this does and does not show:

- For this learner, asking by expected information gain reaches the K2 + K3 target in a median of
  83 reviewed cases against 194 for stream order: a median ratio of 2.26
  (central 95% of runs 1.05 to 5.04). INFOGAIN needed fewer cases in 195 of 200 runs, at most
  half in 132, and more in 5. So the "supported" bar (at most half) is reachable for an ideal
  learner, and it is missed in about a third of runs even by one.
- **Review-order luck is large, and the model run's interval does not include it.** RANDOM and
  PASSIVE are two orders with no real difference between them, and their ratio still ranged from
  0.51 to 1.88 over the central 95% of runs; in 4 of 200 runs RANDOM needed at most half PASSIVE's
  cases. The model run's bootstrap resamples evaluation statements, not review orders, on one seed.
  Read its headline beside its own PASSIVE against RANDOM ratio, and do not lean on a single seed.
- K3 is outside the template families and the learner gets little of it (62 at 300 cases, from 50).
  K4 stays at 50: this learner cannot ask about one municipality's exception.
- The policies review the same number of lines per case (about 10), so the gain is not from longer
  cases.
- Nothing here says a language model with a memory can use the chosen cases. That is the model run.

## Changes after the first run

(none yet)

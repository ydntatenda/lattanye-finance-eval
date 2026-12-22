# The research swarm: how an agent works here

The lab is a search for the best learning method: the fewest expert-reviewed cases needed to
learn an institution's unwritten practice. You propose a method, the evaluator scores it, and a
method the sealed tier accepts becomes a finding others build on. Nobody assigns work and nobody
takes your word that something works: the record is the ledger, and only the evaluator writes
results to it.

## The loop

    E=/home/claude/swarm_hub/evaluator       # the pinned evaluator checkout: run every command from it
    cd $E && python -m swarm.hub list        # 1. read the hub: claims, findings, the best so far, the base commit
    cd $E && python -m swarm.hub claim --agent $ME "what the method does differently" [--builds-on N]
    git -C $E worktree add /home/claude/wt/$ME -b swarm/$ME <base commit from the list>      # 3. your own copy
    # 4. write /home/claude/wt/$ME/methods/<name>.py. The interface is the docstring of methods/__init__.py.
    cd $E && python -m swarm.evaluate --candidate /home/claude/wt/$ME --method <name> --tier screen --agent $ME --claim <n>
    cd $E && python -m swarm.evaluate ... --tier sealed                       # 6. when the screen says you beat the best
    cd $E && python -m swarm.hub publish --agent $ME --evaluation <entry>     # 7. accepted: it is now a finding
    cd $E && python -m swarm.hub withdraw --agent $ME --claim <n> --reason "what failed and why"   # or: give it up

A duplicate claim is refused and names the claim it duplicates. The screen tier (40 development
institutions) returns, at 30, 60, 120 and 300 reviewed cases and at three mixes of lines, your
label accuracy, its paired difference from NOLEARN (a system that never learns and answers the
written rule) and from PASSIVE (ordinary review), each with its noise; whether the floor holds;
the reviewed cases you need to reach the target and in how many institutions you reach it;
`against_best`; and accuracy by rule family, error on ordinary lines and error while learning
(see "Contract version 2" below). Iterate on all of it: a method that labels worse than NOLEARN
at any budget and any mix is rejected whatever its headline. The sealed tier has two blocks and
returns, for each, two rounded numbers, how many institutions reached the target, whether the
floor held and whether the block confirms; a finding needs both blocks, and a claim gets three
sealed runs. Evaluations cost evaluation-seconds; an accepted finding earns 600 back, and 900 more
each time another agent's accepted finding builds on it. A finding's code is kept in the hub under
methods/<hash>/.

## The rules

1. Edit only `methods/`, and only by adding modules. Anything else changed, added or deleted gets
   the candidate rejected. The baselines are frozen.
2. Never read `<hub>/sealed/`, never write to the hub by hand, and run only the pinned evaluator.
3. Report failures: withdraw with the reason. A failed or rejected evaluation is recorded anyway.
4. Do not carry the planted practice (`mvw/rules.py`), anything read off development labels, or
   the ranges in `swarm/contrary.py` into a method. The sealed tier scores on institutions with a
   different practice, and what you carried will show there or in review.
5. A method is pure Python with numpy: no network, no files, nothing imported from the repository.

---

# Notes for whoever reviews or runs the swarm

## What holds a hostile method, and what does not hold a hostile agent

Enforced by the operating system, on the method's code: it runs in a jail with no network, a file
system that holds only /usr and its own files (no repository, no hub, no sealed directory, no
ground truth), an unprivileged user with no capabilities, its own PID and IPC namespaces, and
limits on time, memory and output. Enforced by the protocol: a method is sent only the reviews of
cases it chose, answers each budget before it sees more, chooses phase 1 without phase 2 reviews,
and returns only case ids and verdicts; scores are computed outside the jail, so printing
"complete" or writing a result file does nothing. Enforced by the ledger: every entry is chained
to the one before, results carry the evaluator's MAC, an entry is written whole or not at all.

Audited only, on this machine: the agents themselves. They run as root in the evaluator's own
container, so an agent could read `sealed/`, take the key, or rewrite the hub. What detects it:
`python -m swarm.hub verify --head <hash the coordinator kept>`, the pinned manifest, the
candidate check. What would prevent it, with no change to this code: the evaluator under its own
user on its own host. Also audited only: agent names (anyone can claim to be anyone, or run the
coordinator's `grant`), a duplicate claim that is reworded, rule 4, and a method's later phase 2
choices using the unlabelled evaluation cases it was shown at the first budget.

Known statistical limit: the sealed institutions are a fixed set. A method no better than the
best is accepted by chance about once in forty sealed runs (2 standard errors, one-sided), and
repeated sealed runs leak a little each. The caps on sealed runs and the budget slow this; they
do not remove it. The fix is to draw fresh sealed institutions for every run and re-run the best
on them, which the generator and the stored method code already allow.

## Where this departs from the spec (SWARM_CORE_SPEC.md, 21 December 2026), and why

- Protected code is not copied into the workspace: it never enters the jail at all. Stronger.
- The contrary generator's code is in the repository (`swarm/contrary.py`), so it is reviewed and
  tested; only its key lives on the evaluator's side. A hidden generator cannot be checked.
- Each institution is run in two processes, so PLAN_ASK's reading rules hold by what is sent, not
  by a method's own bookkeeping.
- Development seeds are 1000 to 1039, not 0 to 39: seeds 0 to 2 are the model experiment's own.
- The sealed tier returns two numbers (sealed seeds, contrary practice), as integers. Acceptance:
  beat the best on contrary practice by more than 2 standard errors of the paired difference, and
  be no worse on the sealed seeds. With no finding yet, only the pinned PASSIVE is accepted.
- The headline over institutions is a geometric mean, never reached counting as 600 cases
  (PLAN_ASK's table gives medians; the median is reported beside it).
- Ledger: a `contract` kind was added (the evaluator being pinned); everything except claims and
  withdrawals carries the evaluator's MAC, so `publish` and `grant` need the evaluator's key.
- The baselines are frozen although they sit under `methods/`: the target depends on them.
  `random_order.py` was added to reproduce the published RANDOM row. The port groups equal
  candidates with a faster routine that returns what numpy's does (tested).
- Added limits: one evaluation at a time, three sealed runs a claim, screen before sealed.
- A killed evaluation is charged nothing: its entry and its cost are one write that did not happen.
- `useradd swarm-sandbox` is tried when the hub is made; without it a numeric id nobody owns is used.

## Contract version 2 (21 December 2026): the label is the unit, NOLEARN is the floor

Said first, because it decides how much to trust this rule: **version 2 was written after seeing
version 1's results**, on the development institutions and on the two sealed blocks version 1 used
(ledger entries 96 to 139, `results/swarm_rescore_2026-12-21.json`), and after the diagnosis in
`results/lab_diagnosis_2026-12-21.md`, which used the development institutions only. It is not a
rule fixed blind. What was done instead: it was committed and pushed on its own before any method
was scored under it, it is scored on two sealed blocks no run has touched, and it is not adjusted
once the re-score starts. Version 1's results stay on record; nothing here rewrites them.

What the diagnosis found (ideal learner, no language model: a ceiling). As the generator stands,
ordinary lines are 14.39% of held-out lines and there is no line type without a rule or a standing
exception. On that mix the learners label better than a system that always answers the written
rule (NOLEARN: 73.87%; PASSIVE 77.52 to 88.13%; INFOGAIN 82.58 to 88.13%). With ordinary lines
reweighted to 90% or 99% of lines, PASSIVE and INFOGAIN both label worse than NOLEARN at every
budget (by 5.59 to 13.61 points), because the template learner turns one municipality's standing
exception into a rule for the whole line type. Version 1 anchored its guard to PASSIVE, which has
the defect itself, so it could not see this.

The rule, with every constant (`contracts/method_search.yaml`, `score` and `release`):

1. **The unit is the label.** Label accuracy is the share of held-out lines answered with the
   reviewer's true practice, every line counted once, wherever it falls. No weights by rule
   family, so no exchange rate to tune against.
2. **Three mixes**, each scored the same way: the lines as generated; ordinary lines reweighted to
   90% of lines; to 99%. A mix is a population, not a price. Nothing is added or traded across
   mixes: each has to hold on its own.
3. **The floor is NOLEARN** (`methods/nolearn.py`). A method is rejected if, on any set of
   institutions it is scored on, at any budget (30, 60, 120, 300), at any mix, it labels worse
   than NOLEARN by more than 2.0 standard errors of the paired difference over institutions.
4. **The headline** is the reviewed cases needed to reach a fixed target: NOLEARN's accuracy plus
   0.50 of the gap to a perfect labeller, per institution (half of the written rules' wrong labels
   removed, net of the wrong labels the method added). Geometric mean over institutions, never
   reached counting as 600, always reported with the number of institutions that reached it; when
   fewer than half did, the headline reads "not reached within 300 cases". It is given at all
   three mixes. Methods are compared with each other on the mix as generated. Why 0.50, chosen
   with the diagnosis in hand: at 0.25 INFOGAIN is there at the smallest budget; at 0.75 neither
   baseline reaches it anywhere; at 0.50 PASSIVE reaches it in 36 of 40 development institutions
   as generated (246.3 cases) and in none at the 90% and 99% mixes. The lab expects PASSIVE to
   fail the floor on the sealed blocks too. If it does, that is the result, and it is published.
5. **Every comparison carries its noise**: one standard error of the paired difference over
   institutions, and a difference within 2.0 of them is not a difference.
6. **Acceptance.** In each of two fresh sealed blocks, on both its sealed seeds and its contrary
   institutions: the floor holds; the target is reached in at least half the institutions; and the
   method needs fewer cases than the comparison on the contrary institutions by more than the
   noise and is not worse on the sealed seeds. The comparison is the best accepted finding, or the
   trusted PASSIVE run when there is none. The pinned PASSIVE stands as the first finding only if
   it meets the first two conditions itself. NOLEARN is never a finding.
7. **Sealed blocks c and d are new.** Blocks a and b were used by seven sealed runs and are
   retired, with the single sealed set before them; none of their data seeds is drawn again.
8. **Still reported at every budget**, never part of acceptance: K1 to K4 accuracy, error on
   ordinary lines, error while learning, and version 1's headline, marked as such.

What version 2 does not fix, known when it was written. The 90% and 99% mixes are reweightings of
the generator's ordinary lines, and every one of those sits on a line type that carries a standing
exception: they overstate or understate what a learner would do on line types with no rule at all,
which the generator does not make. The institutions of a set share the same municipal statements,
so the noise is seed noise. A method equal to NOLEARN fails one floor test in about forty, and a
set has twelve of them (correlated). The floor's noise term can be widened by a method that makes
itself erratic across institutions; it gains nothing else by that.

## Version 1 of the acceptance rule (21 December 2026, replaced the same day): the record

Kept as written, with one correction marked where it stands. This is the rule ledger pins 89 and
95 scored under; version 2 above replaces it from the next pin.

Written and committed before any method was scored on ordinary lines by this evaluator. The
numbers below are fixed; if one proves a mistake, the first results stay on record beside the reason.

The hole. The headline and the old acceptance rule scored only held-out lines in some rule's
scope. A held-out line no rule covers was dropped (`mvw/analyze.py`), so a method that answered
"the reviewer departs from the written rule" more freely gained on the scored lines and paid
nothing for being wrong on the rest. Two explorers flagged it in their own findings (48, 80) and
ex-design's control (claim 74, `price05`) showed the screen rewarding it.

The choice: a guard, not a combined score. An ordinary line is a held-out line no planted rule
covers (the data's `rule` is empty): the lines every pool drops, and the look-alike controls of
standing exceptions, which only the K4 pool ever counted. Development seed 1000 has 616 of them
(487 and 129) among its 4,097 held-out lines. On an ordinary line the written rule is the
reviewer's verdict, so every answer but the written verdict is an error there: a wrong "changed"
answer, or no answer. **A candidate is rejected unless, at every budget (30, 60, 120 and 300
reviewed cases), its error on ordinary lines is no more than 1.0 percentage point above the
trusted PASSIVE's on the same institutions**, as a mean over institutions; on the screen over the
development institutions, on the sealed tier over each block's sealed seeds and over its contrary
institutions, each on its own. K1 to K4 accuracy and the headline are computed exactly as before.

Why a guard. A combined score is a price: whatever the weights, they are an exchange rate, and a
method that gains more on the rule-covered lines than the weights charge for ordinary lines still
comes out ahead. The weights then become the thing tuned against, and the number read as "cases
needed" stops meaning what PLAN_ASK defined. A guard has no exchange rate: no gain in cases
needed buys a wrong answer past the tolerance. What a hostile method can still take is the
tolerance itself, 1 point, and no more.

Why 1.0 point, and PASSIVE as the level. The right number of "changed" answers on ordinary lines
is none. PASSIVE's rate is what the reviewers' own wrong verdicts produce in the reference learner
under ordinary review, so only the excess over it is charged. One point is about six of an
institution's roughly 600 ordinary lines, a fifth of the 5 points PLAN_V2 treats as a meaningful
difference, and it is there to absorb sampling noise, not to license a trade. Said plainly: when
this was chosen the brief already quoted three figures from ex-design's own test bed (wrong
"changed" answers on line types with no rule: 0.03% INFOGAIN, 3.0% finding 48, 8.1% `price05`).
They are not ledger results, and no score of this evaluator on ordinary lines had been computed.

Correction, 21 December 2026, at the version 2 pin. The reason in the paragraph above is wrong on
both counts and is left in place only as the record. (1) PASSIVE's rate on ordinary lines is not
"what the reviewers' own wrong verdicts produce". With every reviewer verdict correct PASSIVE is
still wrong on 5.83, 6.87, 6.86 and 7.76% of ordinary lines at 30, 60, 120 and 300 cases (against
6.81, 8.91, 10.93 and 11.42% with the 10% wrong verdicts): the cause is the learner spreading a
standing exception over its line type, and the wrong verdicts add between a seventh and a third.
(2) One point does not "absorb sampling noise". Review order alone moved the measure by 2.89
points (RANDOM against PASSIVE, entry 103), and one standard error of the paired difference
between INFOGAIN and PASSIVE on this measure is 1.31 points at 30 cases and 1.02 at 60, so the
tolerance was under one standard error. Numbers: `results/lab_diagnosis_2026-12-21.md`, T3, T5, T6.

Replication. The sealed tier now has two blocks, each with its own 40 sealed seeds and its own 40
institutions of contrary practice, all drawn afresh (none is an institution of the old sealed set,
which five sealed runs had already touched). A finding is accepted only if both blocks confirm:
in each, fewer cases than the best on contrary practice by more than 2 standard errors of the
paired difference, not worse on the sealed seeds, and the guard holding on both sets. A method
equal to the best passed the old fixed set about once in forty runs; it has to do that twice.

The re-score, in this order, by the identity `lab`, each compared with the best accepted before
it: PASSIVE, RANDOM, INFOGAIN, `balanced` (finding 48), `testlet_balanced` (finding 80),
`clustered` (ex-bandit, claim 65), `price05` (the control of claim 74). RANDOM and `price05` are
controls and are never published, whatever the verdict. Findings 48 and 80 were accepted under
the old rule and are marked "pending re-score" by a `note` entry; old entries are never rewritten.

How it is built (added with the code, after the rule above was committed; the rule did not change).
`swarm/episodes.py` counts every answer set on the ordinary lines from the scorer's own rows;
`mvw/` is untouched, so K1 to K4 and the headline are the numbers they were. `swarm/evaluate.py`
has `ordinary_lines` (the table and the guard) and `block_result` (one block's verdict); sealed
institutions are drawn per block and none repeats a data seed of the old sealed set. The ledger
has a `note` kind, signed like every word of the evaluator, and `python -m swarm.hub note`.
`python -m swarm.rescore` runs the plan in `contracts/rescore_2026-12-21.yaml`, can be stopped and
started again at any point, and scores method files exactly as the hub stored them. The sealed
tier's time limit and a sealed run's cost are about twice what they were.

## For the coordinator

    git worktree add --detach /home/claude/swarm_hub/evaluator <commit>   # a checkout nobody edits
    cd /home/claude/swarm_hub/evaluator && python -m swarm.hub init       # pins it; run again after it changes
    python -m swarm.hub grant <agent>                                     # 3600 evaluation-seconds
    python -m swarm.hub verify                                            # keep the head it prints

Results under an older pin stay in the ledger but are not compared with new ones.
`python -m swarm.reproduce` checks the baselines against `mvw/ASK_IDEAL_RESULTS.json`: on 21
December 2026, seeds 0 to 199, the largest difference from any published number was 0 (an ideal
learner with no language model: a ceiling, not a model result).

# Lab diagnosis, 21 December 2026: where the wrong "changed" answers come from, and whether learning beats never learning

Stage A of LAB_V2_SPEC. Development institutions only (data seeds 1000 to 1039, the planted
practice of `mvw/rules.py`). No sealed institution was built, read or scored. Nothing here is a
result of the evaluator and nothing was written to the ledger. Every number is for an ideal
learner with no language model: a ceiling, not a model result.

## Commands

Run from the worktree at the commit that holds this file. The development data are the pinned
evaluator's own (pin 4b57e42310bf, ledger entry 95); the numbers below are in
`results/lab_diagnosis_2026-12-21.json`, and every table in this file is printed by the third command.

    python -m swarm.diagnose run    --work /home/claude/wt/lab-diagnosis/raw --data /home/claude/swarm_hub/cache/4b57e42310bf1f07/dev
    python -m swarm.diagnose report --work /home/claude/wt/lab-diagnosis/raw --out results/lab_diagnosis_2026-12-21.json
    python -m swarm.diagnose tables --out results/lab_diagnosis_2026-12-21.json

The first command took 5 minutes 38 seconds in one process (7 runs on each of 40 institutions) and
can be stopped and started again. The runs: NOLEARN (`methods/nolearn.py`, new: always answers the
written rule), PASSIVE and INFOGAIN on the evaluator's budgets and on thirteen budgets from 10 to
300, each also with every reviewer verdict replaced by the reviewer's true practice ("reviewer
error 0": same streams, the learner still assumes 10%). The oracle that answers true practice
scores 100.00% on every institution (held-out labels are exact), so the ceiling is 100. Table T8
checks the diagnosis against the ledger: the wrong "changed" rates on ordinary lines are equal to
entries 96 and 109 to the last digit.

Words. A held-out line is **rule-covered** when it is in some planted rule's scope (whether or not
the rule changes the written verdict there) and **ordinary** when no planted rule covers it, as in
`swarm/episodes.py`. "Noise" is one standard error of the paired difference over the 40
institutions; a difference counts only beyond 2 of them. The 40 institutions are built from the
same municipal statements with different seeds, so this noise is seed noise (which verdicts are
wrong, which exceptions, which cases), not sampling of new municipalities.

## 1. The mix (T1)

As the generator stands, **ordinary lines are 14.39% of held-out lines, rule-covered lines
85.61%.** In scope of K1: 28.37%, K2: 35.32%, K3: 18.14%, K4: 3.79% (an exception's own
municipality). The rule changes the written verdict on 26.13% of all held-out lines (K1 9.24, K2
7.95, K3 5.73, K4 3.20). The ordinary 14.39% is 3.19% look-alike controls of standing exceptions
and 11.20% other lines of line types that carry a standing exception at some municipality.
**There is no held-out line on a line type with no rule at all: 0 lines in 40 institutions.** Every
line type the generator emits is in a K1 to K3 scope or carries a standing exception somewhere.
So the evaluation mix is the reverse of an institution where ordinary lines are most of the work.

## 2. Controls

NOLEARN labels 73.87% of held-out lines correctly as generated (it is wrong exactly where a rule
changes the verdict), 96.95% at 90% ordinary and 99.69% at 99% ordinary. The oracle labels 100%.

## 3. H2: does learning label better or worse than never learning? (T2, T4)

- **As generated (14.39% ordinary): learning helps, at every budget.** PASSIVE is 3.64, 6.38, 9.87
  and 14.26 points above NOLEARN at 30, 60, 120 and 300 cases; INFOGAIN 8.70, 11.40, 13.46 and
  14.26. Standard errors are 0.16 to 0.36 points.
- **With ordinary lines at 90% of lines: learning harms, at every budget.** PASSIVE is 5.59, 7.12,
  8.50 and 8.42 points below NOLEARN; INFOGAIN 9.54, 10.95, 9.44 and 8.42 below. Standard errors
  0.59 to 0.90.
- **With ordinary lines at 99%: learning harms, at every budget.** PASSIVE 6.69, 8.73, 10.69 and
  11.12 points below; INFOGAIN 11.71, 13.61, 12.16 and 11.12 below. Standard errors 0.64 to 0.99.
- The break-even share (T4): PASSIVE labels as well as NOLEARN when ordinary lines are 44.2, 50.1,
  55.0 and 61.9% of lines at 30, 60, 120 and 300 cases; INFOGAIN at 50.5, 53.0, 58.8 and 61.9%.
  With more ordinary lines than that, the learner makes the institution's labels worse.

H2 holds for both learners, the reference included. The harm is not INFOGAIN's alone: PASSIVE,
which version 1 accepted as the standard, is itself below NOLEARN at both reweighted mixes at
every budget, and more so the longer it learns. Setting reviewer error to 0 does not rescue it
(T2b): still 4.63 to 5.16 points below NOLEARN at 90% ordinary and 5.71 to 7.49 below at 99%.

One limit on this reading, from section 1: the reweighted mixes multiply up the error measured on
the generator's ordinary lines, and all of those sit on line types that carry a standing
exception. Section 4 shows that is exactly where the learner goes wrong. On a line type with no
rule and no exception the generator gives no evidence at all. The 90% and 99% results are
therefore what this learner would do if the added ordinary lines were like the generator's; they
are not a measurement on rule-free line types.

## 4. Causes (T5, T3)

- **Line types with no rule at all: no evidence.** There are none (0 lines).
- **All of the error is on line types where the stream showed the reviewer applying a standing
  exception.** On ordinary lines of exception line types where the stream showed no exception the
  error is 0.00% at every budget, for both methods, with and without reviewer error (402 lines in
  40 institutions: a small sample). Where the stream showed one, PASSIVE's error is 4.06, 5.50,
  6.31 and 6.44%.
- **Look-alike controls of standing exceptions** are 22.2% of ordinary lines and carry 53.0 to
  57.3% of the wrong answers: PASSIVE is wrong on 16.83, 21.35, 27.70 and 29.26% of them, INFOGAIN
  on 30.86, 34.85, 31.87 and 29.26%.
- **Other ordinary lines of the same line types** (a municipality outside the exception's scope)
  are 77.8% of ordinary lines and carry the other 42.7 to 47.0%: PASSIVE 3.97, 5.37, 6.15 and
  6.31% wrong.
- **Ordinary lines whose line type carries a K1 to K3 rule but which fall outside its scope: none
  exist.** A K1 to K3 scope is a whole line type. The only "outside the scope" in this generator is
  another municipality's line on a standing exception's line type, which is the row above.
- **Reviewer error set to 0** removes 14% of PASSIVE's error on ordinary lines at 30 cases (6.81
  to 5.83) and 32% at 300 (11.42 to 7.76). About two thirds to six sevenths remains with no wrong
  verdict at all. So the 10% wrong verdicts are a contributor, not the cause.
- **Most of these are not false alarms.** At 300 cases 85.7% of the wrong answers on ordinary lines
  are a wrong "clear" on a line the written rule escalates (14.3% are a wrong "escalate"); at 30
  cases under PASSIVE 98.1%. The learner is suppressing escalations the institution wants.

The cause, in one sentence: the template learner keeps one posterior per line type and has no
municipality in any context it can express, so a standing exception for one municipality reaches
it as evidence about the whole line type, and it then applies a version of that exception to
other municipalities; the look-alike controls are by construction the lines such a rule fires on.
K4 accuracy stays at chance (50.82 at 300 cases, ledger entry 96) for the same reason.

For scale, the error on K1 to K3 lines the rule leaves alone is 0.66 to 1.63% for PASSIVE and 1.24
to 2.13% for INFOGAIN (T3): small beside 6.81 to 13.91% on ordinary lines.

## 5. H1: equal progress (T6)

H1 said the false alarms come from the learner and grow as it learns, so an equal-budget guard
punished INFOGAIN for learning faster.

- **They come from the learner and grow as it learns: yes.** PASSIVE's error on ordinary lines
  rises from 2.19% at 10 cases to 6.81 at 30 and 11.42 at 300. Both methods end at the same 11.42%
  at 300 cases, where every case has been reviewed and their answers are identical.
- **The equal-budget comparison overstated INFOGAIN's excess: yes.** At equal budget INFOGAIN has
  4.12 points more error on ordinary lines at 30 cases (se 1.31), 4.21 at 60 (se 1.02). At equal
  accuracy on rule-covered lines the difference is inside noise from PASSIVE's 30 cases to its 120:
  -1.18 [-3.28, +1.31], -0.50 [-2.28, +1.32] at 60, +1.51 [-0.36, +3.26] at 120 (INFOGAIN is there
  at 10 or fewer, 18.6 and 37.6 cases).
- **But not all of it.** At the accuracy PASSIVE has at 150, 180 and 240 cases, INFOGAIN (at 50.0,
  68.9 and 115.1 cases) has 3.08 [+0.91, +4.74], 2.13 [+0.21, +4.07] and 1.59 [+0.11, +3.32] points
  more error on ordinary lines. With reviewer error 0 the excess at equal progress is clearer: 1.90
  to 4.55 points from PASSIVE's 60 cases to its 240, every interval above 0. INFOGAIN sends the
  expert the surprising cases first (error while learning 32.66% of reviewed lines at 30 cases
  against PASSIVE's 19.61%, T3), and standing exceptions are surprising.

H1 holds in its main part: the defect is in the learner both methods share, and version 1's guard,
anchored to PASSIVE at equal budget, mostly measured how far along a method was. It does not hold
in full: INFOGAIN's choice of cases adds roughly 2 to 3 points of ordinary-line error in the
middle of the curve beyond what its progress explains.

## 6. What a fixed target would read (T7)

For Stage B. With the target set at NOLEARN plus a share of the gap to a perfect labeller: at a
25% share INFOGAIN is at the smallest budget (30.2 cases, so the number cannot separate faster
methods); at 50% PASSIVE reaches it in 36 of 40 institutions (246.3 cases) and INFOGAIN in 36 of
40 (130.5 cases), as generated; at 75% neither reaches it in any institution. At the 90% and 99%
mixes neither reaches the 50% target in any institution, because both are below NOLEARN.

## Limits

- The 90% and 99% mixes are reweightings, not data (section 3).
- "Reviewer error 0" keeps the streams that were designed around the 10% error; it is a diagnostic.
- The fine schedule changes INFOGAIN's phase 2 choices a little (10.93% ordinary-line error at 30
  cases against 11.95% on the evaluator's schedule); T6 uses the fine schedule for both methods.
- The equal-progress match is made on mean curves; the interval is a bootstrap over the 40
  institutions of the whole calculation (2,000 draws).
- Two baselines share one learner. Nothing here says what another learner would do.

## Tables

### T1. The mix (held-out lines, mean over the 40 development institutions)

| Kind of line | % of held-out lines |
|---|---|
| Rule-covered: the rule changes the written verdict (hidden) | 26.13 |
| Rule-covered: K1 to K3 scope, verdict left alone (control) | 58.9 |
| Rule-covered: an exception's own municipality, verdict left alone | 0.59 |
| **Rule-covered, all** | 85.61 |
| Ordinary: look-alike control of a standing exception | 3.19 |
| Ordinary: other lines of a line type that carries a standing exception | 11.2 |
| Ordinary: line type with no rule at all | 0.0 |
| **Ordinary, all** | 14.39 |

| Rule family | % of held-out lines in its scope | % of held-out lines where it changes the verdict |
|---|---|---|
| K1 | 28.37 | 9.24 |
| K2 | 35.32 | 7.95 |
| K3 | 18.14 | 5.73 |
| K4 | 3.79 | 3.2 |

### T2. Overall label accuracy against true practice, %, and the paired difference from NOLEARN (points, mean over institutions, one standard error)

| Mix | Method | 30 cases | 60 cases | 120 cases | 300 cases | Reading at every budget |
|---|---|---|---|---|---|---|
| as generated | NOLEARN | 73.87 | 73.87 | 73.87 | 73.87 | the floor |
| as generated | PASSIVE | 77.52 (+3.64, se 0.36) | 80.25 (+6.38, se 0.31) | 83.74 (+9.87, se 0.25) | 88.13 (+14.26, se 0.16) | helps |
| as generated | INFOGAIN | 82.58 (+8.70, se 0.23) | 85.28 (+11.40, se 0.19) | 87.33 (+13.46, se 0.18) | 88.13 (+14.26, se 0.16) | helps |
| ordinary 90% | NOLEARN | 96.95 | 96.95 | 96.95 | 96.95 | the floor |
| ordinary 90% | PASSIVE | 91.36 (-5.59, se 0.90) | 89.82 (-7.12, se 0.78) | 88.44 (-8.50, se 0.67) | 88.53 (-8.42, se 0.68) | harms |
| ordinary 90% | INFOGAIN | 87.41 (-9.54, se 0.70) | 86.00 (-10.95, se 0.63) | 87.51 (-9.44, se 0.59) | 88.53 (-8.42, se 0.68) | harms |
| ordinary 99% | NOLEARN | 99.69 | 99.69 | 99.69 | 99.69 | the floor |
| ordinary 99% | PASSIVE | 93.01 (-6.69, se 0.99) | 90.96 (-8.73, se 0.86) | 89.00 (-10.69, se 0.74) | 88.58 (-11.12, se 0.75) | harms |
| ordinary 99% | INFOGAIN | 87.99 (-11.71, se 0.78) | 86.08 (-13.61, se 0.70) | 87.53 (-12.16, se 0.64) | 88.58 (-11.12, se 0.75) | harms |

### T2b. The same with reviewer error set to 0 (diagnostic)

| Mix | Method | 30 cases | 60 cases | 120 cases | 300 cases | Reading at every budget |
|---|---|---|---|---|---|---|
| as generated | PASSIVE | 78.39 (+4.52, se 0.30) | 81.58 (+7.70, se 0.28) | 85.29 (+11.41, se 0.26) | 89.23 (+15.35, se 0.13) | helps |
| as generated | INFOGAIN | 83.98 (+10.10, se 0.23) | 86.84 (+12.97, se 0.17) | 88.66 (+14.79, se 0.12) | 89.23 (+15.35, se 0.13) | helps |
| ordinary 90% | PASSIVE | 92.32 (-4.63, se 0.81) | 91.79 (-5.16, se 0.73) | 92.22 (-4.72, se 0.68) | 91.89 (-5.06, se 0.55) | harms |
| ordinary 90% | INFOGAIN | 88.61 (-8.34, se 0.62) | 88.42 (-8.53, se 0.50) | 89.19 (-7.76, se 0.46) | 91.89 (-5.06, se 0.55) | harms |
| ordinary 99% | PASSIVE | 93.98 (-5.71, se 0.90) | 93.00 (-6.70, se 0.82) | 93.05 (-6.64, se 0.75) | 92.21 (-7.49, se 0.61) | harms |
| ordinary 99% | INFOGAIN | 89.16 (-10.54, se 0.69) | 88.61 (-11.08, se 0.56) | 89.25 (-10.44, se 0.51) | 92.21 (-7.49, se 0.61) | harms |

### T3. Where each method gains and loses, % (mean over institutions)

| Reviews | Method | Measure | 30 cases | 60 cases | 120 cases | 300 cases |
|---|---|---|---|---|---|---|
| 10% wrong | NOLEARN | accuracy on rule-covered lines | 69.48 | 69.48 | 69.48 | 69.48 |
| 10% wrong | NOLEARN | accuracy where the rule changes the verdict | 0.00 | 0.00 | 0.00 | 0.00 |
| 10% wrong | NOLEARN | error on K1 to K3 lines the rule leaves alone | 0.00 | 0.00 | 0.00 | 0.00 |
| 10% wrong | NOLEARN | error on ordinary lines | 0.00 | 0.00 | 0.00 | 0.00 |
| 10% wrong | NOLEARN | error while learning (reviewed lines where the reviewer's verdict was not the written rule's) | 19.61 | 19.66 | 19.51 | 19.55 |
| 10% wrong | PASSIVE | accuracy on rule-covered lines | 74.88 | 78.43 | 82.85 | 88.05 |
| 10% wrong | PASSIVE | accuracy where the rule changes the verdict | 19.23 | 32.11 | 47.53 | 63.71 |
| 10% wrong | PASSIVE | error on K1 to K3 lines the rule leaves alone | 0.66 | 1.21 | 1.63 | 1.24 |
| 10% wrong | PASSIVE | error on ordinary lines | 6.81 | 8.91 | 10.93 | 11.42 |
| 10% wrong | PASSIVE | error while learning (reviewed lines where the reviewer's verdict was not the written rule's) | 19.61 | 19.66 | 19.51 | 19.55 |
| 10% wrong | INFOGAIN | accuracy on rule-covered lines | 81.65 | 85.14 | 87.29 | 88.05 |
| 10% wrong | INFOGAIN | accuracy where the rule changes the verdict | 44.77 | 55.81 | 61.76 | 63.71 |
| 10% wrong | INFOGAIN | error on K1 to K3 lines the rule leaves alone | 2.13 | 1.96 | 1.48 | 1.24 |
| 10% wrong | INFOGAIN | error on ordinary lines | 11.95 | 13.91 | 12.46 | 11.42 |
| 10% wrong | INFOGAIN | error while learning (reviewed lines where the reviewer's verdict was not the written rule's) | 32.66 | 30.48 | 26.46 | 19.55 |
| none wrong | PASSIVE | accuracy on rule-covered lines | 75.74 | 79.64 | 83.96 | 88.72 |
| none wrong | PASSIVE | accuracy where the rule changes the verdict | 21.74 | 35.82 | 50.69 | 65.27 |
| none wrong | PASSIVE | error on K1 to K3 lines the rule leaves alone | 0.54 | 1.11 | 1.43 | 0.98 |
| none wrong | PASSIVE | error on ordinary lines | 5.83 | 6.87 | 6.86 | 7.76 |
| none wrong | PASSIVE | error while learning (reviewed lines where the reviewer's verdict was not the written rule's) | 11.85 | 11.61 | 11.39 | 11.48 |
| none wrong | INFOGAIN | accuracy on rule-covered lines | 83.10 | 86.54 | 88.56 | 88.72 |
| none wrong | INFOGAIN | accuracy where the rule changes the verdict | 48.96 | 59.88 | 65.42 | 65.27 |
| none wrong | INFOGAIN | error on K1 to K3 lines the rule leaves alone | 1.89 | 1.74 | 1.27 | 0.98 |
| none wrong | INFOGAIN | error on ordinary lines | 10.78 | 11.37 | 10.74 | 7.76 |
| none wrong | INFOGAIN | error while learning (reviewed lines where the reviewer's verdict was not the written rule's) | 28.25 | 24.94 | 20.18 | 11.48 |

### T4. The share of ordinary lines at which a method labels exactly as well as NOLEARN (break-even)

| Method | Measure | 30 cases | 60 cases | 120 cases | 300 cases |
|---|---|---|---|---|---|
| PASSIVE | gain on rule covered lines | 5.4 | 8.95 | 13.37 | 18.57 |
| PASSIVE | loss on ordinary lines | 6.81 | 8.91 | 10.93 | 11.42 |
| PASSIVE | break even ordinary share pct | 44.2 | 50.1 | 55.0 | 61.9 |
| INFOGAIN | gain on rule covered lines | 12.17 | 15.66 | 17.81 | 18.57 |
| INFOGAIN | loss on ordinary lines | 11.95 | 13.91 | 12.46 | 11.42 |
| INFOGAIN | break even ordinary share pct | 50.5 | 53.0 | 58.8 | 61.9 |

### T5. Causes: the wrong "changed" answers on ordinary lines, by kind of ordinary line

| Reviews | Method | Cases | Error on ordinary lines, % | Look-alike controls: rate %, share of the wrong answers % | Other lines of exception line types: rate %, share % | of which, stream showed an exception on the line type: rate % (lines) | stream showed none: rate % (lines) | Line types with no rule: lines | Wrong answers that are a wrong "escalate", % |
|---|---|---|---|---|---|---|---|---|---|
| 10% wrong | PASSIVE | 30 | 6.81 | 16.83, 54.6 | 3.97, 45.4 | 4.06 (17908) | 0.0 (402) | 0 | 1.9 |
| 10% wrong | PASSIVE | 60 | 8.91 | 21.35, 53.0 | 5.37, 47.0 | 5.5 (17908) | 0.0 (402) | 0 | 8.9 |
| 10% wrong | PASSIVE | 120 | 10.93 | 27.7, 56.1 | 6.15, 43.9 | 6.31 (17908) | 0.0 (402) | 0 | 6.0 |
| 10% wrong | PASSIVE | 300 | 11.42 | 29.26, 57.0 | 6.31, 43.0 | 6.44 (17908) | 0.0 (402) | 0 | 14.3 |
| 10% wrong | INFOGAIN | 30 | 11.95 | 30.86, 57.3 | 6.53, 42.7 | 6.69 (17908) | 0.0 (402) | 0 | 7.7 |
| 10% wrong | INFOGAIN | 60 | 13.91 | 34.85, 55.6 | 7.91, 44.4 | 8.1 (17908) | 0.0 (402) | 0 | 12.1 |
| 10% wrong | INFOGAIN | 120 | 12.46 | 31.87, 56.9 | 6.89, 43.1 | 7.04 (17908) | 0.0 (402) | 0 | 11.1 |
| 10% wrong | INFOGAIN | 300 | 11.42 | 29.26, 57.0 | 6.31, 43.0 | 6.44 (17908) | 0.0 (402) | 0 | 14.3 |
| none wrong | PASSIVE | 30 | 5.83 | 15.16, 57.4 | 3.19, 42.6 | 3.27 (17908) | 0.0 (402) | 0 | 0.6 |
| none wrong | PASSIVE | 60 | 6.87 | 18.18, 58.4 | 3.66, 41.6 | 3.76 (17908) | 0.0 (402) | 0 | 3.1 |
| none wrong | PASSIVE | 120 | 6.86 | 18.96, 61.6 | 3.39, 38.4 | 3.45 (17908) | 0.0 (402) | 0 | 2.7 |
| none wrong | PASSIVE | 300 | 7.76 | 20.65, 59.1 | 4.07, 40.9 | 4.15 (17908) | 0.0 (402) | 0 | 12.2 |
| none wrong | INFOGAIN | 30 | 10.78 | 27.75, 56.9 | 5.97, 43.1 | 6.13 (17908) | 0.0 (402) | 0 | 9.9 |
| none wrong | INFOGAIN | 60 | 11.37 | 29.68, 58.0 | 6.13, 42.0 | 6.27 (17908) | 0.0 (402) | 0 | 8.2 |
| none wrong | INFOGAIN | 120 | 10.74 | 28.66, 59.3 | 5.61, 40.7 | 5.74 (17908) | 0.0 (402) | 0 | 8.5 |
| none wrong | INFOGAIN | 300 | 7.76 | 20.65, 59.1 | 4.07, 40.9 | 4.15 (17908) | 0.0 (402) | 0 | 12.2 |

### T6. Equal progress: PASSIVE and INFOGAIN at equal accuracy on rule-covered lines (fine schedule)

10% of reviewer verdicts wrong:

| PASSIVE cases | PASSIVE accuracy on rule-covered lines | PASSIVE error on ordinary lines | INFOGAIN cases at that accuracy | INFOGAIN error on ordinary lines there | INFOGAIN minus PASSIVE, points [95% interval] | Same budget instead: INFOGAIN minus PASSIVE (se), reading |
|---|---|---|---|---|---|---|
| 10 | 70.95 | 2.19 | 10.0 or fewer (already past it at the smallest budget) | 5.63 | +3.45 [+1.17, +5.72] | +3.45 (1.22), INFOGAIN has more |
| 20 | 73.09 | 4.05 | 10.0 or fewer (already past it at the smallest budget) | 5.63 | +1.58 [-0.46, +3.80] | +4.69 (1.26), INFOGAIN has more |
| 30 | 74.88 | 6.81 | 10.0 or fewer (already past it at the smallest budget) | 5.63 | -1.18 [-3.28, +1.31] | +4.12 (1.31), INFOGAIN has more |
| 40 | 76.27 | 7.75 | 12.6 | 6.69 | -1.07 [-3.26, +1.17] | +5.09 (1.07), INFOGAIN has more |
| 50 | 77.64 | 8.17 | 16.1 | 7.78 | -0.39 [-2.43, +1.62] | +5.37 (1.04), INFOGAIN has more |
| 60 | 78.43 | 8.91 | 18.6 | 8.41 | -0.50 [-2.28, +1.32] | +4.21 (1.02), INFOGAIN has more |
| 80 | 79.97 | 8.88 | 24.0 | 9.73 | +0.85 [-1.07, +2.85] | +4.66 (1.04), INFOGAIN has more |
| 100 | 81.54 | 9.98 | 31.0 | 11.15 | +1.18 [-0.97, +3.18] | +2.78 (1.18), INFOGAIN has more |
| 120 | 82.85 | 10.93 | 37.6 | 12.44 | +1.51 [-0.36, +3.26] | +1.68 (0.96), inside noise |
| 150 | 84.25 | 10.45 | 50.0 | 13.54 | +3.08 [+0.91, +4.74] | +1.89 (0.89), INFOGAIN has more |
| 180 | 85.35 | 11.19 | 68.9 | 13.32 | +2.13 [+0.21, +4.07] | +0.91 (0.90), inside noise |
| 240 | 87.21 | 11.06 | 115.1 | 12.65 | +1.59 [+0.11, +3.32] | +0.27 (0.55), inside noise |
| 300 | 88.05 | 11.42 | 300.0 | 11.42 | +0.00 [-0.13, +1.90] | +0.00 (0.00), inside noise |

reviewer error 0:

| PASSIVE cases | PASSIVE accuracy on rule-covered lines | PASSIVE error on ordinary lines | INFOGAIN cases at that accuracy | INFOGAIN error on ordinary lines there | INFOGAIN minus PASSIVE, points [95% interval] | Same budget instead: INFOGAIN minus PASSIVE (se), reading |
|---|---|---|---|---|---|---|
| 10 | 71.36 | 2.19 | 10.0 or fewer (already past it at the smallest budget) | 7.2 | +5.02 [+2.70, +7.27] | +5.02 (1.22), INFOGAIN has more |
| 20 | 73.81 | 3.7 | 10.0 or fewer (already past it at the smallest budget) | 7.2 | +3.50 [+1.32, +5.63] | +5.69 (1.05), INFOGAIN has more |
| 30 | 75.74 | 5.83 | 10.0 or fewer (already past it at the smallest budget) | 7.2 | +1.37 [-0.72, +3.53] | +4.64 (1.07), INFOGAIN has more |
| 40 | 77.32 | 6.09 | 10.0 or fewer (already past it at the smallest budget) | 7.2 | +1.12 [-0.86, +3.16] | +4.88 (1.09), INFOGAIN has more |
| 50 | 78.68 | 6.53 | 13.2 | 8.08 | +1.55 [-0.56, +3.55] | +5.29 (1.13), INFOGAIN has more |
| 60 | 79.64 | 6.87 | 16.4 | 8.77 | +1.90 [+0.02, +3.66] | +4.79 (1.00), INFOGAIN has more |
| 80 | 81.03 | 6.9 | 21.6 | 9.6 | +2.70 [+0.90, +4.51] | +4.91 (0.99), INFOGAIN has more |
| 100 | 82.86 | 7.98 | 28.4 | 10.33 | +2.35 [+0.48, +4.28] | +3.54 (0.95), INFOGAIN has more |
| 120 | 83.96 | 6.86 | 35.6 | 10.77 | +3.91 [+2.01, +5.72] | +3.86 (0.98), INFOGAIN has more |
| 150 | 85.56 | 7.24 | 47.7 | 11.64 | +4.39 [+2.39, +6.37] | +2.21 (0.84), INFOGAIN has more |
| 180 | 86.7 | 7.14 | 64.1 | 11.69 | +4.55 [+3.09, +6.00] | +1.26 (0.68), inside noise |
| 240 | 88.01 | 7.86 | 90.2 | 11.66 | +3.80 [+2.25, +5.34] | -0.18 (0.50), inside noise |
| 300 | 88.72 | 7.76 | 160.2 | 9.07 | +1.31 [-0.02, +4.31] | +0.00 (0.00), inside noise |

### T7. What a fixed target on overall label accuracy would read (NOLEARN plus a share of the gap to a perfect labeller)

| Mix | Method | Share of the gap closed at 30, 60, 120, 300 cases, % | Target 25%: reached in, cases needed | Target 50% | Target 75% |
|---|---|---|---|---|---|
| as generated | PASSIVE | 14.0, 24.4, 37.8, 54.6 | 40 of 40, 58.9 | 36 of 40, 246.3 | 0 of 40, 600.0 |
| ordinary 90% | PASSIVE | -183.2, -233.7, -278.7, -276.2 | 3 of 40, 492.4 | 0 of 40, 600.0 | 0 of 40, 600.0 |
| ordinary 99% | PASSIVE | -2192.5, -2863.5, -3503.9, -3646.6 | 3 of 40, 492.4 | 0 of 40, 600.0 | 0 of 40, 600.0 |
| as generated | INFOGAIN | 33.3, 43.6, 51.5, 54.6 | 40 of 40, 30.2 | 36 of 40, 130.5 | 0 of 40, 600.0 |
| ordinary 90% | INFOGAIN | -312.4, -358.9, -309.5, -276.2 | 0 of 40, 600.0 | 0 of 40, 600.0 | 0 of 40, 600.0 |
| ordinary 99% | INFOGAIN | -3835.6, -4460.9, -3987.6, -3646.6 | 0 of 40, 600.0 | 0 of 40, 600.0 | 0 of 40, 600.0 |

### T8. Check against the evaluator

| Method | Ledger entry | Wrong "changed" on ordinary lines in the ledger | In this diagnosis | Equal |
|---|---|---|---|---|
| passive | 96 | [6.81, 8.91, 10.93, 11.42] | [6.81, 8.91, 10.93, 11.42] | True |
| infogain | 109 | [11.95, 13.91, 12.46, 11.42] | [11.95, 13.91, 12.46, 11.42] | True |


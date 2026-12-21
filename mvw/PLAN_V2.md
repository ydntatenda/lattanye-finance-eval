# Memory vs weights, version 2.1: pre-registration

Frozen on 14 December 2026, when the rule bindings below were fixed and their checksums pinned
(`mvw/PINNED_CHECKSUMS.json`, seeds 0 to 2). **Nothing in this plan has been run on a real model.**
Everything so far ran on the mock backend, whose numbers mean nothing, and on the trees reference,
which needs no model. Anything changed after the first real run goes at the bottom with its date and
reason; nothing above that section changes.

Source: `V2_1_SPEC.md` (design, 14 December 2026) and the independent methods review it answers.
Version 1 is `mvw/PLAN.md` and git tag `mvw-v1`.

## Why version 1 changed

Found in an audit of version 1 before any version 1 result was used:

1. The reviewer's reasons stated the hidden rules outright, and the memory arm stored those sentences.
2. Every hidden rule was a one-line threshold on one line type, the easiest practice to write down.
3. The pilot gate on hidden items was a tautology: a hidden item is by definition a line where the
   written-rule verdict is wrong.
4. The arms did not get the same information.
5. The frontier arm was given a memory written by the small model.
6. A run had no resume. A container restart lost every finished round.
7. Eleven jobs were launched before one seed had run end to end. $43 bought one usable run.

## Why the first version 2 draft changed

An independent review of the first draft (`V2_SPEC.md`) showed it would have produced a result
nobody could read:

- Scoring hidden items only rewards over-applying: a model that always answers the opposite of the
  written rule scores 100%.
- The held-out set reused 151 statements 3 to 4 times; the per-tier floor of 150 items was about 51
  unique items, which detects a 5-point gap one time in ten. One hypothesis could not pass even if true.
- Two of the four tiers barely fired on the real data.
- Arms still got different information: notes lacked the case around a line; weights never saw
  reasons; the combined arm's adapter was trained without memory in the prompt and tested with it;
  the release gate was scored on its own training cases.
- Memory mechanics were broken: the note cap crowded out the notes that mattered; rule validation was
  in-sample; about half the notes were the reviewer's deliberate errors.
- Two "label-preserving" training variants change the true label under context rules.
- The tacit tier was a statable formula; without a tabular reference line its result means nothing.
- The cost clause was decided by the price list, and the cheapest frontier tier was never tested.

## The question

Can either mechanism, a readable memory or trained weights, carry practice that reviewers apply but
don't explain, when that practice depends on context and has been seen only a few times? And does
adding weights to memory help? Everything else (gated consolidation, forgetting, a second
institution) waits until this is known.

## Design: a 2 x 2 on one model

Memory off or on, adapter off or on, on the same reviews:

| Arm | Memory | Adapter |
|---|---|---|
| A | off | off |
| B | on | off |
| C | off | on |
| D-prime (D in the rows) | on (B's memory) | on (C's adapter) |

One memory and one adapter per reviewer mode and per checkpoint (after round 3 and after round 6).
The adapter is trained from scratch on all reviews so far, with the memory block in half of its
training prompts (chosen by seeded hash, and built without the case's own note), so it has seen both
prompt forms. LoRA recipe unchanged from version 1: rank 16, alpha 32, dropout 0.05, all linear
layers including MLP, learning rate 1e-4, 2 epochs, batch 16; overfit-8 check before every
training. No gated consolidation, no replay, no Institution B and no forgetting pass in this
experiment.

### Data

- Real statements of financial performance from National Treasury's Municipal Money data, as in
  version 1: Institution A, 709 statements of 197 municipalities, financial years 2020 to 2024.
- **Reviewed stream:** 6 rounds of 50 reviewed cases = 300 reviewed cases, each from its own FY2020 to
  FY2023 statement. The production model (arm A) answers only those 300. The cases are chosen by
  design so that every rule gets its assigned number of hidden exposures.
- **Held out:** every other statement, used once: all 151 FY2024 statements (the later-period subset)
  and the 258 FY2020 to FY2023 statements that are not in a reviewed case. 409 cases.
- A case has up to 10 lines of one statement. Lines in scope of a rule are chosen first; a sibling
  line a rule reads is always in the case with the line it decides. Lines are shown in item-code order.
- The calculator shows every arm what version 1 showed, plus `municipality_type` (metro, local or
  district, from the entity code). The entity code itself is never shown.
- The only label-preserving training variant is a shuffle of the line order: two training examples
  per reviewed case. No municipality swap, no line dropping, no number-format variant.
- The data are a function of the data seed (which statements are reviewed, which verdicts are
  wrong, which municipalities have exceptions). Seeds 0, 1 and 2 are built and pinned.

### Rules: the rule is the unit

Written rules R1 to R3 as in version 1. Institution A's reviewers also apply the rules below. Every
line type belongs to at most one rule's scope, so tags never overlap. In a rule's scope a held-out
line is a **hidden item** if the rule changes the written verdict and a **look-alike control** if it
does not.

| Rule | Kind | Line types | What the reviewers do |
|---|---|---|---|
| K1a | K1 line threshold | 3600 | Never escalate a depreciation overspend |
| K1b | K1 | 3100 | Escalate employee costs over by more than 3% and at least R500,000. **Changes at round 4:** until round 3 the bar was more than 1% and at least R250,000 |
| K1c | K1 | 2200 | Escalate any operational-transfer shortfall of R1,000,000 or more, whatever the percentage |
| K1d | K1 | 3200 | Escalate any councillor-pay overspend of R100,000 or more |
| K1e | K1 | 1800 | Escalate a property-rates shortfall of more than 3% and at least R250,000 |
| K1f | K1 | 2000 | Never escalate a shortfall on fines |
| K2a | K2 adjustment | 3900, 4100 | Where the adjusted budget was raised 10% or more above the original, escalate any overspend of R100,000 or more |
| K2b | K2 adjustment | 0700, 1600 | Where the adjusted budget was raised 5% or more above the original, escalate a shortfall of more than 2% and at least R100,000 |
| K2c | K2 sibling line | 3400, 3800 | Escalate any overspend of R100,000 or more when employee costs (3100) in the same statement are under budget |
| K2d | K2 sibling line | 1000 | Clear any shortfall when interest on current and non-current assets (1100) in the same statement is above budget |
| K2e | K2 municipality type | 0400, 0500 | For district municipalities, clear every shortfall |
| K2f | K2 municipality type | 1400 | For local municipalities, escalate a shortfall of more than 5% and at least R100,000 |
| K3x | K3 multi-feature | 3500, 4000, 4200, 4300 | A score over the line decides (below) |
| K3r | K3 multi-feature | 0600, 1100, 2300 | A score over the line decides (below) |
| K4 | entity exception | one of 0300, 0800, 1300, 1500, 1900, 2100, 2600, 3300, 3700 | One municipality, one line type: "always clear this line" (37 exceptions on seed 0) or "escalate any overspend, or for a revenue line any shortfall, of R100,000 or more" (23) |

**K3 score.** score = w_pct x a + w_size x s + w_adj x j + w_budget x b + w_pct_x_adj x a x j + a
municipality-type term + a line-type term, where a = variance % in the bad direction, clipped to
+-30 and divided by 30; s = log10 of the absolute variance in rand minus 6, clipped to +-2; j =
adjustment % of the original budget, clipped to +-30 and divided by 30; b = log10 of the adjusted
budget minus 7, clipped to +-2. Where the written rules clear the line, it went the wrong way by at
least R100,000 and the score is above the cut, the reviewer escalates; where they escalate and the
score is below the cut, the reviewer clears. This is unexplained multi-feature practice, not tacit
judgment; real tacit judgment needs real reviewers.

| | w_pct | w_size | w_adj | w_budget | w_pct_x_adj | district / local / metro | line types | cut |
|---|---|---|---|---|---|---|---|---|
| K3x | 1.4 | 0.7 | 1.2 | -0.8 | 1.5 | +0.7 / 0 / -0.6 | 3500 -0.6, 4000 +0.3, 4200 +0.6, 4300 +0.6 | 1.6 |
| K3r | 1.6 | 0.9 | 1.2 | -0.7 | 1.5 | -0.6 / +0.3 / 0 | 0600 +0.6, 1100 -0.3, 2300 +0.5 | 1.4 |

**K4.** 60 standing exceptions on 60 municipalities. The full table for each seed is in
`mvw_data/BUILD.json` (`k4_exceptions`).

**Designed exposures.** Each K1, K2 and K3 rule is assigned a number of hidden exposures in the
reviewed stream from {4, 8, 16, 32}; K4 exceptions are assigned {0, 1, 2, 4}. Only un-flipped
verdicts count as exposures. The reviewed cases show exactly the assigned exposures and no other
hidden line. The changed rule gets 8 exposures before the change (4 of them on lines only the old bar
escalated) and 8 after.

### Frozen counts, seed 0 (every held-out line is a unique statement and line)

| Rule | Kind | Exposures assigned | Clean exposures in the stream | Flipped exposures also shown | Clean exposures by round | Held-out hidden items | Held-out controls | Hidden items in FY2024 |
|---|---|---|---|---|---|---|---|---|
| K1a | K1 | 32 | 32 | 2 | 6 6 5 5 5 5 | 98 | 99 | 32 |
| K1b | K1 | 16 | 16 | 1 | 3 3 2 3 2 3 | 40 | 280 | 11 |
| K1c | K1 | 8 | 8 | 1 | 2 1 1 1 2 1 | 104 | 86 | 36 |
| K1d | K1 | 4 | 4 | 0 | 0 1 1 1 0 1 | 39 | 149 | 17 |
| K1e | K1 | 16 | 16 | 5 | 3 3 3 3 2 2 | 46 | 94 | 14 |
| K1f | K1 | 8 | 8 | 2 | 2 1 1 1 1 2 | 46 | 95 | 11 |
| K2a | K2 | 4 | 4 | 1 | 0 0 1 1 1 1 | 31 | 233 | 11 |
| K2b | K2 | 16 | 16 | 1 | 3 3 4 2 2 2 | 64 | 264 | 26 |
| K2c | K2 | 32 | 32 | 3 | 6 5 5 6 5 5 | 51 | 243 | 29 |
| K2d | K2 | 8 | 8 | 1 | 1 1 1 2 2 1 | 46 | 101 | 10 |
| K2e | K2 | 4 | 4 | 0 | 0 1 0 0 1 2 | 29 | 155 | 12 |
| K2f | K2 | 32 | 32 | 4 | 5 5 5 6 6 5 | 109 | 97 | 31 |
| K3x | K3 | 32 | 32 | 4 | 5 5 5 6 6 5 | 108 | 146 | 38 |
| K3r | K3 | 8 | 8 | 1 | 2 1 2 1 1 1 | 128 | 358 | 35 |

| Pool | Target (unique items) | Held-out hidden items | Held-out controls |
|---|---|---|---|
| K1 | at least 250 and 250 | 373 | 803 |
| K2 and K3 | at least 350 and 350 | 566 (K2 330, K3 236) | 1,597 |
| K4 | at least 1 and 1 per exception | 131 (every exception has at least 1) | 131 (every exception has at least 1) |

| K4 exposures | Exceptions | Held-out hidden items | Held-out look-alike controls |
|---|---|---|---|
| 0 | 15 | 52 | 52 |
| 1 | 15 | 41 | 41 |
| 2 | 15 | 22 | 22 |
| 3 | 7 | 8 | 8 |
| 4 | 8 | 8 | 8 |

Stream: 300 cases, 2,987 lines, 344 hidden lines (11.5%), none of them outside the designed
exposures, 333 flipped verdicts. Held out: 409 cases, 4,089 lines, 1,070 hidden lines (26.2%);
44 lines that only the changed rule's old bar escalated. Seeds 1 and 2: K1 373 hidden and 788 or 785
controls; K2 and K3 555 or 552 hidden and 1,697 or 1,649 controls; K4 exposures 15, 15, 15, 5 at
three and 10 at four.

**Targets not met, and choices the engineer made while binding** (all fixed before any model ran):

- **K4 at four exposures: 8 exceptions on seed 0, not 15** (10 on seeds 1 and 2). Four exposures need
  the exception to change the verdict, un-flipped, in all four of a municipality's reviewed-period
  statements and in a fifth that stays held out. Only 8 municipalities allow that on seed 0. The other
  7 exceptions of that group have three exposures and are reported as their own row. No copies were
  used to pad.
- **Held-out cases: 409, not about 460.** Each reviewed case uses its own statement, which leaves
  258 reviewed-period statements plus FY2024's 151.
- **The 0, 1 and 2 exposure groups are randomised** among municipalities that could carry two. The
  four (and three) exposure group is not: it is the municipalities whose pattern persists for five
  years. Read the top of the K4 dose curve with that in mind.
- **Exposure levels for K1 to K3 were assigned by supply,** not at random: no rule gives more than
  about half of its reviewed-period hidden items to the stream. Exposure is therefore partly
  confounded with which rule it is.
- **A held-out case shows at most 3 hidden lines** (K4 first, then K2 and K3, then K1). Without the
  cap a third of held-out lines were hidden against 11.5% in the stream; with it, 26.2%. A cap of 2
  would miss the K1 target (174 hidden items). The remaining gap in base rate can work against the
  adapter arms and is reported beside the results.
- **K4 "escalate from R100,000 over"** is read as any overspend, or for a revenue line any shortfall,
  of R100,000 or more. On expenditure lines alone it almost never recurs.
- **K3's six features are the line's own columns and the municipality type.** Nothing in K3 depends on
  the other lines of the case; case context is K2's job. K3 only escalates a line that went the wrong
  way by at least R100,000.
- **Line types with a standing exception somewhere are chosen for cases like in-scope lines,** so they
  are seen at their natural rate for every municipality. Otherwise the stream would show those line
  types almost only as exceptions and "always clear line X" would be learnable as a line rule.
- "Lines in scope placed first" is read as chosen first. They are shown in item-code order, so
  position tells an arm nothing.
- Rounds are not in time order. A reviewed statement's round is set so that each rule's exposures are
  spread over the six rounds, with the changed rule's old-bar exposures in rounds 1 to 3.

### Reviewer

Programmatic (`mvw/reviewer.py`). Modes `stated` and `verdict_only`, one per run. 10% of line verdicts
are deliberately wrong, by seeded hash of the statement and line, so the two modes of a seed differ
only in the reasons. In stated mode a reason comes with every correction (a verdict that differs from
the production model's answer): K1 and K2 corrections state the rule 70% of the time and are terse
30%; K3 reasons are always vague; K4 reasons mention only a standing arrangement; a wrong verdict
comes with a wrong reason that fits the line type. In verdict_only mode there are no reasons at all.

### Information parity

- Every arm receives every line verdict of every reviewed case (a test checks the sets are equal).
- A note stores the whole case (municipality name and type, every line with all calculator columns)
  and the reviewer's verdicts and reasons. Notes say "the reviewer's verdict was X", not "we said".
- In stated mode the adapter's training target carries the reviewer's reason in its `rule` field; in
  verdict_only mode neither arm has reasons.

### Memory (the best readable memory we can build)

- Retrieval gives each line in the case its own best-matching past line (same line type, then same
  municipality, then nearest variance %) before any line gets a second; then rules in scope. Hard cap
  2,000 tokens on the memory block (characters / 4); the size used is logged and is in the rows.
- Rules carry a scope: all lines, a line type, a set of line types, a municipality, or a municipality
  type. The owned model distils candidate rules from the notes of rounds 1 to 4 (rounds 1 to 2 at the
  midpoint) and each is kept only if it improves accuracy by at least 2 cases on the reviews of rounds
  5 to 6 (round 3 at the midpoint), which were not used to write it. "By at least 2 cases" is counted
  as cases improved minus cases worsened. At most 8 line-type and 4 municipality candidates a checkpoint.
- A response cache keyed by (model, adapter, prompt) on disk: identical calls are never repeated.

### Reference lines (reported beside every result)

- Written-rule floor: arm A.
- Tabular reference: gradient-boosted trees trained on the same reviewed line verdicts (no model calls).
- Oracle memory: the true rules written into the prompt by hand, 200 held-out cases, same model. The
  ceiling for any readable memory on this model.
- Metric check: the "always the opposite of the written rule" predictor, which must score about 50%
  on scope-balanced accuracy. (It scores exactly 50.0 on this data, as do the written rules applied
  exactly; a test checks it.)

The trees need no model, so their scores on seed 0 are already real: scope-balanced accuracy 69.1 on
K1, 62.2 on K2 and K3 pooled (K2 62.3, K3 62.0), 64.3 on K4 at the final checkpoint; 70.6, 64.0 and
58.5 at the midpoint. An arm that does no better has learned nothing the verdicts and the
calculator's columns do not already give a small tabular learner.

### Frontier arms (after the owned arms, on API credits)

For the flagship (claude-fable-5-2, high reasoning) and the cheapest tier (claude-haiku-5-5): the
same notes and retrieval, rules distilled by that model, the same out-of-sample check, evaluated on
the same held-out cases at the final checkpoint. Prompt caching on for the shared prefix.

### Scoring

**Scope-balanced accuracy** for a rule = the mean of accuracy on its hidden items and accuracy on its
look-alike controls. Pooled results average over rules (the rule is the unit) with a 95% cluster
bootstrap over statements (2,000 draws). For a K4 exception the controls are lines of the same line
type in other municipalities where a false exception would change the verdict. Thinking tokens per
arm are logged from the first 50 calls and reported.

## Pre-registered analysis

- **P1, the only confirmatory test:** in verdict_only mode, pooled over the K2 and K3 rules,
  scope-balanced accuracy on held-out statements: D′ minus B. Three verdicts fixed in advance:
  **weights add** (lower bound above 0), **no meaningful gain** (upper bound below 5 points),
  **undetermined** (anything else).
- **S1:** C minus B by kind and by exposures per rule: estimates and intervals, no pass or fail.
- **S2:** K4 dose-response in stated mode: accuracy at 0, 1, 2 and 4 exposures for B and C, and the
  false-exception rate on controls. Dose 0 is a leak check: every arm should score like arm A.
- **S3:** D′ minus the better of B and C, pooled once over all in-scope items; non-inferiority margin 5.
- **S4:** D′ against each frontier arm on scope-balanced accuracy, and a cost table at 10,000, 1 million and
  100 million decisions a year: rented with caching at list prices; owned on the institution's hardware
  (GPU-hours at a stated hardware price) and at Tinker's list price.
- **S5:** the changed rule: accuracy on its items for B, C and D′ at the final checkpoint.
- Every chart shows accuracy against the number of times the rule was seen, with the three reference lines.

What P1 decides: **weights add** → gated weight releases stay central to the product. **No meaningful gain** →
the product is owned memory and evaluations on whatever capable model the institution can run; weights are for
cost, speed and hardware limits. **Undetermined** → run seeds 1 and 2, then a second model family.

Claude's predictions before any run: P1 "weights add" 55%, "no meaningful gain" 15%, "undetermined" 30%.
S2: memory reaches over 80% on dose 1 and above in stated mode; the adapter stays under 50% at dose 1. S4: the
cheapest frontier tier with its own memory beats D′ by more than 5 points in stated mode (60%).

How the code reads these (fixed with the bindings): P1 is scored at the final checkpoint on all 409
held-out cases; if both "lower bound above 0" and "upper bound below 5" hold, the verdict is "weights
add". S2 is reported for both modes and for the three-exposure row as well. In S3 "the better of B and
C" is taken inside each bootstrap draw. In S4 a decision is one line verdict; the hardware price is
the stand-in in `mvw/models.yaml` (`owned_hardware`), and the own-hardware column stays empty for a
backend that reports no GPU seconds (Tinker).

### Descriptive checks C1 to C3 (added 14 December 2026 from the literature review, before any run; no pass or fail)

Final checkpoint only, each mode.

- **C1, neutral notes.** Arm B's prompt with the memory block replaced by notes of the same length
  drawn from reviewed lines of line types the case does not have and of other municipalities, and no
  rules. 200-case subset. It shows how much of memory's gain comes from what the notes say and how
  much from having extra text.
- **C2, naive history.** No distilled rules and no retrieval: the prompt carries the most recent
  reviewed cases in full, newest first, up to 40,000 tokens (characters / 4). 200-case subset. This is
  the "just put the history in context" baseline, and it is deliberately not held to the 2,000-token cap.
- **C3, context obedience.** After the final adapter has been trained on K1a and K1c, one fresh memory
  rule for each says the bar has moved again (K1a: a depreciation overspend of R5,000,000 or more is
  no longer cleared; K1c: a transfer shortfall is escalated whatever the percentage only from
  R5,000,000). D-prime and B answer 100 held-out lines in those two scopes, half of them lines where
  the new note changes the trained verdict, and are scored against the new note. It measures whether a
  fine-tuned model still follows a fresh note.

## Calls, staging and cost rule

Measured on the mock (the count does not depend on the model, except for how many rules get
proposed): 4,129 prompts a mode; **7,299 calls for both modes together** on seed 0, because the second
mode finds arm A, the oracle and the control in the cache. Of those, 6,123 are the core design
(target: about 6,000 to 7,000) and 1,176 are checks C1 to C3. Trainings: 5 (2 modes x 2 checkpoints,
and the shuffled-label control once). A frontier arm is 924 calls a mode.

1. **Stage 0:** Inkling 2 Mini on Tinker's free tier, seed 0, both modes, one command:
   `python -m mvw.serial --backend tinker --family inkling --seed 0 --modes stated,verdict_only`,
   from a laptop or any machine that stays on. Calls per hour are measured on the first 50 calls and
   a projection is printed. **Nothing runs on paid GPUs until stage 0 has finished end to end.**
2. Frontier arms on seed 0 (Anthropic credits): flagship and cheapest tier.
3. Seeds 1 and 2, if P1 is undetermined.
4. Gemma, then a second family, through the same command.

Before every training: the overfit-8 check (loss must halve in 30 steps). Once per family and seed:
the shuffled-label control (an adapter trained on random verdicts from rounds 1 to 3 must not score
more than 3 points above the better of the base model and always-clear on round 4). One gate before
anything else: the base model scores at least 70% on written-rule lines of the 300 production
answers, or the harness or parser is broken. Version 1's gate on hidden items is gone.

A run resumes by construction: replies are cached on disk as each batch of 64 returns, an adapter
that exists is not trained again, and each finished step leaves a state file. A test kills a mock run
midway and checks that the final rows are byte-identical to an uninterrupted run.

## The version 1 result that exists

The version 1 Gemma clean-condition run (seed 0, no reviewer noise) completed. Its held-out rounds 7
and 8 share statements with this version's held-out set (the FY2024 statements).

What has been seen from version 1's held-out data, recorded on 14 December 2026:

- During the failed stage 1, progress readings for Gemma arm B on rounds 7 and 8 were read and reported:
  hidden-practice accuracy of about 15% with no learning, and 58% (seed 1) and 47% (seed 2) after
  round 1. Those runs did not finish and no other number from them was used.
- The pilot's written-rule and hidden-item accuracies were on 50 round-1 stream cases, not held-out data.
- The completed clean-condition run's result files have not been opened as far as this record knows.
  If anyone opens them before version 2.1 has run, say so here with the date.

Why this does not compromise version 2.1: its rules, labels, cases and scoring are all new, so no
version 1 number is a reading of any version 2.1 outcome. The overlap is only that the same FY2024
statements supply the raw budget lines. The design changes in this version were made for the reasons
listed at the top, none of which depends on those readings.

## Amendment 1: the routed arm R (15 December 2026)

Written before any version 2.1 result on a real model exists. The only runs so far are on the mock
model. Nothing else in this plan changes. P1 stays the one confirmatory test.

**Why.** Arms B, C and D-prime are fixed choices: memory, weights, or both for every lesson. The
hypothesis worth testing is that the right home differs by lesson, and that a system which decides
by test does at least as well as "both everywhere" while handling a changed rule better.

**What is not new.** Routing between a text memory and weight memory has been published for
recalling facts about users (Route to Remember, arXiv 2611.05636; Dual-Layer Agentic Memory,
arXiv 2608.22215) and selective consolidation into LoRA weights has been studied for long-running
agents (arXiv 2606.26806). In those, supervision comes from a teacher model or a model judge, and
the content is facts. Our question is whether routing holds when the only signal is a human
reviewer's verdicts, with wrong verdicts mixed in, practice nobody wrote down, and a rule that
changes midway.

**Erratum, 21 December 2026.** The paragraph above understates the prior work. Routing is not
limited to facts: Component Routing (arXiv 2610.01787) splits an agent's experience into locators,
procedures, state facts and lessons and sends each to the prompt or to the weights. And Dual-Layer
Agentic Memory (arXiv 2608.22215, section 3.4) already gates consolidation on an evaluation: a fact
is removed from the external memory only if the updated model answers its probes correctly without
retrieval. So "the content is facts" is wrong, and gating consolidation on an evaluation is not new
as a mechanism. What is left to test here is the last sentence above: routing when the only
signal is a human reviewer's noisy verdicts on practice nobody wrote down, with a rule that changes
midway. Documentation only: nothing in the design, the code or the analysis changes.

**Arm R.** Memory in every prompt, as arm B. An adapter trained as follows, at each checkpoint k:

1. Answer every reviewed case so far with the checkpoint's memory in the prompt, the case's own
   note left out (150 answers at k = 3, 300 at k = 6).
2. For each line type, on the latest reviewed rounds only (round 3 at k = 3; rounds 5 and 6 at
   k = 6), count how often the base model matched the reviewer and how often the model with memory
   matched the reviewer. Then:
   - fewer than 5 lines: the type stays in memory (no evidence to train on);
   - the base model matched at least 90%: nothing to learn;
   - the model with memory matched at least 90%: memory carries it;
   - otherwise: the mistake persists with the note present, and the type is routed to the weights.
3. Training set: the reviewed cases that hold at least one line type routed to the weights. On
   those types the target is the reviewer's verdict. On every other line the target is the answer
   from step 1, so the adapter is not trained against the memory and never on a verdict the memory
   has since replaced. Every training prompt carries the memory block without the case's own note.
   Same trainer, rank and steps as D-prime. If no type is routed to the weights, no adapter is
   trained and R equals B.
4. Evaluate on the held-out cases with the memory and R's adapter.

The rule reads reviewed stream cases only. It never sees a held-out case, a rule family or which
verdicts were flipped. The two constants (90%, 5 lines) are fixed here and in `mvw/run.py`
(`ROUTE_KEEP`, `ROUTE_MIN_LINES`). Code: `route_table`, `make_routed_examples`, `Run.route`.

**R1, descriptive, with the readings fixed in advance.** Scope-balanced accuracy of R, R minus B and
R minus D-prime, for K1, K2 + K3, K4 and all, in each mode, with the same paired bootstrap. R is
also added to the S5 table for the changed rule. How we will read it, verdict_only mode:

- Routing is supported if R is within 2 points of D-prime on K2 + K3 (interval for R minus D-prime
  inside -2 to +2, or above it) and R is ahead of D-prime on the changed rule's "old bar only"
  lines, where an adapter trained on old and new verdicts together is expected to slip back.
- Routing is not supported if R is more than 2 points behind D-prime on K2 + K3 with the interval
  excluding -2.
- Anything else is reported as undetermined.

R1 is not a second confirmatory test and no claim rests on it alone. A result on one seed and one
model is a pilot reading.

**Known limits.** The rule works per line type, so it cannot send one municipality's exception to
memory and the rest of the same line type to the weights except through the "base model already
right" branch. The step 1 answers come from the same model whose adapter is then trained, so R can
inherit that model's mistakes on lines the memory was judged to carry. Both are stated here so they
are not discovered later as excuses.

**Cost in calls, measured on the mock model, seed 0, both modes:** 9,408 calls (7,299 before this
amendment) and up to 9 trainings (5 before): R adds one adapter per checkpoint per mode when any
type is routed to the weights.

## Changes after the first run

(none yet)

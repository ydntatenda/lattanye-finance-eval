# Deciding experiment: memory vs weights (pre-registration)

Fixed on 14 December 2026, before any model ran. Anything changed after the first real run is
added at the bottom with its date and reason; nothing above that line changes.

## Question

Given the same expert corrections, does training them into an owned model's weights add anything
that a readable memory of those corrections doesn't? And does an owned open model with memory and
weights match a rented frontier model given the same memory?

## Data

- Real statements of financial performance from National Treasury's Municipal Money data (cube
  `incexp_v2`), taken from the November `t3_budget` tasks already in this repo: 900 statements,
  255 municipalities, financial years 2020 to 2024. No new download is needed.
- Institution A: 197 municipalities. Institution B: 58 municipalities (split by a salted hash of
  the municipality code). They never share a municipality.
- A case is 8 lines from one statement. Every arm decides, for each line, escalate or clear.
- Rounds 1 to 6: Institution A, financial years 2020 to 2023, 300 cases each, moving forward in time.
- Rounds 7 and 8 (held out, never reviewed): Institution A, financial year 2024, 600 cases.
- Institution B (held out, never reviewed or trained on): 600 cases, all years.
- Held-out files are checksummed; the checksums are pinned in `mvw/PINNED_CHECKSUMS.json` and checked on every load.
  Only `mvw/evalguard.py` opens them (a test enforces this).

## Rules

Written rules (given to every arm, in `mvw/rules.py`): R1 overspending (expenditure over the adjusted
budget by more than 10% and R1m), R2 under-collection (revenue short by more than 15% and R1m),
R3 unbudgeted spending (no original budget, actual at least R1m and above the adjusted budget).

Hidden practice (applied by each institution's reviewers, written nowhere an arm can see):

| Institution | Rule | What the reviewers do |
|---|---|---|
| A | HA1 | Never escalate debt impairment (3500) or depreciation (3600) overspend |
| A | HA2 | Escalate employee costs (3100) over by more than 3% and R500,000 |
| A | HA3 | Escalate any operational transfer (2200) shortfall of R1m or more, whatever the percentage |
| B | HB1 | Escalate contracted services (3800) over by more than 5% and R500,000 |
| B | HB2 | Clear service-charge (0300 to 0600) shortfalls unless more than 25% short |
| B | HB3 | Escalate councillor pay (3200) overspend of R100,000 or more |

Every label is computed exactly, so no judge model scores anything. An item is a hidden-practice
item when the institution's verdict differs from the written-rule verdict (about 10% of lines,
in about 60% of cases).

## Reviewers

Programmatic, in `mvw/reviewer.py`. Each round the reviewer reviews 50 of the 300 cases, gives
a verdict for every line, and a reason wherever it disagrees with the model. Reasons are written
by hand in `mvw/rules.py`: detailed for most corrections, terse for 30% of hidden-practice ones.
One in ten line verdicts is deliberately wrong, with a plausible wrong reason.

The reviews are of the production model's answers, which are arm A's. So every arm receives
exactly the same corrections.

## Arms

All arms share the best harness: the written rules, a calculator tool's output (variance,
percentage of the adjusted budget, adjustment against the original), the same answer schema
and the same parser.

| Arm | What learns |
|---|---|
| A | Nothing |
| B | Memory only: one markdown note per correction; the owned model distils a rule per line type with at least 3 notes; a rule is kept only if it beats the current memory on earlier reviewed cases, and existing rules and notes are expired when removing them doesn't hurt. Retrieved at inference: rules for the case's line types, else up to 3 nearest notes per line type, 8 at most |
| C | Weights only: each reviewed case plus 4 label-preserving variants (line order, fewer unchanged lines, number format, another municipality's name), a continued LoRA adapter every round with equal-size replay of earlier rounds |
| D | Memory and weights: memory as in B at once; every 2 rounds, a LoRA on the cases since the last release plus replay, then each memory rule is retired if the new weights score as well without it (gain at most 0.5 points) |
| E | Arm B's memory (primary family, Gemma) given to a frontier model with a high reasoning setting, at state 0 (no memory) and state 6 |

LoRA: rank 16, alpha 32, dropout 0.05, all linear layers of the language model, learning rate
1e-4, 2 epochs, batch 16. Every training run starts with an overfit-8 check (loss must halve in
30 steps). Once per family and seed, a shuffled-label control: an adapter trained on random
verdicts at the overall escalation rate must not score more than 3 points above the better of
the base model and an always-clear predictor.

## Models

Chosen on the day of the run by `python -m mvw.pick_models`, recorded in `mvw/models.yaml` with
the date, the price and its source page. Never a model that has a newer release of similar size.

- Gemma: newest instruct model, about 4B to 9B (primary; our planned default base). Modal.
- Qwen: newest instruct model of similar size. Modal.
- Inkling: Inkling 2 Mini (26.4B total, 3.4B active) or newer, on Tinker (free to train and sample
  for accounts with a positive balance, Dec 2026). Priced at Tinker's listed rates for conclusions.
- Reference row only: the November Qwen3.5-4B model, not retrained.
- Frontier, for arm E and as reference points: the current flagship and cheapest tier from
  Anthropic, OpenAI and Google, where a key is available.

## Metrics

For each arm, family and seed: accuracy on rounds 7 and 8 (written-rule and hidden-practice items
separately); accuracy on Institution B, and how often Institution A's practice bleeds into B's
answers; accuracy at the end on lines corrected in rounds 1 to 6 (forgetting); accuracy against
number of corrections; false accusation rate (clear lines escalated) at 80% coverage by
confidence; memory size; p95 latency; cost per 1,000 decisions at real prices.

Clean condition: reviewer noise 0, seed 0, arms B and D, to measure the cost of the wrong verdicts.

## Hypotheses and decision rules

1. H1: D beats B on rounds 7 and 8 by at least 2 points.
2. H2: on hidden-practice items, C and D beat B; on written-rule items, B is within 1 point of D.
3. H3: D lands within 2 points of E at under 5% of E's cost per 1,000 decisions.

Differences are in points with a 95% cluster bootstrap over statements (2,000 draws, seeds pooled).
A hypothesis holds for a family only if its interval excludes zero (and, for H1, the estimate is at
least 2 points). It counts for the bet only if it holds on at least two of the three families.
Every family's result is reported, including where it fails.

Decision table (more than one row can apply):

| Result | What changes |
|---|---|
| H1 holds | Bet holds as written: memory first, weights consolidate |
| D − B interval includes zero | Owned memory and evaluations become the core; weights train only for cost and speed |
| C beats B (interval excludes zero) | Memory stays a short probation lane; train more often |
| E beats D by more than 5 points (interval excludes zero) | Lead on sovereignty and cost; re-test with a larger owned model |
| D matches or beats E | The strongest result for investors and the Base Labs conversation |

Default base: the family with the highest arm-D accuracy; within 1 point, the cheaper one.

## Pilot gates (hour 1, on 50 round-1 cases, before anything else)

- Every owned base model scores at least 70% on written-rule items, or the harness or parser is broken.
- No frontier model scores above 90% on hidden-practice items, or the hidden practice is guessable.

## Predictions (Claude, 14 Dec 2026, before any model ran)

| Arm | Rounds 7 and 8, all items | Hidden-practice items |
|---|---|---|
| A | 85% to 88% | under 15% |
| B | 87% to 91% | 45% to 75% |
| C | 89% to 93% | 60% to 85% |
| D | 90% to 94% | 65% to 85% |
| E (flagship) | 92% to 96% | 70% to 90% |

H1: about even odds. H2: likely on hidden items, unsure on the written-item tolerance. H3: unlikely
on accuracy, near certain on cost. Bleed into Institution B: higher for C and D than for B, because
weights can't be switched off per institution and memory can.

## Deviations from the plan doc, and why

- Reviewers are programmatic, not a frontier model playing a reviewer: exact, reproducible, and
  no API key needed. Real reviewers come in the next study.
- The four training variants per correction are label-preserving surface changes, not
  teacher-model rewrites. A teacher that invents new labelled cases would need the hidden rules,
  which would give the weights arms information the memory arms don't get.
- Arm E uses the primary family's memory (one memory, so the frontier comparison is like for like).
- Frontier models answer with a high reasoning setting, so the rented model is the hardest
  baseline to beat. Arm E runs at states 0 and 6 only: state 6 is what H3 is judged on.
- The owned models answer with thinking off, because their training targets carry no reasoning
  text and the November runs used the same setting. The report says so.
- On Tinker, only if its rate limits make the full curve impossible, the learning curve drops to
  4 points (states 0, 2, 4, 6), recorded below with the date.

## Changes after the first run

Decided on 14 December 2026, after the models and prices were read and before any real model ran.

- 2026-12-14. Qwen is Qwen/Qwen3.5-9B (9.65B), not the 4B. Reason: the 4B is the base our November model was
  built on, so 9B gives a new data point and a stronger owned contender; Gemma E4B (4.5B effective) and Inkling
  (3.4B active) already cover the small end. At 9.65B it sits a little above the "about 4B to 9B" range above.
- 2026-12-14. Frontier models, to hold cost down. H3 and the arm-E decision-table rows are judged on
  claude-fable-5-2 only, at high reasoning, on all 3 seeds. gpt-6.3-astra, gemini-4-carbon, claude-haiku-5-5,
  gpt-6-luna and gemini-3.1-flash-lite run at low reasoning on seed 0 only and are reported as reference points,
  not used for H3. This narrows "frontier models answer with a high reasoning setting" above to the one model H3
  is judged on. If the Anthropic credits cannot cover claude-fable-5-2 at high for 3 seeds, the fallback is medium
  reasoning, not fewer seeds. Seed lists per model are in mvw/models.yaml; mvw/analyze.py holds the H3 model.
- 2026-12-14. Inkling runs on Tinker's free variant (thinkingmachines/Inkling-2-Mini:peft:65536:free, 64K
  context, rate-limited), because the plain model name is billed. Conclusions price it at the plain model's listed
  rates. Its chat template has no thinking switch: it runs at reasoning effort "none", and the model card says
  that does not fully disable reasoning. So Inkling does not answer with thinking fully off, unlike Gemma and
  Qwen; the report says so.
- 2026-12-14. Inkling's output limit is 4,096 tokens per reply; Gemma and Qwen keep 1,200. Reason: in a 12-case
  probe at reasoning effort "none", Inkling spent about 900 of its 1,200 tokens thinking and 2 of 12 answers were
  cut off mid-JSON, which would have been scored as wrong for a harness reason. Thinking tokens are counted and
  priced as output, so this raises Inkling's cost per 1,000 decisions; the report shows it.
- 2026-12-14. Tooling, no change to the design: the Modal image pins vllm 0.35.0 (unpinned, pip installed
  vllm 0.19.1, which cannot load Gemma 4), and Inkling prompts are rendered with Thinking Machines' tml-renderers
  package, because Tinker offers no Hugging Face tokenizer for Inkling.
- 2026-12-14. Pilot (50 round-1 cases): both pre-registered gates passed. Written-rule accuracy: Gemma 87.9%,
  Qwen 89.3%, Inkling 100%. No frontier model scored above 0% on hidden-practice items.
- 2026-12-14. gpt-6.3-astra is not run for now: a cost decision (about $36 of pay-as-you-go spend for one
  reference row, from the pilot's measured $0.0184 a call). It may be run later as a reference. gpt-6-luna stays.
- 2026-12-14. The two Gemini models are not run for now: every pilot call returned HTTP 402 (no billing on the
  AI Studio account). They will be run later through Vertex AI on Google Cloud credits, as reference rows.
  Neither change touches H3, which is judged on claude-fable-5-2 only.
- 2026-12-14. GPU: both Modal families stay on the A100-80GB. Gemma was timed on an L40S as a cost saving and it
  was not adopted: 512 replies took 81 s against 44 s (46 s against 20 s with an adapter) and a 128-example
  training took 410 s against 285 s, so the lower hourly price bought nothing. Timings are in mvw/timings/.
  The code can still place a family on an L40S (owned.<family>.gpu in models.yaml).
- 2026-12-14. Staged run, fixed before any results exist (only the pilot and timing runs have been made; no arm
  has been run on any model). Stage 1 runs Gemma and Inkling. A hypothesis counts if it holds on both. If they
  disagree on any hypothesis, stage 2 runs Qwen with the identical design, and the original rule applies: it
  counts if it holds on at least two of the three families. Qwen is run only to break a disagreement, and this
  rule was fixed before stage 1's results. Reason: cost. The Modal spend is held to the free monthly credits,
  which do not cover two Modal families.
- 2026-12-14. Warm trainer (Trainer in mvw/modal_app.py) built as a cost saving and NOT switched on: runs still
  use the cold trainer (owned.<family>.trainer is unset). Test on Gemma, in one container: train X, train an
  unrelated Y from X's adapter, train X again. The base-model digest was unchanged after every training, no
  adapter weights were left behind, and the second X started from exactly the same losses as the first (overfit
  check 0.4717 both times, first step 0.3517 both times). Its later losses drifted (last step 0.054 against
  0.066), which may be ordinary GPU run-to-run variation; a cold-against-cold control has not been run to
  settle that, so the test is recorded as not yet passed. Measured: the overfit check takes about 132 s per
  training. Micro-batch 16 without gradient checkpointing ran out of memory on the 80 GB card.
- 2026-12-14. Gemini: AI Studio billing was upgraded and 5 test calls per model succeeded. The two Gemini
  reference jobs stay on hold until the charge is confirmed against Google credits.
- 2026-12-14. Warm trainer rejected; all runs use cold starts. Cold-against-cold control on Gemma (the same job
  trained twice in fresh containers): the two cold adapters differ by 1.2% (relative L2). The warm trainer's
  repeat of the same job after an unrelated one differed from its first run by 2.1%, and by 2.0 to 2.1% from
  both cold runs, while its first run sat 1.5 to 1.6% from them. The drift is larger than the cold-to-cold
  difference, so the rule set beforehand (use warm only if within it) says cold.
- 2026-12-14. Stage 1 launched: Gemma (3 seeds, clean condition, all arms), Inkling, and the frontier jobs
  (claude-fable-5-2 high on 3 seeds; claude-haiku-5-5 and gpt-6-luna on seed 0). Inkling's orchestrator and the
  frontier jobs run on small CPU allocations (0.125 and 0.25 cores); this changes cost only. Modal spend limit
  for the month: stop new work at $55.
- 2026-12-14, 22:10 UTC, during stage 1. Gemma's Generator capped at 3 containers (was 12) with a 90 s idle
  window (was 180 s), set live on the running app. Reason: cost. Each concurrent call was getting its own A100,
  so about 8 GPUs were running, mostly idle between calls, and spend ran at about $22 an hour against a $35
  estimate for the whole of Gemma. With the cap, calls queue on busy GPUs. This changes speed and cost only:
  every call still goes to the same model with the same settings.
- 2026-12-14, stage 1 halted at about 23:30 UTC with $43.28 of Modal spend. What happened, in order:
  (1) gemma seed 1 failed at 22:35 on the pre-registered overfit check of its round-3 arm C training (loss 0.546
  at the start, 0.547 at the end); cause not found; not relaunched. (2) Modal restarted the orchestrator
  containers of gemma seed 0 (22:02), gemma seed 2 (22:51) and inkling seed 2 (22:34); a run has no resume, so
  each began again from round 0. (3) At about 23:30 Modal stopped every container in the workspace ("Input rate
  limit (0/s) exceeded"). The pending gemma seed 0 and seed 2 runs and the three frontier jobs were then
  cancelled by hand so they could not restart from scratch unattended. Complete: gemma clean condition (seed 0,
  noise 0). Incomplete and to be rerun in full: gemma seeds 0, 1, 2; all frontier jobs. Inkling's four runs
  were left queued. No result from an incomplete run is used.
- 2026-12-14. Version 1 stops here. The design was replaced before any version 1 result was used: see mvw/PLAN_V2.md (version 2.1 pre-registration). Version 1's code is at git tag mvw-v1.

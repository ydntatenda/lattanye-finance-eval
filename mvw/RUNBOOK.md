# Runbook: memory vs weights, version 2.1

The design and the pre-registered analysis are in `mvw/PLAN_V2.md`. Everything is built and tested
on CPU. Nothing has been run on a real model yet.

The order of work is fixed, because version 1 lost money by launching eleven jobs before one had
finished: **stage 0 first, alone, end to end. Nothing on paid GPUs until it has finished.**

## What stage 0 needs

| Account | Why | Cost |
|---|---|---|
| Tinker, with a small positive balance (`TINKER_API_KEY` in the environment) | Inkling 2 Mini: sampling and up to 9 LoRA trainings (5 for the 2 x 2, up to 4 for the routed arm R) | Free tier within its rate limits (Dec 2026) |

No Modal, no Hugging Face token and no frontier key for stage 0. Run it from a laptop or any machine
that stays on. If the machine sleeps or the process dies, nothing is lost: start the same command again.

## Stage 0, step by step

```bash
git checkout mvw-v2
pip install -r mvw/requirements.txt
python -m mvw.data --seeds 0,1,2        # rebuilds mvw_data/ from the repo's November data
pytest tests/test_mvw.py -q             # 20 offline tests; they fail if the data differ from the pinned checksums
python -m mvw.dryrun                    # the whole experiment on the mock model, about 2 minutes

# 1. look before spending anything: the first 300 calls only
python -m mvw.serial --backend tinker --family inkling --seed 0 --modes stated,verdict_only --stop-after production
#    It prints a line with "event": "projection" after the first 50 calls: calls per hour and the hours one mode
#    should take at that rate (also in mvw_results/inkling/seed0/stated/projection.json), then the written-rule
#    gate. Report both numbers before going on. If the gate fails, stop: the harness or the parser is broken.

# 2. the run itself: the same command without --stop-after. It continues from what step 1 left on disk.
python -m mvw.serial --backend tinker --family inkling --seed 0 --modes stated,verdict_only

# 3. when both modes print "done"
python -m mvw.analyze --results mvw_results     # writes mvw_results/report/REPORT.md
```

About 9,400 calls for both modes together on the mock model (5,188 prompts a mode; the second mode
finds arm A, the oracle and the control in the cache) and up to 9 trainings: two checkpoints in
each mode, the shuffled-label control once, and up to one adapter per checkpoint per mode for the
routed arm R (PLAN_V2 amendment 1). Arm R runs last in each mode; `MVW_NO_ROUTED=1` in the
environment skips it. Modes run one after another and one adapter trains at a time. Tinker
limits concurrent training clients; `--parallel 2` and `--max-train-clients` exist, leave them alone
on the free tier.

## What resume means here

- Every model reply is written to `mvw_results/<family>/seed<N>/cache/responses.jsonl` as each batch
  of 64 returns. A crash costs at most the batch in flight.
- An adapter's name carries a digest of its training data. If it exists, it is not trained again.
- Each finished step leaves `mvw_results/<family>/seed<N>/<mode>/steps/<step>.json`.
- So the same command, run again, replays what is on disk and calls the model only for the rest. A
  finished mode has a `DONE` file and is skipped. To redo a mode from nothing, delete its folder and
  the cache folder; do not do that to "fix" a result.

## After stage 0 (each only when the one before has finished)

```bash
# frontier arms on seed 0, Anthropic credits (ANTHROPIC_API_KEY): about 924 calls a mode each
python -m mvw.frontier --key anthropic_flagship --family inkling --seed 0 --modes stated,verdict_only
python -m mvw.frontier --key anthropic_cheapest --family inkling --seed 0 --modes stated,verdict_only

# seeds 1 and 2, only if P1 came out undetermined
python -m mvw.serial --backend tinker --family inkling --seeds 1,2 --modes stated,verdict_only

# Gemma, when a free GPU route exists. This is the first step that can cost money: estimate it first and ask.
modal deploy mvw/modal_app.py        # Generator and train_lora only; the version 1 orchestration functions refuse to run
python -m mvw.serial --backend modal --family gemma --seed 0 --modes stated,verdict_only
```

## The asking experiment (experiment 2), after stage 0

Design and pre-registered analysis: `mvw/PLAN_ASK.md`. Same model, same memory code, no adapter:
only the choice of which case the expert reviews differs (PASSIVE, RANDOM, UNCERTAIN, INFOGAIN).
It needs the Tinker key and nothing else, trains nothing, and shares stage 0's response cache, so
arm A's 709 answers are not fetched again. **Run it only after stage 0 has finished end to end.**

```bash
git checkout mvw-ask
pytest tests/test_ask.py -q                     # 12 offline tests
python -m mvw.ask --backend mock --seed 0       # the whole experiment on the mock model into mvw_dry/, under a minute

# 1. look first: the call projection, then arm A's answers only (already in the cache after stage 0)
python -m mvw.ask --backend tinker --family inkling --seed 0 --stop-after production
#    It prints "calls_before_running" (calls per policy and mode) before any call, then "projection"
#    (calls per hour, projected hours) and the written-rule gate.

# 2. the run: verdict_only (all four policies), then stated (PASSIVE and INFOGAIN). It resumes like stage 0.
python -m mvw.ask --backend tinker --family inkling --seed 0
#    When both modes are done it writes mvw_results/inkling/seed0/ask/ASK_REPORT.md and prints it.

python -m mvw.ask --backend tinker --family inkling --seed 0 --report-only     # the report again, from the rows on disk
python -m mvw.ask_ideal --seeds 0-199           # optional, no model: the template learner's ceiling, about 6 minutes on 2 cores
```

Calls, both modes on seed 0: 5,787 exact for arm A, selection and evaluation, plus memory building,
which was 3,019 on the mock (8,806 in all) and is at most 13,548. Per policy and mode: the table in
`mvw/PLAN_ASK.md`. Rate limits and network errors: start the command again, or pass `--retries 5`.

What to read: `ASK_REPORT.md` (the headline with its reading, budget to target for every policy,
accuracy by budget and rule family, errors while learning, calls); per mode, `selection.json` (the
order every policy chose in, reviewed cases and lines), `ask_rows.csv.gz`, `ask_cost.json`,
`events.jsonl` and `memory/<policy>-<budget>/rules.md` and `notes.md`. The asking files are named
`ask_*` so `python -m mvw.analyze` does not pick them up. A results folder refuses steps from another
model: the mock writes to `mvw_dry/` for that reason. If the plan had to change, add a dated line
under "Changes after the first run" in `mvw/PLAN_ASK.md`.

## What to read when it finishes

- `mvw_results/report/REPORT.md`: P1 with its verdict, scope-balanced accuracy by kind, mode and arm
  with intervals, S1 to S5, the reference lines (arm A, the trees, the oracle memory, the metric
  check), checks C1 to C3, calls, cost and the thinking-token check
- `accuracy_by_exposure_<family>.png`, `analysis.json`
- Per mode: `events.jsonl` (every step, the gate, the control, memory block sizes), `cost.json`
  (prompts, calls and cost by step; trainings), `memory/checkpoint_6/rules.md` and `notes.md` (exactly
  what the model was told), `reviews.jsonl` (every verdict, including which were deliberately wrong),
  `exposures.json` (how often each rule had been seen at each checkpoint)

## If something fails

- A failed overfit-8 check, shuffled-label control or written-rule gate stops the run with the reason
  in its log, and `--retries` never retries those. Don't loosen the check; find the bug.
- `data differs from the checksums pinned in git`: someone changed the data or the builder. Rebuild
  from a clean checkout. The pinned checksums may only change before any model has run.
- Rate limits and network errors: start the command again, or pass `--retries 5` and let it resume itself.
- Check C2 puts 40,000 tokens of review history (counted as characters / 4) into each of 200 prompts.
  If Tinker rejects those prompts as too long for Inkling's 64K context, that step fails and everything
  before it is kept: record it under "Changes after the first run" in `mvw/PLAN_V2.md` before changing
  the size (`history_tokens` in `mvw/run.py`).

## Not yet run against the real services

Three small pieces of backend code were added for version 2.1 and have only run on the mock:
`TinkerBackend.has_adapter` (looks in the run folder's `tinker/adapters.json`), `ModalBackend.has_adapter`
(lists the `mvw-adapters` volume) and the prompt-cache prefix on the Anthropic call in `APIBackend`.
Stage 0 exercises the first; watch the first training step for it.

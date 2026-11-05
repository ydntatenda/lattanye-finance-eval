# v3 plan (fixed 2026-11-04, before any v3 model ran)

## Why there is a v3

v2 (results in `v2/results/REPORT.md`), on a fresh held-out suite of 300:

| | Adapted Qwen v2 | GPT-5.5 zero-shot |
|---|---|---|
| Overall score | 98.9% | 99.8% |
| Serious errors per 1,000 answered | 113.3 | 3.3 |
| t1_uifw | 100%, 0 serious | 100%, 0 serious |
| t3_budget | 99.8%, 2 serious | 100%, 0 serious |
| t4_payroll | 96.8%, 32 serious | 99.5%, 1 serious |

v2 met the score half of its success rule and missed the serious-error half. Error analysis
of the adapted model's payroll replies: 35 missed and 37 wrongly flagged PERSAL numbers in the
duplicate ID and duplicate account checks (termination checks were nearly fixed: 4 missed).
Its work field listed only the duplicate groups it noticed, so on payrolls with five to seven
duplicate pairs among 200 rows it missed some. Serious errors rose with payroll size, and 148
training examples (mostly the largest payrolls) were left out for length.

Because v2's held-out results informed these changes, v3 is evaluated on a fresh held-out suite.

## What changes

1. Payroll work lists every paid ID number and every paid account number, digits only, in
   sorted order, before the duplicate checks, so repeats sit next to each other and every row
   is covered. Written by code, as before. The prompt asks every model, including GPT-5.5, for
   the same lists.
2. 2,000 payroll training examples (v2: 1,200), with 60 to 220 employees (v2: 60 to 150).
   Held-out payrolls keep 100 to 220 employees, set_b departments, and formats never seen in
   training (dotted IDs and accounts, dates like "31 March 2024").
3. Training length limit 32,768 tokens (v2: 16,384), so long payrolls stay in training.
4. 3 epochs (v2: 2).
5. Qwen's output limit 16,000 tokens (v2: 8,192), the same as GPT-5.5's; vLLM context 49,152
   tokens (v2: 32,768), so the sorted lists fit.
6. Fresh draw: seed 20261106 and split salt `lfe-split-v3`.

## What does not change

- Task types t1_uifw, t3_budget, t4_payroll; held-out 100 each, 300 total; t1 and t3 training
  targets 1,200 and 800; 10% of training entities as the dev set.
- Graders and SERIOUS_ERRORS.md. Learning rate, LoRA rank, alpha, dropout, targets, batch 16.
- Qwen thinking off; GPT-5.5 reasoning medium; temperature 0; API errors retried, never scored.
- The 6-hour training limit, every gate in run_all.sh, the $250 OpenAI cap (per version; the
  spend file is kept with each version's results).
- Every number in the report comes from the results CSVs, including where Qwen loses.

## Success rule (unchanged from v2)

"Matches GPT-5.5" only if the adapted model's overall score is within 1 point of GPT-5.5
zero-shot and its serious errors per 1,000 answered tasks are within 10 of GPT-5.5's.
Otherwise the report states the gap, and the next version is planned the same way.

## Change during the run (2026-11-05)

The smoke run estimated 6.92 hours of training (33.3 s per step, 680 steps), above the 6-hour
limit, so the run stopped before full training, as designed. The limit was raised to 8 hours.
It is a cost guard, not a setting that affects results: no data, hyperparameter, grader or
serious-error definition changed. Base Qwen had already been evaluated; GPT-5.5 had not finished.

# v2 plan (fixed 2026-11-04, before any v2 model ran)

## Why there is a v2

v1 (results in `v1/results/REPORT.md`): the LoRA-adapted Qwen3.5-4B scored 92.1% on 300
held-out tasks against 38.9% for base Qwen and 100% for GPT-5.5 zero-shot, with 423 serious
errors per 1,000 tasks against GPT-5.5's 0.

Error analysis of v1's adapted model:
- t3_budget: 96 of its 99 wrong or missed flags were items close to a rule's cut-off
  (5 to 15% of the adjusted budget, or a difference of R0.5m to R2m). It answers without
  calculating.
- t4_payroll: misses concentrated on paid_after_termination (85 of 157, a date comparison),
  duplicate ID numbers (68 of 300) and duplicate accounts (46 of 302). Held-out payrolls used
  ID, account and date formats never seen in training.

Because v1's held-out results informed these changes, v2 is evaluated on a fresh held-out
suite. v1's results stand as v1.

## What changes

1. Worked answers. Every training answer starts with a `work` field written by code from the
   same rules as the labels, never by a frontier model:
   - t1_uifw: the row or rows used, their amounts, and any subtraction.
   - t3_budget: one line per row: audited actual minus adjusted budget, that difference as a
     percentage of the absolute adjusted budget, and the verdict.
   - t4_payroll: PERSAL numbers paid but not on the HR register; ID numbers (digits only) paid
     to more than one PERSAL number; accounts (digits only) paid for more than one ID number;
     every HR termination with its date in ISO form, whether it is before the pay period, and
     whether that person was paid.
   Every model, including GPT-5.5, gets the same prompt asking for this field. Graders ignore it.
2. Payroll format variety in training: IDs and accounts plain, spaced or dashed; dates ISO,
   dd/mm/yyyy or yyyy/mm/dd; shuffled columns. Held-out payrolls use dotted IDs and accounts
   and dates like "31 March 2024", none of which appear in training.
3. Fresh draw: seed 20261105 (v1: 1234) and split salt `lfe-split-v2` (v1: `lfe-split`), so
   the held-out municipalities, municipal-years and payrolls are new.
4. Dev set: 10% of training entities (never held-out ones) form `datasets/dev.jsonl`, used for
   the validation loss. The held-out suite is used once, for the final evaluation.
5. API errors (rate limits, server errors) are retried and are never scored. In v1, 11 GPT-5.5
   3-shot payroll replies were rate-limit errors scored as invalid JSON
   (`v1/results/CORRECTION.md`).

## What does not change

- Task types: t1_uifw, t3_budget, t4_payroll. t2_audit is not built (its report links were
  dead in v1). Held-out: 100 per type, 300 total. Training targets: 1,200 / 800 / 1,200,
  minus the dev share.
- Graders and SERIOUS_ERRORS.md.
- Hyperparameters: LoRA r 16, alpha 32, dropout 0.05, learning rate 1e-4, 2 epochs, batch 16,
  max length 16,384, same LoRA targets. Qwen thinking off; GPT-5.5 reasoning medium.
- The 6-hour training limit, the $250 OpenAI cap (v1 spent $58.96), every gate in run_all.sh.
- Every number in the report comes from the results CSVs, including where Qwen loses.

## What would count as success

Stated now so it cannot move: the v2 claim is only "matches GPT-5.5" if the adapted model's
overall score is within 1 point of GPT-5.5 zero-shot and its serious errors per 1,000 answered
tasks are within 10 of GPT-5.5's. Otherwise the report states the gap.

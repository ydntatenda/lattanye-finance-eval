Paste this into Claude Code, opened in the lattanye-finance-eval repo.

---

Run stage 0 of the memory-vs-weights experiment, version 2.1, on the `mvw-v2` branch. Everything is
built and tested on CPU; your job is to run one model, one seed, both reviewer modes, end to end,
carefully. Version 1 lost money by fanning out before one run had finished. Do not repeat that.

Read `mvw/PLAN_V2.md` (pre-registered: change nothing above "Changes after the first run") and
`mvw/RUNBOOK.md`, then do this in order:

1. `python -m mvw.data --seeds 0,1,2`, `pytest tests/test_mvw.py -q`, `python -m mvw.dryrun`. All must pass. If the tests say the data differ from the pinned checksums, stop and tell me.
2. Ask me for the Tinker key and export it as `TINKER_API_KEY` in this shell only. Never write a key into a file or the repo. Do not ask for Modal, Hugging Face or frontier keys: stage 0 does not use them.
3. `python -m mvw.serial --backend tinker --family inkling --seed 0 --modes stated,verdict_only --stop-after production`. Read the projection line (calls per hour on the first 50 calls, projected hours for a mode) and the written-rule gate, and report both to me before going on. If the gate fails, stop.
4. The same command without `--stop-after`. It resumes from what is on disk. Leave it running; check `mvw_results/inkling/seed0/*/events.jsonl` every 30 minutes. If it stops on a rate limit or a network error, start the same command again. If it stops on the overfit-8 check or the shuffled-label control, do not retry: read the log, find the cause, and tell me.
5. When both modes are done: `python -m mvw.analyze --results mvw_results`. Read `mvw_results/report/REPORT.md` and tell me, in plain words: the P1 verdict with its estimate and interval; where arms B, C and D-prime sit against the three reference lines (arm A, the trees, the oracle memory); the thinking-token check (if the adapter arms stopped thinking, say so beside every B against C number); and anything that failed or was skipped.
6. If anything in the plan had to change, add a dated line with the reason under "Changes after the first run" in `mvw/PLAN_V2.md`.
7. Commit the report, `analysis.json`, the chart and the per-mode logs (not the cache, not adapters) to the branch, including negative results. Do not push unless I ask.

Stop there. Do not start the frontier arms, more seeds or anything on Modal: each is a separate decision after stage 0 has finished, and anything on paid GPUs needs a cost estimate and my yes first.

---

Second stage. Paste this only after stage 0 above has finished and its report is committed.

Run the asking experiment (experiment 2) on the `mvw-ask` branch: same model, same memory code, no
training. It asks whether choosing which case the expert reviews cuts the reviewed cases needed to
reach a fixed accuracy. Read `mvw/PLAN_ASK.md` (pre-registered: change nothing above "Changes after
the first run") and the asking section of `mvw/RUNBOOK.md`, then do this in order:

1. `pytest tests/test_ask.py -q` and `python -m mvw.ask --backend mock --seed 0`. Both must pass. The mock's numbers mean nothing.
2. Use the same `TINKER_API_KEY` in this shell only. Never write a key into a file or the repo.
3. `python -m mvw.ask --backend tinker --family inkling --seed 0 --stop-after production`. Report the `calls_before_running` projection, the calls per hour and the written-rule gate to me before going on. If the gate fails, stop.
4. `python -m mvw.ask --backend tinker --family inkling --seed 0`. It resumes from what is on disk and shares stage 0's cache. Check `mvw_results/inkling/seed0/ask/*/events.jsonl` every 30 minutes. If it stops on a rate limit or a network error, start the same command again.
5. When both modes are done, read `mvw_results/inkling/seed0/ask/ASK_REPORT.md` and tell me, in plain words: the headline ratio with its interval and its reading (supported, not supported or undetermined); PASSIVE against RANDOM beside it, because review-order luck is large and the interval does not include it; the curves by rule family; errors while learning; and anything that failed or was skipped. One seed and one model is a pilot reading: say so.
6. If anything in the plan had to change, add a dated line with the reason under "Changes after the first run" in `mvw/PLAN_ASK.md`.
7. Commit the report, `ask_analysis.json`, and each mode's `selection.json`, `ask_cost.json` and `events.jsonl` (not the cache), including negative results. Do not push unless I ask.

Stop there. More seeds, a second model family, the frontier learner and the real-reviewer test are each a separate decision.

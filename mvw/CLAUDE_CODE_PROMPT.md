Paste this into Claude Code, opened in the lattanye-finance-eval repo.

---

Run the deciding experiment on the `memory-vs-weights` branch. Everything is already built and
tested on CPU; your job is to run it on real models, carefully, and stop before spending money.

Read `mvw/PLAN.md` (pre-registered, don't change anything above "Changes after the first run")
and `mvw/RUNBOOK.md`, then do the runbook steps in order:

1. `python -m mvw.data` and `pytest tests/test_mvw.py -q`. Both must pass. Then `python -m mvw.dryrun` to see the pipeline end to end on the mock model.
2. `python -m mvw.pick_models`. Pick the newest Gemma and the newest Qwen instruct models of about 4B to 9B, and Inkling 2 Mini (or anything newer of similar size), never one with a newer release of similar size. Fill `mvw/models.yaml`: model IDs, today's Modal H100 price, Tinker's listed Inkling prices, and the current flagship and cheapest model from Anthropic, OpenAI and Google with today's prices. Open each pricing page and record its URL and today's date next to every price. Check Inkling's licence on its model card and how its chat template turns thinking off. Show me the filled file before going on.
3. Ask me for the keys and create the Modal secret `mvw-keys` yourself with `modal secret create`. Never write a key into a file or the repo.
4. `modal deploy mvw/modal_app.py`, then `modal run mvw/modal_app.py::smoke`. If a model fails to load, train or parse, fix the cause if it's in our code; if the model itself won't work with vLLM or PEFT, take the next-newest model of similar size and record why in `models.yaml`.
5. `python -m mvw.launch --pilot-only`. If a pre-registered gate fails, stop and tell me which and why.
6. From the smoke timings, estimate the full Modal spend and the arm E API spend. The settings are chosen for accuracy, not cost: don't reduce seeds, learning-curve points, GPUs or reasoning settings to save money. Tell me the estimate and wait for my approval before launching anything that costs more than the free credits.
7. `python -m mvw.launch`. It runs detached on Modal. Check on it with `modal app logs mvw` every 20 minutes; if a run fails, read its `events.jsonl`, fix the cause, add a dated line under "Changes after the first run" in `mvw/PLAN.md`, and relaunch only that run.
8. When everything is done: `modal volume get mvw-results / mvw_results`, `python -m mvw.analyze --results mvw_results`, then read `mvw_results/report/REPORT.md` and tell me which row of the decision table we landed in and what it means for the bet, in plain words. Commit the report, the summary files, the learning curves and the per-run logs (not the adapters) to the branch, including negative results.

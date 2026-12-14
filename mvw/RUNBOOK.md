# Runbook: memory vs weights

Everything is built and tested on CPU (`python -m mvw.dryrun` runs the whole experiment on a
mock model in about a minute). The GPU part needs your accounts, so it starts from your machine.
After step 6 it runs on Modal, detached, and your laptop can sleep.

## What you need

| Account | Why | Cost |
|---|---|---|
| Modal (`pip install modal && modal setup`) | Gemma and Qwen: training and generation on H100s | $30 free credit; see the estimate below |
| Tinker, with a small positive balance | Inkling 2 Mini training and sampling | Free within rate limits (Dec 2026) |
| Hugging Face token, with the Gemma licence accepted on the model page | Downloading Gemma and Qwen | Free |
| Anthropic key (Claude for Startups credits) | Arm E, and the frontier pilot gate | Credits |
| OpenAI and Google keys (optional) | More arm E baselines | Pay as you go; skipped if absent |

## Steps

```bash
git checkout memory-vs-weights
pip install -r mvw/requirements.txt
python -m mvw.data                      # rebuilds mvw_data/ from the repo's November data; checksums must match the pinned ones
pytest tests/test_mvw.py -q             # 10 offline tests

# 1. pick today's models (never one with a newer release of similar size)
HF_TOKEN=... ANTHROPIC_API_KEY=... python -m mvw.pick_models
#    then fill every FILL in mvw/models.yaml: model IDs, today's prices and the pages they came from,
#    and check Inkling's exact Tinker name, licence, and how its chat template turns thinking off
#    (set owned.<family>.chat_template_kwargs if it isn't enable_thinking: false)

# 2. keys go into one Modal secret, never into files
modal secret create mvw-keys HF_TOKEN=... TINKER_API_KEY=... ANTHROPIC_API_KEY=... [OPENAI_API_KEY=... GEMINI_API_KEY=...]

# 3. deploy, then a 10-minute smoke test of every owned model
modal deploy mvw/modal_app.py
modal run mvw/modal_app.py::smoke

# 4. hour 1: the headroom pilot (pre-registered gates in mvw/PLAN.md)
python -m mvw.launch --pilot-only

# 5. estimate the Modal and API spend from the smoke timings (see below) and approve it before going on

# 6. everything else, detached: 3 families x 3 seeds, the clean condition, arm E
python -m mvw.launch

# 7. when the runs finish (check with: modal app logs mvw)
modal volume get mvw-results / mvw_results
python -m mvw.analyze --results mvw_results     # writes mvw_results/report/REPORT.md
```

## Time and cost (estimates, to be replaced by real numbers from the smoke test)

Settings are chosen for accuracy, not cost: H100s, three seeds for every family, the full learning
curve for every arm, and frontier models with a high reasoning setting.

- Each run (one family, one seed) is about 41,000 short generations and 10 small LoRA trainings
  (250 to 1,000 examples each). Rounds run one after another; arms B, C and D run in parallel
  within a round. About 1.5 to 2 hours of wall time per run, all runs in parallel.
- Modal: roughly 12 to 15 H100-hours for Gemma and Qwen (6 runs plus 2 clean-condition runs). At
  Modal's listed H100 price that is likely $40 to $60, over the free $30. The launcher does not
  cut anything to fit; step 5 gives you the estimate and you approve it or not.
- Tinker: free within rate limits.
- Arm E: about 4,800 calls per seed per frontier model (7 learning-curve points plus Institution B),
  with reasoning on, so most of the API spend is the flagship models. Estimated in step 5 too.

## What to read when it finishes

- `mvw_results/report/REPORT.md`: hypotheses by family with intervals, which decision-table rows
  apply, every arm's final numbers, the default-base choice
- `learning_curves.png`, `disagreements.csv`, `summary.csv`, `hypotheses.json`
- Per run: `events.jsonl` (every step), `train_log.jsonl` (every training run, its overfit check and
  the shuffled control), `memory_B/round_N/rules.md` and `notes.md` (exactly what the model was
  told each round), `reviews.jsonl` (every correction, including which were deliberately wrong)

## If something fails

- A failed overfit-8 check or shuffled-label control stops that run with the reason in its log. Don't
  loosen the check; find the bug.
- `held-out data differs from the checksums pinned in git`: someone changed the data or the
  builder. Rebuild from a clean checkout.
- A model that won't load in vLLM or train with PEFT: the smoke test catches it. Pick the next-newest
  model of similar size and say why in `models.yaml`.

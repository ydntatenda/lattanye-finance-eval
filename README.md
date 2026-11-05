# lattanye-finance-eval

Post-trains Qwen3.5-4B with a LoRA adapter on four South African public-finance task types,
then compares base Qwen3.5-4B, the adapted model and GPT-5.5 (zero-shot and 3-shot) on a
held-out suite. Every number in the report comes from `results/results.csv`.

**Current version: v3** (see `PLAN_V3.md`, fixed before any v3 model ran). v2 is in `v2/`. v1's results,
data and logs are in `v1/`, with one correction in `v1/results/CORRECTION.md`.

This is a new experiment on public data. It is not a reproduction of Lattanye's May 2026
research, which used different data and methods.

## Run it

On a RunPod 80GB GPU pod (H100 or A100) (PyTorch template) with a network volume of 100 GB or more,
mounted at /workspace. Clone onto the volume so downloads, checkpoints and any merged weights
survive a restart; setup.sh and run_all.sh keep the Hugging Face cache in the repo folder.

```bash
cd /workspace
git clone https://github.com/ydntatenda/lattanye-finance-eval.git && cd lattanye-finance-eval
export OPENAI_API_KEY=...   HF_TOKEN=...
bash setup.sh               # installs, runs the offline tests, checks keys, GPU, disk, model and remote
bash run_all.sh             # runs everything; add --pause to stop after each phase
```

If the OpenAI key is not ready, the GPU work does not have to wait:

```bash
export LFE_SKIP_FRONTIER=1
bash setup.sh && bash run_all.sh   # everything except GPT-5.5; the pod can stop when it ends
# later, on the pod or any machine with this repo and requirements.txt installed:
export OPENAI_API_KEY=...          # an OpenAI key (verify rejects an Anthropic sk-ant- key)
bash run_frontier.sh               # GPT-5.5 zero-shot and 3-shot on the same held-out suite, then the report
```

Decided before any model runs (in config.yaml): GPT-5.5 spend is capped at $250, and if the
audit task has fewer than 80 held-out reports it is dropped and the results cover three task types.

`run_all.sh` resumes from the last finished step if it stops. A step that fails is retried once;
a second failure, or any failed check, stops the run with the reason in `logs/`.

## What it does

| Phase | Steps | Automatic checks |
|---|---|---|
| 0 | `lfe.verify` | config filled, keys work, GPU present, installed transformers and vLLM support qwen3_5, GPT-5.5 available, git remote set |
| 1 | `lfe.check_sources`, `lfe.build_datasets`, `lfe.leakage` | every source usable; at least 300 held-out and 2,000 to 5,000 training tasks; no entity in both splits; no near-duplicate inputs |
| 2 | `lfe.run_eval` for base, GPT-5.5 zero-shot, GPT-5.5 3-shot | every prompt fits the context; OpenAI spend stays under the cap |
| 3 | `lfe.train_lora --forward-check`, `--smoke`, the `serve_smoke` probe, then `lfe.train_lora` | text-only loss works on 2 examples; LoRA wraps only text attention and FFN projections; 10-step smoke run; vLLM serves the smoke adapter in language-model-only mode on 5 tasks; adapter pushed to the private Hugging Face repo and confirmed |
| 4 | `lfe.run_eval --model adapted`, `lfe.report` | report refuses mock rows |

## Qwen3.5-4B specifics

Qwen3.5-4B is multimodal: a language model with a vision encoder, whose text layers repeat
three Gated DeltaNet layers then one gated full-attention layer. So:

- `setup.sh` installs vLLM nightly and the newest transformers, as the model card says, falls back
  to transformers main if the release cannot read `qwen3_5`, and pins what it installed in
  `requirements.lock.txt`.
- LoRA targets only the text model's full-attention q/k/v/o and FFN gate/up/down projections.
  Vision modules, DeltaNet projections and the MTP head are excluded. The full module list is
  written to `results/model_modules.txt`, and the adapted list to `adapter/PROVENANCE.json`.
- The model is loaded the way the card does (`AutoModelForMultimodalLM`), and a text-only
  forward pass with loss is checked on 2 examples before any training.
- vLLM runs in language-model-only mode so the vision encoder is skipped.

## What to read when it finishes

- `review/sources_report.md`: what each source returned and its terms
- `review/examples.md`, `review/split_counts.json`: five examples per task type and the split counts
- `SERIOUS_ERRORS.md`: the serious-error definitions (fixed before any model runs)
- `results/REPORT.md`, `results/summary.csv`, `results/cost_vs_score.png`
- `results/leakage.json`

## Rules the code enforces

- Labels come from source data or the payroll generator only. No frontier model writes labels or training answers.
- The split is by entity: held-out municipalities, buyers and payroll generator settings never appear in training.
- Every task type, model and run setting is reported, including where the adapted model loses.
- Keys come from environment variables and are never written to the repo.

## Test without a GPU

```bash
pip install pyyaml numpy matplotlib requests pypdf pytest
python -m pytest -q tests   # includes an end-to-end dry run with mock models
```

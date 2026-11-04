# lattanye-finance-eval

Post-trains Qwen3.5-4B with a LoRA adapter on four South African public-finance task types,
then compares base Qwen3.5-4B, the adapted model and GPT-5.5 (zero-shot and 3-shot) on a
held-out suite. Every number in the report comes from `results/results.csv`.

This is a new experiment on public data. It is not a reproduction of Lattanye's May 2026
research, which used different data and methods.

## Run it

On a RunPod A100 80GB or H100 pod (PyTorch template, 200 GB disk):

```bash
git clone https://github.com/<you>/lattanye-finance-eval.git && cd lattanye-finance-eval
export OPENAI_API_KEY=...   HF_TOKEN=...
# fill every FILL in config.yaml: GPT-5.5 prices, GPU type and hourly rate, Hugging Face repo
bash setup.sh               # installs, runs the offline tests, checks keys, GPU, model and remote
bash run_all.sh             # runs everything; add --pause to stop after each phase
```

`run_all.sh` resumes from the last finished step if it stops. A step that fails is retried once;
a second failure, or any failed check, stops the run with the reason in `logs/`.

## What it does

| Phase | Steps | Automatic checks |
|---|---|---|
| 0 | `lfe.verify` | config filled, keys work, GPU present, base model loads, GPT-5.5 available, git remote set |
| 1 | `lfe.check_sources`, `lfe.build_datasets`, `lfe.leakage` | every source usable; at least 300 held-out and 2,000 to 5,000 training tasks; no entity in both splits; no near-duplicate inputs |
| 2 | `lfe.run_eval` for base, GPT-5.5 zero-shot, GPT-5.5 3-shot | every prompt fits the context; OpenAI spend stays under the cap |
| 3 | `lfe.train_lora --smoke`, then `lfe.train_lora` | 10-step smoke run first; adapter pushed to the private Hugging Face repo and confirmed |
| 4 | `lfe.run_eval --model adapted`, `lfe.report` | report refuses mock rows |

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

#!/usr/bin/env bash
# GPT-5.5 baselines (zero-shot and 3-shot), then the report. No GPU needed, so this runs on the
# pod while training continues, or on any machine after the pod has stopped. Use it when
# run_all.sh ran with LFE_SKIP_FRONTIER=1. It evaluates the same frozen held-out suite with the
# same prompts and settings; the datasets and the Qwen results come from git.
#
#   export OPENAI_API_KEY=...   # the OpenAI key, not the Anthropic one
#   bash run_frontier.sh
set -uo pipefail
cd "$(dirname "$0")"
mkdir -p .state logs results/runs

step() {  # same as run_all.sh: retried once, gate failures are not retried, resumable
  local name="$1"; shift
  if [[ -f ".state/$name" ]]; then echo "== $name: already done"; return 0; fi
  for attempt in 1 2; do
    echo "== $name (attempt $attempt)"
    if "$@" 2>&1 | tee "logs/$name.log"; [[ ${PIPESTATUS[0]} -eq 0 ]]; then
      touch ".state/$name"; return 0
    fi
    if grep -q "STOPPED" "logs/$name.log"; then break; fi
  done
  echo; echo "RUN STOPPED at step '$name'. See logs/$name.log. Nothing was worked around."; exit 1
}

push() { git add -A && git commit -qm "$1" && git push -q || echo "warning: commit or push failed; files are still local"; }

git pull -q --rebase --autostash || echo "warning: git pull failed; using the local files"
if [[ ! -f datasets/heldout.jsonl ]]; then
  echo "RUN STOPPED: datasets/heldout.jsonl is missing. Phase 1 of run_all.sh must finish (and push) first."; exit 1
fi

step verify_openai         python -m lfe.verify --openai-only
step eval_frontier         python -m lfe.run_eval --model frontier
step eval_frontier_fewshot python -m lfe.run_eval --model frontier_fewshot
push "GPT-5.5 baselines"

git pull -q --rebase --autostash || true
# on the pod, .state says whether the adapted evaluation finished; elsewhere, its CSV is only
# pushed to git once it has finished
if [[ -f .state/train ]]; then
  [[ -f .state/eval_adapted ]] && ready=1 || ready=0
else
  [[ -f results/runs/qwen3.5-4b-lattanye-lora.csv && -f results/runs/qwen3.5-4b-base.csv ]] && ready=1 || ready=0
fi
if [[ $ready -eq 1 ]]; then
  step report python -m lfe.report
  push "phase 4: results and report"
  echo; echo "DONE. Read results/REPORT.md before anything goes into the application."
else
  echo "GPT-5.5 done. The adapted model has not been evaluated yet; run_all.sh writes the report when it finishes."
fi

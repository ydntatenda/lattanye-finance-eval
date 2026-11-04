#!/usr/bin/env bash
# Runs the whole experiment end to end. Each step is retried once; a second failure stops
# the run and prints what failed. Finished phases are recorded in .state/, so rerunning
# this script resumes where it stopped. Results are committed and pushed after each phase.
#
#   bash run_all.sh            # no pauses
#   bash run_all.sh --pause    # wait for Enter after each phase so you can review
set -uo pipefail
cd "$(dirname "$0")"
# keep model downloads on the same volume as the repo (the network volume), not the container disk
export HF_HOME="${HF_HOME:-$PWD/.hf_cache}"
PAUSE=0; [[ "${1:-}" == "--pause" ]] && PAUSE=1
mkdir -p .state logs

step() {  # step <name> <command...>
  local name="$1"; shift
  if [[ -f ".state/$name" ]]; then echo "== $name: already done"; return 0; fi
  for attempt in 1 2; do
    echo "== $name (attempt $attempt)"
    if "$@" 2>&1 | tee "logs/$name.log"; [[ ${PIPESTATUS[0]} -eq 0 ]]; then
      touch ".state/$name"; return 0
    fi
    if grep -q "STOPPED" "logs/$name.log"; then break; fi   # gate failures are not retried
  done
  echo; echo "RUN STOPPED at step '$name'. See logs/$name.log. Nothing was worked around."; exit 1
}

phase_done() {  # phase_done <message>
  git add -A && git commit -qm "$1" && git push -q || echo "warning: commit or push failed; files are still local"
  if [[ $PAUSE -eq 1 ]]; then read -rp "Phase finished: $1. Review, then press Enter to continue. "; fi
}

step verify        python -m lfe.verify

# Phase 1: tasks and data
step sources       python -m lfe.check_sources
step datasets      python -m lfe.build_datasets
step leakage       python -m lfe.leakage
phase_done "phase 1: datasets, review samples and leakage check"

# Phase 2: baselines. GPT-5.5 needs no GPU, so it runs in the background while the GPU
# evaluates base Qwen and trains; the run waits for it before the report.
# With LFE_SKIP_FRONTIER=1 the GPU work runs now and GPT-5.5 runs later with run_frontier.sh,
# on the same held-out suite (committed to git after phase 1).
FRONTIER_PID=""
if [[ "${LFE_SKIP_FRONTIER:-0}" == "1" ]]; then
  echo "LFE_SKIP_FRONTIER=1: GPT-5.5 baselines not started here; run bash run_frontier.sh once the OpenAI key is set"
else
( step eval_frontier         python -m lfe.run_eval --model frontier &&
  step eval_frontier_fewshot python -m lfe.run_eval --model frontier_fewshot ) > logs/frontier_background.log 2>&1 &
FRONTIER_PID=$!
echo "GPT-5.5 baselines running in the background (pid $FRONTIER_PID, log logs/frontier_background.log)"
fi
step eval_base             python -m lfe.run_eval --model base
phase_done "phase 2: base Qwen baseline (GPT-5.5 still running in the background)"

# Phase 3: training
step forward_check python -m lfe.train_lora --forward-check
step train_smoke   python -m lfe.train_lora --smoke
step serve_smoke   python -m lfe.run_eval --model adapted --adapter-path adapter_smoke --probe 5
step train         python -m lfe.train_lora
phase_done "phase 3: adapter trained and pushed"

# Phase 4: evaluation and report
step eval_adapted  python -m lfe.run_eval --model adapted
if [[ -n "$FRONTIER_PID" ]]; then
  echo "waiting for the GPT-5.5 baselines to finish"
  if ! wait "$FRONTIER_PID"; then
    echo; echo "RUN STOPPED: the GPT-5.5 baselines failed. See logs/frontier_background.log and logs/eval_frontier*.log."; exit 1
  fi
fi
if [[ -f .state/eval_frontier && -f .state/eval_frontier_fewshot ]]; then
  step report        python -m lfe.report
  phase_done "phase 4: results and report"
  echo; echo "DONE. Read results/REPORT.md before anything goes into the application."
else
  phase_done "phase 4: adapted model evaluated; GPT-5.5 baselines still to run"
  echo; echo "GPU WORK DONE. The pod can stop. Still to do (no GPU needed): bash run_frontier.sh, which runs GPT-5.5 and writes the report."
fi

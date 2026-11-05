#!/usr/bin/env bash
# One-time setup on a RunPod GPU pod (PyTorch template). Safe to rerun.
set -euo pipefail
cd "$(dirname "$0")"
# keep model downloads on the same volume as the repo (the network volume), not the container disk
export HF_HOME="${HF_HOME:-$PWD/.hf_cache}"

python -m pip install --upgrade pip
# RunPod's Debian image ships PyJWT without pip metadata, so pip cannot uninstall it and the vLLM install
# fails. Installing it over the top first is an environment fix only (versions are recorded in environment.txt).
python -m pip install --ignore-installed PyJWT
# Qwen3.5 (model type qwen3_5) needs recent vLLM and transformers. Install them as the model card says.
python -m pip install -U --pre vllm --extra-index-url https://wheels.vllm.ai/nightly
python -m pip install -U transformers
python -m pip install -r requirements.txt
# fast kernels for Qwen3.5's Gated DeltaNet layers; without them training falls back to a much slower path
python -m pip install -U flash-linear-attention || echo "WARNING: flash-linear-attention did not install"
python -m pip install --no-build-isolation causal-conv1d || echo "WARNING: causal-conv1d did not install"

# If this transformers release does not know qwen3_5 yet, use the main branch, as the card recommends.
if ! python -m lfe.verify --model-support-only; then
  echo "transformers release cannot load Qwen3.5; installing transformers from the main branch"
  python -m pip install -U "git+https://github.com/huggingface/transformers.git"
  python -m lfe.verify --model-support-only
fi

git config user.name  >/dev/null 2>&1 || git config user.name  "lattanye-eval"
git config user.email >/dev/null 2>&1 || git config user.email "eval@lattanye.group"

python -m pytest -q tests

# pin exactly what was installed, and record the environment
python -m lfe.env_snapshot
git add results/environment.txt requirements.lock.txt
git commit -qm "environment: pinned versions, pip freeze and nvidia-smi" || echo "environment unchanged"

python -m lfe.verify
echo "setup complete"

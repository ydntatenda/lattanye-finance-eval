#!/usr/bin/env bash
# One-time setup on a RunPod GPU pod (PyTorch template). Safe to rerun.
set -euo pipefail
cd "$(dirname "$0")"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

git config user.name  >/dev/null 2>&1 || git config user.name  "lattanye-eval"
git config user.email >/dev/null 2>&1 || git config user.email "eval@lattanye.group"

python -m pytest -q tests

python -m lfe.env_snapshot
git add results/environment.txt
git commit -qm "environment: pip freeze and nvidia-smi" || echo "environment.txt unchanged"

python -m lfe.verify
echo "setup complete"

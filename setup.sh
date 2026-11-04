#!/usr/bin/env bash
# One-time setup on a RunPod GPU pod (PyTorch template). Safe to rerun.
set -euo pipefail
cd "$(dirname "$0")"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

git config user.name  >/dev/null 2>&1 || git config user.name  "lattanye-eval"
git config user.email >/dev/null 2>&1 || git config user.email "eval@lattanye.group"

python -m pytest -q tests
python -m lfe.verify
echo "setup complete"

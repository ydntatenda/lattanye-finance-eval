"""Phase 0: check everything the run needs before spending GPU or API money.

  python -m lfe.verify           # full check on the pod
  python -m lfe.verify --offline # config only
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

from .common import ROOT, load_config, unfilled


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config()
    problems = []

    missing = unfilled(cfg)
    if missing:
        problems.append("config.yaml still has FILL values: " + ", ".join(missing))
    if not (ROOT / "SERIOUS_ERRORS.md").exists():
        problems.append("SERIOUS_ERRORS.md is missing")
    if args.offline:
        return report(problems)

    for var in ["OPENAI_API_KEY", "HF_TOKEN"]:
        if not os.environ.get(var):
            problems.append(f"environment variable {var} is not set")
    if not shutil.which("nvidia-smi"):
        problems.append("no GPU found (nvidia-smi missing)")
    else:
        print(subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True).stdout.strip())
    try:
        remote = subprocess.check_output(["git", "remote", "get-url", "origin"], cwd=ROOT, text=True).strip()
        print(f"git remote: {remote}")
    except Exception:  # noqa: BLE001
        problems.append("no git remote 'origin'; results could not be pushed after each phase")

    try:
        from transformers import AutoConfig, AutoTokenizer
        AutoConfig.from_pretrained(cfg["models"]["base_qwen"]["hf_id"])
        AutoTokenizer.from_pretrained(cfg["models"]["base_qwen"]["hf_id"])
        print(f"base model found: {cfg['models']['base_qwen']['hf_id']}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"cannot load {cfg['models']['base_qwen']['hf_id']}: {e}")
    try:
        from huggingface_hub import HfApi
        who = HfApi().whoami()
        print(f"Hugging Face user: {who.get('name')}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"Hugging Face token does not work: {e}")
    try:
        from openai import OpenAI
        ids = {m.id for m in OpenAI().models.list()}
        if cfg["models"]["frontier"]["openai_model"] not in ids:
            close = sorted(i for i in ids if "gpt-5" in i)
            problems.append(f"OpenAI model {cfg['models']['frontier']['openai_model']} not available to this key. Available: {close}")
        else:
            print(f"OpenAI model available: {cfg['models']['frontier']['openai_model']}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"OpenAI key does not work: {e}")
    return report(problems)


def report(problems) -> int:
    if problems:
        print("STOPPED. Fix these before running:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 1
    print("verify: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

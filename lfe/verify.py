"""Phase 0: check everything the run needs before spending GPU or API money.

  python -m lfe.verify           # full check on the pod
  python -m lfe.verify --offline # config only
  python -m lfe.verify --openai-only   # just the OpenAI key and model (before run_frontier.sh)

LFE_SKIP_FRONTIER=1 skips the OpenAI checks, so the GPU work can start before the OpenAI key
is in place. GPT-5.5 then runs later with run_frontier.sh, on the same frozen held-out suite.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys

from .common import ROOT, load_config, unfilled


def model_support(hf_id: str) -> list[str]:
    """Can the installed transformers and vLLM load this Qwen3.5 checkpoint? Returns problems."""
    problems = []
    versions = {}
    for pkg in ("transformers", "vllm", "peft", "trl"):
        try:
            versions[pkg] = __import__(pkg).__version__
        except Exception as e:  # noqa: BLE001
            versions[pkg] = f"not importable ({e})"
    print("installed: " + ", ".join(f"{k} {v}" for k, v in versions.items()))
    try:
        from transformers import AutoConfig
        conf = AutoConfig.from_pretrained(hf_id)
        print(f"model type {conf.model_type}, architectures {conf.architectures}")
        if not str(conf.model_type).startswith("qwen3_5"):
            problems.append(f"{hf_id} reports model type {conf.model_type}, expected qwen3_5")
        import transformers
        if not any(hasattr(transformers, c) for c in ("AutoModelForMultimodalLM", "AutoModelForImageTextToText")):
            problems.append(f"transformers {versions['transformers']} has no multimodal model loader")
        try:
            from vllm import ModelRegistry
            archs = set(ModelRegistry.get_supported_archs())
            missing = [a for a in (conf.architectures or []) if a not in archs]
            if missing:
                problems.append(f"vLLM {versions['vllm']} does not support {missing}; install the nightly build")
        except Exception as e:  # noqa: BLE001
            problems.append(f"could not check vLLM support: {e}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"transformers {versions['transformers']} cannot read {hf_id}'s config "
                        f"(qwen3_5 probably unknown to this release): {e}")
    return problems


def skip_frontier() -> bool:
    return os.environ.get("LFE_SKIP_FRONTIER") == "1"


def required_env() -> list[str]:
    return ["HF_TOKEN"] if skip_frontier() else ["OPENAI_API_KEY", "HF_TOKEN"]


def openai_check(cfg) -> list[str]:
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        return ["environment variable OPENAI_API_KEY is not set"]
    if key.startswith("sk-ant-"):
        return ["OPENAI_API_KEY holds an Anthropic key (starts with sk-ant-); it needs an OpenAI key"]
    try:
        from openai import OpenAI
        ids = {m.id for m in OpenAI().models.list()}
    except Exception as e:  # noqa: BLE001
        return [f"OpenAI key does not work: {e}"]
    want = cfg["models"]["frontier"]["openai_model"]
    if want not in ids:
        return [f"OpenAI model {want} not available to this key. Available: {sorted(i for i in ids if 'gpt-5' in i)}"]
    print(f"OpenAI model available: {want}")
    return []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--model-support-only", action="store_true")
    ap.add_argument("--openai-only", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config()
    problems = []
    if args.openai_only:
        return report(openai_check(cfg))
    if args.model_support_only:
        return report(model_support(cfg["models"]["base_qwen"]["hf_id"]))

    missing = unfilled(cfg)
    if missing:
        problems.append("config.yaml still has FILL values: " + ", ".join(missing))
    if not (ROOT / "SERIOUS_ERRORS.md").exists():
        problems.append("SERIOUS_ERRORS.md is missing")
    if args.offline:
        return report(problems)

    for var in required_env():
        if not os.environ.get(var):
            problems.append(f"environment variable {var} is not set")
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    print(f"free disk where the repo lives: {free_gb:.0f} GB")
    if free_gb < 60:
        problems.append(f"only {free_gb:.0f} GB free where the repo lives; use a network volume of 100 GB or more "
                        "and clone the repo onto it (model, vLLM cache, checkpoints and any merged weights need the space)")
    g = cfg["models"]["gpu"]
    print(f"GPU recorded for cost figures: {g['type']} at ${g['usd_per_hour']}/hour")
    if not shutil.which("nvidia-smi"):
        problems.append("no GPU found (nvidia-smi missing)")
    else:
        print(subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True).stdout.strip())
    try:
        remote = subprocess.check_output(["git", "remote", "get-url", "origin"], cwd=ROOT, text=True).strip()
        # never print credentials embedded in the remote URL (logs are committed)
        print(f"git remote: {re.sub(r'//[^/@]+@', '//', remote)}")
    except Exception:  # noqa: BLE001
        problems.append("no git remote 'origin'; results could not be pushed after each phase")

    problems += model_support(cfg["models"]["base_qwen"]["hf_id"])
    try:
        from huggingface_hub import HfApi
        who = HfApi().whoami()
        print(f"Hugging Face user: {who.get('name')}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"Hugging Face token does not work: {e}")
    if skip_frontier():
        print("LFE_SKIP_FRONTIER=1: OpenAI checks skipped; run run_frontier.sh once the key is set")
    else:
        problems += openai_check(cfg)
    return report(problems)


def report(problems) -> int:
    if problems:
        print("STOPPED. Fix these before running:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 1
    print("verify: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

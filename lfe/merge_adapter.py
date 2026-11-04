"""Fallback serving path: merge a LoRA adapter into the base weights for vLLM.

  python -m lfe.merge_adapter --adapter adapter_smoke

Used only if vLLM cannot load the LoRA adapter on Qwen3.5-4B's architecture. Loads the base
model the way training does, applies the adapter with PEFT, calls merge_and_unload, and saves
the merged model, tokenizer and processor files under merged/<adapter name>/.

The merged weights stay on this machine. They are gitignored and never uploaded; only the
unmerged adapter is pushed to Hugging Face.
"""
from __future__ import annotations

import argparse
import json
import sys

from .common import DATA_ROOT, GateError, load_config


def merged_dir(adapter: str):
    return DATA_ROOT / "merged" / adapter


def merge(adapter: str, dry_run: bool = False) -> str:
    src, out = DATA_ROOT / adapter, merged_dir(adapter)
    if not (src / "adapter_config.json").exists():
        raise GateError(f"{src} has no adapter_config.json; nothing to merge")
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    hf_id = cfg["models"]["base_qwen"]["hf_id"]
    if dry_run:
        (out / "config.json").write_text("{}")
    else:
        import torch  # noqa: F401
        from peft import PeftModel
        from transformers import AutoTokenizer

        from .train_lora import load_model

        base, loader = load_model(hf_id)
        model = PeftModel.from_pretrained(base, str(src)).merge_and_unload()
        model.save_pretrained(str(out), safe_serialization=True)
        AutoTokenizer.from_pretrained(hf_id).save_pretrained(str(out))
        try:
            from transformers import AutoProcessor
            AutoProcessor.from_pretrained(hf_id).save_pretrained(str(out))
        except Exception as e:  # noqa: BLE001
            print(f"note: processor files not saved ({e}); vLLM runs language-model-only, so they should not be needed")
    (out / "MERGED.json").write_text(json.dumps({
        "base_model": hf_id, "adapter": adapter, "method": "peft merge_and_unload",
        "uploaded": False, "note": "local only; never pushed",
    }, indent=1))
    print(f"merged {adapter} into {out}")
    return str(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True, help="adapter folder relative to the repo")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    merge(args.adapter, args.dry_run)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GateError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        sys.exit(1)

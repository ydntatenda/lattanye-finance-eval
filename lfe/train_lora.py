"""Phase 3: LoRA SFT on Qwen3.5-4B, then push the adapter to a private Hugging Face repo.

  python -m lfe.train_lora --smoke   # 10 steps, no push, checks the stack works
  python -m lfe.train_lora           # full run, pushes the adapter immediately after

Prompts are rendered with the model's own chat template and the same template arguments
used at inference, so training and evaluation see identical formatting.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from .common import DATASETS, ROOT, GateError, load_config, read_jsonl, rng

# LoRA on the language model's linear layers only. If the checkpoint also carries a vision
# tower or other non-text modules, they are excluded, so vLLM can serve the adapter.
TEXT_PROJ = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")
TARGET_MODULES = r"^(?!.*(?:visual|vision|image|audio|mm_projector|multi_modal)).*\.(?:" + "|".join(TEXT_PROJ) + r")$"


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:  # noqa: BLE001
        return "no-git"


def render(tok, rows, kwargs, max_len):
    out, dropped = [], 0
    for r in rows:
        prompt = tok.apply_chat_template(r["messages"], tokenize=False, add_generation_prompt=True, **kwargs)
        full = tok.apply_chat_template(r["messages"] + [{"role": "assistant", "content": r["target"]}],
                                       tokenize=False, **kwargs)
        if not full.startswith(prompt):
            raise GateError("chat template renders the prompt differently with and without the answer; "
                            "check chat_template_kwargs before training")
        if len(tok(full)["input_ids"]) > max_len:
            dropped += 1
            continue
        out.append({"prompt": prompt, "completion": full[len(prompt):]})
    return out, dropped


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args(argv)

    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    cfg = load_config()
    tc, m = cfg["train"], cfg["models"]["base_qwen"]
    kwargs = m.get("chat_template_kwargs") or {}
    tok = AutoTokenizer.from_pretrained(m["hf_id"])

    rows = read_jsonl(DATASETS / "train.jsonl")
    rng(cfg["seed"], "trainsplit").shuffle(rows)
    n_val = max(1, int(len(rows) * tc["validation_fraction"]))
    val_rows, train_rows = rows[:n_val], rows[n_val:]
    train, d1 = render(tok, train_rows, kwargs, tc["max_seq_len"])
    val, d2 = render(tok, val_rows, kwargs, tc["max_seq_len"])
    if d1 + d2 > 0.05 * len(rows):
        raise GateError(f"{d1 + d2} of {len(rows)} training examples exceed max_seq_len; shrink inputs or raise the limit")

    out_dir = ROOT / ("adapter_smoke" if args.smoke else "adapter")
    sft = SFTConfig(
        output_dir=str(ROOT / "checkpoints"), num_train_epochs=tc["epochs"],
        max_steps=tc["smoke_steps"] if args.smoke else -1,
        per_device_train_batch_size=tc["per_device_batch_size"], gradient_accumulation_steps=tc["grad_accum"],
        learning_rate=tc["learning_rate"], lr_scheduler_type="cosine", warmup_ratio=0.03,
        bf16=True, gradient_checkpointing=True, max_length=tc["max_seq_len"],
        completion_only_loss=True, logging_steps=5, eval_strategy="steps",
        eval_steps=5 if args.smoke else 50, save_strategy="no", seed=cfg["seed"], report_to="none",
    )
    peft = LoraConfig(r=tc["lora_r"], lora_alpha=tc["lora_alpha"], lora_dropout=tc["lora_dropout"],
                      target_modules=TARGET_MODULES, task_type="CAUSAL_LM")
    trainer = SFTTrainer(model=m["hf_id"], args=sft, train_dataset=Dataset.from_list(train),
                         eval_dataset=Dataset.from_list(val), peft_config=peft, processing_class=tok,
                         model_init_kwargs={"torch_dtype": torch.bfloat16})
    adapted = [n for n, _ in trainer.model.named_modules() if n.endswith("lora_A")]
    skipped_nontext = [n for n, _ in trainer.model.named_modules()
                       if n.split(".")[-1] in TEXT_PROJ and any(k in n for k in ("visual", "vision", "image", "audio"))]
    if not adapted:
        raise GateError("LoRA matched no modules; check TARGET_MODULES against the model's module names")
    print(f"LoRA attached to {len(adapted)} text modules; {len(skipped_nontext)} non-text modules left untouched")
    trainer.train()
    trainer.save_model(str(out_dir))

    history = trainer.state.log_history
    prov = {"base_model": m["hf_id"], "seed": cfg["seed"], "git_commit": git_commit(), "train_config": tc,
            "lora_target_modules": TARGET_MODULES, "lora_modules_adapted": len(adapted),
            "nontext_modules_skipped": len(skipped_nontext),
            "chat_template_kwargs": kwargs, "n_train": len(train), "n_val": len(val), "dropped_too_long": d1 + d2,
            "final_train_loss": next((h["loss"] for h in reversed(history) if "loss" in h), None),
            "final_eval_loss": next((h["eval_loss"] for h in reversed(history) if "eval_loss" in h), None)}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / ("loss_history_smoke.json" if args.smoke else "loss_history.json")).write_text(json.dumps(history, indent=1))

    if not args.smoke:
        from huggingface_hub import HfApi
        repo = cfg["hub"]["hf_adapter_repo"]
        api = HfApi()
        api.create_repo(repo, private=True, exist_ok=True, repo_type="model")
        info = api.upload_folder(folder_path=str(out_dir), repo_id=repo, repo_type="model",
                                 commit_message=f"LoRA adapter, seed {cfg['seed']}, code {prov['git_commit'][:12]}")
        prov["hub_repo"] = repo
        prov["hub_commit"] = getattr(info, "oid", None) or str(info)
        files = api.list_repo_files(repo)
        if "adapter_config.json" not in files:
            raise GateError("adapter upload to Hugging Face did not complete; it is still saved locally in adapter/")
    (out_dir / "PROVENANCE.json").write_text(json.dumps(prov, indent=1))
    if not args.smoke:
        api.upload_file(path_or_fileobj=str(out_dir / "PROVENANCE.json"), path_in_repo="PROVENANCE.json",
                        repo_id=repo, repo_type="model", commit_message="provenance")
    print(json.dumps({k: prov[k] for k in ("n_train", "n_val", "final_train_loss", "final_eval_loss")}, indent=1))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GateError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        sys.exit(1)

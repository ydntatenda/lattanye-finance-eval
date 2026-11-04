"""Phase 3: LoRA SFT on Qwen3.5-4B, then push the adapter to a private Hugging Face repo.

  python -m lfe.train_lora --forward-check  # load as the model card does, check text-only loss on 2 examples
  python -m lfe.train_lora --smoke          # 10 steps, no push
  python -m lfe.train_lora                  # full run, pushes the adapter immediately after

Qwen3.5-4B is multimodal: a causal language model with a vision encoder, whose 32 text layers
mix Gated DeltaNet layers with gated full-attention layers. LoRA is applied only to the text
model's full-attention q/k/v/o projections and its FFN gate/up/down projections. Vision modules,
the DeltaNet projections and the multi-token-prediction head are left untouched, so vLLM can
serve the adapter in language-model-only mode.

Prompts are rendered with the model's own chat template and the same template arguments used
at inference, so training and evaluation see identical formatting.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys

from .common import DATA_ROOT, DATASETS, RESULTS, ROOT, GateError, load_config, read_jsonl, rng

ATTN_PROJ = ("q_proj", "k_proj", "v_proj", "o_proj")
FFN_PROJ = ("gate_proj", "up_proj", "down_proj")
EXCLUDE = ("visual", "vision", "image", "video", "audio", "mm_projector", "multi_modal", "merger",
           "linear_attn", "mtp")
TARGET_MODULES = (r"^(?!.*(?:" + "|".join(EXCLUDE) + r")).*\.(?:self_attn\.(?:" + "|".join(ATTN_PROJ) +
                  r")|mlp\.(?:" + "|".join(FFN_PROJ) + r"))$")


def selected_modules(names) -> list[str]:
    return [n for n in names if re.fullmatch(TARGET_MODULES, n)]


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:  # noqa: BLE001
        return "no-git"


def load_model(hf_id: str):
    """Load the way the model card does (AutoModelForMultimodalLM), falling back only if this
    transformers version names the class differently. Returns (model, loader name)."""
    import torch
    import transformers

    last = None
    for cls in ("AutoModelForMultimodalLM", "AutoModelForImageTextToText", "AutoModelForCausalLM"):
        loader = getattr(transformers, cls, None)
        if loader is None:
            continue
        try:
            return loader.from_pretrained(hf_id, torch_dtype=torch.bfloat16, device_map="cuda"), cls
        except (ValueError, KeyError) as e:
            last = e
            continue
    raise GateError(f"no transformers class could load {hf_id} ({last}); upgrade transformers as the model card says")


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


def forward_check(model, tok, examples) -> list[float]:
    """Text-only forward pass with loss on the completion tokens of two examples."""
    import torch

    losses = []
    model.eval()
    for ex in examples[:2]:
        p = tok(ex["prompt"], add_special_tokens=False)["input_ids"]
        c = tok(ex["completion"], add_special_tokens=False)["input_ids"]
        ids = torch.tensor([p + c], device=model.device)
        labels = torch.tensor([[-100] * len(p) + c], device=model.device)
        with torch.no_grad():
            loss = model(input_ids=ids, labels=labels).loss.item()
        if not math.isfinite(loss):
            raise GateError(f"text-only forward pass gave a non-finite loss ({loss})")
        losses.append(loss)
    return losses


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--forward-check", action="store_true")
    args = ap.parse_args(argv)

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

    model, loader = load_model(m["hf_id"])
    names = [n for n, _ in model.named_modules()]
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "model_modules.txt").write_text("\n".join(names) + "\n")
    targets = selected_modules(names)
    n_attn = sum(1 for n in targets if ".self_attn." in n)
    n_ffn = sum(1 for n in targets if ".mlp." in n)
    if not n_attn or not n_ffn:
        raise GateError(f"LoRA targets look wrong: {n_attn} attention and {n_ffn} FFN projections matched. "
                        "Read results/model_modules.txt and adjust TARGET_MODULES.")
    print(f"loaded with {loader}; LoRA targets: {n_attn} full-attention projections, {n_ffn} FFN projections; "
          f"vision, DeltaNet and MTP modules excluded")

    if args.forward_check:
        losses = forward_check(model, tok, train)
        (RESULTS / "forward_check.json").write_text(json.dumps({"loader": loader, "losses": losses,
                                                                "n_targets": len(targets)}, indent=1))
        print(f"forward check passed: text-only losses {[round(x, 3) for x in losses]}")
        return 0

    out_dir = DATA_ROOT / ("adapter_smoke" if args.smoke else "adapter")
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
    trainer = SFTTrainer(model=model, args=sft, train_dataset=Dataset.from_list(train),
                         eval_dataset=Dataset.from_list(val), peft_config=peft, processing_class=tok)
    wrapped = sorted({n.rsplit(".lora_A", 1)[0] for n, _ in trainer.model.named_modules() if n.endswith("lora_A")})
    leaked = [n for n in wrapped if any(k in n for k in EXCLUDE)]
    if not wrapped or leaked:
        raise GateError(f"LoRA wrapped {len(wrapped)} modules, {len(leaked)} of them non-text: {leaked[:5]}")
    trainer.train()
    trainer.save_model(str(out_dir))

    history = trainer.state.log_history
    prov = {"base_model": m["hf_id"], "loader": loader, "seed": cfg["seed"], "git_commit": git_commit(),
            "train_config": tc, "lora_target_pattern": TARGET_MODULES, "lora_modules": wrapped,
            "chat_template_kwargs": kwargs, "n_train": len(train), "n_val": len(val), "dropped_too_long": d1 + d2,
            "final_train_loss": next((h["loss"] for h in reversed(history) if "loss" in h), None),
            "final_eval_loss": next((h["eval_loss"] for h in reversed(history) if "eval_loss" in h), None)}
    (RESULTS / ("loss_history_smoke.json" if args.smoke else "loss_history.json")).write_text(json.dumps(history, indent=1))

    if not args.smoke:
        from huggingface_hub import HfApi
        repo = cfg["hub"]["hf_adapter_repo"]
        api = HfApi()
        api.create_repo(repo, private=True, exist_ok=True, repo_type="model")
        info = api.upload_folder(folder_path=str(out_dir), repo_id=repo, repo_type="model",
                                 commit_message=f"LoRA adapter, seed {cfg['seed']}, code {prov['git_commit'][:12]}")
        prov["hub_repo"] = repo
        prov["hub_commit"] = getattr(info, "oid", None) or str(info)
        if "adapter_config.json" not in api.list_repo_files(repo):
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

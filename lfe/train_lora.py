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


def fast_kernels() -> dict:
    """Qwen3.5's Gated DeltaNet layers train at normal speed only with these libraries;
    without them transformers falls back to a much slower pure-PyTorch path."""
    out = {}
    for mod in ("fla", "causal_conv1d"):
        try:
            __import__(mod)
            out[mod] = True
        except Exception:  # noqa: BLE001
            out[mod] = False
    return out


def make_timer():
    from transformers import TrainerCallback
    import time

    class StepTimer(TrainerCallback):
        def __init__(self):
            self.durations, self._t = [], None

        def on_step_begin(self, args, state, control, **kw):
            self._t = time.time()

        def on_step_end(self, args, state, control, **kw):
            if self._t is not None:
                self.durations.append(time.time() - self._t)

    return StepTimer()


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


WARMUP_FRACTION = 0.03
MAX_DROPPED_SHARE = 0.05


def sft_kwargs(tc: dict, smoke: bool, n_train: int, seed: int) -> dict:
    """Trainer settings. Warmup is given as a whole number of steps (3% of the run), because
    transformers 5 removed warmup_ratio and reads a warmup_steps value below 1 as a ratio."""
    per_step = tc["per_device_batch_size"] * tc["grad_accum"]
    total = tc["smoke_steps"] if smoke else tc["epochs"] * math.ceil(n_train / per_step)
    return dict(
        output_dir=str(ROOT / "checkpoints"), num_train_epochs=tc["epochs"],
        max_steps=tc["smoke_steps"] if smoke else -1,
        per_device_train_batch_size=tc["per_device_batch_size"], gradient_accumulation_steps=tc["grad_accum"],
        learning_rate=tc["learning_rate"], lr_scheduler_type="cosine",
        warmup_steps=max(1, round(WARMUP_FRACTION * total)),
        bf16=True, gradient_checkpointing=True, max_length=tc["max_seq_len"],
        completion_only_loss=True, logging_steps=5, eval_strategy="steps",
        eval_steps=5 if smoke else 100, seed=seed, report_to="none",
        # evaluation one example at a time, like training (the default of 8 long examples per batch is risky)
        per_device_eval_batch_size=1,
        # checkpoints every 50 steps so a crash resumes instead of restarting (adapter + optimizer state only)
        save_strategy="no" if smoke else "steps", save_steps=50, save_total_limit=2,
    )


def make_sft_config(SFTConfig, kw: dict):
    """Build SFTConfig, failing with every unsupported argument named instead of one at a time."""
    import dataclasses
    known = {f.name for f in dataclasses.fields(SFTConfig)}
    unknown = sorted(set(kw) - known)
    if unknown:
        raise GateError(f"SFTConfig in the installed trl does not accept {unknown}; update sft_kwargs in lfe/train_lora.py")
    return SFTConfig(**kw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--forward-check", action="store_true")
    ap.add_argument("--config-check", action="store_true",
                    help="build the trainer config only (no model load), to catch argument changes in new releases")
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
    if (DATASETS / "dev.jsonl").exists():
        # v2: validation is the entity-held dev set built in phase 1
        val_rows, train_rows = read_jsonl(DATASETS / "dev.jsonl"), rows
    else:
        n_val = max(1, int(len(rows) * tc["validation_fraction"]))
        val_rows, train_rows = rows[:n_val], rows[n_val:]
    train, d1 = render(tok, train_rows, kwargs, tc["max_seq_len"])
    val, d2 = render(tok, val_rows, kwargs, tc["max_seq_len"])
    # the 5% limit is on all examples (training plus validation), as in v1, where both came from train.jsonl
    n_all = len(train_rows) + len(val_rows)
    if d1 + d2 > MAX_DROPPED_SHARE * n_all:
        raise GateError(f"{d1 + d2} of {n_all} examples exceed max_seq_len; shrink inputs or raise the limit")

    if args.config_check:
        sft = make_sft_config(SFTConfig, sft_kwargs(tc, False, len(train), cfg["seed"]))
        make_sft_config(SFTConfig, sft_kwargs(tc, True, len(train), cfg["seed"]))
        print(f"config check passed: {len(train)} training examples, warmup_steps={sft.warmup_steps}, "
              f"lr scheduler {sft.lr_scheduler_type}")
        return 0

    # v2 run 1 crashed at step 100 inside cuDNN's attention kernel (CUDNN_STATUS_EXECUTION_FAILED_CUDA_DRIVER).
    # Turning the cuDNN backend off leaves PyTorch's flash and memory-efficient kernels; the maths is the same.
    import torch
    torch.backends.cuda.enable_cudnn_sdp(False)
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
    kernels = fast_kernels()
    if not all(kernels.values()):
        print(f"WARNING: fast DeltaNet kernels missing {kernels}; training will be slow. "
              "The smoke run measures the speed and stops if full training would exceed train.max_hours.")

    if args.forward_check:
        losses = forward_check(model, tok, train)
        (RESULTS / "forward_check.json").write_text(json.dumps({"loader": loader, "losses": losses,
                                                                "n_targets": len(targets)}, indent=1))
        print(f"forward check passed: text-only losses {[round(x, 3) for x in losses]}")
        return 0

    out_dir = DATA_ROOT / ("adapter_smoke" if args.smoke else "adapter")
    sft = make_sft_config(SFTConfig, sft_kwargs(tc, args.smoke, len(train), cfg["seed"]))
    peft = LoraConfig(r=tc["lora_r"], lora_alpha=tc["lora_alpha"], lora_dropout=tc["lora_dropout"],
                      target_modules=TARGET_MODULES, task_type="CAUSAL_LM")
    trainer = SFTTrainer(model=model, args=sft, train_dataset=Dataset.from_list(train),
                         eval_dataset=Dataset.from_list(val), peft_config=peft, processing_class=tok)
    timer = make_timer()
    trainer.add_callback(timer)
    wrapped = sorted({n.rsplit(".lora_A", 1)[0] for n, _ in trainer.model.named_modules() if n.endswith("lora_A")})
    leaked = [n for n in wrapped if any(k in n for k in EXCLUDE)]
    if not wrapped or leaked:
        raise GateError(f"LoRA wrapped {len(wrapped)} modules, {len(leaked)} of them non-text: {leaked[:5]}")
    ckpts = sorted((ROOT / "checkpoints").glob("checkpoint-*")) if not args.smoke else []
    if ckpts:
        print(f"resuming from {ckpts[-1].name}")
    trainer.train(resume_from_checkpoint=True if ckpts else None)
    trainer.save_model(str(out_dir))
    estimate = None
    if args.smoke and timer.durations:
        import statistics
        per_step = statistics.median(timer.durations[1:] or timer.durations)   # skip the warm-up step
        total_steps = math.ceil(len(train) * tc["epochs"] / (tc["per_device_batch_size"] * tc["grad_accum"]))
        estimate = round(per_step * total_steps * 1.1 / 3600, 2)   # +10% for periodic validation
        (RESULTS / "train_estimate.json").write_text(json.dumps(
            {"seconds_per_step": round(per_step, 1), "total_steps": total_steps, "estimated_hours": estimate,
             "fast_kernels": kernels, "limit_hours": tc["max_hours"]}, indent=1))
        print(f"full training estimate: {estimate} h ({total_steps} steps at {per_step:.1f} s); fast kernels {kernels}")
        if estimate > tc["max_hours"]:
            raise GateError(f"full training would take about {estimate} h, over the {tc['max_hours']} h limit. "
                            f"Fast DeltaNet kernels: {kernels}. Install them or change the plan before training.")

    history = trainer.state.log_history
    prov = {"base_model": m["hf_id"], "loader": loader, "seed": cfg["seed"], "git_commit": git_commit(),
            "train_config": tc, "lora_target_pattern": TARGET_MODULES, "lora_modules": wrapped,
            "fast_kernels": kernels, "chat_template_kwargs": kwargs, "n_train": len(train), "n_val": len(val), "dropped_too_long": d1 + d2,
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

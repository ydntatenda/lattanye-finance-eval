"""Modal app for the GPU side of the experiment.

  modal secret create mvw-keys HF_TOKEN=... TINKER_API_KEY=... ANTHROPIC_API_KEY=... [OPENAI_API_KEY=... GEMINI_API_KEY=...]
  modal deploy mvw/modal_app.py
  python -m mvw.launch            # spawns every run, detached; your laptop can sleep

Generator: a warm vLLM container per model, serving the base model and any LoRA adapter.
train_lora: PEFT LoRA training on one A100 (overfit-8 check first, every run).
orchestrate / frontier / pilot: CPU containers that drive one run each.
"""

import hashlib
import json
import os
import time
from pathlib import Path

import modal

app = modal.App("mvw")
ROOT = Path(__file__).resolve().parent.parent
GPU = "A100-80GB"
image = (modal.Image.debian_slim(python_version="3.12")
         # vLLM is pinned: unpinned, pip kept the newest transformers and backtracked to vllm 0.19.1, which cannot
         # load Gemma 4 (per-layer head sizes). vllm 0.35.0 (2026-12-08) requires transformers>=5.16.1,<5.26.0 and torch 2.14.0.
         .pip_install("vllm==0.35.0", "transformers>=5.16.1,<5.26.0", "peft", "accelerate", "pyyaml", "requests", "tinker", "tml-renderers", "huggingface_hub", "numpy")  # tml-renderers: Inkling prompts on Tinker
         .env({"HF_HOME": "/hf", "VLLM_ALLOW_RUNTIME_LORA_UPDATING": "1"})
         .add_local_python_source("mvw")
         .add_local_dir(str(ROOT / "mvw_data"), "/root/mvw_data")
         .add_local_file(str(ROOT / "mvw" / "models.yaml"), "/root/mvw/models.yaml")
         .add_local_file(str(ROOT / "mvw" / "PINNED_CHECKSUMS.json"), "/root/mvw/PINNED_CHECKSUMS.json"))
adapters = modal.Volume.from_name("mvw-adapters", create_if_missing=True)
results = modal.Volume.from_name("mvw-results", create_if_missing=True)
hf = modal.Volume.from_name("mvw-hf", create_if_missing=True)
keys = modal.Secret.from_name("mvw-keys")
VOLS = {"/adapters": adapters, "/results": results, "/hf": hf}


def _cfg():
    import yaml
    return yaml.safe_load(open("/root/mvw/models.yaml"))


def _usd_h(gpu_name: str) -> float:
    """Listed hourly price of a GPU type, from models.yaml (the A100-80GB under gpu, others under gpu_other)."""
    cfg = _cfg()
    if gpu_name == GPU:
        return float(cfg["gpu"]["usd_per_hour"])
    return float(cfg["gpu_other"][gpu_name]["usd_per_hour"])


def _template_kwargs(model_id):
    for m in _cfg()["owned"].values():
        if m.get("model_id") == model_id:
            return m.get("chat_template_kwargs") or {"enable_thinking": False}
    return {"enable_thinking": False}


def _chat_ids(tok, conv, target=None, kwargs=None):
    """Token ids for a conversation, thinking off. Some chat templates refuse a system turn; then
    the system text is folded into the first user turn (the same for training and generation)."""
    kwargs = kwargs if kwargs is not None else {"enable_thinking": False}

    def render(c, gen):
        return tok.apply_chat_template(c, tokenize=False, add_generation_prompt=gen, **kwargs)
    try:
        p = render(conv, True)
    except Exception:
        conv = [{"role": "user", "content": conv[0]["content"] + "\n\n" + conv[1]["content"]}] + conv[2:]
        p = render(conv, True)
    pid = tok(p, add_special_tokens=False)["input_ids"]
    if target is None:
        return pid, conv
    f = render(conv + [{"role": "assistant", "content": target}], False)
    return pid, tok(f, add_special_tokens=False)["input_ids"]


class _GeneratorImpl:
    """vLLM serving, shared by the per-GPU classes below. The GPU type changes cost, not the model or its settings."""
    GPU_NAME = GPU

    def _load(self):
        from vllm import LLM, SamplingParams
        common = dict(model=self.model_id, enable_lora=True, max_lora_rank=16, max_loras=4, max_model_len=8192,
                      gpu_memory_utilization=0.90, seed=0)
        try:
            self.llm = LLM(**common, language_model_only=True)
        except TypeError:
            try:
                self.llm = LLM(**common, limit_mm_per_prompt={"image": 0, "video": 0})
            except Exception:
                self.llm = LLM(**common)
        self.tok = self.llm.get_tokenizer()
        self.params = SamplingParams(temperature=0.0, max_tokens=1200, seed=0)
        self.usd_h = _usd_h(self.GPU_NAME)
        self.kw = _template_kwargs(self.model_id)

    def _generate(self, convs, adapter=None):
        from vllm import TokensPrompt
        from vllm.lora.request import LoRARequest
        lora = None
        if adapter:
            adapters.reload()
            lid = int(hashlib.sha256(adapter.encode()).hexdigest(), 16) % 2_000_000_000 + 1
            lora = LoRARequest(adapter, lid, f"/adapters/{adapter}")
        prompts = [TokensPrompt(prompt_token_ids=_chat_ids(self.tok, c, kwargs=self.kw)[0]) for c in convs]
        t0 = time.time()
        outs = self.llm.generate(prompts, self.params, lora_request=lora, use_tqdm=False)
        wall = time.time() - t0
        per = wall / max(1, len(convs))
        return [{"text": o.outputs[0].text, "input_tokens": len(o.prompt_token_ids), "output_tokens": len(o.outputs[0].token_ids),
                 "latency_s": per, "gpu_s": per, "usd": per * self.usd_h / 3600} for o in outs]


_GEN = dict(image=image, volumes=VOLS, secrets=[keys], timeout=3 * 3600, scaledown_window=180, max_containers=12)


@app.cls(gpu=GPU, **_GEN)
class Generator(_GeneratorImpl):
    model_id: str = modal.parameter()

    @modal.enter()
    def load(self):
        self._load()

    @modal.method()
    def generate(self, convs, adapter=None):
        return self._generate(convs, adapter)


@app.cls(gpu="L40S", **_GEN)
class GeneratorL40S(_GeneratorImpl):
    GPU_NAME = "L40S"
    model_id: str = modal.parameter()

    @modal.enter()
    def load(self):
        self._load()

    @modal.method()
    def generate(self, convs, adapter=None):
        return self._generate(convs, adapter)


_TRAIN = dict(image=image, volumes=VOLS, secrets=[keys], timeout=3 * 3600, max_containers=12)


@app.function(gpu=GPU, **_TRAIN)
def train_lora(model_id, examples, init_adapter, name, seed):
    return _train_lora_impl(model_id, examples, init_adapter, name, seed, GPU)


@app.function(gpu="L40S", **_TRAIN)
def train_lora_l40s(model_id, examples, init_adapter, name, seed):
    return _train_lora_impl(model_id, examples, init_adapter, name, seed, "L40S")


def _train_lora_impl(model_id, examples, init_adapter, name, seed, gpu_name, lr=1e-4, epochs=2, batch=16, micro=4, rank=16):
    import random
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    t0 = time.time()
    torch.manual_seed(seed); random.seed(seed)
    tok = AutoTokenizer.from_pretrained(model_id)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    try:
        model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.bfloat16, device_map="cuda")
    except (ValueError, KeyError):
        from transformers import AutoModelForImageTextToText
        model = AutoModelForImageTextToText.from_pretrained(model_id, torch_dtype=torch.bfloat16, device_map="cuda")
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    cfg = LoraConfig(r=rank, lora_alpha=2 * rank, lora_dropout=0.05, target_modules="all-linear",
                     exclude_modules=r".*(vision|visual|vit|mm_|multi_modal|audio|embed_tokens|lm_head).*", task_type="CAUSAL_LM")
    if init_adapter:
        adapters.reload()
        model = PeftModel.from_pretrained(model, f"/adapters/{init_adapter}", is_trainable=True)
    else:
        model = get_peft_model(model, cfg)

    kw = _template_kwargs(model_id)
    data = []
    for e in examples:
        pid, fid = _chat_ids(tok, e["messages"], e["target"], kwargs=kw)
        labels = [-100] * len(pid) + fid[len(pid):]
        data.append((fid, labels))
    n_tokens = sum(len(f) for f, _ in data)

    def run_steps(rows, steps_or_epochs, lr_, by_epochs, adapter_name):
        opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr_)
        model.train(); losses = []
        order = []
        if by_epochs:
            for _ in range(steps_or_epochs):
                idx = list(range(len(rows))); random.shuffle(idx); order += idx
        else:
            order = [i % len(rows) for i in range(steps_or_epochs * len(rows))]
        for s in range(0, len(order), batch):
            chunk = order[s:s + batch]
            opt.zero_grad(); tot = 0.0
            for m in range(0, len(chunk), micro):
                mb = [rows[i] for i in chunk[m:m + micro]]
                L = max(len(f) for f, _ in mb)
                ids = torch.tensor([f + [tok.pad_token_id] * (L - len(f)) for f, _ in mb], device="cuda")
                lab = torch.tensor([l + [-100] * (L - len(l)) for _, l in mb], device="cuda")
                att = torch.tensor([[1] * len(f) + [0] * (L - len(f)) for f, _ in mb], device="cuda")
                loss = model(input_ids=ids, attention_mask=att, labels=lab).loss * len(mb) / len(chunk)
                loss.backward(); tot += float(loss)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); losses.append(tot)
        return losses

    # overfit-8 check on a separate adapter: the loss must fall by half in 30 steps
    model.add_adapter("overfit", cfg); model.set_adapter("overfit")
    for n, p in model.named_parameters():
        p.requires_grad = "lora_" in n and ".overfit." in n
    small = data[:8]
    of = run_steps(small, 30, 5e-4, False, "overfit")
    check = {"passed": of[-1] < 0.5 * of[0], "first": of[0], "last": of[-1]}
    model.set_adapter("default"); model.delete_adapter("overfit")
    for n, p in model.named_parameters():
        p.requires_grad = "lora_" in n and ".default." in n
    if not check["passed"]:
        raise RuntimeError(f"overfit-8 check failed for {name}: {check}")
    losses = run_steps(data, epochs, lr, True, "default")
    out = f"/adapters/{name}"
    model.save_pretrained(out)
    tok.save_pretrained(out)
    adapters.commit()
    wall = time.time() - t0
    usd_h = _usd_h(gpu_name)
    return {"adapter": name, "steps": len(losses), "loss_first": losses[0], "loss_last": losses[-1],
            "train_tokens": n_tokens * epochs, "overfit_check": check, "wall_s": wall, "usd": wall * usd_h / 3600}


@app.function(image=image, volumes=VOLS, secrets=[keys], timeout=24 * 3600, cpu=2)
def orchestrate(family: str, seed: int, noise: float, arms: str = "ABCD", curve: str = "0,1,2,3,4,5,6"):
    from mvw.run import Run, make_backend
    cfg = _cfg()
    out = Path("/results") / family / f"seed{seed}_noise{int(noise * 100)}"
    b = make_backend(cfg["owned"][family]["backend"], family, cfg, out)
    stop = {"go": True}

    def committer():
        while stop["go"]:
            time.sleep(120)
            results.commit()
    import threading
    threading.Thread(target=committer, daemon=True).start()
    try:
        Run(b, out, seed, noise, Path("/root/mvw_data"), arms, [int(x) for x in curve.split(",")], family).go()
        if cfg["owned"][family]["backend"] == "tinker":
            for name in json.loads((out / "adapters.json").read_text()).values():
                if name:
                    b.download(name, Path("/adapters") / name)
            adapters.commit()
    finally:
        stop["go"] = False
        results.commit()


@app.function(image=image, volumes=VOLS, secrets=[keys], timeout=24 * 3600, cpu=2)
def frontier(key: str, seeds: list[int] | None = None, noise: float = 0.10):
    """Arm E: a frontier model with arm B's memory from the primary family, at state 0 (no memory:
    the frontier harness baseline) and after every round. Waits for those memories to exist."""
    from mvw.backends import APIBackend
    from mvw.frontier import run_frontier
    cfg = _cfg()
    prim = cfg["run"]["primary_family"]
    if cfg["frontier"][key].get("skip"):
        print(f"skipping {key}: {cfg['frontier'][key]['skip']}"); return
    if not APIBackend.has_key(cfg["frontier"][key]["provider"]):
        print(f"skipping {key}: no key for {cfg['frontier'][key]['provider']} in the mvw-keys secret"); return
    seeds = seeds if seeds is not None else cfg["frontier"][key].get("seeds", cfg["run"]["seeds"])  # per-model seed list
    for s in seeds:
        mem = Path("/results") / prim / f"seed{s}_noise{int(noise * 100)}" / "memory_B" / "round_6" / "state.json"
        while not mem.exists():
            time.sleep(300); results.reload()
        run_frontier(cfg["frontier"][key], key, s, noise, mem.parent.parent, Path("/results") / "frontier" / key / f"seed{s}",
                     Path("/root/mvw_data"), states=tuple(cfg["run"]["frontier_states"]))
        results.commit()


@app.function(image=image, volumes=VOLS, secrets=[keys], timeout=4 * 3600, cpu=2)
def pilot():
    from mvw.pilot import run_pilot
    out = run_pilot(_cfg(), Path("/root/mvw_data"), Path("/results/pilot"))
    results.commit()
    return out


@app.function(image=image, volumes=VOLS, secrets=[keys], timeout=2 * 3600, cpu=2)
def smoke(only: str = ""):
    """Ten-minute check before anything big: for every owned model, generate on 4 cases, train a
    tiny adapter on 16 examples (overfit-8 check included), generate with it, and parse. Stops on
    the first failure with the reason. `--only inkling` (comma-separated families) reruns part of it."""
    import random
    from mvw import harness
    from mvw.reviewer import review_round, strip, visible
    from mvw.run import make_backend, make_examples
    cfg = _cfg()
    cases = [json.loads(l) for l in open("/root/mvw_data/stream/round_1.jsonl")][:16]
    answers = {c["case_id"]: {"verdicts": {l["item_code"]: "clear" for l in c["lines"]}} for c in cases}
    vis = [visible(x) for x in review_round(cases, answers, 16, 0.0, 0, 1)]
    exs = make_examples(vis, random.Random(0), n_variants=0)
    report = {}
    for fam, m in cfg["owned"].items():
        if only and fam not in only.split(","):
            continue
        b = make_backend(m["backend"], fam, cfg, Path("/results/smoke") / fam)
        convs = [harness.prompt(strip(c)) for c in cases[:4]]
        base = b.generate(convs)
        parsed = [harness.parse(o["text"], strip(c))["parsed"] for o, c in zip(base, cases[:4])]
        info = b.train(exs, None, f"smoke-{fam}", 0)
        tuned = b.generate(convs, info["adapter"])
        parsed2 = [harness.parse(o["text"], strip(c))["parsed"] for o, c in zip(tuned, cases[:4])]
        report[fam] = {"model": m["model_id"], "base_parsed": sum(parsed), "tuned_parsed": sum(parsed2),
                       "overfit_check": info["overfit_check"], "train_s": info.get("wall_s"), "sample": base[0]["text"][:300]}
        print(json.dumps({fam: report[fam]}, indent=1), flush=True)
        if sum(parsed2) < 3:
            raise RuntimeError(f"{fam}: the tuned model's replies don't parse ({sum(parsed2)}/4)")
    results.commit()
    return report

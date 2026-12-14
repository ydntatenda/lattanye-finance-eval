"""Model backends. Every backend has the same two calls:

  generate(convs, adapter=None, meta=None) -> [{"text", "input_tokens", "output_tokens", "latency_s", "gpu_s", "usd"}]
  train(examples, init_adapter, name, seed) -> {"adapter", "steps", "loss_first", "loss_last", "train_tokens", "overfit_check", ...}

MockBackend runs on CPU and imitates a learner so the whole pipeline can be tested end to end.
Its numbers mean nothing and every row it produces is marked backend=mock; the report refuses
mock rows unless --allow-mock is passed (dry runs only).
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from pathlib import Path

from . import rules

# ---------------------------------------------------------------- shared helpers


def parse_table(prompt_text: str) -> list[dict]:
    part = prompt_text.split("Lines:\n", 1)[1].split("\n\nReply with", 1)[0]
    rows = part.strip().split("\n")
    head = rows[0].split("|")
    out = []
    for r in rows[1:]:
        d = dict(zip(head, r.split("|")))
        def num(x):
            x = x.replace(",", "").replace("%", "").strip()
            return None if x == "" else float(x)
        out.append({"item_code": d["item_code"], "item_label": d["item_label"], "line_type": d["line_type"],
                    "original_budget": num(d["original_budget"]), "adjusted_budget": num(d["adjusted_budget"]),
                    "audited_actual": num(d["audited_actual"]), "variance": num(d["variance"]),
                    "variance_pct_of_adjusted": num(d["variance_pct_of_adjusted"]),
                    "adjustment_pct_of_original": num(d["adjustment_pct_of_original"])})
    return out


# ---------------------------------------------------------------- mock


class MockBackend:
    """Imitates a small model: applies the written rules from the calculator columns, makes a few
    random slips, follows memory rules written in the mock's own rule format, and 'learns' from
    training data as a lookup of how the reviewer departed from the written rules by line type
    and variance sign."""

    family, model_id, backend = "mock", "mock-learner", "mock"

    def __init__(self, workdir: Path, slip: float = 0.03):
        self.dir = Path(workdir) / "mock_adapters"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.slip = slip

    def _rng(self, text, adapter):
        return random.Random(hashlib.sha256((text + str(adapter)).encode()).hexdigest())

    def generate(self, convs, adapter=None, meta=None):
        table = json.loads((self.dir / f"{adapter}.json").read_text()) if adapter else {}
        out = []
        for i, conv in enumerate(convs):
            t0 = time.time()
            text = conv[-1]["content"]
            if meta and meta[i] and meta[i].get("kind") == "distil":
                out.append(self._distil(meta[i]["notes"]))
                continue
            lines = parse_table(text)
            mem_rules = re.findall(r"For .*?\((\d{4})\) lines: (escalate|clear) when over budget(?: by more than ([\d.]+)%)?", text)
            mem_notes = re.findall(r"\((\d{4}), (?:revenue|expenditure|other)\):.*?\(([+-][\d.]+)% of adjusted\)\. We said (\w+); the reviewer said (\w+)", text)
            rnd = self._rng(text, adapter)
            res = []
            for l in lines:
                v, why = rules.written(l)
                sign = "over" if (l["variance"] or 0) > 0 else "under"
                key = f"{l['item_code']}|{sign}"
                if key in table:
                    v, why = table[key], "learned"
                for code, verdict, thr in mem_rules:
                    if code == l["item_code"] and sign == "over" and (not thr or (l["variance_pct_of_adjusted"] or 0) > float(thr)):
                        v, why = verdict, "memory rule"
                for code, pct, said, rev in mem_notes:
                    if code == l["item_code"] and (float(pct) > 0) == (sign == "over") and said == v:
                        v, why = rev, "memory note"
                if rnd.random() < self.slip:
                    v = "clear" if v == "escalate" else "escalate"
                res.append({"item_code": l["item_code"], "verdict": v, "rule": why})
            txt = json.dumps({"lines": res, "confidence": round(0.5 + 0.5 * rnd.random(), 2)})
            out.append({"text": txt, "input_tokens": len(text) // 4, "output_tokens": len(txt) // 4,
                        "latency_s": time.time() - t0, "gpu_s": 0.0, "usd": 0.0})
        return out

    def _distil(self, notes):
        over = [n for n in notes if (n["variance"] or 0) > 0]
        if not over:
            return {"text": "NONE", "input_tokens": 0, "output_tokens": 1, "latency_s": 0, "gpu_s": 0, "usd": 0}
        votes = {}
        for n in over:
            votes[n["reviewer_verdict"]] = votes.get(n["reviewer_verdict"], 0) + 1
        v = max(votes, key=votes.get)
        esc = [n["pct"] for n in over if n["reviewer_verdict"] == "escalate" and n["pct"] is not None]
        thr = f" by more than {max(0.0, min(esc) - 0.5):.1f}%" if v == "escalate" and esc else ""
        n0 = notes[0]
        txt = f"For {n0['item_label']} ({n0['item_code']}) lines: {v} when over budget{thr}; otherwise follow the written rules."
        return {"text": txt, "input_tokens": 0, "output_tokens": len(txt) // 4, "latency_s": 0, "gpu_s": 0, "usd": 0}

    def train(self, examples, init_adapter, name, seed):
        table = json.loads((self.dir / f"{init_adapter}.json").read_text()) if init_adapter else {}
        counts = {}
        for ex in examples:
            lines = parse_table(ex["messages"][-1]["content"])
            tgt = {x["item_code"]: x["verdict"] for x in json.loads(ex["target"])["lines"]}
            for l in lines:
                sign = "over" if (l["variance"] or 0) > 0 else "under"
                key = f"{l['item_code']}|{sign}"
                c = counts.setdefault(key, {"differs": 0, "n": 0, "verdict": {}})
                c["n"] += 1
                if tgt[l["item_code"]] != rules.written(l)[0]:
                    c["differs"] += 1
                    c["verdict"][tgt[l["item_code"]]] = c["verdict"].get(tgt[l["item_code"]], 0) + 1
        for key, c in counts.items():
            if c["n"] >= 5 and c["differs"] / c["n"] >= 0.6:
                table[key] = max(c["verdict"], key=c["verdict"].get)
        (self.dir / f"{name}.json").write_text(json.dumps(table))
        return {"adapter": name, "steps": len(examples), "loss_first": 1.0, "loss_last": 0.5, "train_tokens": 0,
                "overfit_check": {"passed": True, "note": "mock"}, "wall_s": 0.0, "usd": 0.0}


# ---------------------------------------------------------------- Modal (Gemma, Qwen)


class ModalBackend:
    """Client for mvw/modal_app.py. Generation runs on a warm vLLM container per model; training
    runs as its own GPU function. Adapters live in the Modal volume 'mvw-adapters'."""

    backend = "modal"

    # deployed class and function per GPU type (mvw/modal_app.py); a model's GPU is owned.<family>.gpu in models.yaml
    BY_GPU = {"A100-80GB": ("Generator", "train_lora"), "L40S": ("GeneratorL40S", "train_lora_l40s")}

    def __init__(self, family: str, model_id: str, app_name: str = "mvw", gpu: str = "A100-80GB", trainer: str = "cold"):
        import modal
        self.family, self.model_id = family, model_id
        gen, train = self.BY_GPU[gpu]
        self.gen_cls = modal.Cls.from_name(app_name, gen)(model_id=model_id)
        self.train_fn = modal.Function.from_name(app_name, train)
        # trainer: warm keeps the base model loaded between trainings (A100-80GB only); see Trainer in mvw/modal_app.py
        self.warm = modal.Cls.from_name(app_name, "Trainer")(model_id=model_id) if trainer == "warm" else None

    def generate(self, convs, adapter=None, meta=None):
        out = []
        for i in range(0, len(convs), 2048):   # vLLM batches internally; large calls keep the GPU full
            out += self.gen_cls.generate.remote(convs[i:i + 2048], adapter)
        return out

    def train(self, examples, init_adapter, name, seed):
        if self.warm is not None:
            return self.warm.train.remote(examples, init_adapter, name, seed)
        return self.train_fn.remote(self.model_id, examples, init_adapter, name, seed)


# ---------------------------------------------------------------- Tinker (Inkling)


def _ready(x, method):
    """Tinker's create_* calls return futures that newer SDKs require you to resolve."""
    return x if hasattr(x, method) and not hasattr(x, "result") else (x.result() if hasattr(x, "result") else x)


class TinkerBackend:
    """Inkling 2 Mini on Tinker: LoRA training and sampling through the Tinker SDK. Free for
    accounts with a positive balance within rate limits (Dec 2026); conclusions still use the
    listed Tinker prices recorded in mvw/models.yaml."""

    backend = "tinker"

    def __init__(self, family: str, model_id: str, prices: dict, workdir: Path, lora_rank: int = 16,
                 lr: float = 1e-4, epochs: int = 2, batch: int = 16, max_tokens: int = 1200, template_kwargs: dict | None = None):
        import tinker
        self.tinker = tinker
        self.family, self.model_id, self.prices = family, model_id, prices
        self.service = tinker.ServiceClient()
        self.rank, self.lr, self.epochs, self.batch, self.max_tokens = lora_rank, lr, epochs, batch, max_tokens
        self.template_kwargs = template_kwargs or {}
        self.dir = Path(workdir) / "tinker"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.paths = {}  # adapter name -> {"state": tinker path, "sampler": tinker path}
        self._samplers = {}
        self._renderer = None
        idx = self.dir / "adapters.json"
        if idx.exists():
            self.paths = json.loads(idx.read_text())

    # Thinking Machines models have no Hugging Face tokenizer on Tinker (get_tokenizer raises): prompts are
    # rendered, and replies parsed, with the tml-renderers package. Same effort names as the model's chat template.
    EFFORT = {"none": 0.0, "minimal": 0.1, "low": 0.2, "medium": 0.7, "high": 0.9, "xhigh": 0.99, "max": 0.99}

    @property
    def renderer(self):
        if self._renderer is None:
            from tml_renderers import renderers
            eff = self.template_kwargs.get("reasoning_effort", "none")
            self._renderer = renderers.Inkling2(effort=self.EFFORT[eff] if isinstance(eff, str) else float(eff))
        return self._renderer

    def _msgs(self, conv):
        from tml_renderers import chat
        return chat.OpenAIMessage.from_openai_chat_dicts([{"role": m["role"], "content": m["content"]} for m in conv])

    def _prompt(self, conv):
        """(Tinker ModelInput, token count, parser) for a conversation, at the configured thinking effort."""
        from tml_renderers import tinker as tml_tinker
        spans, parser = self.renderer.render_for_completion(self._msgs(conv))
        mi = tml_tinker.token_spans_to_tinker_model_input(spans)
        return mi, len(mi.to_ints()), parser

    def _reply_text(self, parser, toks):
        """The model's answer text, without its thinking. A reply cut off mid-message (token limit) keeps
        whatever text was complete; if nothing parses, the raw decoded tokens are returned for the harness parser."""
        from tml_renderers import chat
        try:
            msgs = list(parser.parse_tokens(toks))
        except ValueError as e:
            msgs = [m for m, _ in (getattr(e, "completed", None) or [])]
            if getattr(e, "unfinished_message", None) is not None:
                msgs.append(e.unfinished_message)
        txt = "".join(m.content.text for m in msgs if isinstance(m.content, chat.Text))
        return txt if txt else self.renderer.tokenizer.decode(toks)

    def _sampler(self, adapter):
        if adapter not in self._samplers:
            if adapter is None:
                self._samplers[None] = _ready(self.service.create_sampling_client(base_model=self.model_id), "sample")
            else:
                self._samplers[adapter] = _ready(self.service.create_sampling_client(model_path=self.paths[adapter]["sampler"]), "sample")
        return self._samplers[adapter]

    def generate(self, convs, adapter=None, meta=None):
        T = self.tinker
        sc = self._sampler(adapter)
        params = T.types.SamplingParams(max_tokens=self.max_tokens, temperature=0.0,
                                        stop=[self.renderer.tokenizer.encode_special("content_model_end_sampling")])
        out = [None] * len(convs)
        pending = list(range(len(convs)))
        wait = 2.0
        while pending:
            futs, t0 = {}, time.time()
            for i in pending:
                mi, n, parser = self._prompt(convs[i])
                try:
                    futs[i] = (sc.sample(prompt=mi, num_samples=1, sampling_params=params), n, parser)
                except T.RateLimitError:
                    break
            nxt = [i for i in pending if i not in futs]
            for i, (f, n_in, parser) in futs.items():
                try:
                    seq = f.result().sequences[0]
                    t = getattr(seq, "tokens", None)
                    toks = [int(x) for x in (t if t is not None else seq.tokens_np)]
                    txt = self._reply_text(parser, toks)
                    usd = n_in / 1e6 * self.prices["input_per_m"] + len(toks) / 1e6 * self.prices["output_per_m"]
                    out[i] = {"text": txt, "input_tokens": n_in, "output_tokens": len(toks), "latency_s": time.time() - t0,
                              "gpu_s": 0.0, "usd": usd}
                except T.RateLimitError:
                    nxt.append(i)
            if nxt:
                time.sleep(wait); wait = min(60.0, wait * 2)
            else:
                wait = 2.0
            pending = nxt
        return out

    def _datum(self, ex):
        T = self.tinker
        from tml_renderers import tinker as tml_tinker
        conv = list(ex["messages"]) + [{"role": "assistant", "content": ex["target"]}]
        example = self.renderer.render_for_sft(self._msgs(conv))[-1]   # loss weights are 1 on the assistant turn only
        mi, w = tml_tinker.training_example_to_tinker_model_input_and_weights(example)
        full = mi.to_ints()
        return T.types.Datum(model_input=T.types.ModelInput.from_ints(full[:-1]),
                             loss_fn_inputs={"target_tokens": full[1:], "weights": [float(x) for x in w[1:]]}), len(full)

    def _loss(self, res):
        m = res.metrics or {}
        for k in ("loss:mean", "loss", "loss:sum"):
            if k in m:
                return float(m[k])
        return float("nan")

    def _new_client(self, seed):
        # all attention and MLP layers, not the unembedding, to match the Modal LoRA
        return _ready(self.service.create_lora_training_client(base_model=self.model_id, rank=self.rank, seed=seed,
                                                               train_mlp=True, train_attn=True, train_unembed=False), "forward_backward")

    def overfit_check(self, examples, seed):
        T = self.tinker
        tc = self._new_client(seed)
        data = [self._datum(e)[0] for e in examples[:8]]
        losses = []
        for _ in range(30):
            res = tc.forward_backward(data, "cross_entropy").result()
            tc.optim_step(adam_params=T.types.AdamParams(learning_rate=5e-4)).result()
            losses.append(self._loss(res))
        return {"passed": losses[-1] < 0.5 * losses[0], "first": losses[0], "last": losses[-1]}

    def train(self, examples, init_adapter, name, seed):
        T = self.tinker
        t0 = time.time()
        check = self.overfit_check(examples, seed)
        if not check["passed"]:
            raise RuntimeError(f"overfit-8 check failed for {name}: {check}")
        if init_adapter:
            tc = _ready(self.service.create_training_client_from_state_with_optimizer(self.paths[init_adapter]["state"]), "forward_backward")
        else:
            tc = self._new_client(seed)
        rnd = random.Random(seed)
        data = [self._datum(e) for e in examples]
        tokens = sum(n for _, n in data) * self.epochs
        losses, steps = [], 0
        for _ in range(self.epochs):
            rnd.shuffle(data)
            for i in range(0, len(data), self.batch):
                res = tc.forward_backward([d for d, _ in data[i:i + self.batch]], "cross_entropy").result()
                tc.optim_step(adam_params=T.types.AdamParams(learning_rate=self.lr)).result()
                losses.append(self._loss(res)); steps += 1
        state = tc.save_state(name).result().path
        sampler = tc.save_weights_for_sampler(name).result().path
        self.paths[name] = {"state": state, "sampler": sampler}
        (self.dir / "adapters.json").write_text(json.dumps(self.paths, indent=1))
        return {"adapter": name, "steps": steps, "loss_first": losses[0], "loss_last": losses[-1], "train_tokens": tokens,
                "overfit_check": check, "wall_s": time.time() - t0,
                "usd": tokens / 1e6 * self.prices["train_per_m"], "tinker_state": state, "tinker_sampler": sampler}

    def download(self, name: str, dest: Path) -> None:
        """Download a final adapter so we hold the weights ourselves (tinker CLI)."""
        import subprocess
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tinker", "checkpoint", "download", self.paths[name]["sampler"], "--output", str(dest)], check=True)


# ---------------------------------------------------------------- frontier APIs (arm E)


def _scrub(msg: str) -> str:
    """Error text that is safe to log: no key values, whether they came from the environment or a URL."""
    import re
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "TINKER_API_KEY", "HF_TOKEN"):
        v = os.environ.get(k)
        if v:
            msg = msg.replace(v, f"<{k}>")
    return re.sub(r"([?&](?:key|api_key|token)=)[^&\s)]+", r"\g<1><redacted>", msg)


class APIBackend:
    """Frontier models for arm E, through each provider's HTTP API. Prices per million tokens
    come from mvw/models.yaml, filled on the day of the run from each provider's pricing page."""

    backend = "api"
    KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google": "GEMINI_API_KEY"}

    @classmethod
    def has_key(cls, provider: str) -> bool:
        """False when the provider's key is not in the environment: that model is skipped, never scored on empty answers."""
        return bool(os.environ.get(cls.KEY_ENV[provider]))

    def __init__(self, provider: str, model_id: str, prices: dict, max_tokens: int = 1500, workers: int = 16,
                 thinking_budget: int | None = None, reasoning_effort: str | None = None):
        self.provider, self.model_id, self.family = provider, model_id, f"{provider}:{model_id}"
        self.prices, self.max_tokens, self.workers = prices, max_tokens, workers
        self.thinking_budget, self.reasoning_effort = thinking_budget, reasoning_effort

    def _one(self, conv):
        import requests
        t0 = time.time()
        sys_msg = conv[0]["content"]
        for attempt in range(6):
            try:
                if self.provider == "anthropic":
                    r = requests.post("https://api.anthropic.com/v1/messages", timeout=300, headers={
                        "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
                        # Current Claude models (Fable 5.x, Opus 5.x, Sonnet 5.x, Haiku 5.5) reject budget_tokens and
                        # non-default temperature with a 400: thinking is adaptive and its depth is set by effort.
                        json=({"model": self.model_id, "max_tokens": 16000, "system": sys_msg, "messages": conv[1:],
                               "thinking": {"type": "adaptive"}, "output_config": {"effort": self.reasoning_effort}}
                              if self.reasoning_effort else
                              {"model": self.model_id, "max_tokens": self.max_tokens + self.thinking_budget, "system": sys_msg,
                               "messages": conv[1:], "thinking": {"type": "enabled", "budget_tokens": self.thinking_budget}}
                              if self.thinking_budget else
                              {"model": self.model_id, "max_tokens": self.max_tokens, "system": sys_msg,
                               "messages": conv[1:], "temperature": 0}))
                    r.raise_for_status(); j = r.json()
                    txt = "".join(b.get("text", "") for b in j["content"] if b.get("type") == "text")
                    i_t, o_t = j["usage"]["input_tokens"], j["usage"]["output_tokens"]
                elif self.provider == "openai":
                    r = requests.post("https://api.openai.com/v1/responses", timeout=300, headers={
                        "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                        json={"model": self.model_id, "instructions": sys_msg, "input": conv[1:],
                              "max_output_tokens": self.max_tokens * 16,
                              **({"reasoning": {"effort": self.reasoning_effort}} if self.reasoning_effort else {})})
                    r.raise_for_status(); j = r.json()
                    txt = j.get("output_text") or "".join(c.get("text", "") for o in j.get("output", []) for c in o.get("content", []) or [])
                    i_t, o_t = j["usage"]["input_tokens"], j["usage"]["output_tokens"]
                elif self.provider == "google":
                    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent",
                                      timeout=300, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},  # header, never the URL: URLs end up in error messages and logs
                                      json={"systemInstruction": {"parts": [{"text": sys_msg}]},
                                            "contents": [{"role": "user", "parts": [{"text": conv[1]["content"]}]}],
                                            # Gemini 3+ sets thinking by level (reasoning_effort in models.yaml); older models by token budget
                                            "generationConfig": {"temperature": 0, **({"thinkingConfig": {"thinkingLevel": self.reasoning_effort}} if self.reasoning_effort
                                                                                      else {"thinkingConfig": {"thinkingBudget": self.thinking_budget}} if self.thinking_budget else {})}})
                    r.raise_for_status(); j = r.json()
                    txt = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
                    u = j.get("usageMetadata", {})
                    i_t, o_t = u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
                else:
                    raise ValueError(self.provider)
                usd = i_t / 1e6 * self.prices["input_per_m"] + o_t / 1e6 * self.prices["output_per_m"]
                return {"text": txt, "input_tokens": i_t, "output_tokens": o_t, "latency_s": time.time() - t0, "gpu_s": 0.0, "usd": usd}
            except Exception as e:  # retried, never scored as an answer
                err = _scrub(str(e))
                time.sleep(min(60, 2 ** attempt))
        return {"text": "", "input_tokens": 0, "output_tokens": 0, "latency_s": time.time() - t0, "gpu_s": 0.0, "usd": 0.0, "error": err}

    def generate(self, convs, adapter=None, meta=None):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(self.workers) as ex:
            outs = list(ex.map(self._one, convs))
        bad = [o["error"] for o in outs if o.get("error")]
        if bad:  # a call that failed six times is a broken key, quota or request: stop, never score it as an answer
            raise RuntimeError(f"{self.family}: {len(bad)} of {len(outs)} calls failed after retries: {bad[0][:300]}")
        return outs

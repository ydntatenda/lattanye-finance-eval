"""Model backends. Every backend returns one dict per task with the reply text, token
counts, latency and cost, so all models are logged the same way."""
from __future__ import annotations

import asyncio
import json
import random
import time

from .common import RESULTS, GateError, rng

MAX_TOKENS = 8192            # Qwen, thinking off
FRONTIER_MAX_TOKENS = 16000  # GPT-5.5: reasoning tokens count against this limit


def qwen_max_tokens(cfg: dict) -> int:
    """Qwen's output limit: config eval.qwen_max_tokens (v3: 16000, like GPT-5.5), else 8192 as in v1 and v2."""
    return int(cfg["eval"].get("qwen_max_tokens", MAX_TOKENS))


def with_fewshot(task: dict, shots: list[dict]) -> list[dict]:
    msgs = [task["messages"][0]]
    for s in shots:
        msgs += [s["messages"][1], {"role": "assistant", "content": s["target"]}]
    return msgs + [task["messages"][1]]


class VLLMBackend:
    """Base Qwen3.5-4B, optionally with the LoRA adapter. Batch inference with vLLM."""

    def __init__(self, cfg: dict, adapter_path: str | None = None, model_path: str | None = None):
        from vllm import LLM, SamplingParams
        from vllm.lora.request import LoRARequest

        self.cfg = cfg
        m = cfg["models"]["base_qwen"]
        # model_path is set when serving a merged adapter: the merged weights replace the base model
        common = dict(model=model_path or m["hf_id"], max_model_len=cfg["eval"]["max_model_len"], seed=cfg["seed"],
                      enable_lora=adapter_path is not None, max_lora_rank=cfg["train"]["lora_r"],
                      gpu_memory_utilization=0.9)
        # Qwen3.5-4B is multimodal; run it in language-model-only mode so the vision encoder is skipped.
        try:
            self.llm = LLM(**common, language_model_only=True)
            self.mode = "language-model-only"
        except TypeError as e:
            if "language_model_only" not in str(e):
                raise
            # older engine without that argument: the equivalent is allowing zero images and videos
            self.llm = LLM(**common, limit_mm_per_prompt={"image": 0, "video": 0})
            self.mode = "multimodal inputs disabled (limit_mm_per_prompt=0)"
        print(f"vLLM loaded {model_path or m['hf_id']} in {self.mode} mode")
        self.params = SamplingParams(temperature=cfg["eval"]["temperature"], max_tokens=qwen_max_tokens(cfg), seed=cfg["seed"])
        self.lora = LoRARequest("lattanye", 1, adapter_path) if adapter_path else None
        self.kwargs = m.get("chat_template_kwargs") or {}
        self.tok = self.llm.get_tokenizer()

    def check_lengths(self, tasks: list[dict]) -> None:
        limit = self.cfg["eval"]["max_model_len"] - qwen_max_tokens(self.cfg)
        too_long = []
        for t in tasks:
            ids = self.tok.apply_chat_template(t["messages"], add_generation_prompt=True, tokenize=True, **self.kwargs)
            if len(ids) > limit:
                too_long.append((t["task_id"], len(ids)))
        if too_long:
            raise GateError(f"{len(too_long)} tasks exceed the context limit of {limit} prompt tokens, e.g. {too_long[:5]}. "
                            "Rebuild those task types with smaller inputs rather than dropping tasks.")

    def run(self, tasks: list[dict], fewshot=None) -> list[dict]:
        convs = [t["messages"] for t in tasks]
        t0 = time.time()
        outs = self.llm.chat(convs, self.params, lora_request=self.lora, use_tqdm=True,
                             chat_template_kwargs=self.kwargs)
        wall = time.time() - t0
        per_task_usd = self.cfg["models"]["gpu"]["usd_per_hour"] * wall / 3600 / max(1, len(tasks))
        return [{
            "task_id": t["task_id"], "text": o.outputs[0].text,
            "input_tokens": len(o.prompt_token_ids), "output_tokens": len(o.outputs[0].token_ids),
            "latency_s": wall / len(tasks), "latency_note": "batch wall time / tasks",
            "cost_usd": per_task_usd, "error": "", "finish_reason": o.outputs[0].finish_reason or "",
        } for t, o in zip(tasks, outs)]


API_ATTEMPTS = 8
API_CONCURRENCY = 4


class OpenAIBackend:
    def __init__(self, cfg: dict):
        from openai import AsyncOpenAI

        self.cfg = cfg
        f = cfg["models"]["frontier"]
        self.model = f["openai_model"]
        self.p_in = f["usd_per_1m_input_tokens"] / 1e6
        self.p_out = f["usd_per_1m_output_tokens"] / 1e6
        self.client = AsyncOpenAI()
        self.temperature_supported = True
        self.reasoning_effort = cfg["eval"]["frontier_reasoning_effort"]
        self.spend_path = RESULTS / "openai_spend.json"

    def spent(self) -> float:
        return json.loads(self.spend_path.read_text())["usd"] if self.spend_path.exists() else 0.0

    def _record_spend(self, usd: float) -> None:
        RESULTS.mkdir(exist_ok=True)
        self.spend_path.write_text(json.dumps({"usd": self.spent() + usd}))

    def check_budget(self, tasks: list[dict], fewshot_chars: int = 0) -> None:
        chars = sum(len(json.dumps(t["messages"])) + fewshot_chars for t in tasks)
        est = chars / 3.5 * self.p_in + len(tasks) * 5000 * self.p_out  # reasoning output is the larger cost
        cap = self.cfg["budget"]["max_openai_usd"]
        if self.spent() + est > cap:
            raise GateError(f"OpenAI budget: spent ${self.spent():.2f}, this run estimated ${est:.2f}, cap ${cap}. "
                            "Raise budget.max_openai_usd in config.yaml to continue.")

    async def _one(self, sem, task, msgs):
        async with sem:
            kw = {"model": self.model, "messages": msgs, "max_completion_tokens": FRONTIER_MAX_TOKENS,
                  "reasoning_effort": self.reasoning_effort, "response_format": {"type": "json_object"}}
            if self.temperature_supported:
                kw["temperature"] = self.cfg["eval"]["temperature"]
            for attempt in range(API_ATTEMPTS):
                t0 = time.time()
                try:
                    r = await self.client.chat.completions.create(**kw)
                    u = r.usage
                    cost = u.prompt_tokens * self.p_in + u.completion_tokens * self.p_out
                    self._record_spend(cost)
                    return {"task_id": task["task_id"], "text": r.choices[0].message.content or "",
                            "input_tokens": u.prompt_tokens, "output_tokens": u.completion_tokens,
                            "latency_s": time.time() - t0, "latency_note": "per request",
                            "cost_usd": cost, "error": "", "finish_reason": r.choices[0].finish_reason or ""}
                except Exception as e:  # noqa: BLE001
                    msg = str(e)
                    if "reasoning_effort" in msg:
                        raise GateError(f"the API rejected reasoning_effort={self.reasoning_effort}; "
                                        "not dropping it silently, because the report states the setting") from e
                    if "temperature" in msg and "temperature" in kw:
                        self.temperature_supported = False
                        kw.pop("temperature")
                        continue
                    if attempt == API_ATTEMPTS - 1:
                        return {"task_id": task["task_id"], "text": "", "input_tokens": 0, "output_tokens": 0,
                                "latency_s": 0.0, "latency_note": "", "cost_usd": 0.0, "error": msg[:300],
                                "finish_reason": "error"}
                    # rate limits (429) and server errors get a longer wait than other failures
                    wait = min(90, 5 * 2 ** attempt) if ("429" in msg or "Rate limit" in msg or "50" in msg[:20]) else 2 ** attempt
                    await asyncio.sleep(wait + random.random())

    def run(self, tasks: list[dict], fewshot: dict[str, list[dict]] | None = None) -> list[dict]:
        shots_chars = 0
        if fewshot:
            shots_chars = max(sum(len(s["messages"][1]["content"]) + len(s["target"]) for s in v) for v in fewshot.values())
        self.check_budget(tasks, shots_chars)

        async def go():
            sem = asyncio.Semaphore(API_CONCURRENCY)
            jobs = []
            for t in tasks:
                msgs = with_fewshot(t, fewshot[t["task_type"]]) if fewshot else t["messages"]
                jobs.append(self._one(sem, t, msgs))
            return await asyncio.gather(*jobs)

        return asyncio.run(go())


class MockBackend:
    """Dry runs only. Returns the gold answer for some tasks and junk for others.
    Its rows go to results_dryrun/ and the report refuses to include them."""

    def __init__(self, cfg: dict, name: str, accuracy: float):
        self.cfg, self.name, self.accuracy = cfg, name, accuracy

    def run(self, tasks: list[dict], fewshot=None) -> list[dict]:
        out = []
        for t in tasks:
            r = rng(0, self.name, t["task_id"])
            text = t["target"] if r.random() < self.accuracy else '{"reason": "unsure"}'
            out.append({"task_id": t["task_id"], "text": text, "input_tokens": len(t["messages"][1]["content"]) // 4,
                        "output_tokens": 60, "latency_s": 0.01, "latency_note": "mock",
                        "cost_usd": 0.0001 if "gpt" in self.name else 0.00001, "error": "",
                        "finish_reason": "length" if r.random() < 0.05 else "stop"})
        return out

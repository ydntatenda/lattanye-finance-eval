"""Run on the day: list the newest candidate models so nobody can ask why an old one was used.
Prints candidates and writes mvw/models_candidates.json. A person (or Claude Code) then fills
mvw/models.yaml, including each price and the page it came from.

  HF_TOKEN=... ANTHROPIC_API_KEY=... [OPENAI_API_KEY=... GEMINI_API_KEY=...] python -m mvw.pick_models
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent


def hf_candidates(author: str, search: str, lo=3.5e9, hi=10.5e9, limit=60):
    h = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}"} if os.environ.get("HF_TOKEN") else {}
    r = requests.get("https://huggingface.co/api/models", headers=h, timeout=60,
                     params={"author": author, "search": search, "sort": "createdAt", "direction": -1, "limit": limit})
    r.raise_for_status()
    out = []
    for m in r.json():
        mid = m["id"]
        info = requests.get(f"https://huggingface.co/api/models/{mid}", headers=h, timeout=60).json()
        total = (info.get("safetensors") or {}).get("total")
        tags = info.get("tags", [])
        cfg = info.get("config") or {}
        moe = any("moe" in str(x).lower() for x in [cfg.get("model_type"), *(cfg.get("architectures") or [])])
        if total and lo <= total <= hi:
            out.append({"id": mid, "params_b": round(total / 1e9, 2), "created": info.get("createdAt"),
                        "moe": moe, "license": next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), None),
                        "instruct_hint": any(k in mid.lower() for k in ("-it", "instruct", "chat")) or "conversational" in tags})
    return out


def provider_models():
    out = {}
    if os.environ.get("ANTHROPIC_API_KEY"):
        r = requests.get("https://api.anthropic.com/v1/models", timeout=60, params={"limit": 100},
                         headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        out["anthropic"] = [{"id": m["id"], "created": m.get("created_at")} for m in r.json().get("data", [])]
    if os.environ.get("OPENAI_API_KEY"):
        r = requests.get("https://api.openai.com/v1/models", timeout=60, headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
        out["openai"] = sorted(({"id": m["id"], "created": m.get("created")} for m in r.json().get("data", [])), key=lambda m: -(m["created"] or 0))
    if os.environ.get("GEMINI_API_KEY"):
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", timeout=60, params={"key": os.environ["GEMINI_API_KEY"], "pageSize": 200})
        out["google"] = [{"id": m["name"].split("/")[-1], "display": m.get("displayName")} for m in r.json().get("models", [])]
    return out


if __name__ == "__main__":
    c = {"gemma": hf_candidates("google", "gemma"), "qwen": hf_candidates("Qwen", "Qwen"),
         "inkling": hf_candidates("thinkingmachines", "Inkling", lo=1e9, hi=40e9), "providers": provider_models()}
    (ROOT / "mvw" / "models_candidates.json").write_text(json.dumps(c, indent=1))
    for k in ("gemma", "qwen", "inkling"):
        print(f"\n{k}: newest first")
        for m in c[k][:12]:
            print(f"  {m['created']}  {m['id']}  {m['params_b']}B  moe={m['moe']}  licence={m['license']}  instruct={m['instruct_hint']}")
    print("\nprovider models written to mvw/models_candidates.json")

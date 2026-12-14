"""Headroom pilot (hour 1): 50 reviewed-stream cases from round 1, never held-out ones. Every
owned base model and every configured frontier model answers them with the best harness and no
memory. Pre-registered gates, fixed 2026-12-14:
  - every owned base model scores at least 70% on written-rule items (else the harness or parsing is broken)
  - no frontier model scores above 90% on hidden-practice items (else the hidden practice is guessable)
If a gate fails, the run stops and reports why."""
from __future__ import annotations

import json
from pathlib import Path

from . import harness
from .reviewer import strip


def score(cases, outs):
    w = h = nw = nh = 0
    for c, o in zip(cases, outs):
        v = harness.parse(o.get("text", ""), c)["verdicts"]
        for l in c["lines"]:
            ok = v.get(l["item_code"]) == l["verdict"]
            if l["item_kind"] == "hidden":
                nh += 1; h += ok
            else:
                nw += 1; w += ok
    n = max(1, len(outs))
    errs = [o["error"] for o in outs if o.get("error")]
    return {"written_acc": w / max(1, nw), "hidden_acc": h / max(1, nh), "n_written": nw, "n_hidden": nh,
            # real usage on these calls, for the spend estimate (step 6 of the runbook)
            "calls": len(outs), "errors": len(errs), "first_error": errs[0][:300] if errs else "",
            "mean_input_tokens": sum(o.get("input_tokens", 0) for o in outs) / n,
            "mean_output_tokens": sum(o.get("output_tokens", 0) for o in outs) / n,
            "usd_per_call": sum(o.get("usd", 0.0) for o in outs) / n, "mean_latency_s": sum(o.get("latency_s", 0.0) for o in outs) / n,
            "gpu_s_per_call": sum(o.get("gpu_s", 0.0) for o in outs) / n}


def run_pilot(cfg: dict, data_root: Path, out: Path) -> dict:
    from .backends import APIBackend
    from .run import make_backend
    out.mkdir(parents=True, exist_ok=True)
    cases = [json.loads(l) for l in open(data_root / "stream" / "round_1.jsonl")][:50]
    convs = [harness.prompt(strip(c)) for c in cases]
    res, fails = {}, []
    for fam, m in cfg["owned"].items():
        b = make_backend(m["backend"], fam, cfg, out / fam)
        res[fam] = score(cases, b.generate(convs))
        if res[fam]["written_acc"] < 0.70:
            fails.append(f"{fam} written-rule accuracy {res[fam]['written_acc']:.1%} < 70%")
    for key, f in cfg["frontier"].items():
        if "FILL" in (str(f["model_id"]), str(f["input_per_m"])):
            continue
        if f.get("skip"):
            res[key] = {"skipped": f["skip"]}
            continue
        if not APIBackend.has_key(f["provider"]):
            res[key] = {"skipped": f"no key for {f['provider']}"}
            continue
        b = APIBackend(f["provider"], f["model_id"], {"input_per_m": float(f["input_per_m"]), "output_per_m": float(f["output_per_m"])},
                   thinking_budget=f.get("thinking_budget"), reasoning_effort=f.get("reasoning_effort"))
        try:
            res[key] = score(cases, b.generate(convs))
        except RuntimeError as e:   # calls failed after retries: report it, score nothing
            res[key] = {"failed": str(e)}
            fails.append(str(e))
            continue
        if res[key]["hidden_acc"] > 0.90:
            fails.append(f"{key} hidden-practice accuracy {res[key]['hidden_acc']:.1%} > 90%")
    report = {"results": res, "gate_failures": fails, "passed": not fails}
    (out / "pilot.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return report

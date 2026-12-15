"""Pilot: the first 50 reviewed-stream cases, never held-out ones, answered by an owned base model
with the best harness and no memory. One gate, fixed in advance:

  - the base model scores at least 70% on written-rule lines (else the harness or the parser is broken)

Version 1 also gated on hidden items. That gate was a tautology (a hidden item is by definition a
line where the written-rule verdict is wrong) and is gone. The pilot reports the share of hidden
items per kind of rule, the calls per hour and the reply sizes. Its replies go into the run's
cache, so the run itself does not ask for them again.

  python -m mvw.pilot --backend tinker --family inkling --seed 0
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import yaml

from . import data, harness
from .cache import CachedBackend
from .reviewer import strip
from .run import ROOT, WRITTEN_GATE, make_backend


def run_pilot(backend, data_root: Path, seed: int, out: Path, n: int = 50) -> dict:
    stream = data.load_stream(data_root, seed)
    cases = [c for r in sorted(stream) for c in stream[r]][:n]
    t0, before = time.time(), backend.calls
    outs = backend.generate([harness.prompt(strip(c)) for c in cases])
    wall, made = time.time() - t0, backend.calls - before
    w = nw = 0
    kinds: dict[str, list[int]] = {}
    for c, o in zip(cases, outs):
        v = harness.parse(o.get("text", ""), c)["verdicts"]
        for l in c["lines"]:
            if l["role"] != "hidden":
                nw += 1; w += v.get(l["item_code"]) == l["verdict"]
            if l["kind"]:
                k = kinds.setdefault(l["kind"], [0, 0])
                k[0] += l["role"] == "hidden"; k[1] += 1
    lines = sum(len(c["lines"]) for c in cases)
    acc = w / max(1, nw)
    rep = {"cases": len(cases), "written_rule_accuracy": round(acc, 4), "gate": WRITTEN_GATE, "passed": acc >= WRITTEN_GATE,
           "hidden_share_by_kind": {k: {"hidden": v[0], "in_scope": v[1], "share_of_all_lines": round(v[0] / lines, 4)} for k, v in sorted(kinds.items())},
           "calls_made": made, "wall_s": round(wall, 1), "calls_per_hour": round(3600 * made / wall) if made and wall > 0 else None,
           "mean_input_tokens": sum(o.get("input_tokens", 0) for o in outs) / len(outs),
           "mean_output_tokens": sum(o.get("output_tokens", 0) for o in outs) / len(outs),
           "usd_per_call": sum(o.get("usd", 0.0) for o in outs) / len(outs)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "pilot.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    if not rep["passed"]:
        raise SystemExit(f"pilot gate failed: written-rule accuracy {acc:.1%} is under {WRITTEN_GATE:.0%}")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="mock", choices=["mock", "tinker", "modal"])
    ap.add_argument("--family", default="inkling")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--results", default=str(ROOT / "mvw_results"))
    ap.add_argument("--data-root", default=str(ROOT / "mvw_data"))
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(open(ROOT / "mvw" / "models.yaml")) if a.backend != "mock" else {}
    base = Path(a.results) / a.family / f"seed{a.seed}"
    run_pilot(CachedBackend(make_backend(a.backend, a.family, cfg, base), base / "cache"), Path(a.data_root), a.seed, base)


if __name__ == "__main__":
    main()

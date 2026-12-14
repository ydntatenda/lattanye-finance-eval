"""Spawn every run on Modal, detached, after the pilot passes. Your machine can sleep.

  python -m mvw.launch --pilot-only     # hour 1: the headroom pilot
  python -m mvw.launch                  # stage 1: Gemma, Inkling and the frontier jobs
  python -m mvw.launch --stage 2        # stage 2: Qwen, identical design; only if stage 1 disagrees (PLAN.md)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import modal
import yaml

ROOT = Path(__file__).resolve().parent.parent


def check(cfg):
    bad = []
    def walk(x, p=""):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, f"{p}{k}.")
        elif isinstance(x, str) and "FILL" in x and not p.startswith("frontier."):
            bad.append(p.rstrip("."))
    walk(cfg)
    if bad:
        raise SystemExit("models.yaml still has FILL values: " + ", ".join(bad))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot-only", action="store_true")
    ap.add_argument("--stage", type=int, default=1, choices=[1, 2])
    a = ap.parse_args()
    cfg = yaml.safe_load(open(ROOT / "mvw" / "models.yaml"))
    check(cfg)
    if a.pilot_only:
        print(json.dumps(modal.Function.from_name("mvw", "pilot").remote(), indent=1))
        return
    orchs = {False: modal.Function.from_name("mvw", "orchestrate"), True: modal.Function.from_name("mvw", "orchestrate_light")}
    calls = []
    fams = cfg["run"]["stages"][a.stage]
    for fam, m in cfg["owned"].items():
        if fam not in fams:
            print(f"not in stage {a.stage}: {fam}"); continue
        curve = cfg["run"]["tinker_curve"] if m["backend"] == "tinker" else "0,1,2,3,4,5,6"
        for s in cfg["run"]["seeds"]:
            calls.append({"job": f"{fam}-s{s}", "id": orchs[m["backend"] == "tinker"].spawn(fam, s, cfg["run"]["noise"], "ABCD", curve).object_id})
        cc = cfg["run"]["clean_condition"]
        for s in cc["seeds"]:
            calls.append({"job": f"{fam}-s{s}-clean", "id": orchs[m["backend"] == "tinker"].spawn(fam, s, cc["noise"], cc["arms"], "0,6").object_id})
    fr = modal.Function.from_name("mvw", "frontier")
    for key, f in (cfg["frontier"].items() if a.stage == 1 else []):   # arm E uses Gemma's memory: stage 1 only
        if "FILL" in (str(f["model_id"]), str(f["input_per_m"])):
            print(f"skipping {key}: not configured"); continue
        if f.get("skip"):
            print(f"skipping {key}: {f['skip']}"); continue
        seeds = f.get("seeds", cfg["run"]["seeds"])  # per-model seed list in models.yaml
        calls.append({"job": f"frontier-{key}", "seeds": seeds, "id": fr.spawn(key, seeds, cfg["run"]["noise"]).object_id})
    (ROOT / "mvw_results").mkdir(exist_ok=True)
    (ROOT / "mvw_results" / f"LAUNCH_stage{a.stage}.json").write_text(json.dumps(calls, indent=1))
    print(json.dumps(calls, indent=1))


if __name__ == "__main__":
    main()

"""Modal spend estimate from measured rates (mvw/timings/, 2026-12-14).  python mvw/estimate.py [mvw/timings/l40s_gemma.json]
 Low/high bracket the idle-and-reload overhead, which is not measured."""
import json, sys
FULL = {"A": 3300, "B": 16140, "C": 4600, "D": 17356}; CLEAN = {"A": 3300, "B": 7222, "C": 0, "D": 7820}   # calls per run (dry run)
TR_FULL, TR_CLEAN = (10, 5500), (3, 2500)                                                             # trainings, examples
def run_gpu_s(m, calls, tr, ov):
    gen = (calls["A"] + 1.15 * calls["B"]) * m["base"] + calls["C"] * m["adpt"] + 1.15 * calls["D"] * (0.25 * m["base"] + 0.75 * m["adpt"])
    idle = ov * (12 * 180 + 12 * m["load"]) * (sum(calls.values()) / sum(FULL.values()))
    train = tr[1] * 2 * m["pass"] + tr[0] * m["fixed"]
    return gen, idle, train
def family(m, seeds, clean, ov):
    g = i = t = 0.0
    for calls, tr, n in ((FULL, TR_FULL, seeds), (CLEAN, TR_CLEAN, 1 if clean else 0)):
        a, b, c = run_gpu_s(m, calls, tr, ov); g += n * a; i += n * b; t += n * c
    return {"gen_h": g / 3600, "idle_h": i / 3600, "train_h": t / 3600, "usd": (g + i + t) / 3600 * m["usd_h"]}
def total(gemma, qwen, q_seeds=3, q_clean=True, cpu=(5.0, 9.0)):
    out = []
    for ov, c in ((0.5, cpu[0]), (1.0, cpu[1])):
        G = family(gemma, 3, True, ov); Q = family(qwen, q_seeds, q_clean, ov)
        out.append((G, Q, G["usd"] + Q["usd"] + c))
    return out
A100, L40S = 2.6892, 1.9908
gemma_a100 = {"base": 44.1 / 512, "adpt": 19.8 / 512, "pass": 0.457, "fixed": 286, "load": 60, "usd_h": A100}
qwen_a100 = {"base": 78.3 / 512, "adpt": 56.9 / 512, "pass": 0.441, "fixed": 505, "load": 90, "usd_h": A100}
def show(label, gemma, qwen, **kw):
    lo, hi = total(gemma, qwen, **kw)
    f = lambda x: f"{x['usd']:.1f} (gen {x['gen_h']:.1f}h, idle {x['idle_h']:.1f}h, train {x['train_h']:.1f}h)"
    print(f"{label}: ${lo[2]:.0f} to ${hi[2]:.0f} | gemma {f(lo[0])} .. {hi[0]['usd']:.1f} | qwen {f(lo[1])} .. {hi[1]['usd']:.1f}")
if __name__ == "__main__":
    gl = dict(gemma_a100)
    if len(sys.argv) > 1:
        j = json.load(open(sys.argv[1]))["gemma"]; smoke_fixed_s = float(sys.argv[2]) if len(sys.argv) > 2 else None
        gl = {"base": j["gen_base_warm"]["gpu_s_total"] / 512, "adpt": j["gen_adapter"]["gpu_s_total"] / 512, "usd_h": L40S, "load": 60,
              # no 16-example run on the L40S: scale the A100 per-pass and fixed costs by the ratio of the two 128-example runs
              "pass": 0.457 * j["train"]["wall_s"] / 285.2, "fixed": 168 * j["train"]["wall_s"] / 285.2 + (j["train"]["outer_wall_s"] - j["train"]["wall_s"])}
        print("gemma on L40S rates:", {k: round(v, 4) for k, v in gl.items()})
    else:
        gl["usd_h"] = L40S; print("gemma on L40S: assuming A100 speed (not yet measured)")
    show("0. both on A100-80GB          ", gemma_a100, qwen_a100)
    show("1. Gemma on L40S              ", gl, qwen_a100)
    show("2. + no Qwen clean condition  ", gl, qwen_a100, q_clean=False)
    show("3. + Qwen on 2 seeds          ", gl, qwen_a100, q_clean=False, q_seeds=2)

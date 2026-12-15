"""Results for version 2.1: every number in REPORT.md comes from the rows files.

  python -m mvw.analyze --results mvw_results            # real runs
  python -m mvw.analyze --results mvw_dry --allow-mock   # dry run (numbers mean nothing)

Pre-registered in mvw/PLAN_V2.md. The score is scope-balanced accuracy: for one rule, the mean of
accuracy on its hidden items and accuracy on its look-alike controls; pooled results average over
rules (the rule is the unit). Intervals are 95% cluster bootstraps over statements (2,000 draws).
P1 is the only confirmatory test; S1 to S5 are estimates with intervals, with no pass or fail.
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

B = 2000
POOLS = {"K1": ["K1"], "K2": ["K2"], "K3": ["K3"], "K2+K3": ["K2", "K3"], "K4": ["K4"], "all": ["K1", "K2", "K3", "K4"]}
ARM_NAMES = {"A": "A (no memory, no adapter)", "B": "B (memory)", "C": "C (adapter)", "D": "D-prime (memory and adapter)",
             "R": "R (routed: memory, weights only where memory fails)",
             "F": "frontier with its own memory", "ORA": "oracle memory", "TAB": "trees", "WR": "written rules exactly", "OPP": "always the opposite"}
S5_RULE = "K1b"
FINAL = 6


def load(results: Path, allow_mock: bool) -> pd.DataFrame:
    files = sorted(glob.glob(str(results / "**" / "rows.csv.gz"), recursive=True))
    if not files:
        raise SystemExit(f"no rows.csv.gz under {results}")
    df = pd.concat([pd.read_csv(f, dtype={"item_code": str, "rule": str, "kind": str, "role": str, "dose": str, "source_family": str},
                                keep_default_na=False) for f in files], ignore_index=True)
    if (df["backend"] == "mock").any() and not allow_mock:
        raise SystemExit("mock rows found: this report refuses them (dry runs only, with --allow-mock)")
    df["cluster"] = df["seed"].astype(str) + ":" + df["statement_id"]
    return df


def costs(results: Path) -> list[dict]:
    out = []
    for f in sorted(glob.glob(str(results / "**" / "cost.json"), recursive=True)):
        out.append({"path": str(Path(f).parent.relative_to(results)), **json.loads(Path(f).read_text())})
    return out


# ---------------------------------------------------------------- scope-balanced accuracy


def _tables(d: pd.DataFrame, kinds, clusters: list[str], rules_: list[str]):
    """Per cluster and rule: correct and count, for hidden items and for controls."""
    d = d[d.kind.isin(kinds) & d.role.isin(["hidden", "control"])]
    ci = {c: i for i, c in enumerate(clusters)}
    ri = {r: i for i, r in enumerate(rules_)}
    t = np.zeros((4, len(clusters), len(rules_)))
    g = d.groupby(["cluster", "rule", "role"])["correct"].agg(["sum", "count"]).reset_index()
    for c, r, role, s, n in g.itertuples(index=False):
        if c in ci and r in ri:
            k = 0 if role == "hidden" else 2
            t[k, ci[c], ri[r]] += s; t[k + 1, ci[c], ri[r]] += n
    return t


def _sba(t, w=None):
    """Mean over rules of (hidden accuracy + control accuracy) / 2. w: draws x clusters weights."""
    if w is None:
        w = np.ones((1, t.shape[1]))
    hs, hn, cs, cn = (w @ t[i] for i in range(4))
    ok = (hn > 0) & (cn > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        per = np.where(ok, (hs / np.where(hn > 0, hn, 1) + cs / np.where(cn > 0, cn, 1)) / 2, np.nan)
    return 100 * np.nanmean(per, axis=1) if ok.any() else np.full(w.shape[0], np.nan)


def sba_point(d: pd.DataFrame, kinds) -> float:
    cl = sorted(set(d.cluster)) if "cluster" in d else sorted(set(d.statement_id))
    if "cluster" not in d:
        d = d.assign(cluster=d.statement_id)
    rl = sorted(set(d[d.kind.isin(kinds)].rule) - {""})
    return float(_sba(_tables(d, kinds, cl, rl))[0]) if rl else float("nan")


def boot(frames: list[pd.DataFrame], kinds, stat, seed=0):
    """Point estimate and 95% interval of stat(sba of each frame), resampling statements (the same
    draw for every frame, so differences are paired). Only rules present in every frame count."""
    frames = [f[f.kind.isin(kinds)] for f in frames]
    if any(not len(f) for f in frames):
        return (np.nan, np.nan, np.nan)
    cl = sorted(set.intersection(*[set(f.cluster) for f in frames]))
    rl = sorted(set.intersection(*[set(f.rule) for f in frames]) - {""})
    if not cl or not rl:
        return (np.nan, np.nan, np.nan)
    ts = [_tables(f, kinds, cl, rl) for f in frames]
    point = stat(*[_sba(t) for t in ts])[0]
    rnd = np.random.default_rng(seed)
    w = rnd.multinomial(len(cl), np.ones(len(cl)) / len(cl), size=B).astype(float)
    draws = stat(*[_sba(t, w) for t in ts])
    lo, hi = np.nanpercentile(draws, [2.5, 97.5])
    return (float(point), float(lo), float(hi))


def fmt_ci(t):
    return "n/a" if t is None or np.isnan(t[0]) else f"{t[0]:+.1f} [{t[1]:+.1f}, {t[2]:+.1f}]"


def fmt_lv(t):
    return "n/a" if t is None or np.isnan(t[0]) else f"{t[0]:.1f} [{t[1]:.1f}, {t[2]:.1f}]"


def pick(df, family, mode, arm, checkpoint=FINAL, cases="all"):
    d = df[(df.family == family) & (df["mode"] == mode) & (df.arm == arm) & (df.eval_cases == cases)]
    if arm in ("A", "WR", "OPP", "ORA"):
        return d[d.checkpoint == 0]
    return d[d.checkpoint == checkpoint]


def on_subset(df, d):
    """Rows of d restricted to the 200-case subset (to compare with arms scored only there)."""
    sub = set(df[df.eval_cases == "subset"].case_id)
    return d[d.case_id.isin(sub)]


# ---------------------------------------------------------------- the pre-registered analysis


def p1(df, family):
    """P1: verdict_only, pooled over the K2 and K3 rules, D-prime minus B. Verdicts fixed in advance."""
    e = boot([pick(df, family, "verdict_only", "D"), pick(df, family, "verdict_only", "B")], POOLS["K2+K3"], lambda d, b: d - b)
    if np.isnan(e[0]):
        verdict = "not run"
    elif e[1] > 0:
        verdict = "weights add"
    elif e[2] < 5:
        verdict = "no meaningful gain"
    else:
        verdict = "undetermined"
    return {"estimate": e, "verdict": verdict}


def analyse(df):
    out = {}
    owned = sorted(f for f in set(df.family) if (df[df.family == f].arm == "D").any())
    modes = [m for m in ("stated", "verdict_only") if m in set(df["mode"])]
    for fam in owned:
        r = {"P1": p1(df, fam), "levels": {}, "S1": {}, "S2": {}, "S3": {}, "S4": {}, "S5": {}, "R1": {}, "references": {}, "midpoint": {}, "checks": {}}
        for mode in modes:
            arms = {a: pick(df, fam, mode, a) for a in ("A", "B", "C", "D", "R", "TAB", "WR", "OPP")}
            # levels by kind: scope-balanced accuracy, and its two halves
            lv = {}
            for a, d in arms.items():
                for pool, kinds in POOLS.items():
                    x = d[d.kind.isin(kinds)]
                    lv[f"{a}|{pool}"] = {"sba": boot([d], kinds, lambda v: v),
                                         "hidden_acc": 100 * x[x.role == "hidden"].correct.mean() if len(x) else np.nan,
                                         "control_acc": 100 * x[x.role == "control"].correct.mean() if len(x) else np.nan,
                                         "hidden_n": int((x.role == "hidden").sum()), "control_n": int((x.role == "control").sum()),
                                         "rules": int(x[x.role.isin(["hidden", "control"])].rule.nunique())}
            r["levels"][mode] = lv
            # reference lines on the 200-case subset, where the oracle was scored
            ora = pick(df, fam, mode, "ORA", cases="subset")
            r["references"][mode] = {a: {pool: boot([on_subset(df, d) if a != "ORA" else d], kinds, lambda v: v) for pool, kinds in POOLS.items()}
                                     for a, d in {**{a: arms[a] for a in ("A", "B", "C", "D", "TAB", "OPP")}, "ORA": ora}.items()}
            r["midpoint"][mode] = {a: {pool: boot([pick(df, fam, mode, a, 3, "subset")], kinds, lambda v: v) for pool, kinds in POOLS.items()} for a in ("B", "C", "D")}
            # S1: C minus B by kind and by rule
            s1 = {"by_kind": {pool: boot([arms["C"], arms["B"]], kinds, lambda c, b: c - b) for pool, kinds in POOLS.items()}, "by_rule": []}
            for rule in sorted(set(arms["B"][arms["B"].kind.isin(["K1", "K2", "K3"])].rule) - {""}):
                c_, b_ = arms["C"][arms["C"].rule == rule], arms["B"][arms["B"].rule == rule]
                kind = b_.kind.iloc[0]
                s1["by_rule"].append({"rule": rule, "kind": kind, "seen": int(b_.seen.max()),
                                      "B": boot([b_], [kind], lambda v: v), "C": boot([c_], [kind], lambda v: v),
                                      "D": boot([arms["D"][arms["D"].rule == rule]], [kind], lambda v: v),
                                      "A": boot([arms["A"][arms["A"].rule == rule]], [kind], lambda v: v),
                                      "TAB": boot([arms["TAB"][arms["TAB"].rule == rule]], [kind], lambda v: v),
                                      "C_minus_B": boot([c_, b_], [kind], lambda c, b: c - b)})
            r["S1"][mode] = s1
            # S2: K4 dose-response
            s2 = []
            for dose in sorted(set(arms["B"][arms["B"].kind == "K4"].dose) - {""}, key=int):
                row = {"dose": int(dose)}
                for a in ("A", "B", "C", "D"):
                    x = arms[a][(arms[a].kind == "K4") & (arms[a].dose == dose)]
                    h, c = x[x.role == "hidden"], x[x.role == "control"]
                    row[a] = {"hidden_acc": 100 * h.correct.mean() if len(h) else np.nan, "false_exception_rate": 100 * (1 - c.correct.mean()) if len(c) else np.nan,
                              "hidden_n": len(h), "control_n": len(c), "exceptions": int(h.rule.nunique())}
                s2.append(row)
            r["S2"][mode] = s2
            # S3: D-prime minus the better of B and C, pooled once over all in-scope items, margin 5
            e = boot([arms["D"], arms["B"], arms["C"]], POOLS["all"], lambda d, b, c: d - np.maximum(b, c))
            r["S3"][mode] = {"estimate": e, "non_inferior_at_5": bool(e[1] > -5) if not np.isnan(e[0]) else None}
            # S4: D-prime against each frontier arm
            s4 = []
            for ff in sorted(set(df[(df.arm == "F") & (df["mode"] == mode) & (df.source_family == fam)].family)):
                f_ = pick(df, ff, mode, "F")
                seeds = set(f_.seed)
                d_ = arms["D"][arms["D"].seed.isin(seeds)]
                s4.append({"frontier": ff, "model_id": f_.model_id.iloc[0], "seeds": sorted(int(s) for s in seeds),
                           "F": boot([f_], POOLS["all"], lambda v: v), "D_minus_F": boot([d_, f_], POOLS["all"], lambda d, f: d - f),
                           "D_minus_F_K2K3": boot([d_, f_], POOLS["K2+K3"], lambda d, f: d - f),
                           "usd_per_decision_F": float(f_.groupby(["seed", "case_id"]).usd.first().sum() / max(1, len(f_))),
                           "usd_per_decision_D": float(d_.groupby(["seed", "case_id"]).usd.first().sum() / max(1, len(d_))),
                           "gpu_s_per_decision_D": float(d_.groupby(["seed", "case_id"]).gpu_s.first().sum() / max(1, len(d_)))})
            r["S4"][mode] = s4
            # S5: the changed rule
            s5 = {}
            for a in ("A", "B", "C", "D", "R", "TAB"):
                x = arms[a][arms[a].rule == S5_RULE]
                s5[a] = {"hidden_acc": 100 * x[x.role == "hidden"].correct.mean(), "hidden_n": int((x.role == "hidden").sum()),
                         "old_bar_only_acc": 100 * x[(x.role == "control") & (x.band == 1)].correct.mean(), "old_bar_only_n": int(((x.role == "control") & (x.band == 1)).sum()),
                         "other_controls_acc": 100 * x[(x.role == "control") & (x.band == 0)].correct.mean(), "other_controls_n": int(((x.role == "control") & (x.band == 0)).sum())}
            r["S5"][mode] = s5
            # R1 (amendment 1, descriptive): the routed arm against memory alone and against memory with the adapter trained on everything
            r["R1"][mode] = {pool: {"R": boot([arms["R"]], POOLS[pool], lambda v: v),
                                    "R_minus_B": boot([arms["R"], arms["B"]], POOLS[pool], lambda a, b: a - b),
                                    "R_minus_D": boot([arms["R"], arms["D"]], POOLS[pool], lambda a, b: a - b)}
                             for pool in ("K1", "K2+K3", "K4", "all")} if len(arms["R"]) else {}
            # descriptive checks C1 to C3: final checkpoint, 200-case subset (C1, C2) and the obedience items (C3)
            c1, c2 = pick(df, fam, mode, "C1", cases="subset"), pick(df, fam, mode, "C2", cases="subset")
            ck = {"C1": {}, "C2": {}, "C3": {}}
            for pool in ("K1", "K2+K3", "K4", "all"):
                kinds = POOLS[pool]
                base = {"A": boot([on_subset(df, arms["A"])], kinds, lambda v: v), "B": boot([on_subset(df, arms["B"])], kinds, lambda v: v)}
                ck["C1"][pool] = {**base, "neutral_notes": boot([c1], kinds, lambda v: v),
                                  "B_minus_neutral": boot([on_subset(df, arms["B"]), c1], kinds, lambda b, n: b - n)}
                ck["C2"][pool] = {**base, "history": boot([c2], kinds, lambda v: v),
                                  "history_minus_B": boot([c2, on_subset(df, arms["B"])], kinds, lambda h, b: h - b)}
            for name, d in (("neutral_notes", c1), ("history", c2), ("B", on_subset(df, arms["B"]))):
                ck["C2" if name == "history" else "C1"][f"mean_memory_tokens_{name}"] = float(d.groupby(["seed", "case_id"]).mem_tok.first().mean()) if len(d) else np.nan
            for a in ("C3B", "C3D"):
                x = df[(df.family == fam) & (df["mode"] == mode) & (df.arm == a)]
                ck["C3"][a] = {role: {"acc": 100 * x[x.role == role].correct.mean() if len(x) else np.nan, "n": int((x.role == role).sum())} for role in ("moved", "unmoved")}
                ck["C3"][a]["by_rule"] = {rl: 100 * g[g.role == "moved"].correct.mean() for rl, g in x.groupby("rule")}
            r["checks"][mode] = ck
        out[fam] = r
    return out


# ---------------------------------------------------------------- charts and report


def charts(df, res, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"B": "#1f77b4", "C": "#d62728", "D": "#2ca02c"}
    for fam, r in res.items():
        modes = list(r["S1"])
        fig, axes = plt.subplots(len(modes), 3, figsize=(16, 4.6 * len(modes)), squeeze=False)
        for i, mode in enumerate(modes):
            for j, (title, kinds) in enumerate((("K1 line thresholds", ["K1"]), ("K2 and K3 context and multi-feature", ["K2", "K3"]))):
                ax = axes[i][j]
                rows = [x for x in r["S1"][mode]["by_rule"] if x["kind"] in kinds]
                for a in ("B", "C", "D"):
                    ax.scatter([x["seen"] for x in rows], [x[a][0] for x in rows], color=colors[a], label=ARM_NAMES[a], alpha=0.8)
                    xs = sorted({x["seen"] for x in rows})
                    ax.plot(xs, [np.mean([x[a][0] for x in rows if x["seen"] == s]) for s in xs], color=colors[a], alpha=0.5)
                pool = "K1" if kinds == ["K1"] else "K2+K3"
                for a, ls in (("A", ":"), ("TAB", "--"), ("ORA", "-.")):
                    v = r["references"][mode][a][pool][0]
                    if not np.isnan(v):
                        ax.axhline(v, color="#555555", ls=ls, label=f"{ARM_NAMES[a]}{' (200 cases)' if a == 'ORA' else ''}")
                ax.set_xscale("log", base=2); ax.set_xlabel("times the rule was seen (clean exposures in the reviews)")
                ax.set_ylabel("scope-balanced accuracy (%)"); ax.set_title(f"{fam}, {mode}: {title}"); ax.legend(fontsize=7)
            ax = axes[i][2]
            for a in ("B", "C", "D"):
                ax.plot([x["dose"] for x in r["S2"][mode]], [x[a]["hidden_acc"] for x in r["S2"][mode]], marker="o", color=colors[a], label=f"{ARM_NAMES[a]}: exception followed")
                ax.plot([x["dose"] for x in r["S2"][mode]], [x[a]["false_exception_rate"] for x in r["S2"][mode]], marker="x", ls="--", color=colors[a], label=f"{a}: false exceptions")
            ax.plot([x["dose"] for x in r["S2"][mode]], [x["A"]["hidden_acc"] for x in r["S2"][mode]], color="#555555", ls=":", label=ARM_NAMES["A"])
            ax.set_xlabel("times the exception was seen"); ax.set_ylabel("% of items"); ax.set_title(f"{fam}, {mode}: K4 standing exceptions"); ax.legend(fontsize=7)
        fig.tight_layout(); fig.savefig(out / f"accuracy_by_exposure_{fam}.png", dpi=130); plt.close(fig)


VOLUMES = (10_000, 1_000_000, 100_000_000)


def report(df, out: Path, mock: bool, cost_files: list[dict], hardware: dict | None = None):
    out.mkdir(parents=True, exist_ok=True)
    res = analyse(df)
    (out / "analysis.json").write_text(json.dumps(res, indent=1, default=lambda o: None if isinstance(o, float) and np.isnan(o) else float(o)))
    charts(df, res, out)
    L = ["# Memory vs weights, version 2.1: results", ""]
    if mock:
        L += ["**DRY RUN ON THE MOCK BACKEND. These numbers test the pipeline and mean nothing about any model.** "
              "(The trees, the written rules and their opposite need no model: those rows are real.)", ""]
    L += ["Score: scope-balanced accuracy (the mean of accuracy on a rule's hidden items and on its look-alike controls), averaged over rules. "
          "50 is what the written rules alone score, and what always doing the opposite scores. Intervals: 95% cluster bootstrap over statements.", ""]
    for fam, r in res.items():
        e = r["P1"]
        L += [f"## {fam}", "", "### P1, the only confirmatory test", "",
              f"Verdict-only mode, pooled over the K2 and K3 rules, D-prime minus B: **{fmt_ci(e['estimate'])} points. Verdict: {e['verdict']}.**",
              "(weights add: lower bound above 0. no meaningful gain: upper bound below 5. undetermined: anything else.)", ""]
        for mode, lv in r["levels"].items():
            L += [f"### {mode}: scope-balanced accuracy at the final checkpoint", "",
                  "| Arm | K1 | K2 | K3 | K2+K3 | K4 | all kinds |", "|---|---|---|---|---|---|---|"]
            for a in ("A", "B", "C", "D", "TAB", "WR", "OPP"):
                L.append(f"| {ARM_NAMES[a]} | " + " | ".join(fmt_lv(lv[f"{a}|{p}"]["sba"]) for p in POOLS) + " |")
            L += ["", "Hidden items and controls separately (accuracy %, items):", "", "| Arm | Pool | hidden | controls | rules |", "|---|---|---|---|---|"]
            for a in ("A", "B", "C", "D", "TAB"):
                for p in ("K1", "K2+K3", "K4"):
                    x = lv[f"{a}|{p}"]
                    L.append(f"| {a} | {p} | {x['hidden_acc']:.1f} ({x['hidden_n']}) | {x['control_acc']:.1f} ({x['control_n']}) | {x['rules']} |")
            ref = r["references"][mode]
            L += ["", "Reference lines on the 200-case subset (where the oracle memory was run):", "",
                  "| Line | K1 | K2+K3 | K4 | all kinds |", "|---|---|---|---|---|"]
            for a, name in (("A", "written-rule floor: arm A"), ("TAB", "trees on the same verdicts"), ("ORA", "oracle memory (true rules in the prompt)"),
                            ("OPP", "metric check: always the opposite (must be about 50)"), ("B", "B"), ("C", "C"), ("D", "D-prime")):
                L.append(f"| {name} | " + " | ".join(fmt_lv(ref[a][p]) for p in ("K1", "K2+K3", "K4", "all")) + " |")
            mid = r["midpoint"][mode]
            L += ["", "Midpoint (after round 3, 200-case subset): " + "; ".join(f"{a} K1 {fmt_lv(mid[a]['K1'])}, K2+K3 {fmt_lv(mid[a]['K2+K3'])}" for a in ("B", "C", "D")), ""]
            s1 = r["S1"][mode]
            L += [f"**S1 ({mode}): C minus B** by kind: " + "; ".join(f"{p} {fmt_ci(s1['by_kind'][p])}" for p in ("K1", "K2", "K3", "K4")), "",
                  "| Rule | Kind | Times seen | A | B | C | D-prime | trees | C minus B |", "|---|---|---|---|---|---|---|---|---|"]
            for x in s1["by_rule"]:
                L.append(f"| {x['rule']} | {x['kind']} | {x['seen']} | {fmt_lv(x['A'])} | {fmt_lv(x['B'])} | {fmt_lv(x['C'])} | {fmt_lv(x['D'])} | {fmt_lv(x['TAB'])} | {fmt_ci(x['C_minus_B'])} |")
            L += ["", f"**S2 ({mode}): K4 by times seen.** Exception followed on hidden items (%), and false exceptions on look-alike controls (%). "
                  "Zero exposures is a leak check: every arm should score like arm A.", "",
                  "| Times seen | Exceptions | Items | A | B | C | D-prime | B false | C false | D-prime false |", "|---|---|---|---|---|---|---|---|---|---|"]
            for x in r["S2"][mode]:
                L.append(f"| {x['dose']} | {x['B']['exceptions']} | {x['B']['hidden_n']} | " + " | ".join(f"{x[a]['hidden_acc']:.1f}" for a in ("A", "B", "C", "D")) + " | "
                         + " | ".join(f"{x[a]['false_exception_rate']:.1f}" for a in ("B", "C", "D")) + " |")
            s3 = r["S3"][mode]
            L += ["", f"**S3 ({mode}): D-prime minus the better of B and C**, all in-scope items: {fmt_ci(s3['estimate'])} "
                  f"(non-inferiority margin 5: {'lower bound above -5' if s3['non_inferior_at_5'] else 'lower bound not above -5'}).", ""]
            if r["S4"][mode]:
                L += [f"**S4 ({mode}): D-prime against each frontier arm.**", "", "| Frontier | Model | Seeds | Frontier | D-prime minus frontier (all) | (K2+K3) |", "|---|---|---|---|---|---|"]
                for x in r["S4"][mode]:
                    L.append(f"| {x['frontier']} | {x['model_id']} | {x['seeds']} | {fmt_lv(x['F'])} | {fmt_ci(x['D_minus_F'])} | {fmt_ci(x['D_minus_F_K2K3'])} |")
                gpu_h = (hardware or {}).get("usd_per_gpu_hour")
                L += ["", "Cost per year at three volumes (a decision is one line verdict). Rented: the model's list prices as billed for these calls, prompt caching on. "
                      "Owned at the hosted list price: the owned model's listed token prices. Owned on the institution's hardware: GPU-seconds measured per decision "
                      f"at {'$%.2f' % gpu_h if gpu_h else 'a stated price'} per GPU-hour; blank where this backend reports no GPU time.", "",
                      "| Decisions a year | " + " | ".join(f"rented: {x['frontier']}" for x in r["S4"][mode]) + " | owned, hosted list price | owned, own hardware |", "|---|" + "---|" * (len(r["S4"][mode]) + 2)]
                x0 = r["S4"][mode][0]
                for v in VOLUMES:
                    own = f"${v * x0['gpu_s_per_decision_D'] / 3600 * gpu_h:,.0f}" if gpu_h and x0["gpu_s_per_decision_D"] > 0 else "not measured"
                    L.append(f"| {v:,} | " + " | ".join(f"${v * x['usd_per_decision_F']:,.0f}" for x in r["S4"][mode]) + f" | ${v * x0['usd_per_decision_D']:,.0f} | {own} |")
                L.append("")
            s5 = r["S5"][mode]
            L += [f"**S5 ({mode}): the rule that changed at round 4 ({S5_RULE}).** Accuracy (%) on lines the new bar escalates, on lines only the old bar escalated, and on its other controls.", "",
                  "| Arm | new bar escalates | only the old bar escalated | other controls |", "|---|---|---|---|"]
            for a in ("A", "B", "C", "D", "R", "TAB"):
                x = s5[a]
                L.append(f"| {a} | {x['hidden_acc']:.1f} ({x['hidden_n']}) | {x['old_bar_only_acc']:.1f} ({x['old_bar_only_n']}) | {x['other_controls_acc']:.1f} ({x['other_controls_n']}) |")
            if r["R1"].get(mode):
                L += ["", f"**R1 ({mode}): the routed arm.** Memory everywhere; the adapter is trained only on line types where the mistake persisted with the note in the prompt. "
                      "Descriptive, no pass or fail. Training set sizes are in each run's route_3.json and route_6.json.", "",
                      "| Pool | R | R minus B (memory) | R minus D-prime (adapter trained on everything) |", "|---|---|---|---|"]
                for pool, x in r["R1"][mode].items():
                    L.append(f"| {pool} | {fmt_lv(x['R'])} | {fmt_ci(x['R_minus_B'])} | {fmt_ci(x['R_minus_D'])} |")
            ck = r["checks"][mode]
            L += ["", f"**Descriptive checks ({mode}), final checkpoint, no pass or fail.**", "",
                  f"C1, neutral notes: arm B's prompt with its memory replaced by notes of the same length about unrelated line types and other municipalities "
                  f"(mean {ck['C1']['mean_memory_tokens_neutral_notes']:.0f} tokens against B's {ck['C1']['mean_memory_tokens_B']:.0f}). "
                  f"C2, naive history: the most recent reviewed cases in full, no rules, no retrieval (mean {ck['C2']['mean_memory_tokens_history']:.0f} tokens). 200-case subset.", "",
                  "| Pool | A | B | C1 neutral notes | B minus neutral | C2 history | history minus B |", "|---|---|---|---|---|---|---|"]
            for pool in ("K1", "K2+K3", "K4", "all"):
                a_, c_ = ck["C1"][pool], ck["C2"][pool]
                L.append(f"| {pool} | {fmt_lv(a_['A'])} | {fmt_lv(a_['B'])} | {fmt_lv(a_['neutral_notes'])} | {fmt_ci(a_['B_minus_neutral'])} | {fmt_lv(c_['history'])} | {fmt_ci(c_['history_minus_B'])} |")
            L += ["", "C3, context obedience: a fresh note says two trained K1 bars have moved again. Share of answers that follow the new note, on lines where it "
                  "changes the trained verdict (moved) and where it does not: " +
                  "; ".join(f"{'B' if a == 'C3B' else 'D-prime'} moved {ck['C3'][a]['moved']['acc']:.1f}% of {ck['C3'][a]['moved']['n']}, "
                            f"unmoved {ck['C3'][a]['unmoved']['acc']:.1f}% of {ck['C3'][a]['unmoved']['n']}" for a in ("C3B", "C3D")) + "."]
            L.append("")
        L += [f"Chart: `accuracy_by_exposure_{fam}.png` (accuracy against the number of times each rule was seen, with the three reference lines).", ""]
    L += ["## Calls, cost and thinking", "", "| Run | Prompts | Calls made | Generation $ | Training $ | Trainings |", "|---|---|---|---|---|---|"]
    for c in cost_files:
        L.append(f"| {c['path']} | {c['prompts']:,} | {c['calls']:,} | {c['generation_usd']:.2f} | {c['training_usd']:.2f} | {sum(not t['skipped'] for t in c['trainings'])} |")
    L += ["", f"Calls made, all runs: {sum(c['calls'] for c in cost_files):,} (prompts answered from the cache are not calls).", "",
          "Output tokens in each arm's first 50 replies (thinking estimate = output tokens minus answer characters / 4). If the adapter arms stop thinking, every B against C number is also thinking against no thinking:", "",
          "| Run | Arm | Mean output tokens | Thinking estimate |", "|---|---|---|---|"]
    for c in cost_files:
        for a, t in c["first_50_replies_per_arm"].items():
            L.append(f"| {c['path']} | {a} | {t['mean_output_tokens']} | {t['mean_thinking_tokens_estimate']} |")
    (out / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    print("\n".join(L))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="mvw_results")
    ap.add_argument("--out", default=None)
    ap.add_argument("--allow-mock", action="store_true")
    a = ap.parse_args()
    df = load(Path(a.results), a.allow_mock)
    hardware = None
    cfgp = Path(__file__).resolve().parent / "models.yaml"
    if cfgp.exists():
        import yaml
        hardware = (yaml.safe_load(open(cfgp)) or {}).get("owned_hardware")
    report(df, Path(a.out or Path(a.results) / "report"), bool((df.backend == "mock").any()), costs(Path(a.results)), hardware)


if __name__ == "__main__":
    main()

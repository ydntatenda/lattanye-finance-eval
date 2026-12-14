"""Results for the deciding experiment: every number in REPORT.md comes from the rows files.

  python -m mvw.analyze --results mvw_results            # real runs
  python -m mvw.analyze --results mvw_dry --allow-mock   # dry run (numbers mean nothing)

Pre-registered (2026-12-14, mvw/PLAN.md): hypotheses, thresholds, the decision table, cluster
bootstrap over statements (2,000 draws), 3 seeds, a result counts for the bet only if it holds
on at least two of the three owned families.
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

B = 2000
OWNED = ["gemma", "qwen", "inkling"]
# H3 and the arm-E decision rows are judged on this frontier model only (3 seeds, high reasoning). Every other
# frontier model is a reference point: seed 0, low reasoning (mvw/PLAN.md, change of 2026-12-14).
H3_MODEL = "claude-fable-5-2"


def load(results: Path, allow_mock: bool) -> pd.DataFrame:
    files = glob.glob(str(results / "**" / "rows.csv.gz"), recursive=True)
    if not files:
        raise SystemExit(f"no rows.csv.gz under {results}")
    df = pd.concat([pd.read_csv(f, dtype={"item_code": str, "a_practice": str, "corrections": float}, keep_default_na=False, na_values={"corrections": [""], "confidence": [""]}) for f in files], ignore_index=True)
    if (df["backend"] == "mock").any() and not allow_mock:
        raise SystemExit("mock rows found: this report refuses them (dry runs only, with --allow-mock)")
    return df


def final_rows(df, arm, family, eval_set="later", noise=0.10):
    """The rows an arm is judged on: A at state 0 (it never learns); E on Institution B at state 0
    (B has no memory of its own); every other arm at its last state."""
    d = df[(df.arm == arm) & (df.family == family) & (df.eval_set == eval_set) & (np.isclose(df.noise, noise))]
    if not len(d):
        return d
    if arm == "A" or (arm == "E" and eval_set == "inst_b"):
        return d[d.state == 0]
    return d[d.state == d.state.max()]


def acc_by_stmt(d, kind=None):
    if kind:
        d = d[d.item_kind == kind]
    g = d.groupby(["seed", "statement_id"])["correct"].agg(["sum", "count"]).reset_index()
    return g


def boot_diff(d1, d2, kind=None, seed=0):
    """Difference in accuracy (d1 - d2), points, with a 95% cluster bootstrap over statements,
    pooling seeds (each draw resamples statements, the same draw for both arms)."""
    g1, g2 = acc_by_stmt(d1, kind), acc_by_stmt(d2, kind)
    stm = sorted(set(g1.statement_id) & set(g2.statement_id))
    if not stm:
        return np.nan, np.nan, np.nan
    def table(g):
        p = g.pivot_table(index="statement_id", columns="seed", values=["sum", "count"], aggfunc="sum").fillna(0)
        return p["sum"].reindex(stm).fillna(0).sum(axis=1).values, p["count"].reindex(stm).fillna(0).sum(axis=1).values
    s1, n1 = table(g1); s2, n2 = table(g2)
    point = 100 * (s1.sum() / n1.sum() - s2.sum() / n2.sum())
    rnd = np.random.default_rng(seed)
    idx = rnd.integers(0, len(stm), size=(B, len(stm)))
    diffs = 100 * (s1[idx].sum(1) / np.maximum(1, n1[idx].sum(1)) - s2[idx].sum(1) / np.maximum(1, n2[idx].sum(1)))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return point, lo, hi


def acc(d, kind=None):
    if kind:
        d = d[d.item_kind == kind]
    return 100 * d.correct.mean() if len(d) else np.nan


def case_level(d):
    return d.groupby(["seed", "case_id"]).agg(usd=("usd", "first"), lat=("latency_s", "first"), gpu_s=("gpu_s", "first"),
                                               in_tok=("in_tok", "first"), out_tok=("out_tok", "first")).reset_index()


def false_accusation_at(d, coverage=0.8):
    cases = d.groupby(["seed", "case_id"])["confidence"].first().reset_index()
    out = []
    for s, g in cases.groupby("seed"):
        keep = set(g.sort_values("confidence", ascending=False).head(int(round(coverage * len(g)))).case_id)
        x = d[(d.seed == s) & d.case_id.isin(keep) & (d.truth == "clear")]
        out.append((x.pred == "escalate").mean() if len(x) else np.nan)
    return 100 * np.nanmean(out)


def summarise(df):
    fams = sorted(set(df.family))
    rows = []
    for fam in fams:
        for arm in "ABCDE":
            d = final_rows(df, arm, fam)
            if not len(d):
                continue
            b_ = final_rows(df, arm, fam, "inst_b")
            f_ = df[(df.arm == arm) & (df.family == fam) & (df.eval_set == "forgetting") & np.isclose(df.noise, 0.10)]
            cl = case_level(d)
            bleed = b_[(b_.a_practice != "") & (b_.a_practice != b_.truth)]
            rows.append({
                "family": fam, "arm": arm, "model_id": d.model_id.iloc[0], "seeds": d.seed.nunique(),
                "later_acc": acc(d), "later_written": acc(d, "written"), "later_hidden": acc(d, "hidden"),
                "inst_b_acc": acc(b_), "inst_b_written": acc(b_, "written"),
                "a_practice_bleed_on_b": 100 * (bleed.pred == bleed.a_practice).mean() if len(bleed) else np.nan,
                "forgetting_corrected_acc": 100 * f_[f_.a_practice == "corrected"].correct.mean() if len(f_) else np.nan,
                "false_accusation_at_80pct": false_accusation_at(d),
                "usd_per_1000_decisions": 1000 * cl.usd.mean(), "p95_latency_s": float(np.percentile(cl.lat, 95)),
                "memory_tokens": float(d.memory_tokens.mean()), "parse_fail_pct": 100 * (1 - d.parsed.mean()),
            })
    return pd.DataFrame(rows)


def hypotheses(df, summ):
    out = []
    e_fam = sorted(f for f in set(df.family) if f not in OWNED and f not in ("mock",) and (df[df.family == f].arm == "E").any())
    e_model = {f: df[(df.family == f) & (df.arm == "E")].model_id.iloc[0] for f in e_fam}
    judged = [f for f in e_fam if e_model[f] == H3_MODEL] or (e_fam if (df.backend == "mock").all() else [])  # dry run only: the mock frontier stands in
    for fam in [f for f in sorted(set(df.family)) if (df[df.family == f].arm == "D").any()]:
        D, Bm, C = (final_rows(df, a, fam) for a in "DBC")
        h1 = boot_diff(D, Bm)
        h2c = boot_diff(C, Bm, "hidden"); h2d = boot_diff(D, Bm, "hidden"); h2w = boot_diff(D, Bm, "written")
        r = {"family": fam,
             "H1_D_minus_B": h1, "H1_holds": h1[0] >= 2 and h1[1] > 0,
             "H2_hidden_C_minus_B": h2c, "H2_hidden_D_minus_B": h2d, "H2_written_D_minus_B": h2w,
             "H2_holds": h2c[1] > 0 and h2d[1] > 0 and abs(h2w[0]) <= 1}
        cost_d = summ[(summ.family == fam) & (summ.arm == "D")].usd_per_1000_decisions.iloc[0]
        h3 = []
        for ef in e_fam:
            E = final_rows(df, "E", ef)
            d_e = boot_diff(D, E)
            cost_e = summ[(summ.family == ef) & (summ.arm == "E")].usd_per_1000_decisions.iloc[0]
            h3.append({"frontier": ef, "model_id": e_model[ef], "judged": ef in judged, "seeds": int(E.seed.nunique()),
                       "D_minus_E": d_e, "cost_ratio": cost_d / cost_e if cost_e else np.nan,
                       "holds": d_e[0] >= -2 and (cost_d / cost_e if cost_e else 1) < 0.05})
        r["H3"] = h3
        r["H3_holds"] = any(x["judged"] for x in h3) and all(x["holds"] for x in h3 if x["judged"])
        rows_ = []
        if r["H1_holds"]:
            rows_.append("Memory plus weights beats memory alone: bet holds as written")
        if not r["H1_holds"] and h1[1] <= 0 <= h1[2]:
            rows_.append("Memory alone matches memory plus weights: owned memory and evaluations become the core")
        c_b = boot_diff(C, Bm)
        if c_b[1] > 0:
            rows_.append("Weights alone beats memory alone: memory stays a short probation lane")
        for x in [x for x in h3 if x["judged"]]:
            if x["D_minus_E"][0] < -5 and x["D_minus_E"][2] < 0:
                rows_.append(f"{x['frontier']} with our memory beats the owned model by a wide margin: ownership costs accuracy")
            if x["D_minus_E"][0] >= 0:
                rows_.append(f"Owned model with memory and weights matches or beats {x['frontier']} with our memory")
        r["C_minus_B"] = c_b
        r["decision_rows"] = rows_
        out.append(r)
    return out


def curves(df, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fams = [f for f in sorted(set(df.family)) if (df[df.family == f].arm == "D").any()]
    fig, axes = plt.subplots(2, max(1, len(fams)), figsize=(5 * max(1, len(fams)), 8), squeeze=False)
    colors = {"A": "#888888", "B": "#1f77b4", "C": "#d62728", "D": "#2ca02c"}
    for j, fam in enumerate(fams):
        d = df[(df.family == fam) & (df.eval_set == "later") & np.isclose(df.noise, 0.10)]
        base = d[(d.arm == "A") & (d.state == 0)]
        for i, kind in enumerate([None, "hidden"]):
            ax = axes[i][j]
            for arm in "BCD":
                xs, ys = [0], [acc(base, kind)]
                da = d[d.arm == arm]
                for st, g in da.groupby("state"):
                    xs.append(g.corrections.mean()); ys.append(acc(g, kind))
                ax.plot(xs, ys, marker="o", color=colors[arm], label=f"{arm}")
            ax.axhline(acc(base, kind), color=colors["A"], ls="--", label="A (no learning)")
            ax.set_title(f"{fam}: {'all items' if kind is None else 'hidden-practice items'}")
            ax.set_xlabel("corrections received"); ax.set_ylabel("accuracy on rounds 7-8 (%)")
            ax.legend()
    fig.tight_layout(); fig.savefig(out / "learning_curves.png", dpi=130)


def disagreements(df, n=20):
    d = df[(df.eval_set == "later") & (df.seed == 0) & np.isclose(df.noise, 0.10)]
    fam = "gemma" if "gemma" in set(d.family) else sorted(set(d.family))[0]
    d = d[d.family == fam]
    fin = {a: final_rows(d, a, fam) for a in "ABCD"}
    piv = None
    for a, x in fin.items():
        x = x[["case_id", "item_code", "truth", "pred"]].rename(columns={"pred": a})
        piv = x if piv is None else piv.merge(x[["case_id", "item_code", a]], on=["case_id", "item_code"])
    piv = piv[piv[["A", "B", "C", "D"]].nunique(axis=1) > 1]
    cases = piv.case_id.drop_duplicates().head(n)
    return piv[piv.case_id.isin(cases)]


def fmt_ci(t):
    return f"{t[0]:+.1f} [{t[1]:+.1f}, {t[2]:+.1f}]"


STAGE1, TIEBREAK = ("gemma", "inkling"), "qwen"


def stage_rule(hyp):
    """Staged rule (PLAN.md, 2026-12-14, fixed before any results). Stage 1 is Gemma and Inkling: a hypothesis
    counts if it holds on both. If they disagree on any hypothesis, stage 2 runs Qwen and the original rule
    applies: it counts if it holds on at least two of the three families."""
    by = {h["family"]: h for h in hyp}
    out = []
    for name in ("H1", "H2", "H3"):
        holds = {f: bool(by[f][f"{name}_holds"]) for f in (*STAGE1, TIEBREAK) if f in by}
        s1 = [holds[f] for f in STAGE1 if f in holds]
        r = {"hypothesis": name, "holds": holds, "stage1_complete": len(s1) == len(STAGE1),
             "stage1_agree": len(s1) == len(STAGE1) and len(set(s1)) == 1}
        if not r["stage1_complete"]:
            r["verdict"] = "stage 1 incomplete: needs both " + " and ".join(STAGE1)
        elif TIEBREAK in holds:
            k = sum(holds.values())
            r["verdict"] = f"holds on {k} of 3 families: " + ("counts" if k >= 2 else "does not count")
        elif r["stage1_agree"]:
            r["verdict"] = "holds on both: counts" if s1[0] else "fails on both: does not count"
        else:
            r["verdict"] = f"{STAGE1[0]} and {STAGE1[1]} disagree: STAGE 2 NEEDED (run {TIEBREAK})"
        out.append(r)
    need = any(r["stage1_complete"] and not r["stage1_agree"] for r in out) and TIEBREAK not in by
    return {"hypotheses": out, "stage2_needed": need}


def report(df, out: Path, mock: bool):
    out.mkdir(parents=True, exist_ok=True)
    summ = summarise(df)
    summ.to_csv(out / "summary.csv", index=False)
    hyp = hypotheses(df, summ)
    (out / "hypotheses.json").write_text(json.dumps(hyp, indent=1, default=float))
    curves(df, out)
    dis = disagreements(df)
    dis.to_csv(out / "disagreements.csv", index=False)
    L = ["# Deciding experiment: memory vs weights, results", ""]
    if mock:
        L += ["**DRY RUN ON THE MOCK BACKEND. These numbers test the pipeline and mean nothing about any model.**", ""]
    owned = [h for h in hyp if h["family"] in OWNED or mock]
    if mock:
        for name in ("H1", "H2", "H3"):
            k = sum(bool(h[f"{name}_holds"]) for h in owned)
            L.append(f"- {name} holds on {k} of {len(owned)} owned families (counts for the bet if at least 2).")
    else:
        st = stage_rule(hyp)
        (out / "stage.json").write_text(json.dumps(st, indent=1))
        L += ["## Staged rule (fixed on 2026-12-14, before any results)", "",
              f"Stage 1 is {STAGE1[0]} and {STAGE1[1]}: a hypothesis counts if it holds on both. If they disagree on any "
              f"hypothesis, stage 2 runs {TIEBREAK} and a hypothesis counts if it holds on at least two of the three.", "",
              "| Hypothesis | " + " | ".join((*STAGE1, TIEBREAK)) + " | Stage 1 agrees | Verdict |", "|---|---|---|---|---|---|"]
        word = lambda r, f: {True: "holds", False: "fails"}.get(r["holds"].get(f), "not run")
        for r in st["hypotheses"]:
            agree = ("yes" if r["stage1_agree"] else "NO") if r["stage1_complete"] else "incomplete"
            L.append(f"| {r['hypothesis']} | " + " | ".join(word(r, f) for f in (*STAGE1, TIEBREAK)) + f" | {agree} | {r['verdict']} |")
        L += ["", "**Stage 2 is needed: run `python -m mvw.launch --stage 2`.**" if st["stage2_needed"] else
              ("Stage 2 has been run." if any(TIEBREAK in r["holds"] for r in st["hypotheses"]) else
               "Stage 2 is not needed on these results." if all(r["stage1_complete"] for r in st["hypotheses"]) else "Stage 1 is not complete.")]
    L += ["", "## Hypotheses by family (points, 95% cluster-bootstrap interval)", "",
          "| Family | H1: D − B | H2: hidden C − B | H2: hidden D − B | H2: written D − B | C − B | Decision-table rows |",
          "|---|---|---|---|---|---|---|"]
    for h in hyp:
        L.append(f"| {h['family']} | {fmt_ci(h['H1_D_minus_B'])} | {fmt_ci(h['H2_hidden_C_minus_B'])} | {fmt_ci(h['H2_hidden_D_minus_B'])} | "
                 f"{fmt_ci(h['H2_written_D_minus_B'])} | {fmt_ci(h['C_minus_B'])} | {'; '.join(h['decision_rows']) or 'none'} |")
    if any(h["H3"] for h in hyp):
        L += ["", f"H3 and the arm-E decision rows are judged on {H3_MODEL} only; the other frontier models are reference points.", "",
              "| Family | Frontier | Model | Role | Seeds | D − E | D cost / E cost | Within 2 points at under 5% of the cost |", "|---|---|---|---|---|---|---|---|"]
        for h in hyp:
            for x in h["H3"]:
                L.append(f"| {h['family']} | {x['frontier']} | {x['model_id']} | {'H3' if x['judged'] else 'reference'} | {x['seeds']} | "
                         f"{fmt_ci(x['D_minus_E'])} | {x['cost_ratio']:.3f} | {x['holds']} |")
    L += ["", "## Every arm, final state", "", summ.round(2).to_markdown(index=False), "",
          "Learning curves: `learning_curves.png`. Twenty cases where arms disagree: `disagreements.csv`.",
          "Cost per 1,000 decisions is inference only, at the prices in mvw/models.yaml; training cost per run is in each run's cost.json."]
    d_rows = summ[(summ.arm == "D") & summ.family.isin(OWNED)]
    if len(d_rows):
        best = d_rows.sort_values(["later_acc", "usd_per_1000_decisions"], ascending=[False, True]).iloc[0]
        L += ["", f"Default base by the pre-registered rule (highest arm-D accuracy; within 1 point, the cheaper): **{best.family}** ({best.model_id})."]
    (out / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    print("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="mvw_results")
    ap.add_argument("--out", default=None)
    ap.add_argument("--allow-mock", action="store_true")
    a = ap.parse_args()
    df = load(Path(a.results), a.allow_mock)
    report(df, Path(a.out or Path(a.results) / "report"), (df.backend == "mock").any())


if __name__ == "__main__":
    main()

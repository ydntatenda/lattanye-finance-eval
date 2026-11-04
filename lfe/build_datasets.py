"""Phase 1: build the four task types, split by entity, write datasets and review samples.

Labels come only from source data or the payroll generator. No frontier model is called here.
Use --only t4_payroll (etc.) to build a subset, e.g. for offline tests.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from .common import (DATASETS, RAW, REVIEW, TASK_TYPES, GateError, entity_in_heldout,
                     load_config, rng, write_jsonl)
from .tasks import t1_uifw, t2_audit, t3_budget, t3_procurement, t4_payroll

SYSTEM = "You are a careful public finance analyst. Reply with only a JSON object."


def record(task_type, split, entity, idx, prompt, answer, reason, meta=None, work=None) -> dict:
    return {
        "task_id": f"{task_type}-{split}-{idx:05d}",
        "task_type": task_type,
        "split": split,
        "entity": entity,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "answer": answer,
        # with worked answers, "work" comes first so the model writes its checks before the flags
        "target": json.dumps({**({"work": work} if work is not None else {}), **answer, "reason": reason}, ensure_ascii=False),
        "meta": meta or {},
    }


def worked(cfg) -> bool:
    return bool(cfg.get("experiment", {}).get("worked_answers"))


def take(items: list, n: int, r) -> list:
    items = list(items)
    r.shuffle(items)
    return items[:n]


def build_t4(cfg) -> dict[str, list]:
    t = cfg["tasks"]["t4_payroll"]
    out = {}
    for split, n in [("train", t["train"]), ("heldout", t["heldout"])]:
        settings = cfg["payroll_generator"][split]
        rows = []
        for i in range(n):
            case = t4_payroll.generate(cfg["seed"], i, settings)
            prompt, ans, reason, *w = t4_payroll.to_task(case, worked(cfg))
            persal = [line.split(",")[0] for line in case["payroll_csv"].splitlines()[1:]]
            rows.append(record("t4_payroll", split, case["entity"], i, prompt, ans, reason,
                               {"persal_nos": persal, "n_employees": case["n_employees"], "synthetic": True,
                                "formats": case["formats"]}, work=w[0] if w else None))
        out[split] = rows
    return out


def build_t1(cfg, mm) -> dict[str, list]:
    t, frac = cfg["tasks"]["t1_uifw"], cfg["tasks"]["heldout_fraction_of_entities"]
    measures = mm.measures("uifwexp") or ["amount"]
    facts = mm.facts("uifwexp")
    measure = next((m for m in measures if any(isinstance(f.get(m), (int, float)) for f in facts[:500])), None)
    if measure is None:
        raise GateError("t1: could not find a numeric measure in uifwexp facts")
    by_muni = defaultdict(list)
    labels = {}
    for f in facts:
        code = f.get("demarcation.code")
        if code:
            by_muni[code].append(f)
            labels[code] = f.get("demarcation.label", code)
    out = {"train": [], "heldout": []}
    for split, n in [("train", t["train"]), ("heldout", t["heldout"])]:
        munis = [m for m in by_muni if entity_in_heldout(m, frac) == (split == "heldout")]
        per = math.ceil(n / max(1, len(munis))) + 1
        pool = []
        for m in munis:
            rows = t1_uifw.normalise_rows(by_muni[m], measure)
            for prompt, ans, reason, *w in t1_uifw.make_questions(labels[m], rows, rng(cfg["seed"], "t1", m), per, worked(cfg)):
                pool.append((m, prompt, ans, reason, w[0] if w else None))
        for i, (m, prompt, ans, reason, work) in enumerate(take(pool, n, rng(cfg["seed"], "t1take", split))):
            out[split].append(record("t1_uifw", split, m, i, prompt, ans, reason, {"measure": measure}, work=work))
    return out


def build_t2(cfg, mm) -> dict[str, list]:
    t, frac = cfg["tasks"]["t2_audit"], cfg["tasks"]["heldout_fraction_of_entities"]
    ops = mm.facts("audit_opinions")
    if not ops:
        raise GateError("t2: audit_opinions returned no rows")
    keys = ops[0].keys()
    url_key = next((k for k in keys if "url" in k.lower()), None)
    label_key = next((k for k in keys if k.startswith("opinion") and k.endswith("label")), None)
    if not url_key or not label_key:
        raise GateError(f"t2: could not find opinion label or report url fields in {list(keys)}")
    rows = [o for o in ops if o.get(url_key) and o.get(label_key)
            and "outstanding" not in str(o[label_key]).lower()]
    classes = sorted({o[label_key] for o in rows})
    out = {"train": [], "heldout": []}
    for split, n in [("train", t["train"]), ("heldout", t["heldout"])]:
        cand = [o for o in rows if entity_in_heldout(o["demarcation.code"], frac) == (split == "heldout")]
        # more candidates than needed: some PDFs have no text layer, and some reports are skipped
        # because their Opinion and Basis sections cannot be located with confidence
        cand = take(cand, int(n * 2.5), rng(cfg["seed"], "t2", split))
        with ThreadPoolExecutor(8) as ex:
            texts = list(ex.map(lambda o: t2_audit_text(o, url_key), cand))
        i, skipped = 0, Counter()
        for o, text in zip(cand, texts):
            if i >= n:
                break
            if text is None:
                skipped["no text layer"] += 1
                continue
            task = t2_audit.to_task(text, o[label_key], classes,
                                    o.get("demarcation.label", o["demarcation.code"]),
                                    o.get("financial_year_end.year"))
            if task is None:
                skipped["opinion sections not located"] += 1
                continue
            prompt, ans, reason = task
            out[split].append(record("t2_audit", split, o["demarcation.code"], i, prompt, ans, reason,
                                     {"report_url": o[url_key], "classes": classes}))
            i += 1
        print(f"t2 {split}: {i} tasks, skipped {dict(skipped)}")
    write_t2_samples(out)
    return out


def write_t2_samples(out: dict[str, list]) -> None:
    """Five masked excerpts, with their labels, for checking the masking by eye."""
    rows = (out["heldout"] + out["train"])[:5]
    path = DATASETS / "review" / "t2_samples.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write("# t2_audit: five masked excerpts\n\nCheck that nothing in the text gives the outcome away.\n\n")
        for r in rows:
            excerpt = r["messages"][1]["content"].split("Report excerpt:\n", 1)[-1]
            f.write(f"## {r['task_id']}: label {r['answer']['opinion']}\n\n{r['meta']['report_url']}\n\n```\n{excerpt[:5000]}\n```\n\n")


def t2_audit_text(o, url_key):
    from .sources.municipal_money import pdf_text
    return pdf_text(o[url_key], RAW / "audit_pdfs")


def annual_period(mm, cube: str) -> str:
    """The period_length value used for annual figures, discovered from the cube."""
    vals = [c.get("period_length.length") for c in mm.aggregate(cube, ["period_length.length"], aggregates="_count")]
    year = [v for v in vals if v and "year" in str(v).lower()]
    if not year:
        raise GateError(f"t3_budget: no annual period_length in {cube}; values are {vals}")
    return year[0]


def build_t3_budget(cfg, mm) -> dict[str, list]:
    t, frac = cfg["tasks"]["t3_budget"], cfg["tasks"]["heldout_fraction_of_entities"]
    rules, cube = t["rules"], t["cube"]
    period = annual_period(mm, cube)
    years = sorted(int(c["financial_year_end.year"]) for c in
                   mm.aggregate(cube, ["financial_year_end.year"], cut={"period_length.length": period}, aggregates="_count")
                   if c.get("financial_year_end.year"))
    drill = ["demarcation.code", "demarcation.label", "amount_type.code", "amount_type.label", "item.code", "item.label"]
    cands = []
    for y in years:
        cells = mm.aggregate(cube, drill, cut={"financial_year_end.year": y, "period_length.length": period})
        by_muni, labels = defaultdict(list), {}
        for c in cells:
            if c.get("demarcation.code"):
                by_muni[c["demarcation.code"]].append(c)
                labels[c["demarcation.code"]] = c.get("demarcation.label") or c["demarcation.code"]
        kept = 0
        for m, mc in by_muni.items():
            rows = t3_budget.pivot(mc)
            if t3_budget.usable(rows):
                cands.append((m, labels[m], y, rows))
                kept += 1
        print(f"t3_budget {cube} {y}: {len(by_muni)} municipalities, {kept} with 10+ items having both figures")
    out = {"train": [], "heldout": []}
    for split, n in [("train", t["train"]), ("heldout", t["heldout"])]:
        pool = [c for c in cands if entity_in_heldout(c[0], frac) == (split == "heldout")]
        for i, (m, label, y, rows) in enumerate(take(pool, n, rng(cfg["seed"], "t3budget", split))):
            prompt, ans, reason, *w = t3_budget.to_task(label, y, rows, rules, worked(cfg))
            out[split].append(record("t3_budget", split, m, i, prompt, ans, reason,
                                     {"item_codes": sorted(rows), "financial_year_end": y, "cube": cube},
                                     work=w[0] if w else None))
    return out


def build_t3(cfg) -> dict[str, list]:
    """Not used since 2026-11-04: eTenders had too few usable award records. Kept for reference."""
    from .sources.ocds import load_releases
    src, t = cfg["sources"], cfg["tasks"]
    rules, frac = t["procurement"], t["heldout_fraction_of_entities"]
    rels = load_releases(src)
    rows = [r for rel in rels for r in t3_procurement.flatten_release(rel)]
    seen, uniq = set(), []
    for r in rows:
        if r["record_id"] not in seen:
            seen.add(r["record_id"])
            uniq.append(r)
    by_buyer = defaultdict(list)
    for r in uniq:
        by_buyer[r["buyer_id"]].append(r)
    lo, hi = rules["records_per_set"]
    out = {"train": [], "heldout": []}
    for split in ["train", "heldout"]:
        sets = []
        for b, items in by_buyer.items():
            if entity_in_heldout(str(b), frac) != (split == "heldout") or len(items) < 15:
                continue
            items = sorted(items, key=lambda r: r["award_date"])
            r_ = rng(cfg["seed"], "t3", b)
            i = 0
            while i < len(items):
                size = r_.randint(lo, hi)
                chunk = items[i : i + size]
                if len(chunk) >= 15:
                    sets.append((b, chunk))
                i += size
        for k, (b, chunk) in enumerate(take(sets, t["t3_procurement"][split], rng(cfg["seed"], "t3take", split))):
            prompt, ans, reason = t3_procurement.to_task(chunk, rules)
            out[split].append(record("t3_procurement", split, str(b), k, prompt, ans, reason,
                                     {"record_ids": [c["record_id"] for c in chunk]}))
    return out


def apply_audit_rule(cfg, built: dict, t2_error: str | None = None) -> dict:
    """Pre-registered rule: drop t2_audit entirely if it has too few held-out reports.
    Decided in config before any model runs; the decision is written to datasets/decisions.json."""
    threshold = cfg["tasks"]["t2_drop_if_heldout_below"]
    if "t2_audit" not in built and t2_error is None:
        return {}
    n = len(built.get("t2_audit", {}).get("heldout", []))
    decision = {"rule": f"drop t2_audit if it has fewer than {threshold} held-out reports",
                "t2_heldout_reports": n, "t2_build_error": t2_error}
    if n < threshold:
        built.pop("t2_audit", None)
        decision["t2_audit"] = "dropped"
        decision["reported_task_types"] = sorted(built)
        print(f"t2_audit dropped by the pre-registered rule: {n} held-out reports, below {threshold}"
              + (f" (build error: {t2_error})" if t2_error else ""))
    else:
        decision["t2_audit"] = "kept"
        decision["reported_task_types"] = sorted(built)
    DATASETS.mkdir(parents=True, exist_ok=True)
    (DATASETS / "decisions.json").write_text(json.dumps(decision, indent=1))
    return decision


def record_t2_excluded(cfg) -> None:
    """v2 does not build t2_audit: in v1 the report links were dead (9 usable held-out reports of 80 needed)."""
    DATASETS.mkdir(parents=True, exist_ok=True)
    (DATASETS / "decisions.json").write_text(json.dumps({
        "rule": f"drop t2_audit if it has fewer than {cfg['tasks']['t2_drop_if_heldout_below']} held-out reports",
        "t2_audit": "dropped", "t2_heldout_reports": 0,
        "t2_build_error": "not built in v2: in v1 the Auditor-General report links in Municipal Money were dead "
                          "(9 usable held-out reports of 80 needed)",
        "reported_task_types": sorted(cfg["tasks"]["build"])}, indent=1))


def split_dev(cfg, built: dict) -> list:
    """Move a share of the training entities (never held-out ones) into a dev set, used for the
    validation loss during training. The held-out suite is not touched until the final evaluation."""
    frac = cfg["tasks"].get("dev_fraction_of_training_entities", 0)
    dev = []
    if not frac:
        return dev
    for tt, splits in built.items():
        keep = []
        for r in splits["train"]:
            if entity_in_heldout(r["entity"], frac, salt="lfe-dev"):
                dev.append({**r, "split": "dev", "task_id": r["task_id"].replace("-train-", "-dev-")})
            else:
                keep.append(r)
        splits["train"] = keep
    return dev


def gate_and_write(cfg, built: dict[str, dict[str, list]]) -> None:
    dev = split_dev(cfg, built)
    problems = []
    for tt, splits in built.items():
        tcfg = cfg["tasks"][tt]
        if len(splits["heldout"]) < tcfg["heldout"]:
            problems.append(f"{tt}: held-out has {len(splits['heldout'])}, needs {tcfg['heldout']}")
        if len(splits["train"]) < 0.5 * tcfg["train"]:
            problems.append(f"{tt}: training has {len(splits['train'])}, below half the target {tcfg['train']}")
        ents = ({r["entity"] for r in splits["train"]}, {r["entity"] for r in splits["heldout"]})
        if ents[0] & ents[1]:
            problems.append(f"{tt}: {len(ents[0] & ents[1])} entities appear in both splits")
    train = [r for s in built.values() for r in s["train"]]
    held = [r for s in built.values() for r in s["heldout"]]
    if len(held) < 300:
        problems.append(f"held-out suite has {len(held)} tasks, needs at least 300")
    if not 2000 <= len(train) <= 5000:
        problems.append(f"training has {len(train)} examples, target is 2,000 to 5,000")

    write_jsonl(DATASETS / "train.jsonl", train)
    write_jsonl(DATASETS / "heldout.jsonl", held)
    if dev:
        write_jsonl(DATASETS / "dev.jsonl", dev)
        dev_ents = {(r["task_type"], r["entity"]) for r in dev}
        if dev_ents & {(r["task_type"], r["entity"]) for r in train + held}:
            problems.append("dev entities also appear in train or held-out")
    REVIEW.mkdir(exist_ok=True)
    with open(REVIEW / "examples.md", "w") as f:
        f.write("# Five examples of each task type (held-out split)\n\n")
        for tt, s in built.items():
            for r in s["heldout"][:5]:
                f.write(f"## {r['task_id']} ({r['entity']})\n\n```\n{r['messages'][1]['content'][:4000]}\n```\n\n"
                        f"Gold answer:\n```json\n{json.dumps(r['answer'], indent=1)}\n```\n\n")
    counts = {tt: {k: len(v) for k, v in s.items()} for tt, s in built.items()}
    for tt in counts:
        counts[tt]["dev"] = sum(1 for r in dev if r["task_type"] == tt)
    (REVIEW / "split_counts.json").write_text(json.dumps(counts, indent=1))
    write_readme(counts)
    print(json.dumps(counts, indent=1))
    if problems:
        raise GateError("dataset gate failed:\n- " + "\n- ".join(problems))


README = """# Datasets

Built by `python -m lfe.build_datasets`. No label or training answer was produced by GPT-5.5 or
any other frontier model. Training targets are the gold answer plus a templated reason.

| Task | Source | Licence / terms | How labels were made | Synthetic? |
|---|---|---|---|---|
| t1_uifw: extract UIFW figures | National Treasury Municipal Money API, cube `uifwexp` | Municipal Money terms of use (municipaldata.treasury.gov.za/terms) | The figure, or difference of two figures, read from the source rows. Questions are only asked where exactly one row matches. | No |
| t2_audit: classify audit outcome | Auditor-General reports linked from Municipal Money cube `audit_opinions` | Municipal Money terms; reports are public Auditor-General documents | The outcome recorded in `audit_opinions`. Outcome words are masked in the report text. Reports without a text layer are skipped. | No |
| t3_budget: budget variance flags | National Treasury Municipal Money API, cube `incexp_v2` (statement of financial performance), annual figures summed across functions | Municipal Money terms of use | Two stated rules (audited actual above or below the adjusted budget by more than the stated share and amount) applied to the published figures. A flag means the item meets the rule, not that anything was wrong. | No |
| t4_payroll: payroll anomalies | Generated by `lfe/tasks/t4_payroll.py` | n/a | Rules applied to the final generated data. Held-out payrolls use different generator settings (size, anomaly rate, ID, account and date formats, departments, column order). | Yes, entirely |

t3_budget replaced t3_procurement on 2026-11-04, before any model ran: the eTenders API returned HTTP 500 on
almost every request, and the OCP Data Registry copy had too few award records with dates for the task.

Split: by entity. Municipalities (t1, t2, t3) and generator settings (t4) in the held-out
suite never appear in training. `python -m lfe.leakage` checks this and near-duplicate text.

Counts (train / held-out):
"""


def write_readme(counts: dict) -> None:
    lines = [README] + [f"- {tt}: {c.get('train', 0)} / {c.get('heldout', 0)}" for tt, c in counts.items()]
    dp = DATASETS / "decisions.json"
    if dp.exists():
        d = json.loads(dp.read_text())
        lines += ["", f"Pre-registered rule ({d['rule']}): t2_audit {d['t2_audit']} with {d['t2_heldout_reports']} "
                  f"held-out reports." + (f" Build error: {d['t2_build_error']}" if d.get("t2_build_error") else "")]
    fp = RAW / "ocds" / "failed_days.json"
    if fp.exists():
        f = json.loads(fp.read_text())
        lines += ["", f"eTenders OCDS: {len(f['failed'])} of {f['days']} days could not be fetched after splitting "
                  "the request down to one day and 50 records a page; those days are missing from t3_procurement."
                  + (f" Days: {', '.join(f['failed'])}" if f["failed"] else "")]
    DATASETS.mkdir(exist_ok=True)
    (DATASETS / "README.md").write_text("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", choices=TASK_TYPES + ["t3_procurement"])
    args = ap.parse_args(argv)
    cfg = load_config()
    wanted = args.only or cfg["tasks"].get("build") or TASK_TYPES
    built, t2_error = {}, None
    if not args.only and "t2_audit" not in wanted:
        record_t2_excluded(cfg)
    if "t4_payroll" in wanted:
        built["t4_payroll"] = build_t4(cfg)
    if {"t1_uifw", "t2_audit", "t3_budget"} & set(wanted):
        from .sources.municipal_money import MunicipalMoney
        mm = MunicipalMoney(cfg["sources"]["municipal_money_api"])
        if "t1_uifw" in wanted:
            built["t1_uifw"] = build_t1(cfg, mm)
        if "t3_budget" in wanted:
            built["t3_budget"] = build_t3_budget(cfg, mm)
        if "t2_audit" in wanted:
            try:
                built["t2_audit"] = build_t2(cfg, mm)
            except (GateError, RuntimeError) as e:
                t2_error = str(e)[:300]
    if "t3_procurement" in wanted:          # not in TASK_TYPES since 2026-11-04; only via --only
        built["t3_procurement"] = build_t3(cfg)
    if "t2_audit" in wanted:
        apply_audit_rule(cfg, built, t2_error)
    try:
        gate_and_write(cfg, built)
    except GateError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 0 if args.only else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Phase 1, step 1: check the public sources before building anything on them.

Writes review/sources_report.md. Exits non-zero (stopping run_all.sh) if a source the
tasks need is unusable, so no task is silently dropped.
"""
from __future__ import annotations

import json
import sys

from .common import REVIEW, load_config
from .sources.municipal_money import MunicipalMoney


def main() -> int:
    cfg = load_config()
    src = cfg["sources"]
    lines, failures = ["# Source check", ""], []

    mm = MunicipalMoney(src["municipal_money_api"])
    try:
        cubes = mm.cubes()
        names = [c if isinstance(c, str) else c.get("name") for c in cubes]
        lines.append(f"Municipal Money API reachable. Cubes: {', '.join(map(str, names))}")
        for cube in ["uifwexp", "audit_opinions", "municipalities", cfg["tasks"]["t3_budget"]["cube"]]:
            if cube not in names:
                failures.append(f"Municipal Money cube missing: {cube}")
                continue
            model = mm.model(cube)
            dims = list((model.get("dimensions") or {}).keys())
            meas = mm.measures(cube)
            sample = mm.facts(cube, pagesize=3, limit=3)
            lines += ["", f"## {cube}", f"Dimensions: {dims}", f"Measures: {meas}",
                      "Sample rows:", "```", json.dumps(sample, indent=1)[:3000], "```"]
        from .common import RAW
        from .sources.municipal_money import pdf_text
        ops = mm.facts("audit_opinions", pagesize=50, limit=50)
        url_key = next((k for r in ops for k in r if "url" in k.lower()), None)
        texts = [pdf_text(r[url_key], RAW / "audit_pdfs") for r in ops[:5] if url_key and r.get(url_key)]
        usable = sum(1 for t in texts if t)
        lines.append(f"\nAuditor-General report PDFs: report link field = {url_key}; {usable} of {len(texts)} sampled PDFs have a text layer.")
        if not usable:
            lines.append("WARNING: no sampled Auditor-General PDF has extractable text. t2_audit will probably "
                         "fall short and be dropped by the pre-registered rule.")
        lines.append("\nTerms: Municipal Money data is subject to https://municipaldata.treasury.gov.za/terms. Read them before publishing.")
    except Exception as e:  # noqa: BLE001
        failures.append(f"Municipal Money API unusable: {e}")

    try:
        from .build_datasets import annual_period
        from .tasks.t3_budget import amount_type_role, pivot, usable as budget_usable
        cube = cfg["tasks"]["t3_budget"]["cube"]
        period = annual_period(mm, cube)
        types = mm.aggregate(cube, ["amount_type.code", "amount_type.label"], aggregates="_count")
        roles = {amount_type_role(c.get("amount_type.code"), c.get("amount_type.label")) for c in types}
        years = sorted(int(c["financial_year_end.year"]) for c in
                       mm.aggregate(cube, ["financial_year_end.year"], cut={"period_length.length": period}, aggregates="_count")
                       if c.get("financial_year_end.year"))
        lines += ["", f"## {cube} (t3_budget)", f"Annual period_length value: {period}",
                  "Amount types: " + "; ".join(f"{c.get('amount_type.code')} = {c.get('amount_type.label')}" for c in types),
                  f"Financial years with annual figures: {years}"]
        missing = {"adjusted_budget", "audited_actual"} - roles
        if missing:
            failures.append(f"{cube}: no amount type recognised as {sorted(missing)}")
        elif years:
            # which municipalities publish each amount type in each year (a light count query per year)
            best, best_both = None, -1
            lines += ["", "| Year | Municipalities with ADJB | with AUDA | with both |", "|---|---|---|---|"]
            for y in years:
                cnt = mm.aggregate(cube, ["demarcation.code", "amount_type.code", "amount_type.label"],
                                   cut={"financial_year_end.year": y, "period_length.length": period}, aggregates="_count")
                has = {"adjusted_budget": set(), "audited_actual": set()}
                for c in cnt:
                    role = amount_type_role(c.get("amount_type.code"), c.get("amount_type.label"))
                    if role in has:
                        has[role].add(c.get("demarcation.code"))
                both = has["adjusted_budget"] & has["audited_actual"]
                lines.append(f"| {y} | {len(has['adjusted_budget'])} | {len(has['audited_actual'])} | {len(both)} |")
                if len(both) > best_both:
                    best, best_both = y, len(both)
            y = best
            cells = mm.aggregate(cube, ["demarcation.code", "amount_type.code", "amount_type.label", "item.code", "item.label"],
                                 cut={"financial_year_end.year": y, "period_length.length": period})
            by_m = {}
            for c in cells:
                by_m.setdefault(c.get("demarcation.code"), []).append(c)
            ok = sum(1 for mc in by_m.values() if budget_usable(pivot(mc)))
            lines.append(f"\nBest year {y}: {len(by_m)} municipalities, {ok} with 10 or more items having both an "
                         "adjusted budget and an audited actual.")
            if ok < 30:
                failures.append(f"{cube}: only {ok} municipalities usable in the best year ({y})")
        else:
            failures.append(f"{cube}: no financial years with annual figures")
    except Exception as e:  # noqa: BLE001
        failures.append(f"t3_budget source ({cfg['tasks']['t3_budget']['cube']}) unusable: {e}")

    lines += ["", "## Result", *(f"- STOPPED: {f}" for f in failures)] if failures else ["", "## Result", "All sources usable."]
    REVIEW.mkdir(exist_ok=True)
    (REVIEW / "sources_report.md").write_text("\n".join(lines))
    print("\n".join(lines[-(len(failures) + 2):]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

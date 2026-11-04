"""Phase 1, step 1: check the public sources before building anything on them.

Writes review/sources_report.md. Exits non-zero (stopping run_all.sh) if a source the
tasks need is unusable, so no task is silently dropped.
"""
from __future__ import annotations

import json
import sys
from collections import Counter

from .common import REVIEW, load_config
from .sources.municipal_money import MunicipalMoney
from .sources.ocds import registry_releases, window
from .tasks.t3_procurement import flatten_release


def main() -> int:
    cfg = load_config()
    src = cfg["sources"]
    lines, failures = ["# Source check", ""], []

    mm = MunicipalMoney(src["municipal_money_api"])
    try:
        cubes = mm.cubes()
        names = [c if isinstance(c, str) else c.get("name") for c in cubes]
        lines.append(f"Municipal Money API reachable. Cubes: {', '.join(map(str, names))}")
        for cube in ["uifwexp", "audit_opinions", "municipalities"]:
            if cube not in names:
                failures.append(f"Municipal Money cube missing: {cube}")
                continue
            model = mm.model(cube)
            dims = list((model.get("dimensions") or {}).keys())
            meas = mm.measures(cube)
            sample = mm.facts(cube, pagesize=3)[:3]
            lines += ["", f"## {cube}", f"Dimensions: {dims}", f"Measures: {meas}",
                      "Sample rows:", "```", json.dumps(sample, indent=1)[:3000], "```"]
        from .common import RAW
        from .sources.municipal_money import pdf_text
        ops = mm.facts("audit_opinions", pagesize=50)[:50]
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
        if src.get("etenders_source", "registry") == "registry":
            rels = registry_releases(src["ocds_registry_url"], src["ocds_registry_periods"][:1],
                                     src["ocds_date_from"], src["ocds_date_to"], limit=2000)
            lines += ["", f"eTenders data via the OCP Data Registry: {src['ocds_registry_url'].format(period=src['ocds_registry_periods'][0])}"]
        else:
            from datetime import date, timedelta
            d0 = date.fromisoformat(src["ocds_date_from"])
            failed: list[str] = []
            rels = window(src["etenders_ocds_api"], d0, d0 + timedelta(days=6), failed)
            if failed:
                lines += ["", f"eTenders OCDS: {len(failed)} of the first 7 days could not be fetched: {failed}"]
            if len(failed) == 7:
                raise RuntimeError("every day in the first week failed at every page size")
        rows = [r for rel in rels for r in flatten_release(rel)]
        buyers = Counter(r["buyer_id"] for r in rows)
        lines += ["", "## eTenders OCDS", f"Releases sampled: {len(rels)}",
                  f"Award rows with every field the rules need: {len(rows)}",
                  f"Buyers with 15+ usable awards in the sample: {sum(1 for n in buyers.values() if n >= 15)}",
                  "Sample release:", "```", json.dumps(rels[:1], indent=1)[:4000], "```",
                  "Licence: the OCP Data Registry publishes this data under PDDL; the API route falls under the eTenders portal terms."]
        if not rows:
            failures.append("eTenders OCDS returned releases but no award has all required fields")
    except Exception as e:  # noqa: BLE001
        failures.append(f"eTenders OCDS API unusable: {e}")

    lines += ["", "## Result", *(f"- STOPPED: {f}" for f in failures)] if failures else ["", "## Result", "All sources usable."]
    REVIEW.mkdir(exist_ok=True)
    (REVIEW / "sources_report.md").write_text("\n".join(lines))
    print("\n".join(lines[-(len(failures) + 2):]))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

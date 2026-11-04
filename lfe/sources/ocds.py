"""National Treasury eTenders OCDS data. Cached under raw/ocds/ and raw/ocds_registry/.

Two routes to the same publisher's data:
- registry (default): the Open Contracting Partnership Data Registry's bulk files of the
  National Treasury eTenders publication (PDDL licence), downloaded once per year file.
  Used because the eTenders API returned HTTP 500 on almost every request on 2026-11-04.
- api: the eTenders OCDS releases API directly, with the splitting described below.

The API returns HTTP 500 for many requests, most often when a date window or page is large.
So a window that fails is split in half, down to a single day, and a single day that still
fails is retried with smaller pages. Days that fail at every size are skipped and recorded in
raw/ocds/failed_days.json; the dataset README and check_sources report how many, and the build
stops if more than MAX_FAILED_DAY_SHARE of the days could not be fetched.
"""
from __future__ import annotations

import json
import time
from datetime import date, timedelta

import requests

from ..common import RAW, GateError

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "lattanye-finance-eval research client"

PAGE_SIZES = [1000, 200, 50]          # tried in order for a single day that keeps failing
ATTEMPTS = 3
MAX_FAILED_DAY_SHARE = 0.10


class RequestFailed(RuntimeError):
    pass


def _get(api: str, params: dict) -> list[dict]:
    """One request with retries. Raises RequestFailed after ATTEMPTS failures."""
    last = None
    for attempt in range(ATTEMPTS):
        try:
            r = SESSION.get(api, params=params, timeout=120)
            r.raise_for_status()
            data = r.json()
            rels = data.get("releases", data) if isinstance(data, dict) else data
            if not isinstance(rels, list):
                raise ValueError(f"unexpected response shape: {type(rels)}")
            return rels
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (attempt + 1))
    raise RequestFailed(f"eTenders OCDS request failed {ATTEMPTS} times: {params} ({last})")


def _page(api: str, d_from: str, d_to: str, page: int, size: int = 1000) -> list[dict]:
    path = RAW / "ocds" / f"{d_from}_{d_to}_{size}_{page}.json"
    if path.exists():
        return json.loads(path.read_text())
    rels = _get(api, {"PageNumber": page, "PageSize": size, "dateFrom": d_from, "dateTo": d_to})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rels))
    return rels


def _all_pages(api: str, a: date, b: date, size: int) -> list[dict]:
    out, page = [], 1
    while True:
        batch = _page(api, a.isoformat(), b.isoformat(), page, size)
        out += batch
        if len(batch) < size:
            return out
        page += 1


def window(api: str, a: date, b: date, failed: list[str]) -> list[dict]:
    """All releases from a to b inclusive, splitting the window when the API fails."""
    if a < b:
        try:
            return _all_pages(api, a, b, PAGE_SIZES[0])
        except RequestFailed:
            mid = a + (b - a) // 2
            return window(api, a, mid, failed) + window(api, mid + timedelta(days=1), b, failed)
    for size in PAGE_SIZES:
        try:
            return _all_pages(api, a, a, size)
        except RequestFailed:
            continue
    failed.append(a.isoformat())
    return []


def releases(api: str, d_from: str, d_to: str) -> list[dict]:
    """All releases between two dates, month by month, with failed days skipped and recorded."""
    start, end = date.fromisoformat(d_from), date.fromisoformat(d_to)
    out, failed = [], []
    cur = start
    while cur <= end:
        nxt = min((cur.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), end)
        out += window(api, cur, nxt, failed)
        cur = nxt + timedelta(days=1)
    days = (end - start).days + 1
    (RAW / "ocds").mkdir(parents=True, exist_ok=True)
    (RAW / "ocds" / "failed_days.json").write_text(json.dumps({"days": days, "failed": failed}, indent=1))
    if len(failed) > MAX_FAILED_DAY_SHARE * days:
        raise GateError(f"STOPPED: eTenders OCDS failed on {len(failed)} of {days} days "
                        f"(limit {MAX_FAILED_DAY_SHARE:.0%}); see raw/ocds/failed_days.json")
    print(f"eTenders OCDS: {len(out)} releases, {len(failed)} of {days} days could not be fetched")
    return out


# ---------- OCP Data Registry bulk files ----------

KEEP = ("ocid", "date", "buyer", "tender", "awards")


def _download(url: str, path) -> None:
    if path.exists() and path.stat().st_size > 0:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    last = None
    for attempt in range(ATTEMPTS):
        try:
            with SESSION.get(url, stream=True, timeout=300) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            tmp.rename(path)
            return
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (attempt + 1))
    raise RequestFailed(f"OCP Data Registry download failed {ATTEMPTS} times: {url} ({last})")


def _in_range(rel: dict, a: str, b: str) -> bool:
    """A release counts when any award date falls inside the window (dates compared as YYYY-MM-DD)."""
    return any(a <= str((aw or {}).get("date") or "")[:10] <= b for aw in rel.get("awards") or [])


def registry_releases(url_template: str, periods, d_from: str, d_to: str, limit: int | None = None) -> list[dict]:
    """Releases with an award dated d_from..d_to from the registry's per-year JSON Lines files."""
    import gzip
    out = []
    for period in periods:
        path = RAW / "ocds_registry" / f"{period}.jsonl.gz"
        _download(url_template.format(period=period), path)
        n = 0
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                obj = json.loads(line)
                # each line is normally one compiled release; accept a release package too
                rels = obj["releases"] if "releases" in obj and "ocid" not in obj else [obj]
                for rel in rels:
                    n += 1
                    if _in_range(rel, d_from, d_to):
                        out.append({k: rel.get(k) for k in KEEP})
                        if limit and len(out) >= limit:
                            return out
        print(f"OCP Data Registry {period}: {n} releases read, {len(out)} kept so far")
    return out


def load_releases(src: dict) -> list[dict]:
    """The releases build_datasets uses, from whichever route config.yaml names."""
    if src.get("etenders_source", "registry") == "registry":
        return registry_releases(src["ocds_registry_url"], src["ocds_registry_periods"],
                                 src["ocds_date_from"], src["ocds_date_to"])
    return releases(src["etenders_ocds_api"], src["ocds_date_from"], src["ocds_date_to"])

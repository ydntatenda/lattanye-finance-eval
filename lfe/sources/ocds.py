"""Client for National Treasury's eTenders OCDS releases API. Cached under raw/ocds/.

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

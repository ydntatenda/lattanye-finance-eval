"""Client for National Treasury's eTenders OCDS releases API. Cached under raw/ocds/."""
from __future__ import annotations

import json
import time
from datetime import date, timedelta

import requests

from ..common import RAW

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "lattanye-finance-eval research client"


def _page(api: str, d_from: str, d_to: str, page: int, size: int = 1000) -> list[dict]:
    path = RAW / "ocds" / f"{d_from}_{d_to}_{page}.json"
    if path.exists():
        return json.loads(path.read_text())
    params = {"PageNumber": page, "PageSize": size, "dateFrom": d_from, "dateTo": d_to}
    last = None
    for attempt in range(2):
        try:
            r = SESSION.get(api, params=params, timeout=120)
            r.raise_for_status()
            data = r.json()
            rels = data.get("releases", data) if isinstance(data, dict) else data
            if not isinstance(rels, list):
                raise ValueError(f"unexpected response shape: {type(rels)}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(rels))
            return rels
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"eTenders OCDS request failed twice: {params} ({last})")


def releases(api: str, d_from: str, d_to: str, month_chunks: bool = True) -> list[dict]:
    """All releases between two dates, fetched month by month to keep pages small."""
    start, end = date.fromisoformat(d_from), date.fromisoformat(d_to)
    out = []
    cur = start
    while cur <= end:
        nxt = min((cur.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), end)
        page = 1
        while True:
            batch = _page(api, cur.isoformat(), nxt.isoformat(), page)
            out += batch
            if len(batch) < 1000:
                break
            page += 1
        cur = nxt + timedelta(days=1)
    return out

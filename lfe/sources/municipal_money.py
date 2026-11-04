"""Client for the National Treasury Municipal Money API (babbage-style cubes).

Cube structure is discovered at run time from /cubes/<cube>/model rather than assumed.
Responses are cached under raw/ so a rerun never refetches.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from ..common import RAW, stable_hash

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "lattanye-finance-eval research client"


def _get(url: str, params: dict | None = None, cache: bool = True, tries: int = 2) -> dict:
    key = stable_hash(url + json.dumps(params or {}, sort_keys=True))[:24]
    path = RAW / "municipal_money" / f"{key}.json"
    if cache and path.exists():
        return json.loads(path.read_text())
    last = None
    for attempt in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=60)
            r.raise_for_status()
            data = r.json()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Municipal Money request failed twice: {url} {params} ({last})")


class MunicipalMoney:
    def __init__(self, api: str):
        self.api = api.rstrip("/")

    def cubes(self) -> list[str]:
        data = _get(f"{self.api}/cubes", cache=False)
        return list(data.get("data", data) if isinstance(data, dict) else data)

    def model(self, cube: str) -> dict:
        data = _get(f"{self.api}/cubes/{cube}/model")
        return data.get("model", data)

    def facts(self, cube: str, cut: dict | None = None, pagesize: int = 10_000, limit: int | None = None) -> list[dict]:
        params = {"pagesize": pagesize}
        if cut:
            params["cut"] = "|".join(f'{k}:"{v}"' if isinstance(v, str) else f"{k}:{v}" for k, v in cut.items())
        rows, page = [], 1
        while True:
            params["page"] = page
            data = _get(f"{self.api}/cubes/{cube}/facts", params)
            batch = data.get("data", [])
            rows += batch
            total = data.get("total_fact_count", len(rows))
            if not batch or len(rows) >= total or (limit and len(rows) >= limit):
                return rows[:limit] if limit else rows
            page += 1

    def aggregate(self, cube: str, drilldown: list[str], cut: dict | None = None,
                  aggregates: str = "amount.sum", pagesize: int = 10_000) -> list[dict]:
        """Babbage aggregate query: one cell per drilldown combination, summed over the rest."""
        params = {"drilldown": "|".join(drilldown), "aggregates": aggregates, "pagesize": pagesize}
        if cut:
            params["cut"] = "|".join(f'{k}:"{v}"' if isinstance(v, str) else f"{k}:{v}" for k, v in cut.items())
        cells, page = [], 1
        while True:
            params["page"] = page
            data = _get(f"{self.api}/cubes/{cube}/aggregate", params)
            batch = data.get("cells", [])
            cells += batch
            total = data.get("total_cell_count", len(cells))
            if not batch or len(cells) >= total:
                return cells
            page += 1

    def municipalities(self) -> list[dict]:
        return self.facts("municipalities")

    def measures(self, cube: str) -> list[str]:
        m = self.model(cube).get("measures", {})
        return [v.get("ref", k) for k, v in m.items()] if isinstance(m, dict) else []


def pdf_text(url: str, cache_dir: Path) -> str | None:
    """Download an audit report PDF and return its text, or None if it has no text layer."""
    from pypdf import PdfReader

    path = cache_dir / (stable_hash(url)[:24] + ".pdf")
    if not path.exists():
        for attempt in range(2):
            try:
                r = SESSION.get(url, timeout=120)
                r.raise_for_status()
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(r.content)
                break
            except Exception:  # noqa: BLE001
                if attempt == 1:
                    return None
                time.sleep(3)
    try:
        reader = PdfReader(str(path))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:8])
    except Exception:  # noqa: BLE001
        return None
    return text if len(text.strip()) >= 800 else None

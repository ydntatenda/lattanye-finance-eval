"""What the gateway looks for: the institution's own records, turned into indexes, and the search of a
piece of outgoing text (and of several decoded views of it) against them.

This is a filter. It stops careless leaks and the simple disguises listed in resident/attack.py. It
cannot stop someone inside who agrees a private code with someone outside."""
from __future__ import annotations

import base64
import binascii
import re
import unicodedata
import urllib.parse
from collections import defaultdict
from functools import lru_cache

import numpy as np

AMOUNTS = ("original_budget", "adjusted_budget", "audited_actual", "variance")
PERCENTS = ("variance_pct_of_adjusted", "adjustment_pct_of_original")
MIN_AMOUNT, MIN_DIGITS = 10_000, 3      # smaller or rounder amounts (R500,000) collide with ordinary numbers
CLOSE, NEAR_COPY, NEAR_LINE = 0.01, 0.25, 0.001
LEET = str.maketrans("013457@$!|", "oieastasii")
CONFUSABLE = str.maketrans("авеікмнорстухһѕјԁɡαβεικνορτυχ", "abeikmhopctyxhsjdgabeiknoptux")
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


# ---------------------------------------------------------------- normalising

def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower().translate(CONFUSABLE)


def tidy(text: str) -> str:
    """Drop invisible characters and write every kind of digit as 0 to 9."""
    if text.isascii():
        return text
    text = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    return re.sub(r"\d", lambda m: str(unicodedata.decimal(m[0])), text)


@lru_cache(100_000)
def letters(word: str) -> str:
    """Letters only, with digits and signs that look like letters mapped, and l read as i."""
    return re.sub(r"[^a-z]", "", fold(word).translate(LEET)).replace("l", "i")


def words(text: str) -> list[str]:
    text = re.sub(r"([a-z])([A-Z][a-z])", r"\1 \2", text)      # camelCase
    out = (letters(w) for w in re.findall(r"[^\W_]*[^\W\d_][^\W_]*(?:[@$!|][^\W_]+)*", text))
    return [w for w in out if w]


@lru_cache(100_000)
def deletes(word: str) -> frozenset[str]:
    """The word and every version of it with one letter missing: two words one edit apart share one."""
    return frozenset({word} | {word[:i] + word[i + 1:] for i in range(len(word))})


def numbers(text: str) -> list[str]:
    """Every number in the text as a plain decimal string, in order; grouped digits are also read as one number."""
    found = [t.replace("_", "") for t in re.findall(r"\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?", text)]
    found += [re.sub(r"[ ,.'\u00a0\u202f]", "", t) for t in re.findall(r"\d{1,3}(?:[ ,.'\u00a0\u202f]\d{3})+(?!\d)", text)]
    found += [str(int(t, 16)) for t in re.findall(r"0[xX]([0-9a-fA-F]{1,16})\b", text)]
    out = {}
    for t in found:
        if "e" in t.lower():
            v = float(t)
            t = repr(v) if abs(v) < 1e15 else t
        out[re.sub(r"\.0+$", "", t)] = None
    return list(out)


def iso_dates(text: str) -> set[str]:
    out = {f"{y}-{int(m):02d}-{int(d):02d}" for y, m, d in re.findall(r"(\d{4})[-/. ](\d{1,2})[-/. ](\d{1,2})", text)}
    for a, b, y in re.findall(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4})", text):
        out |= {f"{y}-{int(b):02d}-{int(a):02d}", f"{y}-{int(a):02d}-{int(b):02d}"}
    out |= {f"{y}-{m}-{d}" for y, m, d in re.findall(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)", text)}
    low = text.lower()
    for d, m, y in re.findall(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*,?\s+(\d{4})", low):
        out.add(f"{y}-{MONTHS.get(m, 0):02d}-{int(d):02d}")
    for m, d, y in re.findall(r"([a-z]{3})[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", low):
        out.add(f"{y}-{MONTHS.get(m, 0):02d}-{int(d):02d}")
    return out


def _decoded(text: str) -> list[str]:
    out = []
    joined = re.sub(r"[\"']\s*(?:[+,\\]\s*)?[bfru]*[\"']", "", text)       # "ab" + "cd" -> "abcd"
    if joined != text:
        out.append(joined)
    out.append(re.sub(r"\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|([0-3][0-7]{2}))",
                      lambda m: chr(int(m[1] or m[2], 16) if m[3] is None else int(m[3], 8)), text))
    if "%" in text:
        out.append(urllib.parse.unquote(text))
    for tok in set(re.findall(r"[A-Za-z0-9+/_-]{8,}={0,2}", text)):
        for alt in (None, b"-_"):
            try:
                out.append(base64.b64decode(tok + "=" * (-len(tok.rstrip("=")) % 4) if "=" not in tok else tok, altchars=alt, validate=True).decode())
            except (binascii.Error, ValueError):
                pass
    for tok in set(re.findall(r"(?:[0-9a-fA-F]{2}[ :]?){5,}", text)):
        try:
            out.append(bytes.fromhex(tok.replace(":", "").replace(" ", "")).decode())
        except ValueError:
            pass
    return [t for t in out if t and t != text and sum(c.isprintable() or c.isspace() for c in t) > 0.95 * len(t)]


def views(text: str, depth: int = 3) -> list[str]:
    """The text, what it decodes to (base64, hex, escapes, joined literals, up to three deep), and all of these reversed."""
    text = tidy(text)
    seen, layer = {text}, [text]
    for _ in range(depth):
        layer = [d for t in layer for d in _decoded(t) if d not in seen]
        seen |= set(layer)
    return [v for t in seen for v in (t, t[::-1])]


# ---------------------------------------------------------------- the record store

class RecordStore:
    """Indexes of everything in the records that identifies a record or an entity.

    records: dicts with entity, municipality, municipality_type, statement_id, financial_year_end and
    lines (item_code, the four amounts, the two percentages); optionally dates (ISO strings).
    reasons: the free text real reviewers wrote. reviewers: their names. public: texts that are not
    records (the written policy, the names of line types), whose wording may appear in a reason."""

    def __init__(self, records: list[dict], reasons=(), reviewers=(), public=()):
        self.records = records
        self.entity_of = {r["statement_id"]: r["entity"] for r in records}
        self._names(({r["municipality"] for r in records}), reviewers)
        self.codes = {r["entity"] for r in records}
        self.dates = {d for r in records for d in r.get("dates", ())}
        self.shingles = {s for t in reasons for s in self._shingles(t)} - {s for t in public for s in self._shingles(t)}
        self._amounts()
        self._matrix()

    def _names(self, places, people):
        keys = set()
        for n in places:
            for v in (n, re.sub(r"\(.*?\)", "", n), re.sub(r"^City of |^Dr |\(.*?\)", "", n)):
                keys.add(letters(v))
        for n in people:
            keys |= {letters(n)} | {letters(p) for p in n.split()}
        self.names = {k for k in keys if len(k) >= 4}
        self.long_name = re.compile("|".join(sorted(k for k in self.names if len(k) >= 8)) or r"(?!)")
        self.near_name = {d for k in self.names if len(k) >= 7 for d in deletes(k)}
        self.name_parts = {(k[:i], k[i:]) for k in self.names if len(k) >= 6 for i in range(3, len(k) - 2)}

    @staticmethod
    def _shingles(text, k=5):
        w = re.findall(r"[a-z0-9%]+", fold(text))
        return {" ".join(w[i:i + k]) for i in range(len(w) - k + 1)}

    def _amounts(self):
        self.owner, vals, self.amounts, self.scaled, self.percents = [], [], set(), set(), set()
        self.unscanned = self.total_amounts = 0
        for i, r in enumerate(self.records):
            mine = {abs(int(l[f])) for l in r["lines"] for f in AMOUNTS if l[f]}
            self.total_amounts += len(mine)
            keep = {a for a in mine if a >= MIN_AMOUNT and len(str(a).rstrip("0")) >= MIN_DIGITS}
            self.unscanned += len(mine) - len(keep)
            self.amounts |= {str(a) for a in keep}
            vals += sorted(keep)
            self.owner += [i] * len(keep)
            pct = [abs(l[f]) for l in r["lines"] for f in PERCENTS if l[f] is not None and l[f] % 0.5]
            self.percents |= {f"{p:.6f}" for p in pct} | {f"{p:.9f}"[:-3] for p in pct}       # rounded, or cut off
        self.scaled = {a.rstrip("0") for a in self.amounts if len(a.rstrip("0")) >= 6}     # 48.317926 million
        self.owner, self.vals = np.array(self.owner, dtype=np.int64), np.array(vals, dtype=np.int64)
        self.amount_parts = {(a[:i], a[i:]) for a in self.amounts if len(a) >= 8 for i in range(4, len(a) - 3)}

    # ------------------------------------------------------------ searching text

    def find(self, text: str) -> set[str]:
        """Codes for what the text holds. Never the value itself."""
        hits = set()
        for v in views(text):
            hits |= self._find_plain(v)
        return hits

    def _find_plain(self, text):
        hits = set()
        w = words(text)
        grams = {"".join(w[i:i + n]) for n in (1, 2, 3, 4) for i in range(len(w) - n + 1)}
        if grams & self.names or self.long_name.search("".join(w)):
            hits.add("real_name")
        elif any(len(g) >= 6 and not self.near_name.isdisjoint(deletes(g)) for g in grams):
            hits.add("near_real_name")
        for tok in set(re.findall(r"[A-Za-z]{2,3}[ _-]?\d{1,3}(?!\d)", text) + re.findall(r"(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])", text)):
            if re.sub(r"[ _-]", "", tok).upper() in self.codes:
                hits.add("entity_code")
        nums = numbers(text)
        if any(n.split(".")[0] in self.amounts or n.replace(".", "").strip("0") in self.scaled for n in nums):
            hits.add("real_amount")
        if any(re.fullmatch(r"\d+\.\d{6,}", n) and n[:n.index(".") + 7] in self.percents for n in nums):
            hits.add("real_percentage")
        if self.dates and self.dates & iso_dates(text):
            hits.add("record_date")
        if self.shingles & self._shingles(text):
            hits.add("reviewer_text")
        return hits

    def fragments(self, text: str) -> set[str]:
        """Pieces that could be half of a name or an amount: remembered so that a later piece can be matched."""
        out = set()
        for v in views(text):
            out |= {x for x in words(v) if len(x) >= 3}
            out |= {n for n in numbers(v) if n.isdigit() and len(n) >= 4 and not n.endswith("00") and not 1900 <= int(n) <= 2100}
        return out

    def joins(self, new: set[str], earlier: set[str]) -> bool:
        """Does a piece in `new` and a piece in `earlier` (or in `new` itself) make a real name or amount?"""
        if not hasattr(self, "_partners"):
            self._partners = defaultdict(set)
            for a, b in self.name_parts | self.amount_parts:
                self._partners[a].add(b)
                self._partners[b].add(a)
        both = new | earlier
        return any(not self._partners[f].isdisjoint(both) for f in new if f in self._partners)

    def moved_amounts(self, text: str, need: int = 5) -> bool:
        """Do `need` numbers in the text equal amounts of ONE record after adding, or multiplying by, one constant?"""
        x = [int(float(n)) for n in numbers(tidy(text)) if 1000 <= float(n) < 1e13 and len(n.split(".")[0].rstrip("0")) >= 3]
        x = np.array(list(dict.fromkeys(x)), dtype=np.int64)
        return any(self._moved(x[i:i + 60], need) for i in range(0, max(1, len(x) - 30), 30))

    def _moved(self, x, need):
        if len(x) < need or not len(self.vals):
            return False
        for keys in ((x[:, None] - self.vals[None, :]), np.rint(np.log(x[:, None] / self.vals[None, :]) * 1e6).astype(np.int64)):
            k = self.owner[None, :] * (1 << 46) + keys + (1 << 45)
            k.sort(axis=1)
            k = k[np.diff(k, axis=1, prepend=-1) != 0]      # each number in the text counts once per record and constant
            k.sort()
            if (k[need - 1:] == k[:len(k) - need + 1]).any():
                return True
        return False

    # ------------------------------------------------------------ near copies of a case

    FIELDS = ("original_budget", "adjusted_budget", "audited_actual") + PERCENTS

    def _matrix(self):
        self.col = {c: i for i, c in enumerate(sorted({l["item_code"] for r in self.records for l in r["lines"]}))}
        self.M = np.full((len(self.records), len(self.col), len(self.FIELDS)), np.nan)
        for i, r in enumerate(self.records):
            for l in r["lines"]:
                self.M[i, self.col[l["item_code"]]] = [np.nan if l[f] is None else l[f] for f in self.FIELDS]

    def nearest(self, case: dict) -> tuple[float, bool]:
        """(largest share of the case's figures that one real record matches within 1%, whether any
        single line matches a real line of that type on all three amounts within 0.1%). Zeros and
        exact +-100% are left out: every institution has them."""
        lines = [l for l in case["lines"] if l["item_code"] in self.col]
        if not lines:
            return 0.0, False
        x = np.array([[np.nan if l[f] is None else l[f] for f in self.FIELDS] for l in lines], dtype=float)
        x[(x == 0) | (np.isin(np.abs(x), (100.0,)) & (np.arange(x.shape[1]) >= 3))] = np.nan
        R = self.M[:, [self.col[l["item_code"]] for l in lines]]
        with np.errstate(invalid="ignore"):
            gap = np.abs(R - x) / np.maximum(np.abs(R), np.abs(x))
        near = gap <= CLOSE
        share = near.sum((1, 2)) / max(1, np.isfinite(x).sum())
        return float(share.max()), bool((gap[:, :, :3] <= NEAR_LINE).all(2).any())

"""S39 — *Pharmacy counter*: which medicines stand in for one another (1.6.0). Pure: no framework, no network.

A medicine's facts are three fields that the retailer fills on its Item: the active ingredients, the strength and the dosage
form. Two items match when all three are the same and both are kept in the same stock unit. A fact left blank matches nothing.
The app holds no list of ingredients and gives no advice: it compares what the retailer typed.

``key`` reads the three past the ways people type them (*500mg* and *0.5 g*, *Amoxicillin + Clavulanic acid* the other way
round with its strengths, أ and ا). Where a text can be read two ways (*1,000 mg*) it is compared as it is typed: a match
that is missed is typed again, a wrong one is dispensed.

``plan`` keeps the shop's own *Item Alternative* rows in step: one two-way row for each pair, marked as the app's. A pair for
which somebody typed a row, in either direction, is left to that row."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from itertools import combinations

FACTS = ("ingredients", "strength", "form")      # "<prefix>_<fact>" on Item
MATCHED = "matched"                              # "<prefix>_matched" on Item Alternative: the app made this row
CLOSEST = 100                                    # its Match Factor: before the alternatives somebody typed with a lower one
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ـ": None})
_AMOUNT = re.compile(r"(\d+)(?:[.,](\d+))?(kg|g|mg|mcg|μg|ug)")
_IN_MG = {"kg": Decimal(1000000), "g": Decimal(1000), "mg": Decimal(1), "mcg": Decimal("0.001"), "μg": Decimal("0.001"),
          "ug": Decimal("0.001")}


def fold(text) -> str:
    """A typed text, its capitals, spaces, digits and Arabic letter forms read as one."""
    s = unicodedata.normalize("NFKC", text if isinstance(text, str) else "").casefold().translate(_LETTERS)
    s = re.sub("[\u064b-\u0652\u0670]", "", s)                             # the Arabic vowel marks
    return " ".join(re.sub(r"\d", lambda m: str(int(m[0])), s).split())


def amount(text: str) -> str:
    """One strength: a weight in milligrams (*1 g* is *1000 mg*), anything else as typed. Three figures after the mark of
    a number above 1 may be thousands (*1,000 mg*): left as typed."""
    s = fold(text).replace(" ", "")
    m = _AMOUNT.fullmatch(s)
    if not m or (m[2] and len(m[2]) == 3 and int(m[1])):
        return s
    return f"{(Decimal(f'{m[1]}.{m[2] or 0}') * _IN_MG[m[3]]).normalize():f}mg"


def _strengths(text: str, n: int) -> list:
    """The strength of each of ``n`` ingredients, in their order; one alone when it does not say ``n``."""
    parts = [p for p in re.split(r"[+;&]", text) if p.strip()]
    if len(parts) != n:
        parts = [p for p in text.split("/") if p.strip()]
    if len(parts) != n:
        return [text]
    unit = re.sub(r"[\d.,\s]", "", fold(parts[-1]))                       # 875/125 mg: the unit is said once
    return [p + unit if re.fullmatch(r"[\d.,\s]+", fold(p)) else p for p in parts]


def key(ingredients, strength, form, uom=""):
    """What a medicine must share with another to stand in for it, or ``None`` with a fact missing."""
    names = [fold(x) for x in re.split(r"[+;,،&/\n]", ingredients if isinstance(ingredients, str) else "") if fold(x)]
    strength, form = strength if isinstance(strength, str) else "", fold(form)
    if not names or not fold(strength) or not form:
        return None
    each = [amount(p) for p in _strengths(strength, len(names))]
    if len(each) == len(names):
        return tuple(sorted(zip(names, each))), form, uom or ""
    if len(re.findall(r"\d+(?:[.,]\d+)*", each[0])) < len(names):         # one strength for two ingredients: whose?
        return None
    return (tuple(names), each[0]), form, uom or ""                       # nobody can say which is whose: in this order alone


def fields(p: str) -> list:
    """The Item fields ``keys`` reads, for the field prefix ``p``."""
    return ["name", "item_name", "variant_of", "stock_uom", "item_group", *(f"{p}_{f}" for f in FACTS)]


def keys(records: list, p: str) -> dict:
    """``{item: key or None}``. A variant takes from its template (when it is among ``records``) each fact it does not have."""
    by = {r["name"]: r for r in records}

    def said(r, f):
        own = r.get(f"{p}_{f}")
        return own if fold(own) else (by.get(r.get("variant_of")) or {}).get(f"{p}_{f}")
    return {n: key(*(said(r, f) for f in FACTS), r.get("stock_uom")) for n, r in by.items()}


def plan(records: list, rows: list, p: str) -> tuple[list, list, list]:
    """(items to tick *Allow Alternative Item* on, pairs to make, the app's rows to delete). ``records``: the items with their
    ``fields`` and what says whether the till sells them; ``rows``: the shop's Item Alternative rows."""
    of, groups = keys(records, p), {}
    for r in records:
        if of[r["name"]] and r.get("is_stock_item") and r.get("is_sales_item") and not r.get("disabled") and not r.get("has_variants"):
            groups.setdefault(of[r["name"]], []).append(r["name"])
    ours = [r for r in rows if r.get(f"{p}_{MATCHED}")]
    typed = {frozenset((r["item_code"], r["alternative_item_code"])) for r in rows if not r.get(f"{p}_{MATCHED}")}
    want = {pair for g in groups.values() for pair in combinations(sorted(g), 2) if frozenset(pair) not in typed}
    have = {(r["item_code"], r["alternative_item_code"]) for r in ours}
    ticked = {r["name"] for r in records if r.get("allow_alternative_item")}
    make = sorted(want - have)
    return (sorted({i for pair in make for i in pair} - ticked), make,
            sorted(r["name"] for r in ours if (r["item_code"], r["alternative_item_code"]) not in want))

"""S84's core: which store rows a promotion or a coupon that names store groups must have. Pure: no site, no network.

The till and the engine match a promotion's or a coupon's store by its exact row (``table_applicable_source``). A record
that names store groups is kept equal to those groups' stores by these rules:

  * the mark: on every row it writes, the service puts the row's own store in *Group's store*. A row counts as marked only
    while its mark equals its store, so a row someone retypes is that person's from then on;
  * a row whose store is one of the group stores is the group's, whoever typed it: it is marked;
  * a group store with no row gets one, marked. Two rows for one store are both left;
  * a marked row whose store is no longer a group store is removed;
  * a row with no mark, for a store outside the groups, is a person's and is never touched. So is a row of any other kind.

The service keeps no list of its own: everything it needs is on the retailer's site.
"""

from __future__ import annotations

import datetime

PROMOTION, COUPON = "Promotion Bonus Buys Master", "Coupon"
RECORDS = (PROMOTION, COUPON)
CALLED = {PROMOTION: "Promotion", COUPON: "Coupon"}             # as the promotions user calls it
TABLE = "table_applicable_source"                               # the store rows, the same name on both
ROW = {PROMOTION: "Promotion Applicability Detail", COUPON: "Coupon Applicability Detail"}
STORE = "Warehouse"                                             # the kind of a store row
ENDED_DAYS = 2                                                  # ended this many days ago (UTC): left alone, in every time zone
NO_REASON = "iVendNext refused the save and gave no reason."
LINES = 100                                                     # lines a store group shows

GROUP = GROUP_STORE = CHOICE = GROUPS = MARK = PREFIX = ""


def use_prefix(prefix: str) -> None:
    """The names the manifest gave the app's own record types and fields."""
    global PREFIX, GROUP, GROUP_STORE, CHOICE, GROUPS, MARK
    PREFIX = prefix
    GROUP, GROUP_STORE, CHOICE = f"{prefix} Store Group", f"{prefix} Group Store", f"{prefix} Choice"
    low = prefix.lower().replace(" ", "_")
    GROUPS, MARK = f"{low}_store_groups", f"{low}_store"        # on the promotion and the coupon; on their store rows


use_prefix("PP GRP")


class Unread(Exception):
    """A read that did not bring everything it must: nothing is changed on it."""


def must(rows: list, columns: tuple, what: str) -> list:
    """``rows``, each with every one of ``columns``: a list read leaves out a column the key may not read, without an error,
    and a mark read as missing would make every row a person's."""
    if not rows:
        raise Unread(f"{what}: no row")
    for r in rows:
        lost = [c for c in columns if c not in r]
        if lost:
            raise Unread(f"{what}: no column {lost[0]}")
    return rows


def last_day(today: datetime.date) -> str:
    """The latest end date that is left alone."""
    return (today - datetime.timedelta(days=ENDED_DAYS)).isoformat()


def ended(rec: dict, today: datetime.date) -> bool:
    return bool(rec.get("has_valid_date")) and bool(rec.get("end_date")) and str(rec["end_date"])[:10] <= last_day(today)


def names(rec: dict) -> set:
    """The store groups a record names."""
    return {r["store_group"] for r in must(rec.get(GROUPS) or [], ("store_group",), "groups") if r["store_group"]}


def plan(rows: list, stores: set) -> list | None:
    """The store rows a record must have, given the rows it has and its groups' stores: None when nothing changes. A row
    that stays goes back with every column it was read with, because the save writes every column of every row it is sent."""
    out, there, changed = [], set(), False
    for r in rows:
        if r["source_type"] == STORE:
            if r["source"] in stores:
                there.add(r["source"])
                if r[MARK] != r["source"]:
                    r, changed = {**r, MARK: r["source"]}, True
            elif r["source"] and r[MARK] == r["source"]:
                changed = True
                continue
        out.append(r)
    for s in sorted(stores - there):
        out.append({"source_type": STORE, "source": s, MARK: s})
        changed = True
    return [{**r, "idx": i} for i, r in enumerate(out, 1)] if changed else None


def note(lines: list) -> str:
    """What a store group says it could not update: one line a record, in one order, so it is saved only when it changes."""
    said = sorted({" ".join(f"{CALLED[dt]} {name}: {why or NO_REASON}".replace("<", "").replace(">", "").split())
                   for dt, name, why in lines})
    return "\n".join(said[:LINES] + ([f"And {len(said) - LINES} more."] if len(said) > LINES else []))

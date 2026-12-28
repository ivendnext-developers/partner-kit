"""Did a list read bring every field that was asked for? (standard library only)

An administrator takes *Read* on a record type away from the app's role, and the site answers 403. For the types that a site lets every app choose
from (Item, Item Group, Company, User, UOM and Currency) it answers **200, with no error**: the rows come back with the name and a few words (an
item's name, group and description) and without every other field, a joined one or a table's column too. A service that reads such a field with
``row.get(...)`` takes it for *not set*: no age limit, no weight, no share. An empty field is there, as ``None``. So ask, at the door, of every list:

    rows = ...the list's ``data``
    if gone := asked.left_out(rows, fields):
        raise KeyRefused(f"GET {doctype} -> no {gone[0]}: the app's role may not read it")     # your own class for a 401 or a 403

⚠ A field that is itself a table is always left out of a list, right or no right: read its columns (``uoms.uom as unit``).
"""
from __future__ import annotations


def name_of(field: str) -> str:
    """The name a field has in the answer: the one after ``as``, or its own, without its table's."""
    source, _, alias = str(field).partition(" as ")
    return (alias or source.rpartition(".")[2]).strip().strip("`")


def left_out(rows, fields) -> list[str]:
    """The fields asked for that some row does not carry: a right that is missing, never an empty field. ``*`` asks for none by name."""
    names = [name_of(f) for f in fields if f != "*"]
    return [n for n in names if any(n not in r for r in rows if isinstance(r, dict))]

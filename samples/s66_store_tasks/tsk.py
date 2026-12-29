"""S66 — *Store checklists*: the pure core (no network), shared by the service and its tests.

A **template** is a store checklist: its questions in order, each *Yes or no*, *Number* (with the lowest and highest
figures that are in order, and a unit), *Photo* or *Text*; whether it is required; who gets its finding and in how many
days. A **run** is one store's checklist for one day; its questions are copied from the template the first time it is
opened. An **answer** is graded here (``grade``): *Yes* is in order and *No* is a finding; a number outside its range is
a finding; a photo or a text is in order once given. The run's *score* is the share of its items answered and in order.
A supervisor certifies a run with the workflow's *Certify* step, offered only once every required item has an answer
(``CERTIFY_CONDITION``, the same rule as ``missing``); the step and the finding's *Resolve* and *Cancel* keep the typed
*Status* in step (version 0.2.0). An item out of order is a
**finding** (the app's own record, with its owner, its fix-by date and its status) and a to-do for the owner.

The names follow the app's prefix (``use_prefix``): the kit's sample is ``PP TSK``; the App library's app is
``IVENDNEXT TSK``, and its field on the retailer's Warehouse starts with the app's id (``ivendnext_tsk_owner``).
"""

from __future__ import annotations

import datetime
import html
import re

YES_NO, NUMBER, PHOTO, TEXT = "Yes or no", "Number", "Photo", "Text"
KINDS = (YES_NO, NUMBER, PHOTO, TEXT)
IN_ORDER, FINDING = "In order", "Finding"
OPEN, CERTIFIED = "Open", "Certified"
TODO = "ToDo"
F_OPEN, F_RESOLVED, F_CANCELLED = "Open", "Resolved", "Cancelled"
CLOSED_FROM_TODO = "Closed from its to-do."
ANSWER_MAX = 140                   # an answer's text, as a Data field keeps it
SUBJECT_MAX = 140
DEFAULT_FIX_DAYS = 1
NUMBER_RE = re.compile(r"^\s*[-+]?(\d+(\.\d*)?|\.\d+)\s*$")

PREFIX = "PP TSK"
TEMPLATE = RUN = ANSWER = FINDING_DT = SUPERVISOR = ""
RUN_OPEN = RUN_CERTIFIED = FINDING_RESOLVED = FINDING_CANCELLED = ""   # the workflow states (prefixed; both start at Open)
# the Certify step's condition, on the run's own rows: missing() in the site's words (a row's Required is 0 or 1 there);
# a run nobody has opened has no rows yet (its questions are copied at its first opening): never certified empty
CERTIFY_CONDITION = "doc.answers and not [a for a in doc.answers if a.required and not a.result]"
APP_ID = ""


def use_prefix(prefix: str) -> None:
    """Name every record type, role and field from the app's prefix (``PP TSK``, or ``IVENDNEXT TSK``)."""
    global PREFIX, TEMPLATE, RUN, ANSWER, FINDING_DT, SUPERVISOR, APP_ID, RUN_OPEN, RUN_CERTIFIED, FINDING_RESOLVED, FINDING_CANCELLED
    PREFIX = prefix.strip() or "PP TSK"
    TEMPLATE, RUN, ANSWER = f"{PREFIX} Template", f"{PREFIX} Run", f"{PREFIX} Answer"
    FINDING_DT = f"{PREFIX} Finding"
    SUPERVISOR = f"{PREFIX} Supervisor"
    RUN_OPEN, RUN_CERTIFIED = f"{PREFIX} Open", f"{PREFIX} Certified"
    FINDING_RESOLVED, FINDING_CANCELLED = f"{PREFIX} Resolved", f"{PREFIX} Cancelled"
    APP_ID = PREFIX.lower().replace(" ", "_")


use_prefix(PREFIX)


def field(name: str) -> str:
    """A field the app adds to a retailer's record type (Warehouse): ``<app id>_<name>``."""
    return f"{APP_ID}_{name}"


# ── numbers ──
def number(text) -> float | None:
    """A figure typed on the page or in a template's range; None when it is blank or not a number. A comma is read as
    the decimal point when there is no point (``4,5`` on a phone set to a comma-decimal language)."""
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    if isinstance(text, str):
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        if NUMBER_RE.match(text):
            return float(text)
    return None


def signed(row: dict) -> bool:
    """Whether a number item's range goes below zero (a freezer): the page then offers a keypad with a minus key."""
    return any((number(row.get(k)) or 0) < 0 for k in ("low", "high"))


def shown(x: float) -> str:
    """A figure as the page shows it: no trailing zeros (4.0 → 4, 4.50 → 4.5)."""
    return f"{x:.3f}".rstrip("0").rstrip(".") if x == x else ""


def range_words(row: dict) -> str:
    """The range an item's number must be in, in words (``2 to 5 °C``, ``at most 5 °C``), or "" when it has none."""
    low, high, unit = number(row.get("low")), number(row.get("high")), (row.get("unit") or "").strip()
    unit = f" {unit}" if unit else ""
    if low is not None and high is not None:
        return f"{shown(low)} to {shown(high)}{unit}"
    if high is not None:
        return f"at most {shown(high)}{unit}"
    if low is not None:
        return f"at least {shown(low)}{unit}"
    return ""


# ── the questions a run asks ──
def questions(template: dict) -> list[dict]:
    """The run's rows, copied from the template's items in their order (what was asked stays what it was)."""
    out = []
    for it in template.get("items") or []:
        q = (it.get("question") or "").strip()
        if not q:
            continue
        kind = it.get("kind") if it.get("kind") in KINDS else YES_NO
        out.append({"question": q[:SUBJECT_MAX], "kind": kind, "required": 1 if _ticked(it.get("required"), True) else 0,
                    "low": (it.get("low") or "").strip() if isinstance(it.get("low"), str) else _text(it.get("low")),
                    "high": (it.get("high") or "").strip() if isinstance(it.get("high"), str) else _text(it.get("high")),
                    "unit": (it.get("unit") or "").strip(), "finding_owner": it.get("finding_owner") or "",
                    "fix_days": _days(it.get("fix_days"))})
    return out


def _text(x) -> str:
    return "" if x is None else shown(float(x)) if isinstance(x, (int, float)) and not isinstance(x, bool) else str(x)


def _ticked(x, default: bool) -> bool:
    if x is None or x == "":
        return default
    return x in (1, "1", True)


def _days(x) -> int:
    try:
        n = int(x)
    except (TypeError, ValueError):
        return DEFAULT_FIX_DAYS
    return n if n > 0 else DEFAULT_FIX_DAYS


# ── grading ──
class Refusal(ValueError):
    """An answer the page may not write, in words for the person holding the phone."""


def grade(row: dict, answer, photo: str = "") -> tuple[str, str]:
    """``(the answer as kept, "In order" or "Finding")`` for one item, or Refusal in words.

    *Yes or no*: ``Yes`` or ``No``. *Number*: a figure, checked against the item's range. *Photo*: a photo attached to
    the item (``photo``). *Text*: words."""
    kind = row.get("kind")
    if kind == YES_NO:
        if answer not in ("Yes", "No"):
            raise Refusal("Tap Yes or No.")
        return answer, IN_ORDER if answer == "Yes" else FINDING
    if kind == NUMBER:
        x = number(answer)
        if x is None:
            raise Refusal("Type a number.")
        low, high = number(row.get("low")), number(row.get("high"))
        out = (low is not None and x < low) or (high is not None and x > high)
        return shown(x), FINDING if out else IN_ORDER
    if kind == PHOTO:
        if not (photo or row.get("photo")):
            raise Refusal("Take the photo first.")
        return "Photo", IN_ORDER
    text = answer.strip() if isinstance(answer, str) else ""
    if not text:
        raise Refusal("Write the answer first.")
    return text[:ANSWER_MAX], IN_ORDER


def score(rows: list[dict]) -> float:
    """The share of a run's items in order, in per cent with one decimal: of its required items and the optional ones
    answered (an optional item left blank counts neither way; a run with nothing to count scores 0)."""
    counted = [r for r in rows if _ticked(r.get("required"), True) or r.get("result")]
    if not counted:
        return 0.0
    good = sum(1 for r in counted if r.get("result") == IN_ORDER)
    return round(100.0 * good / len(counted), 1)


def findings(rows: list[dict]) -> int:
    return sum(1 for r in rows if r.get("result") == FINDING)


def missing(rows: list[dict]) -> list[str]:
    """The required items with no answer yet, by their question, in the run's order."""
    return [r.get("question") or "" for r in rows if _ticked(r.get("required"), True) and not r.get("result")]


def refusal_to_certify(rows: list[dict]) -> str:
    """Why the run cannot be certified yet, in words naming the items, or "" when it can."""
    left = missing(rows)
    if not left:
        return ""
    names = ", ".join(left[:5]) + (f" and {len(left) - 5} more" if len(left) > 5 else "")
    item = "item has" if len(left) == 1 else "items have"
    return f"Not yet: {len(left)} required {item} no answer: {names}."


# ── the finding ──
def owner_of(row: dict, store_owner: str, keeper: str, answered_by: str) -> str:
    """Who gets the finding: the item's own owner, else the store's *Checklist findings go to*, else whoever last kept the
    template (head office, who may open a finding), else whoever answered."""
    return row.get("finding_owner") or store_owner or keeper or answered_by


def due_of(row: dict, today: datetime.date) -> datetime.date:
    return today + datetime.timedelta(days=_days(row.get("fix_days")))


def subject(store: str, template: str, row: dict) -> str:
    """The to-do's first words: the question first, so a list of them reads apart."""
    return f"{row.get('question') or ''}: {store}, {template}"[:SUBJECT_MAX]


def answer_words(row: dict) -> str:
    """The answer as the finding keeps it, with the range it was outside (``7.5 (in order: 0 to 5 °C)``)."""
    rng = range_words(row) if row.get("kind") == NUMBER else ""
    return f"{row.get('answer') or ''}{f' (in order: {rng})' if rng else ''}"[:ANSWER_MAX]


def new_finding(run: dict, row: dict, owner: str, due: datetime.date, answered_by: str, at: str) -> dict:
    """The finding as the service writes it (the app's own record type): plain values, never markup."""
    return {"run": run["name"], "row": row["name"], "store": run.get("store"), "template": run.get("template"),
            "question": row.get("question"), "answer": answer_words(row), "photo": row.get("photo") or "",
            "answered_by": answered_by, "answered_at": at, "finding_owner": owner, "due": due.isoformat(),
            "status": F_OPEN}


def todo_text(subj: str, due: datetime.date) -> str:
    return f"<p>{html.escape(subj)}</p><p>Fix it by {due.isoformat()}, then use Actions, Resolve on the finding, or close this to-do.</p>"


# ── the day's runs ──
def time_of(text) -> datetime.time | None:
    """A Time field's value (``05:00:00``, ``5:00``) as a time; None when blank or unreadable."""
    if isinstance(text, datetime.time):
        return text
    if not isinstance(text, str) or not text.strip():
        return None
    parts = text.strip().split(".")[0].split(":")
    try:
        h, m, s = (int(p) for p in (parts + ["0", "0"])[:3])
        return datetime.time(h, m, s)
    except ValueError:
        return None


def opens_now(template: dict, now: datetime.datetime) -> bool:
    """Whether a template opened every day is open at the site's ``now`` (its *Opens at*; blank: midnight)."""
    if not _ticked(template.get("every_day"), False) or _ticked(template.get("disabled"), False):
        return False
    at = time_of(template.get("opens_at")) or datetime.time(0, 0)
    return now.time() >= at


def run_key(template: str, store: str, day: datetime.date) -> str:
    """One run per template, store and day: the key two passes at once cannot both write (a unique field)."""
    return f"{template}|{store}|{day.isoformat()}"[:140]


def due_at(template: dict, day: datetime.date) -> str:
    """When the day's run is due: its *Due by* that day (blank: the end of the day), as the site's own time. 0.5.1: a *Due by*
    earlier than *Opens at* is the next day's (a night checklist, opened at 22:00 and due by 06:00)."""
    at = time_of(template.get("due_by")) or datetime.time(23, 59, 59)
    if at < (time_of(template.get("opens_at")) or datetime.time(0, 0)):
        day += datetime.timedelta(days=1)
    return datetime.datetime.combine(day, at).strftime("%Y-%m-%d %H:%M:%S")


def title_of(template: str, store: str) -> str:
    """What the run list shows for a run, a phone's only column (TSKDESKDOOR): *Pre-opening · Thika Road*."""
    return f"{template} · {store}"[:140]


def new_run(template: dict, store: str, day: datetime.date) -> dict:
    return {"template": template["name"], "store": store, "run_date": day.isoformat(), "due": due_at(template, day),
            "status": OPEN, "run_key": run_key(template["name"], store, day), "title": title_of(template["name"], store)}

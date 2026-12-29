"""S16 — *Assign pick route*: the pure core (no framework, no network), shared by the service and its tests.

The shop's Desk button sends one signed POST per press (the Desk action extension point, ``desk_action/1``):

    {"point": "desk_action/1", "context": {"v": 1, "action", "label", "user", "lang",
                                           "records": [{"doctype", "name", "fields": {...send_fields...}}],
                                           "inputs": {"picker", "priority"}, "idempotency_key"}}

``verify`` checks the signature the shop puts on every call; ``plan`` turns one record into the pick task the
service creates over the record API; ``answer`` builds the reply in the extension point's closed vocabulary
(a ``message`` plus at most one of ``open_record`` · ``refresh``). ⛔ The answer never writes anything: the
task is written by the service itself, with its own API key and its own rights, BEFORE it answers.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

TASK = "PP PCK Pick Task"
BODY_MAX = 280        # the most a Desk message holds
SKEW_S = 300          # a request stamped further than this from our clock is refused (a replay window, not a clock)


def use_prefix(prefix: str):
    """The record types under another prefix: ``IVENDNEXT PCK`` for the App library's app."""
    global TASK
    TASK = f"{prefix} Pick Task"


def verify(timestamp: str | None, signature: str | None, raw: bytes, secret: str, now: float | None = None) -> str:
    """``""`` when the request is the shop's, else why not. The signature is base64 HMAC-SHA256 of
    ``<timestamp>.<raw body>`` with the subscription's secret (the installer handed it back once)."""
    ts, sig = timestamp or "", signature or ""
    if not (ts.isascii() and ts.isdigit()) or abs((now or time.time()) - int(ts)) > SKEW_S:
        return "the request's time is missing or too far from ours"
    want = base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig.encode()):
        return "the signature does not match"
    return ""


def context_of(body: dict) -> dict:
    """The press's context, or ``ValueError`` — only the shape this sample needs, checked before any write."""
    if not isinstance(body, dict) or body.get("point") != "desk_action/1":
        raise ValueError("not a desk_action/1 call")
    ctx = body.get("context")
    if not isinstance(ctx, dict) or ctx.get("v") != 1 or not isinstance(ctx.get("records"), list) or not ctx["records"]:
        raise ValueError("no records")
    key = ctx.get("idempotency_key")
    if not isinstance(key, str) or not 8 <= len(key) <= 64:
        raise ValueError("no idempotency key")
    inputs = ctx.get("inputs") or {}
    if not isinstance(inputs.get("picker"), str) or not inputs["picker"]:
        raise ValueError("no picker")
    return ctx


def left(row: dict) -> int:
    """What is still to pick of an order line, in thousandths: what Desk's own delivery note would take. A line the
    supplier sends straight to the customer is never in the store. A site on 0.2 sends neither field: the whole line."""
    return 0 if row.get("delivered_by_supplier") else max(0, (row.get("qty") or 0) - (row.get("delivered_qty") or 0))


def plan(record: dict, inputs: dict, key: str) -> dict:
    """The pick task for one Sales Order: what is left to deliver, ordered by warehouse, then item. Quantities arrive in
    THOUSANDTHS (an integer, the extension points' one rule), so 2.5 units arrive as 2500."""
    f = record["fields"]
    rows = sorted((r for r in f.get("items") or [] if left(r)),
                  key=lambda r: (r.get("warehouse") or f.get("set_warehouse") or "", r.get("item_code") or ""))
    lines = [{"item_code": r["item_code"], "item_name": r.get("item_name"), "qty": left(r) / 1000,
              "uom": r.get("uom"), "warehouse": r.get("warehouse") or f.get("set_warehouse"), "stop": i + 1}
             for i, r in enumerate(rows)]
    return {"doctype": TASK, "sales_order": record["name"], "customer": f.get("customer"),
            "picker": inputs["picker"], "priority": inputs.get("priority") or "Normal",
            "pick_by": f.get("delivery_date"), "press_key": key, "lines": lines}


def summary(tasks: list[dict]) -> str:
    lines = sum(len(t["lines"]) for t in tasks)
    places = len({ln["warehouse"] for t in tasks for ln in t["lines"]})
    return f"{lines} line{'s' if lines != 1 else ''} across {places} warehouse{'s' if places != 1 else ''}"


def named(names: list[str]) -> str:
    """The first two names, and how many more: Desk's message holds 280 characters."""
    return ", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else "")


def answer(tasks: list[dict], names: list[str], already: dict | None = None, nothing: list[str] | None = None) -> dict:
    """The reply. One order: the message, then its task opens. Several (the list's bulk press): the message only.
    The message names no one: the person who pressed chose the picker in the dialog. ``already``: {an order: its other
    task, still open}; ``nothing``: the orders with nothing left to pick, for which no task was made."""
    already, nothing = already or {}, nothing or []
    said = [f"{summary(tasks)}."] if tasks else []
    if nothing:
        said.append(f"Nothing left to pick on {named(nothing)}: no task made.")
    if already and len(tasks) == 1:
        said.append(f"This order has another open task, {next(iter(already.values()))}. Set the one you do not need to "
                    "Picked, or the goods are picked twice.")
    elif already:
        said.append(f"Already had an open task: {named(list(already))}. Set the ones you do not need to Picked, or the "
                    "goods are picked twice.")
    title = "Nothing to pick" if not tasks else "Route assigned" if len(tasks) == 1 else f"{len(tasks)} routes assigned"
    body = " ".join(said)
    out = {"message": {"title": title, "body": body if len(body) <= BODY_MAX else body[:BODY_MAX - 1] + "…", "level": "warning" if already or nothing else "success"}}
    return {**out, "open_record": {"doctype": TASK, "name": names[0]}} if len(tasks) == 1 and not nothing else out

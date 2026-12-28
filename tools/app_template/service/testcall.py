"""The test call: a site (or our server, or ``ivn test``) asks a connection point "do you answer?" without a sale.

A call carrying ``X-iVendNext-Test: 1`` is checked like any call to that point, and then answered without running the
point's handler:

    200 {"test": "ok", "point": "<the point's key>"}
    403 {"error": "not connected: …"}      from a point that reads the site, when the site takes no key of the app's

The order is the whole contract, and every service built from the template keeps it:
  1. the route is matched first: a test call to a route the service does not have answers 404, so a test can never pass
     at a wrong address;
  2. the signature is checked exactly as for a real call, with the same secret: a bad one gets the real refusal;
  3. only then the test answer, and the point's handler never runs: nothing is judged, written or counted. A point whose
     handler reads the site makes the same reads first, for a customer and an item that nobody has (``answer``'s
     ``read``): a key the site refuses, or a right taken away, then shows in *Test connection*, where the administrator
     looks, and for an app CitiXsys hosts the site says there to press *Connect again*.

The connect and disconnect routes are not points: a test call there is an ordinary call. The call's form is the one in
the request to the POS team (a header, nothing in the body); if the POS settles another form, the kit follows it.
Standard library only.
"""
from __future__ import annotations

import json
import sys

import shops                        # the key the site knows the point by (shops.ALIASES, set for a combined app)

HEADER = "X-iVendNext-Test"
NOT_CONNECTED = ("not connected: this site refuses the app's key, or a read it needs; an administrator presses Connect again on its package, "
                 "and gives the app's role its Read again if that does not help")


def is_test(headers) -> bool:
    """Whether the call is a test call (the header's value is exactly ``1``)."""
    value = headers.get(HEADER) if headers is not None else None
    return isinstance(value, str) and value.strip() == "1"


def answer(key: str, read=None, refused=()) -> tuple[int, dict]:
    """The test call's answer for the point ``key`` (the app's own key for it: in an app made from several samples, the
    key carries the sample's tag, as the manifest names it). ``read``: for a point that reads the site, a function that
    makes those reads now, with nothing kept from an earlier call; it raises one of the classes ``refused`` when the site
    has handed over no key or refuses it (401, 403), and anything else when the site cannot be read."""
    try:
        if read:
            read()
    except Exception as e:          # noqa: BLE001 — the class only: no shop data in the log
        print(json.dumps({"test": shops.public_key(key), "error": type(e).__name__}), file=sys.stderr, flush=True)
        return (403, {"error": NOT_CONNECTED}) if isinstance(e, refused) else (503, {"error": "the site cannot be read"})
    return 200, {"test": "ok", "point": shops.public_key(key)}

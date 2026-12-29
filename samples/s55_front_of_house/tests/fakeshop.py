"""A stand-in for the shop as S55's service reads it, as the app's own user: the settings with their store rows and the
shop's ``modified`` check, reservations and waiting parties (the guest's fields kept apart and never answered, as the
shop leaves out a field the app's user may not read), and the till's open-check door (``check_open`` keeping its
first answer for a key, refusing the same key with other arguments; ``floor_status``), and the till's tables (*Retail
Floor Place*, whose ``held_from`` and ``held_to`` the app writes and the floor answers), and the store's Warehouse with
its *Time Zone*. It is the shop as S55 reads it,
never the shop's own rules beyond these."""

import copy
import datetime
import itertools

import app

CO = "Bistro Co"
STORE = "Bistro - BC"
REG = "Bistro R1"
T12, T14 = "FP-T12", "FP-T14"
LABELS = {T12: "Table 12", T14: "Table 14"}
OTHER_STORE, OTHER_PLACE = "Harbour - BC", "FP-H1"     # another store of the chain, with a booked table of its own
GUEST = {"guest_name", "phone", "customer", "notes"}       # the fields only the host role reads


def settings(**row):
    return {"name": CO, "company": CO, "modified": "2026-10-29 09:00:00.000001",
            "stores": [dict({"name": "ROW-1", "parent": CO, "store": STORE, "register": REG, "minutes": 90, "second_check": 0,
                             "run_started": "", "modified": "2026-10-29 09:00:00.000001",
                             "no_show_deposit": "Keep it"}, **row)]}


def booking(name, time_, place=T12, status="Booked", date="2026-10-29", party=4, **kw):
    return dict({"name": name, "status": status, "store": STORE, "booking_date": date, "booking_time": time_,
                 "minutes": None, "party": party, "place": place, "place_label": LABELS.get(place, place),
                 "deposit_sale": None, "deposit_amount": None, "check_name": "", "seat_key": "", "seat_request": "",
                 "app_note": "", "guest_name": "Ana Lima", "phone": "+351 912 000 111", "customer": "CUST-ANA",
                 "notes": "a birthday", "modified": "2026-10-29 10:00:00.000001"}, **kw)


def waiting(name, place=T14, party=2, status="Waiting", **kw):
    return dict({"name": name, "status": status, "store": STORE, "party": party, "place": place,
                 "place_label": LABELS.get(place, place), "check_name": "", "seat_key": "", "seat_request": "",
                 "app_note": "", "guest_name": "Ben Ode", "phone": "+44 7700 900123",
                 "modified": "2026-10-29 19:00:00.000001"}, **kw)


class FakeTenant:
    def __init__(self, reservations=(), waitlist=(), settings_=None, clock="2026-10-29 19:00:00", refuse=None,
                 door_refuse=None, lose_open=0, stale_seat=0, open_checks=(), floor_refuse=None, place_right=True,
                 zone="", store_right=True, check_refuse=None):
        self.settings = {CO: settings_ or settings()}
        self.other_store_saves = None
        self.res = {r["name"]: copy.deepcopy(r) for r in reservations}
        self.wait = {w["name"]: copy.deepcopy(w) for w in waitlist}
        self.clock = datetime.datetime.fromisoformat(clock)
        self.refuse, self.door_refuse, self.lose_open, self.stale_seat = refuse, door_refuse, lose_open, stale_seat
        self.check_refuse = check_refuse     # the status the till refuses to read a check with
        self.floor_refuse = floor_refuse     # the floor read's own refusal (the till asks it first: is the caller assigned?)
        self.keys = {}                   # the door's memory: key → (arguments, check)
        self.checks = [dict(c) for c in open_checks]     # {"check", "place"} already open on the floor
        self.places = {p: {"name": p, "label": LABELS[p], "store": STORE, "held_from": None, "held_to": None}
                       for p in LABELS}
        self.places[OTHER_PLACE] = {"name": OTHER_PLACE, "label": "Table 1", "store": OTHER_STORE,   # another store's
                                    "held_from": "2026-10-29 21:00:00", "held_to": "2026-10-29 22:30:00"}
        self.place_right = place_right   # False: the app's user has no write on the tables (a site not yet updated)
        self.stores = {STORE: {"name": STORE, "warehouse_name": "Bistro", "custom_mpos_time_zone": zone}}
        self.store_right = store_right   # False: the app's user may not read the store (a site on manifest 0.3.0)
        self.n = itertools.count(1)
        self.calls, self.sent = [], []

    def _tick(self) -> str:
        self.clock += datetime.timedelta(seconds=1)
        return self.clock.isoformat(sep=" ") + ".000001"

    def _gate(self, what):
        self.calls.append(what)
        if self.refuse and what.startswith(self.refuse[0]):
            raise app.TenantError(f"{what} -> HTTP {self.refuse[1]}", self.refuse[1], *self.refuse[2:])

    def _table(self, doctype):
        if doctype.endswith(" Reservation"):
            return self.res
        if doctype.endswith(" Waitlist Entry"):
            return self.wait
        if doctype.endswith(" Settings"):
            return self.settings
        if doctype.endswith(" Store"):
            return {r["name"]: r for s in self.settings.values() for r in s["stores"]}
        if doctype == app.PLACE:
            if not self.place_right:
                raise app.TenantError("403", 403, "PermissionError")
            return self.places
        if doctype == "Warehouse":
            if not self.store_right:
                raise app.TenantError("403", 403, "PermissionError")
            return self.stores
        raise app.TenantError("404", 404)

    @staticmethod
    def _as_app(rec):
        """The record as the app's user reads it: the guest's fields are left out."""
        return {k: v for k, v in copy.deepcopy(rec).items() if k not in GUEST}

    # ── the record API ──
    def doc(self, doctype, name):
        self._gate(f"GET {doctype}")
        t = self._table(doctype)
        if name not in t:
            raise app.TenantError("404", 404)
        return self._as_app(t[name])

    def rows(self, doctype, fields, filters, parent=None, order_by=""):
        self._gate(f"LIST {doctype}")
        if doctype.endswith(" Store"):
            src = [dict(r) for s in self.settings.values() for r in s["stores"]]
        else:
            src = [self._as_app(r) for r in self._table(doctype).values()]
        out = []
        for r in src:
            ok = True
            for f, op, v in filters:
                if op == "=" and r.get(f) != v or op == "in" and r.get(f) not in v or \
                        op == ">=" and str(r.get(f) or "") < v:
                    ok = False
            if ok:
                out.append({k: r.get(k) for k in fields if k not in GUEST})
        if order_by:                                            # the one order the app asks: by date, then time
            out.sort(key=lambda r: (str(r.get("booking_date")), str(r.get("booking_time"))))
        return out

    def update(self, doctype, name, body):
        self._gate(f"PUT {doctype}")
        self.sent.append(copy.deepcopy(body))
        t = self._table(doctype)
        rec = t[name]
        if doctype.endswith(" Store") and self.other_store_saves and ("run_started" in body) and \
                (self.other_store_saves[0] == "any" or (self.other_store_saves[0] == "clear" and not body["run_started"])):
            self.other_store_saves = None                       # a save at another store, between this read and this write
            rec["modified"] = self._tick()
        if "modified" in body:
            if self.stale_seat and "seat_key" in body:          # the host saved the record a moment before
                self.stale_seat -= 1
                rec["modified"] = self._tick()
                raise app.TenantError("PUT -> HTTP 417", 417, app.STALE)
            if body["modified"] != rec.get("modified"):
                raise app.TenantError("PUT -> HTTP 417", 417, app.STALE)
        if doctype == app.PLACE:                                # the site stores an empty time as none
            body = {k: (v or None) for k, v in body.items()}
        rec.update({k: v for k, v in body.items() if k != "modified"})
        rec["modified"] = self._tick()
        if doctype.endswith(" Store"):                          # a row's save saves its settings: every row is re-stamped
            for r in self.settings[rec["parent"]]["stores"]:
                r["modified"] = rec["modified"]
        return self._as_app(rec)

    # ── the till's open-check door ──
    def call(self, verb, body=None, query=None):
        self._gate(f"CALL {verb}")
        self.sent.append(copy.deepcopy(body or query))
        if verb == "floor_status":
            if self.floor_refuse:
                kind, code, said = self.floor_refuse
                raise app.TenantError(f"{verb} -> HTTP {code}", code, kind, said)
            places = []
            for p in LABELS:
                cs = [c for c in self.checks if c["place"] == p]
                place = {"place": p, "label": LABELS[p], "status": "seated" if cs else "free",
                         "checks": [{"check": c["check"], "status": c.get("status") or "seated", "covers": c.get("covers")} for c in cs]}     # never its source
                if self.places[p]["held_to"]:                   # the till answers a hold only while one is set
                    place.update(held_from=self.places[p]["held_from"], held_to=self.places[p]["held_to"])
                places.append(place)
            return {"store": query["store"], "sections": [], "places": places, "tabs": []}
        if verb == "check_get":
            if self.check_refuse:
                raise app.TenantError(f"{verb} -> HTTP {self.check_refuse}", self.check_refuse, "PermissionError")
            return {**next(c for c in self.checks if c["check"] == query["check"]), "status": "open"}      # the check's own state, not its table's
        if verb != "check_open":
            raise app.TenantError("404", 404)
        if self.door_refuse:
            kind, code, said = self.door_refuse
            raise app.TenantError(f"{verb} -> HTTP {code}", code, kind, said)
        key = body["key"]
        args = {k: v for k, v in body.items() if k != "key"}
        if key in self.keys:
            first_args, check = self.keys[key]
            if first_args != args:
                raise app.TenantError(f"{verb} -> HTTP 417", 417, "CheckRequestError",
                                      "That key was already used for another request.")
        elif body.get("only_if_free") and any(c["place"] == body["place"] for c in self.checks):
            raise app.TenantError(f"{verb} -> HTTP 417", 417, "PlaceTakenError", "That table has an open check.")
        else:
            check = {"check": f"CHK-{next(self.n):04d}", "version": 1, "status": "open", "store": body["store"],
                     "place": body.get("place"), "covers": body.get("covers"), "lines": []}
            self.keys[key] = (args, check)
            self.checks.append({"check": check["check"], "place": body.get("place")})
        if self.lose_open:
            self.lose_open -= 1
            raise app.TenantError(f"{verb} -> TimeoutError")        # the check opened; the answer was lost
        return copy.deepcopy(check)

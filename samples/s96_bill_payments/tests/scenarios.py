"""One bill paid once, whatever is cut short: the scenarios, run against the stand-in site by ``test_once.py`` and against a real
site by whoever has one (``World`` needs two doors: the app's own user's, and an administrator's).

The biller's side is the stand-in service's own code (``standin/biller_service.py``), called without a network. Every scenario
ends with ``World.settled``: each line's bill is paid once at the biller, or never, and its record says which.
"""

import datetime
import os
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), os.path.join(os.path.dirname(HERE), "standin")]
import app  # noqa: E402
import billers  # noqa: E402
import biller_service  # noqa: E402

bills = app.bills
CALLS = ("doc", "rows", "insert", "update")
WRITES = ("insert", "update")
ACCOUNT = "55501234"


class Cut(BaseException):
    """The service was stopped here: its host went away, or its time ran out."""


class Tap:
    """A door that counts its calls, and does one thing at one of them: ``cut`` the service after it, ``lose`` a write's reply,
    ``drop`` a write on its way, or run ``then`` (another call) right after it."""

    def __init__(self, door, at=None, what=None, then=None):
        self.door, self.at, self.what, self.then, self.n, self.log, self.until = door, at, what, then, 0, [], None

    def __getattr__(self, name):
        real = getattr(self.door, name)
        if name not in CALLS:
            return real

        def call(*a, **k):
            return self.step(name, lambda: real(*a, **k))
        return call

    def step(self, name, real):
        here, self.n = self.n, self.n + 1
        self.log.append(name)
        hit = here == self.at
        if hit and self.what == "drop":
            raise app.TenantError(f"{name} -> TimeoutError")
        try:
            return real()
        finally:
            if hit and self.what == "cut":
                raise Cut()
            if hit and self.what == "lose":
                raise app.TenantError(f"{name} -> TimeoutError")
            if hit and self.what == "then":
                self.then()


class Side(billers.Service):
    """The partner's service, called in process. A call to it is a step of the tap too: its answer may be lost."""

    def __init__(self, partner, tap=None):
        super().__init__({"address": "https://biller.example", "service_key": partner.key}, "standin")
        self.partner, self.tap = partner, tap

    def _call(self, call, seconds, **sent):
        def real():
            code, out = self.partner.answer(call, sent)
            return out if code == 200 else None
        if not isinstance(self.tap, Tap):
            return real()
        try:
            return self.tap.step(call, real)
        except app.TenantError:
            return None


class World:
    def __init__(self, service, boss, item, store, till, account, now, book, currency="AED"):
        """``service()``: a new door of the app's user; ``book(line, details)``: a paid sale with one bill line, its key's two parts."""
        self.service, self.boss, self.item, self.store, self.till, self.account, self.now, self.book, self.currency = service, boss, item, store, till, account, now, book, currency
        self.partner, self.lines = biller_service.Biller(sleep=lambda s: None), []
        self.biller = None

    def bill(self, tap=None, sides=None):
        return app.Payment(tap or self.service(), "standin", self.now(), sides=sides or (lambda *_: Side(self.partner, tap)))

    # ── what is there ──

    def rec(self, line):
        got = app.payments(self.boss, ["line_key", "=", line["key"]])
        return got[0] if got else None

    def query(self, line, why):
        got = self.boss.rows(bills.QUERY, ["name", "why", "finished_as", "biller_reference", "amount", "sale", "service_said"], [["asked_about", "=", f"{self.rec(line)['name']}-{why}"]], "name asc")
        return got[0] if got else None

    # ── a line, and its calls ──

    def look(self, account=ACCOUNT, owed=250.37, least=5, most=250.37, **more):
        return self.boss.insert(bills.PAYMENT, {"state": bills.LOOKED, "biller": self.biller, "item": self.item, "store": self.store, "sale_ref": secrets.token_hex(4), "account": account, "last_four": account[-4:],
                                                "owed": owed, "least": least, "most": most, "currency": self.currency, "digits": bills.digits(self.currency), **more})

    def line(self, amount=250.37, lookup=None, call=(), **booked):
        lookup = lookup or self.look()
        sale, row = self.book({"item_code": self.item, "qty": 1, "amount": amount, "net_amount": amount, "income_account": self.account, "item_tax_rate": "{}", **booked}, bills.detail(lookup))
        d = bills.digits(self.currency)
        out = {"call": "issue", "key": f"{sale}:{row}", "sale": sale, "line": row, "store": self.store, "till": self.till, "item": self.item, "currency": self.currency, "digits": d,
               "amount_minor": bills.minor(amount, d), **dict(call)}
        self.lines.append(out)
        return out

    def ask(self, line, tap=None):
        """(the answer's verdict, its reason), or None: the till got no answer."""
        return self.say(lambda: self.bill(tap).issue(line))

    def cancel(self, line, tap=None):
        return self.say(lambda: self.bill(tap).void({k: line[k] for k in ("key", "sale", "store", "till")}))

    @staticmethod
    def say(call):
        try:
            got = call()
        except (app.Unclear, app.TenantError, Cut):
            return None
        return got["verdict"], got.get("reason") or ""

    def quarter(self, door=None):
        p = app.Pass(door or self.service(), "standin", self.now(), sides=lambda *_: Side(self.partner))
        p.quarter()
        return p

    # ── what must hold ──

    def settled(self, *given, open_=False):
        """``given``: the lines a customer was given a receipt for. Every reference was paid at most once, for its line's amount and
        its lookup's account; a record says *Paid* only when the biller has the money, and *Refused* only when it never will."""
        wrong, taken = [], self.partner.paid()
        pays = [r for c, r in self.partner.calls if c == "pay"]
        for line in self.lines:
            rec = self.rec(line)
            had = taken.get(rec["name"]) if rec else None
            if had and (had["amount_minor"], had["account"]) != (line["amount_minor"], rec["account"]):
                wrong.append("another amount or account was paid")
            if rec and rec["state"] == bills.PAID and not had:
                wrong.append("a payment reads Paid and the biller has none")
            if rec and rec["state"] in bills.CLOSED and had and not self.query(line, bills.LATE):
                wrong.append(f"the biller has a payment that reads {rec['state']}")
            if not open_ and rec and rec["state"] in (bills.POSTING, bills.CANCEL_ASKED):
                wrong.append(f"a payment is left {rec['state']}")
            if line in given and not had:
                wrong.append("a customer has a receipt and the biller was not paid")
        if len(taken) > len({r for r in pays}):
            wrong.append("more was paid than was asked")
        if self.partner.seq > len({r for r in pays}):
            wrong.append("a reference was paid twice")
        return wrong


def stand_in(at="2026-12-24 10:00:00"):
    """A world on the stand-in site, with one biller that is ready."""
    import standin
    site = standin.Site(at)
    boss = site.door("boss")
    site.kept["Account"]["Held for Kingsbury - DXB"] = {"name": "Held for Kingsbury - DXB", "root_type": "Liability", "account_type": "", "is_group": 0, "disabled": 0, "company": "Northgate"}
    site.kept["Item"]["POWER-BILL"] = {"name": "POWER-BILL", "item_name": "Electricity bill", "disabled": 0, "is_stock_item": 0, "custom_is_gift_card": 0, "custom_change_price": 1, bills.TICK: 1, "modified": site.now(),
                                      "item_defaults": [{"name": "d1", "company": "Northgate", "income_account": "Held for Kingsbury - DXB"}], "taxes": [{"item_tax_template": "Zero"}]}
    site.kept["POS Profile"]["Till 1"] = {"name": "Till 1", "company": "Northgate", "income_account": None, "disabled": 0}

    def book(line, detail, **sale):
        name, row = f"INV/{secrets.token_hex(4)}", secrets.token_hex(5)
        site.kept["POS Invoice"][name] = {"name": name, "docstatus": 1, "is_return": 0, "currency": "AED", "posting_date": site.at.date().isoformat(), "creation": site.now(), "set_warehouse": "Mall - DXB", "pos_profile": "Till 1", "custom_pos_opening_entry": "DAY-1", "custom_tender_discount_amount": 0,
                                          "return_against": "", "items": [{"name": row, **line}], "taxes": [{"account_head": "VAT - DXB", "rate": 0}], "details": [{"sale_attribute": bills.DETAIL, "attribute_value": detail}] if detail else [], **sale}
        return name, row
    w = World(lambda: site.door("service"), boss, "POWER-BILL", "Mall - DXB", "Till 1", "Held for Kingsbury - DXB", lambda: site.at, book)
    w.site = site
    w.biller = boss.insert(bills.BILLER, {"biller_name": "Kingsbury Power", "item": "POWER-BILL", "account": "Held for Kingsbury - DXB", "company": "Northgate", "ready": 1, "checked_on": "2026-12-24 09:00:00",
                                          "methods_not_taken": [{"mode_of_payment": "Cash Club"}]})["name"]
    boss.insert(bills.CONNECTION, {"biller": w.biller, "kind": bills.SERVICE, "biller_code": "KP", "address": "https://biller.example", "service_key": "standin-key"})
    return w


# ── the scenarios ──

def _steps(world, run):
    """How many calls ``run`` makes, and which, by running it once with a tap that does nothing."""
    tap = Tap(world.service())
    run(tap)
    return tap.log


def cut_after_each_step(w):
    """The service is stopped after each of its calls, the biller's among them; the till asks again and gets one payment."""
    log, wrong = _steps(w, lambda tap: w.ask(w.line(), tap)), []
    for i in range(len(log)):
        line = w.line()
        w.ask(line, Tap(w.service(), i, "cut"))
        if w.ask(line) != ("issued", ""):
            wrong.append(f"cut at {i}: not issued")
    return wrong + w.settled(*w.lines)


def each_reply_lost(w):
    """Each write's reply is lost, or the write itself; the same for the biller's answer."""
    log, wrong = _steps(w, lambda tap: w.ask(w.line(), tap)), []
    for what in ("lose", "drop"):
        for i, name in enumerate(log):
            if name in (*WRITES, "pay"):
                line = w.line()
                w.ask(line, Tap(w.service(), i, what))
                if w.ask(line) != ("issued", ""):
                    wrong.append(f"{what} at {i}: not issued")
    return wrong + w.settled(*w.lines)


def try_again_during_the_first_ask(w):
    """A cashier presses **Try again** at each step of the first ask."""
    log, wrong = _steps(w, lambda tap: w.ask(w.line(), tap)), []
    for i in range(len(log)):
        line, second = w.line(), []
        first = w.ask(line, Tap(w.service(), i, "then", lambda line=line, second=second: second.append(w.ask(line))))
        if not {first, *second} <= {("issued", ""), None} or w.ask(line) != ("issued", ""):
            wrong.append(f"asked at {i}: {first} {second}")
    return wrong + w.settled(*w.lines)


def two_sales_name_one_lookup(w):
    """Two sales with one *Bill reference*: one is paid, the other refused, at whatever step the second comes."""
    log, wrong = _steps(w, lambda tap: w.ask(w.line(), tap)), []
    for i in range(len(log)):
        lookup = w.look()
        one, two, second = w.line(lookup=lookup), w.line(lookup=lookup), []
        first = w.ask(one, Tap(w.service(), i, "then", lambda two=two, second=second: second.append(w.ask(two))))
        got = sorted([str(w.ask(one)), str(w.ask(two))])
        if got != sorted([str(("issued", "")), str(("refuse", bills.USED_UP))]):
            wrong.append(f"at {i}: {first} {second} {got}")
        if (first == ("issued", "") and w.ask(one) != first) or (second == [("issued", "")] and w.ask(two) != ("issued", "")):
            wrong.append(f"at {i}: a receipt was given and later refused")
    return wrong + w.settled()


def a_cancel_at_each_step(w):
    """The sale is cancelled, or **Cancel code** pressed, at each step of the ask: the money goes back only once the biller has none."""
    log, wrong = _steps(w, lambda tap: w.ask(w.line(), tap)), []
    for keeps in (False, True):
        for i in range(len(log)):
            line, said = w.line(), []

            def cancel(line=line, said=said, keeps=keeps):
                w.partner.mode = "keeps" if keeps else "up"
                said.append(w.cancel(line))
                w.partner.mode = "up"
            asked = w.ask(line, Tap(w.service(), i, "then", cancel))
            again, rec = w.ask(line), w.rec(line)
            if said[0] == ("voided", "") and (again or ("",))[0] == "issued":
                wrong.append(f"at {i}: issued after a cancel that went through")
            if said[0] and said[0][0] == "refuse" and again != ("issued", ""):
                wrong.append(f"at {i}: the biller kept it and the till reads {again}")
            if rec["state"] == bills.PAID and said[0] == ("voided", ""):
                wrong.append(f"at {i}: refunded and paid ({asked})")
    return wrong + w.settled()


def a_cancel_cut_at_each_step(w):
    """The service is stopped, or a reply lost, at each step of a cancel; the next press ends it."""
    line = w.line()
    w.ask(line)
    log, wrong = _steps(w, lambda tap: w.cancel(line, tap)), []
    for what in ("cut", "lose", "drop"):
        for i, name in enumerate(log):
            if what == "cut" or name in (*WRITES, "cancel"):
                line = w.line()
                w.ask(line)
                w.cancel(line, Tap(w.service(), i, what))
                if w.cancel(line) != ("voided", ""):
                    wrong.append(f"{what} at {i}: not voided")
                if w.ask(line) != ("refuse", bills.WAS_CANCELLED):
                    wrong.append(f"{what} at {i}: an ask after a cancel")
    return wrong + w.settled()


def a_cancel_before_any_ask(w):
    """A cancel that comes first wins over the ask that follows."""
    line = w.line()
    wrong = [] if w.cancel(line) == ("voided", "") and w.ask(line) == ("refuse", bills.WAS_CANCELLED) else ["the ask was not refused"]
    line = w.line()
    log = _steps(w, lambda tap: w.cancel(line, tap))
    for i in range(len(log)):
        line = w.line()
        w.cancel(line, Tap(w.service(), i, "then", lambda line=line: w.ask(line)))
        if w.cancel(line) != ("voided", ""):
            wrong.append(f"asked at {i} of a cancel: not voided")
    return wrong + w.settled()


def the_pass_beside_a_call(w):
    """The quarter-hour pass runs at each step of an ask and of a cancel, and pays nothing twice."""
    log, wrong = _steps(w, lambda tap: w.ask(w.line(), tap)), []
    for i in range(len(log)):
        line = w.line()
        w.ask(line, Tap(w.service(), i, "then", w.quarter))
        if w.ask(line) != ("issued", ""):
            wrong.append(f"the pass at {i}")
        w.cancel(line, Tap(w.service(), min(i, 5), "then", w.quarter))
    return wrong + w.settled()


ALL = [cut_after_each_step, each_reply_lost, try_again_during_the_first_ask, two_sales_name_one_lookup, a_cancel_at_each_step, a_cancel_cut_at_each_step, a_cancel_before_any_ask, the_pass_beside_a_call]


def later(at, **delta):
    return at + datetime.timedelta(**delta)

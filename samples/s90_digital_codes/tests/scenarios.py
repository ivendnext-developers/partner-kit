"""One code for one line, whatever is cut short: the scenarios, run against the stand-in site by ``test_one_code.py`` and
against a real site by whoever has one (``World`` needs two doors: the app's own user's, and an administrator's).

Every scenario ends with ``World.settled``: each line has one code or a refusal, no code has two lines, none is lost.
"""

import datetime
import os
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service")]
import app  # noqa: E402

dc = app.dc
WRITES = ("insert", "update")
CALLS = ("doc", "rows", "insert", "update")


class Cut(BaseException):
    """The service was stopped here: its host went away, or its time ran out."""


class Tap:
    """A door that counts its calls, and does one thing at one of them: ``cut`` the service after it, ``lose`` a write's reply,
    ``drop`` a write on its way, or run ``then`` (another call) right after it."""

    def __init__(self, door, at=None, what=None, then=None):
        self.door, self.at, self.what, self.then, self.n, self.log = door, at, what, then, 0, []
        self.until = None

    def __getattr__(self, name):
        real = getattr(self.door, name)
        if name not in CALLS:
            return real

        def call(*a, **k):
            here, self.n = self.n, self.n + 1
            self.log.append(name)
            hit = here == self.at
            if hit and self.what == "drop":
                raise app.TenantError(f"{name} -> TimeoutError")
            try:
                return real(*a, **k)
            finally:
                if hit and self.what == "cut":
                    raise Cut()
                if hit and self.what == "lose":
                    raise app.TenantError(f"{name} -> TimeoutError")
                if hit and self.what == "then":
                    self.then()
        return call


class World:
    def __init__(self, service, boss, item, store, today, currency="AED", face=50):
        self.service, self.boss, self.item, self.store, self.now = service, boss, item, store, today      # ``service()``: a new door
        self.currency, self.face, self.lines = currency, face, []

    # ── what is there ──

    def codes(self, **by):
        return self.boss.rows(dc.CODE, ["name", "batch", "status", "line_key", "sale", "store", "issued_on"], [["item", "=", self.item], *([k, "=", v] for k, v in by.items())], "name asc")

    def sale(self, line):
        got = self.boss.rows(dc.SALE, ["name", "state", "digital_code", "reason"], [["name", "=", line["key"]]], "name asc")
        return got[0] if got else None

    def request(self, code):
        got = self.boss.rows(dc.REQUEST, ["name", "finished_as", "item", "sale", "store"], [["name", "=", code]], "name asc")
        return got[0] if got else None

    def load(self, n=4, **more):
        """A batch of made-up codes that the pass has looked at."""
        b = self.boss.insert(dc.BATCH, {"item": self.item, "face_value": self.face, "currency": self.currency, "code_length": 12, **more})
        for _ in range(n):
            self.boss.insert(dc.CODE, {"batch": b["name"], "code": secrets.token_hex(6).upper()})
        self.quarter()
        return b["name"]

    def quarter(self, door=None):
        p = app.Pass(door or self.service(), self.now())
        p.quarter()
        return p

    # ── a line, and its calls ──

    def line(self, **more):
        sale, row = f"DGC-T/{secrets.token_hex(4)}", secrets.token_hex(5)
        out = {"key": f"{sale}:{row}", "sale": sale, "line": row, "store": self.store, "item": self.item, "currency": self.currency, "exponent": 2,
               "face_minor": self.face * 100, "face_value": float(self.face), "amount": float(self.face), "ref": False, **more}
        self.lines.append(out)
        return out

    def ask(self, line, tap=None, pick=lambda codes: codes[0]):
        """(the answer's verdict, its ``ref`` or its reason), or None: the till got no answer."""
        return self.say(app.Till(tap or self.service(), line, self.now(), pick).issue)

    def cancel(self, line, tap=None, ref=False):
        return self.say(app.Till(tap or self.service(), {**line, "ref": ref}, self.now()).void)

    @staticmethod
    def say(call):
        try:
            got = call()
        except (app.Unclear, app.TenantError, Cut):
            return None
        return got["verdict"], got.get("ref") or got.get("reason") or ""

    # ── what must hold ──

    def settled(self, *given):
        """``given``: the lines a customer was shown a code for. Every code is on sale, or held by one line that names it."""
        codes, wrong = self.codes(), []
        held = {}
        for c in codes:
            if c["status"] == dc.AVAILABLE and c["line_key"]:
                wrong.append("a code on sale still names a line")
            if c["status"] in (dc.ISSUED, dc.REFUND_ASKED, dc.CANCELLED):
                held.setdefault(c["line_key"], []).append(c)
        for line in self.lines:
            sale, mine = self.sale(line), held.pop(line["key"], [])
            if len(mine) > 1:
                wrong.append(f"a line holds {len(mine)} codes")
            if mine and (not sale or sale["digital_code"] != mine[0]["name"]):
                wrong.append("a line's code sale does not name its code")
            if mine and sale and sale["state"] not in (dc.ISSUED, dc.CANCEL_ASKED) and mine[0]["status"] != dc.CANCELLED:
                wrong.append(f"a code is lost: its line is {sale['state']}")
            if line in given and not mine:
                wrong.append("a code that was shown is held by nobody")
        if held:
            wrong.append("a code is held by a line nobody sold")
        return wrong


def steps(world, call) -> int:
    """How many calls of the site one whole run of ``call(tap)`` makes."""
    tap = Tap(world.service())
    call(tap)
    return tap.n


# ── the scenarios: each gives a list of what went wrong ──

def cut_after_each_step(w):
    """The service is stopped after each of its calls in turn; the till asks again."""
    out = []
    for n in range(steps(w, lambda t: w.ask(w.line(), t))):
        line, before = w.line(), len(w.codes(status=dc.AVAILABLE))
        w.ask(line, Tap(w.service(), n, "cut"))
        got = w.ask(line)
        if not got or got[0] != "issued" or w.ask(line) != got:
            out.append(f"cut after call {n}: the next ask got {got and got[0]}")
        if before - len(w.codes(status=dc.AVAILABLE)) != 1:
            out.append(f"cut after call {n}: not one code left the stock")
        out += [f"cut after call {n}: {x}" for x in w.settled(line)]
    return out


def a_lost_reply_to_each_write(w, what="lose"):
    out = []
    tap = Tap(w.service())
    w.ask(w.line(), tap)
    for n in [i for i, name in enumerate(tap.log) if name in WRITES]:
        line, before = w.line(), len(w.codes(status=dc.AVAILABLE))
        first = w.ask(line, Tap(w.service(), n, what))
        got = w.ask(line)
        if not got or got[0] != "issued" or (first and first != got):
            out.append(f"{what} at write {n}: {first and first[0]}, then {got and got[0]}")
        if before - len(w.codes(status=dc.AVAILABLE)) != 1:
            out.append(f"{what} at write {n}: not one code left the stock")
        out += [f"{what} at write {n}: {x}" for x in w.settled(line)]
    return out


def a_write_that_never_arrived(w):
    return a_lost_reply_to_each_write(w, "drop")


def try_again_during_the_first_ask(w):
    out = []
    for n in range(steps(w, lambda t: w.ask(w.line(), t))):
        line, second, before = w.line(), [], len(w.codes(status=dc.AVAILABLE))
        first = w.ask(line, Tap(w.service(), n, "then", lambda line=line, second=second: second.append(w.ask(line, pick=lambda codes: codes[-1]))))
        said = {a for a in (first, *second) if a}
        if len(said) != 1 or next(iter(said))[0] != "issued":
            out.append(f"a second ask after call {n}: {len(said)} different answers")
        if before - len(w.codes(status=dc.AVAILABLE)) != 1:
            out.append(f"a second ask after call {n}: not one code left the stock")
        out += [f"a second ask after call {n}: {x}" for x in w.settled(line)]
    return out


def two_lines_reach_for_one_code(w):
    out = []
    for n in range(steps(w, lambda t: w.ask(w.line(), t))):
        one, two, other = w.line(), w.line(), []
        first = w.ask(one, Tap(w.service(), n, "then", lambda two=two, other=other: other.append(w.ask(two))))
        got = [first or w.ask(one), other[0] or w.ask(two)]
        if [g and g[0] for g in got] != ["issued", "issued"] or got[0] == got[1]:
            out.append(f"another line after call {n}: {[g and g[0] for g in got]}, the same code: {got[0] == got[1]}")
        out += [f"another line after call {n}: {x}" for x in w.settled(one, two)]
    return out


def a_cancel_at_each_step(w, beside=False, ref=False):
    """A cancel with no reference arrives at each step of an ask, alone or beside another till selling the same item. If it
    is *voided* the till refunds the line: then the ask must have given nothing, and the code is on sale again."""
    out = []
    for n in range(steps(w, lambda t: w.ask(w.line(), t))):
        line, other, said, free = w.line(), w.line() if beside else None, [], len(w.codes(status=dc.AVAILABLE))

        def then():
            if beside:
                w.ask(other)
            said.append(w.cancel(line, ref=ref))
            if beside:
                w.ask(other)
        answer = w.ask(line, Tap(w.service(), n, "then", then))
        void, later = said[0], w.ask(line)
        at = f"a cancel after call {n}{' beside another till' if beside else ''}"
        if later is None or later[0] != "refuse":
            out.append(f"{at}: a later ask got {later and later[0]}")
        if void and void[0] == "voided":
            if answer and answer[0] == "issued":
                out.append(f"{at}: the money went back and the code was given")
            if free - len(w.codes(status=dc.AVAILABLE)) != (1 if beside else 0):
                out.append(f"{at}: the code is not on sale again")
        elif not void or w.sale(line)["state"] != dc.CANCEL_ASKED or w.codes(line_key=line["key"])[0]["status"] != dc.REFUND_ASKED:
            out.append(f"{at}: refused, and the code does not wait for its vendor")
        out += [f"{at}: {x}" for x in w.settled(*([line] if answer and answer[0] == "issued" else []), *([other] if beside else []))]
    return out


def a_cancel_beside_another_till(w):
    return a_cancel_at_each_step(w, beside=True)


def an_ask_at_each_step_of_a_cancel(w):
    """The till's retry runs inside a cancel, at each of its steps: of a line still waiting, and of one whose call was cut off
    after it claimed a code."""
    out = []
    whole = steps(w, lambda t: w.ask(w.line(), t))
    for cut in (None, *range(whole)):
        for n in range(8):
            line, asked = w.line(), []
            if cut is not None:
                w.ask(line, Tap(w.service(), cut, "cut"))
            tap = Tap(w.service(), n, "then", lambda line=line, asked=asked: asked.append(w.ask(line)))
            void = w.cancel(line, tap) or w.cancel(line)
            if not asked:
                break
            w.quarter_after(line)
            at = f"an ask after call {n} of a cancel, the first ask cut at {cut}"
            gave = asked[0] and asked[0][0] == "issued"
            if void[0] == "voided" and gave:
                out.append(f"{at}: the money went back and the code was given")
            if (w.ask(line) or ("none",))[0] != "refuse":
                out.append(f"{at}: a later ask was not refused")
            out += [f"{at}: {x}" for x in w.settled(*([line] if gave else []))]
    return out


def a_cancel_cut_at_each_step(w):
    """A cancel of a line whose first ask was cut off, itself cut off: the pass takes the code back."""
    out = []
    for cut in range(steps(w, lambda t: w.ask(w.line(), t)) - 1):
        for n in range(8):
            line, free = w.line(), len(w.codes(status=dc.AVAILABLE))
            w.ask(line, Tap(w.service(), cut, "cut"))
            tap = Tap(w.service(), n, "cut")
            w.cancel(line, tap)
            if tap.n <= n:
                break
            again = w.cancel(line)
            w.quarter_after(line)
            at = f"a cancel cut after call {n}, the ask at {cut}"
            if again and again[0] == "voided" and len(w.codes(status=dc.AVAILABLE)) != free:
                out.append(f"{at}: the code is not on sale again")
            if not again:
                out.append(f"{at}: the next cancel got no answer")
            out += [f"{at}: {x}" for x in w.settled()]
    return out


def a_batch_stopped_between_two_asks(w):
    """At each step of an ask, the batch its code is of is stopped, and the till asks again: the second ask gives another code, and
    the first may claim its own after that. It goes back on sale."""
    out = []
    first = w.load(40, use_by="2099-12-31")                     # sells before the batches with no date
    for n in range(steps(w, lambda t: w.ask(w.line(), t))):
        line, said, free = w.line(), [], len(w.codes(status=dc.AVAILABLE))

        def then():
            w.boss.update(dc.BATCH, first, {"stop_selling": 1})
            said.append(w.ask(line))
        got = w.ask(line, Tap(w.service(), n, "then", then))
        w.boss.update(dc.BATCH, first, {"stop_selling": 0})
        if len({a for a in (got, *said) if a}) != 1:
            out.append(f"stopped after call {n}: not one answer")
        if free - len(w.codes(status=dc.AVAILABLE)) != 1:
            out.append(f"stopped after call {n}: not one code left the stock")
        out += [f"stopped after call {n}: {x}" for x in w.settled(line)]
    return out


def the_pass_at_each_step(w):
    """The pass runs whole at each step of an ask, and of a cancel after it."""
    out = []
    for n in range(steps(w, lambda t: w.ask(w.line(), t))):
        line = w.line()
        got = w.ask(line, Tap(w.service(), n, "then", lambda line=line: w.quarter_after(line))) or w.ask(line)
        if not got or got[0] != "issued":
            out.append(f"the pass after call {n} of an ask: {got and got[0]}")
        out += [f"the pass after call {n} of an ask: {x}" for x in w.settled(line)]
        void = w.cancel(line, Tap(w.service(), n, "then", lambda line=line: w.quarter_after(line)), ref=True)
        if not void or void[0] != "refuse" or w.codes(line_key=line["key"])[0]["status"] != dc.REFUND_ASKED:
            out.append(f"the pass after call {n} of a cancel: {void and void[0]}")
        out += [f"the pass after call {n} of a cancel: {x}" for x in w.settled(line)]
    return out


def the_vendor_blocks_the_code(w):
    """Refused, then blocked, then voided; the pass after it leaves the code Cancelled. And put back before the press."""
    out, line = [], w.line()
    ref = w.ask(line)[1]
    first = w.cancel(line, ref=True)
    if first != ("refuse", dc.BLOCK_FIRST) or not w.request(ref):
        out.append(f"the first cancel: {first}")
    w.answer_request(ref, dc.NOT_BLOCKED)
    if w.cancel(line, ref=True) != ("refuse", dc.CANNOT_BLOCK):
        out.append("a vendor that will not block it is not told")
    w.answer_request(ref, "")
    if w.cancel(line, ref=True) != ("refuse", dc.BLOCK_FIRST):
        out.append("asked again, and the cancel is not refused")
    w.answer_request(ref, dc.BLOCKED)
    for n in range(12):                     # cut at each step on the way: it ends voided, once
        tap = Tap(w.service(), n, "cut")
        w.cancel(line, tap, ref=True)
        if tap.n <= n:
            break
    if w.cancel(line, ref=True) != ("voided", "") or w.sale(line)["state"] != dc.CANCELLED:
        out.append("blocked, and not voided")
    w.quarter_after(line)
    if [c["status"] for c in w.codes(line_key=line["key"])] != [dc.CANCELLED]:
        out.append("the pass put a blocked code back on sale")
    if (w.ask(line) or ("none",))[0] != "refuse":
        out.append("a cancelled line was given a code again")
    return out + w.settled()


ALL = (cut_after_each_step, a_lost_reply_to_each_write, a_write_that_never_arrived, try_again_during_the_first_ask, two_lines_reach_for_one_code,
       a_cancel_at_each_step, a_cancel_beside_another_till, an_ask_at_each_step_of_a_cancel, a_cancel_cut_at_each_step, a_batch_stopped_between_two_asks,
       the_pass_at_each_step,
       the_vendor_blocks_the_code)


class Later(World):
    """What a scenario needs beyond the doors: a pass that believes a quarter of an hour went by, and head office's answer."""

    def quarter_after(self, line):
        """The pass, as it would run a quarter of an hour after this line's last call (its wait set to nothing)."""
        was, app.LEFT_S = app.LEFT_S, -60
        try:
            return self.quarter()
        finally:
            app.LEFT_S = was

    def answer_request(self, ref, mark):
        """The mark the workflow leaves. On a real site the manager's own step writes it: give a World that takes the step."""
        self.boss.update(dc.REQUEST, ref, {"finished_as": mark})


def stand_in(n=400):
    """The world on the stand-in site, with one batch of ``n`` codes."""
    import standin
    site = standin.Site()
    now = datetime.datetime(2026, 12, 24, 10, 0)
    w = Later(lambda: site.door("service"), site.door("boss"), "TOPUP-50", "Mall - DXB", lambda: now)
    w.site = site
    if n:
        w.load(n)
    return w

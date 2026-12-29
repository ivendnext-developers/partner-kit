"""S96 — *Bill payments*: what the app knows without asking anybody (standard library only, nothing of the web).

The names of its records; the words a cashier reads; when a sale with a bill may be paid (``before_payment``); when a booked
line is exactly what was agreed (``booked_as_agreed``); what a day's bills come to. The rule that one bill is paid once, to
the account looked up on that sale, is the service's (``service/app.py``): it lives in the order of its reads and writes.
"""

from __future__ import annotations

import json
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PREFIX = "PP BIL"
BILLER = CONNECTION = PAYMENT = QUERY = DAY = TICK = ""
DETAIL = "Bill reference"                       # the sale detail the lookup page answers


def use_prefix(prefix: str) -> None:
    """The record types of this copy of the app: the sample's ``PP BIL``, the App library's ``IVENDNEXT BIL``, or your own."""
    global PREFIX, BILLER, CONNECTION, PAYMENT, QUERY, DAY, TICK
    PREFIX = prefix
    BILLER, CONNECTION, PAYMENT, QUERY, DAY = (f"{prefix} {n}" for n in ("Biller", "Biller Connection", "Bill Payment", "Bill Payment Query", "Bills by Day"))
    TICK = f"{prefix.lower().replace(' ', '_')}_paid_for_customer"          # the tick on Item that names the lines to post


use_prefix(PREFIX)

# a payment's states, and the marks the query's workflow leaves (never a state's name: the retailer may add states)
LOOKED, POSTING, PAID, REFUSED, CANCEL_ASKED, CANCELLED = "Looked up", "Posting", "Paid", "Refused", "Cancel asked", "Cancelled"
CLOSED = (REFUSED, CANCELLED)
MONEY_BACK, KEEPS = "Money can go back", "Biller keeps it"
# why head office is asked about a payment: the key's ending, and its words
REFUND, UNSETTLED, LATE = "refund", "unsettled", "late"
WHY = {REFUND: "A customer asks for the money back", UNSETTLED: "The biller has not settled it for a day", LATE: "The biller paid it after it was closed"}
SIMULATOR, SERVICE = "Simulator", "Biller service"

LINE_MAX, SENTENCE_MAX, MORE_LINES = 48, 100, 3     # characters the till prints on a line; of a biller's sentence; a biller's own lines
STAMP = "%Y-%m-%d %H:%M:%S"

# Why a paid line is refused. The till writes "Biller could not issue <item>: <reason>. Refund this line.": a phrase, no full stop.
NO_LOOKUP, NO_BILLER, DISCOUNTED, TAXED = "no account was looked up for it", "no biller is set up for it", "a discount was taken on it", "tax was taken on it"
WRONG_ACCOUNT, NOT_ONE, OTHER_MONEY, OUTSIDE = "this till books it to the wrong account", "it was sold more than once on one line", "its currency is not the lookup's", "the biller does not take this amount"
USED_UP, NOT_NEWEST, WAS_CANCELLED, SALE_CANCELLED = "its account was already paid on another sale", "another account was looked up after this one", "this payment was cancelled", "its sale was cancelled"
# A cancel's sentence is shown alone, 140 characters at most.
KEPT_ASK = "The biller has this payment and has not given it back. Head office has been told. Press Cancel code again later."
KEPT_FOR_GOOD = "No refund: the biller keeps this payment. Tell the customer."
OFF_IN_DESK = " The sale was cancelled in Desk: your answer is enough, and nobody has to press Cancel code."
NOT_CLEAR = "The biller has not answered, so this payment may have gone through. Press Cancel code again later."
# the check before payment: what to do next, 140 characters at most
TWO_BILLS = "One bill a sale. Take the second bill on a sale of its own."
LOOK_FIRST = "Look the bill's account up first: press Bill account. If this screen has no such button, take the bill on a new sale at a counter till."
LOOK_AGAIN = "Another account was looked up after this one. Press Bill account and look it up again."
MONEY_CHANGED = "The sale's currency changed after the lookup. Press Bill account and look it up again."
NO_DISCOUNT = "A discount can't be taken with a bill. Take the discount off, or take the bill on a sale of its own."
APART = "Take the bill on a sale of its own, not with goods coming back."
OWED_BACK = "The biller was not paid, and the customer has not had the money back. Find the sale in Returns and refund the bill's line."
RETURNED = "The bill's line was refunded or its sale cancelled, and the biller still has the payment. Settle it with the biller. It stays on this list as the record."


def num(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


ZERO = "BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split()
THREE = "BHD IQD JOD KWD LYD OMR TND".split()


def digits(currency: str) -> int:
    """A currency's own minor-unit digits, as the till counts them. The page is not told them; every later call carries the
    till's own count, and a payment whose lookup counted another is refused before it is paid."""
    return 0 if currency in ZERO else 3 if currency in THREE else 4 if currency in ("CLF", "UYW") else 2


def minor(value, exponent: int) -> int:
    """A money value in whole minor units, as the till counts it."""
    try:
        return int((Decimal(str(value or 0)) * 10 ** exponent).to_integral_value(ROUND_HALF_UP))
    except InvalidOperation:
        return -1


def major(units: int, exponent: int) -> float:
    return float(Decimal(units) / 10 ** exponent)


def money(units: int, currency: str, exponent: int) -> str:
    return f"{Decimal(units) / 10 ** exponent:,.{exponent}f} {currency}"


def cut(text: str, most: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def plain(value, most: int = LINE_MAX) -> str:
    """``value`` trimmed if the till would print it, else "". One line it would not print refuses the whole answer, after the
    biller was paid. The same rule as the till's: no angle bracket, no control, private or direction character."""
    text = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(text) <= most or set(text) & set("<>\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"):
        return ""
    return "" if any(unicodedata.category(c) in ("Cc", "Zl", "Zp", "Co", "Cs") for c in text) else text


def refuse(reason: str) -> dict:
    return {"verdict": "refuse", "reason": cut(reason, 140)}


VOIDED, ALLOW = {"verdict": "voided"}, {"verdict": "allow"}


# ── the till's call after payment ──

def read(body) -> dict:
    """What the service uses of the till's call, or ValueError. The customer's id is in the call and is not read."""
    ctx = body.get("context") if isinstance(body, dict) else None
    if not isinstance(ctx, dict) or ctx.get("call") not in ("issue", "void"):
        raise ValueError("not a fulfil call")
    key = ctx.get("idempotency_key")
    if not isinstance(key, str) or not 3 <= len(key) <= 140:
        raise ValueError("no key")
    out = {"call": ctx["call"], "key": key, "sale": str(ctx.get("invoice") or ""), "store": str(ctx.get("store") or ""), "till": str(ctx.get("pos_profile") or "")}
    if ctx["call"] == "void":
        return out
    line = ctx.get("line")
    if not isinstance(line, dict) or not all(isinstance(v, int) and not isinstance(v, bool) for v in (ctx.get("currency_exponent"), line.get("amount_minor"))) or not all(
            isinstance(v, str) and v for v in (ctx.get("invoice"), ctx.get("currency"), line.get("item_code"))):
        raise ValueError("the line is not whole")
    return {**out, "line": key.rpartition(":")[2], "item": line["item_code"], "currency": ctx["currency"], "digits": ctx["currency_exponent"], "amount_minor": line["amount_minor"]}


# ── the booked line ──

def tax_on(line: dict, taxes: list) -> bool:
    """Does any tax row of the sale charge this line? Its own item tax template replaces a row's rate; a rate that reads *not
    applicable* charges nothing."""
    try:
        own = json.loads(line.get("item_tax_rate") or "{}")
    except ValueError:
        own = {}
    return any(num(own[t["account_head"]] if t["account_head"] in own else t.get("rate")) for t in taxes)


def booked_as_agreed(call: dict, biller: dict | None, sale: dict, line: dict, taxes: list, paid: dict | None) -> str:
    """"" when the booked line is exactly what was agreed, else why it is refused: nothing goes to the biller then.
    ``paid``: the *Bill payment* the sale's own detail names."""
    if sale["docstatus"] == 2:
        return SALE_CANCELLED
    if not biller:
        return NO_BILLER
    if tax_on(line, taxes):
        return TAXED
    if line["income_account"] != biller["account"]:
        return WRONG_ACCOUNT
    amount = minor(line["amount"], call["digits"])
    if num(line["qty"]) != 1:
        return NOT_ONE
    if minor(line["net_amount"], call["digits"]) != amount or num(sale.get("custom_tender_discount_amount")):
        return DISCOUNTED
    if not paid or paid["item"] != call["item"]:
        return NO_LOOKUP
    if paid["state"] != LOOKED:
        return USED_UP
    if not sale["currency"] == call["currency"] == paid["currency"] or paid["digits"] != call["digits"]:
        return OTHER_MONEY
    if amount != call["amount_minor"] or amount <= 0 or limits(amount, paid):
        return OUTSIDE
    return ""


def limits(amount: int, paid: dict) -> str:
    """"" when the biller takes ``amount`` (minor units) for this account, else what it takes."""
    d, cur = int(num(paid["digits"])), paid["currency"]
    least, most = minor(paid.get("least"), d), minor(paid.get("most"), d)
    if (not least or amount >= least) and (not most or amount <= most):
        return ""
    if least and most:
        return f"between {money(least, cur, d)} and {money(most, cur, d)}"
    return f"at least {money(least, cur, d)}" if least else f"at most {money(most, cur, d)}"


def receipt(payment: dict, trial: bool) -> dict:
    """The till's answer for a payment the biller took: ``ref`` is the payment's name, which is the reference the biller got."""
    more = [plain(x) for x in str(payment.get("more_lines") or "").split("\n")]
    lines = ["TRIAL: nothing was paid to a biller"] if trial else []
    lines += [plain(cut(payment["biller"].replace("<", "(").replace(">", ")"), LINE_MAX)), plain(f"Account ending {payment['last_four']}"), plain(cut(f"Reference {payment['biller_reference']}", LINE_MAX))]
    return {"verdict": "issued", "ref": payment["name"], "lines": [x for x in lines + more[:MORE_LINES] if x][:6]}


# ── the check before payment ──

def before_payment(ctx: dict, billers: dict, bill: list, lookup: dict | None, till: dict, day_is_wrong: bool) -> dict:
    """The answer for a sale with a bill. ``bill``: its bill lines; ``lookup``: the newest lookup of this sale; ``till``: the
    POS Profile's own *Income Account*; ``day_is_wrong``: this POS day has a bill booked to another account."""
    if len(bill) > 1:
        return refuse(TWO_BILLS)
    line = bill[0]
    b, item = billers[line["item_code"]], cut(line.get("item_name") or line["item_code"], 40)
    name = cut(b["name"], 40)
    where = ("now" if not num(b["ready"]) or num(b["stop_taking"]) else "at this store" if other_company(b, ctx.get("company")) else
             "on this till" if till.get("income_account") else "")
    if where:
        return refuse(f"{name}'s bills can't be taken {where}. Take {item} off and tell head office.")
    if day_is_wrong:
        return refuse(f"Take {cut(item, 30)} off. This till takes {cut(name, 30)}'s bills again once its day is closed.")
    named = reference(ctx.get("sale_attributes"))
    if not named:
        return refuse(LOOK_FIRST)
    if not lookup or lookup["name"] != named or lookup["item"] != line["item_code"]:
        return refuse(LOOK_AGAIN)
    if lookup["currency"] != ctx["currency"] or lookup["digits"] != ctx["currency_exponent"]:
        return refuse(MONEY_CHANGED)
    amount, totals = line["amount_minor"], ctx.get("totals") or {}
    if amount <= 0:
        return refuse(f"Type what the customer pays as the price of {item}.")
    if line.get("discount_minor") or line.get("promo_qty_milli") or num(totals.get("discount_minor")):
        return refuse(NO_DISCOUNT)
    if len(ctx["lines"]) == 1 and num(totals.get("tax_minor")):
        return refuse(f"This till adds tax to {name}'s bills. Take {item} off and tell head office.")
    takes = limits(amount, lookup)
    if takes:
        return refuse(f"{cut(name, 30)} takes {takes}. Change the price of {cut(item, 30)}.")
    offered = ctx.get("offered_tenders") or []
    off = [m for m in offered if m in b["methods"]][:20]
    return {**ALLOW, "exclude_tenders": off, "reason": f"{name}'s bills can't be paid this way."} if off else ALLOW


def other_company(b: dict, company) -> bool:
    """A biller's account is one company's: at another's store the line would be booked elsewhere."""
    return bool(company and b.get("company") and company != b["company"])


def reference(details) -> str:
    """The *Bill payment* a sale's own detail names: its first word. The rest is for the cashier."""
    for d in details or []:
        if d.get("name") == DETAIL:
            return str(d.get("value") or "").split(" ")[0]
    return ""


def detail(payment: dict) -> str:
    """What the sale shows: whose account, its last characters, what is owed (the till keeps 140 characters)."""
    d = int(num(payment["digits"]))
    owed = f" · {money(minor(payment['owed'], d), payment['currency'], d)} owed" if num(payment.get("owed")) else ""
    return f"{payment['name']} · {cut(payment['biller'], 60)} ending {payment['last_four']}{owed}"


# ── is a biller ready ──

def has_its_own(b: dict, item: dict, own_account: str) -> bool:
    """The item is already sold as something else: its account is not this app's to change."""
    return bool(own_account and own_account != b["account"] and not num(item[TICK]))


def what_is_missing(b: dict, account: dict | None, item: dict | None, own_account: str, connection: dict | None, reached: bool = True) -> list:
    """What stops this biller's bills, in the words of what to do."""
    out = []
    if not account or account["root_type"] != "Liability" or num(account["is_group"]) or num(account["disabled"]) or account.get("account_type") in ("Payable", "Receivable"):
        out.append("Choose an account under Liabilities whose Account Type is not Payable or Receivable.")
    if not item or num(item["disabled"]):
        out.append("Choose an item that is not disabled.")
    elif num(item["is_stock_item"]) or num(item["custom_is_gift_card"]):
        out.append(f"Untick Maintain Stock and Is Gift Card on {item['name']}, or choose another item.")
    elif has_its_own(b, item, own_account):
        out.append(f"{item['name']} has a Default Income Account of its own. Choose an item made for this biller.")
    elif not (num(item["custom_change_price"]) and num(item[TICK])) or (account and own_account != b["account"]):
        out.append(f"Press Set up and check, so that {item['name']} is set up for bills.")
    if not connection:
        out.append("Ask an administrator to add this biller's Biller connection.")
    elif connection["kind"] == SERVICE and not (connection.get("address") and connection.get("service_key")):
        out.append("Ask an administrator to fill in the address and key on its Biller connection.")
    elif connection["kind"] == SERVICE and not reached:
        out.append("Ask an administrator to correct the address on its Biller connection: it is not one on the internet.")
    return out


TAX_STOP = "Sale {sale} took tax on this biller's bill, so its bills are stopped. Give {item} a 0% item tax template that names every tax account your stores charge, then press Set up and check."
ACCOUNT_STOP = "Sale {sale} booked this biller's bill to {account}. Its bills are stopped. Press Set up and check, and close the POS day of {till} before it takes a bill again."


# ── a day's bills ──

NO_DAY = {"bills_paid": 0, "amount_paid": 0.0, "bills_back": 0, "amount_back": 0.0, "to_pay": 0.0, "waiting": 0, "to_look_at": 0}


def by_day(paid: list, back: list, waiting: list, looks: list) -> dict:
    """{(biller, currency, day): what its *Bills by day* should show}, from counts the site made. A payment counts on the day the
    biller took it and a reversal on the day it was given back, as the biller's own statement does."""
    out: dict = {}
    for rows, count, amount in ((paid, "bills_paid", "amount_paid"), (back, "bills_back", "amount_back"), (waiting, "waiting", ""), (looks, "to_look_at", "")):
        for r in rows:
            d = out.setdefault((r["biller"], r["currency"], str(r["day"])[:10]), dict(NO_DAY))
            d[count] = int(num(r["n"]))
            if amount:
                d[amount] = round(num(r["total"]), digits(r["currency"]))
    for (_, currency, _), d in out.items():
        d["to_pay"] = round(d["amount_paid"] - d["amount_back"], digits(currency))
    return out

"""S43 — a third party that pays part of a sale: the plan's rules, as pure functions (standard library only).

The service (service/app.py) reads the shop's records and calls these; the tests call them with fixtures. Nothing here
reads or writes the shop.

    door_coverage(context, plan, member, customer_barred, list_prices)   the payer door's answer, as ``payer/1`` takes it
    coverage(request, plan, member, customer_barred, list_prices)   the same split in the sale's own decimals
    return_split(claim_lines, returned, earlier_returns)            what a return gives back to the payer and the patient
    check_plan(plan)                                                a plan's settings, refused in words

The rules are rebuilt from an iVend Retail add-on we built for a pharmacy chain (its calculation and the eight cases its
comments describe), never ported:

- **co-pay %**: the patient pays this share of the covered amount inside the limit;
- **invoice upper limit**: the payer covers at most this much of one sale; the rest of the covered amount is the patient's;
- **monthly allowance**: the payer pays at most what is left of it (``payer_left``, which the service counts from the
  customer's booked sales of the month); the rest is the patient's, and is not co-pay (ours, not the add-on's);
- **maximum patient amount**: the co-pay never exceeds it (the excess over the limit and extra-item pay are not co-pay);
- **extra-item pay**: a fixed amount per stock unit of an item the patient always pays, at face, before anything else;
- **discount before or after the limit**: the limit is compared with the covered amount after the sale's discount
  (``Before the limit``) or before it (``After the limit``);
- **co-pay before or after the discount**: the co-pay % is taken of the amount before the sale's discount (the discount
  is then wholly the payer's) or after it (shared);
- **no partial refunds**: the lines the plan paid a share of are returned together and whole, or not at all;
- **a customer barred from sales a third party pays** (Customer ``pp_icp_insurance_barred``).

Two departures from that add-on, on purpose:
1. **The sale's prices are never changed here.** The add-on re-priced each line from the insurer's special price list and
   added a surcharge so the patient paid the excess over the limit undiscounted. Here the shop's own pricing (the
   plan's price list, its pricing rules) prices the sale; these rules only split its total. So the excess carries the
   sale's own discount, and the payer's share plus the patient's always equals the sale's total, to the cent.
3. **The store's own promotions are the plan's choice.** The add-on cleared every promotion on an insured line and gave
   only the insurer's own discount. Here a plan's tick *The store's own promotions apply on this plan* says whether the
   shop's promotions price a sale on it (the payer door switches them off when it is clear; a coupon, a staff discount
   and an old-style pricing rule still apply); whatever discount the sale then carries is split by the rules below.
2. **A return is never re-calculated.** The add-on ran the split again on negative amounts, and its 2024 generic version
   clamped the patient's share at zero, which gave a refunded patient nothing back. Here a return gives back each returned line's own
   shares from the claim, in proportion to the quantity returned.

The price-list rule is one a pharmacy customer ran (a third party's add-on: we know the rule, not its code): when the plan names a price list, an
item it does not carry, or carries at zero, is *not the plan's* (BRD VR-29, VR-36). The add-on refused the sale; here
the customer pays that line in full on the same sale (``covered`` false, payer share 0, its reason and a message
saying so) and the plan pays its share of the others, so one prescription stays one sale. A sale with no line the plan
covers pays nothing, and is *no cover*. The rule is read from the plan's list itself (``list_prices``), never from
the line's rate: the till ignores a zero row on the plan's list, and leaves a line the list does not carry, or carries
at zero, at the price it would have without the plan (the customer's own default list, else the store's), so a rate
on the line proves nothing.
"""
from __future__ import annotations

import unicodedata
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

CONTRACT = "payer/1"
BEFORE_LIMIT, AFTER_LIMIT = "Before the limit", "After the limit"
BEFORE_DISCOUNT, AFTER_DISCOUNT = "Before the discount", "After the discount"
FORMULARY_ONLY, EVERY_ITEM = "Formulary items", "Every item"
ZERO = Decimal(0)

# what a sale is refused for, why a line is the customer's, and the words the till shows (BRD §7; ⟨…⟩ filled in)
WORDS = {
    "barred": "{customer} cannot buy on {payer}.",                              # VR-30
    "no_member": "{customer} has no cover with {payer} today.",
    "plan_off": "{plan} is not active today.",
    "plan_currency": "{plan} is priced in another currency than this sale.",
    "plan_list": "{plan} prices its sales on {plan_list}: pick the cover again, or put the invoice on that list.",
    "not_on_list": "{item} is not on {payer}'s list: the customer pays it.",       # VR-29, informational
    "zero_on_list": "{item} has no price on {payer}'s list: the customer pays it.",  # VR-36, informational
    "not_covered": "{item} is not covered by {plan}: the customer pays it.",  # informational, never a refusal
    "over_limit": "{plan} covers {limit} of {item} on one sale: the customer pays the rest.",
    "partial_return": "A sale {payer} paid part of is returned whole: return every line it paid for.",
    "pays_nothing": "{plan} pays nothing on this sale: the customer pays it all.",
    "no_allowance": "{plan} has no allowance left for this customer this month: they pay it all.",
    "allowance": "{left} {currency} left this month on {plan}: the customer pays the rest.",      # on a cover, never a refusal
}
MESSAGE_MAX = 140           # the door takes a message of at most 140 characters
# what the door refuses in a text (and with it the whole answer): markup, control and bidirectional-control characters
_REFUSED_CHARS = set("<>\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_REFUSED_KINDS = {"Cc", "Zl", "Zp", "Co", "Cs"}


def D(v) -> Decimal:
    if v is None or v == "":
        return ZERO
    return v if isinstance(v, Decimal) else Decimal(str(v))


def _q(v: Decimal, places: int) -> Decimal:
    return v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def check_plan(plan: dict) -> list[str]:
    """A plan's settings, refused in words (the Desk's own form cannot express these)."""
    bad = []
    p = D(plan.get("copay_percent"))
    if not ZERO <= p <= 100:
        bad.append("The co-pay % is between 0 and 100.")
    for f, label in (("invoice_upper_limit", "invoice upper limit"), ("max_patient_amount", "maximum patient amount"),
                     ("allowance", "monthly allowance per customer")):
        if D(plan.get(f)) < 0:
            bad.append(f"The {label} is 0 (none) or more.")
    if plan.get("discount_order", BEFORE_LIMIT) not in (BEFORE_LIMIT, AFTER_LIMIT):
        bad.append(f"The discount is applied '{BEFORE_LIMIT}' or '{AFTER_LIMIT}'.")
    if plan.get("copay_order", BEFORE_DISCOUNT) not in (BEFORE_DISCOUNT, AFTER_DISCOUNT):
        bad.append(f"The co-pay is taken '{BEFORE_DISCOUNT}' or '{AFTER_DISCOUNT}'.")
    if plan.get("covers", FORMULARY_ONLY) not in (FORMULARY_ONLY, EVERY_ITEM):
        bad.append(f"The plan covers '{FORMULARY_ONLY}' or '{EVERY_ITEM}'.")
    rows = plan.get("formulary")
    for r in rows if isinstance(rows, list) else []:   # a data set names its formulary; the service resolves the rows
        if bool(r.get("item_code")) == bool(r.get("item_group")):
            bad.append("Each formulary row names an item or an item group, not both.")
        if D(r.get("extra_pay")) < 0 or D(r.get("max_qty")) < 0:
            bad.append("A formulary row's extra-item pay and maximum quantity are 0 (none) or more.")
    return bad


def _fit(code: str, **names) -> str:
    """A sentence of ``WORDS`` that fits the door's message whole: the plan's name is cut, never a number or the end."""
    over = len(WORDS[code].format(**names)) - MESSAGE_MAX
    return WORDS[code].format(**dict(names, plan=names["plan"][:-over - 1] + "…") if over > 0 else names)


def _row_for(plan: dict, line: dict):
    """The formulary row for a line: the item's own row, else its item group's, else none."""
    rows = plan.get("formulary") or []
    for r in rows:
        if r.get("item_code") and r["item_code"] == line.get("item_code"):
            return r
    for r in rows:
        if r.get("item_group") and r["item_group"] == line.get("item_group"):
            return r
    return None


def _in_force(rec: dict, today: str) -> bool:
    if not int(rec.get("active", 1) or 0):
        return False
    return (not rec.get("valid_from") or rec["valid_from"] <= today) and (not rec.get("valid_to") or today <= rec["valid_to"])


def coverage(request: dict, plan: dict | None, member: dict | None, customer_barred: bool,
             list_prices: dict | None = None, payer: dict | None = None) -> dict:
    """The payer door's coverage answer in the sale's own decimals (``door_coverage`` turns it into ``payer/1``'s answer).

    request: {sale_ref, customer, date (YYYY-MM-DD), currency, price_list? (the list the sale is priced on), precision,
              prescription?, payer_cap? (the most the payer pays), payer_left? (what is left of the plan's monthly allowance for
              this customer; none sent, or None: the plan has no allowance),
              lines: [{line_id, item_code, item_group, gtin, qty, uom, conversion_factor, rate, amount, discount}]}
      ``amount``  what the line costs the customer, tax included, after the sale's discount (the till's line total);
      ``discount`` the discount the shop's pricing gave on it, on the same basis (0 when none).
    plan, member: the shop's records (None when there is none); payer: the payer record (its title and active tick).
    list_prices: {line_id or item_code: price or None} read from the plan's price list (only when the plan names one):
      a line's own entry first (its unit), then its item's.

    answer: "cover" (every line sellable on the cover; a line the plan does not pay, its list's included, is the
    customer's in full), or "no_cover" (the sale cannot be paid by this payer at all).
    """
    today = request.get("date") or ""
    places = int(request.get("precision", 2))
    payer_title = (payer or {}).get("title") or (plan or {}).get("payer") or "the payer"
    names = {"customer": request.get("customer") or "The customer", "payer": payer_title,
             "plan": (plan or {}).get("title") or (plan or {}).get("name") or "The plan",
             "plan_list": (plan or {}).get("price_list") or ""}
    base = {"contract": CONTRACT, "sale_ref": request.get("sale_ref"), "payer": (plan or {}).get("payer"),
            "plan": (plan or {}).get("name"), "member": (member or {}).get("name"),
            "claim_ref": claim_ref(request.get("sale_ref"), (plan or {}).get("payer")),
            "no_partial_refund": bool(int((plan or {}).get("no_partial_refund") or 0))}

    def no_cover(code):
        return dict(base, answer="no_cover", code=code, message=_fit(code, **names), lines=[],
                    totals={"payer_share": "0", "patient_share": str(_q(sum((D(l.get("amount")) for l in
                            request.get("lines") or []), ZERO), places))})

    if customer_barred:
        return no_cover("barred")
    if not member or not _in_force(member, today) or (plan and member.get("plan") != plan.get("name")):
        return no_cover("no_member")
    if not plan or not _in_force(plan, today) or (payer is not None and not _in_force(payer, today)):
        return no_cover("plan_off")
    if plan.get("currency") and request.get("currency") and plan["currency"] != request["currency"]:
        return no_cover("plan_currency")    # its limits and its list are in its own currency, never converted here
    if plan.get("price_list") and request.get("price_list") is not None and request["price_list"] != plan["price_list"]:
        # the till prices a plan's sale on the plan's list; a Desk invoice keeps its own (payer.md §7): never split
        # the store's price as if it were the payer's tariff
        return no_cover("plan_list")
    allowed = request.get("payer_left")
    if allowed is not None:                         # a part of a minor unit is not paid: taken down, never up
        allowed = max(D(allowed), ZERO).quantize(Decimal(1).scaleb(-places), rounding=ROUND_DOWN)
        if not allowed:
            return no_cover("no_allowance")

    p = D(plan.get("copay_percent")) / 100
    limit = D(plan.get("invoice_upper_limit"))
    cap = D(plan.get("max_patient_amount"))
    every = plan.get("covers", FORMULARY_ONLY) == EVERY_ITEM
    out, cov, taken = [], [], {}        # taken: the stock units of each item the plan has covered so far on this sale
    for line in request.get("lines") or []:
        item = line.get("item_code")
        net = D(line.get("amount"))
        gross = net + D(line.get("discount"))
        stock_qty = D(line.get("qty")) * (D(line.get("conversion_factor")) or Decimal(1))
        row = _row_for(plan, line)
        res = {"line_id": line.get("line_id"), "item_code": item, "covered": False, "sellable": True,
               "reason": None, "message": None, "covered_qty": "0", "qty_limit": None, "extra_pay": "0"}
        if plan.get("price_list"):
            lp = list_prices or {}
            price = lp[line.get("line_id")] if line.get("line_id") in lp else lp.get(item)
            code = "not_on_list" if price is None else ("zero_on_list" if D(price) <= 0 else None)
            if code:                                    # off the plan's list: the customer's, on the same sale
                res.update(reason=code, message=WORDS[code].format(item=item, **names))
                out.append((res, net, ZERO, ZERO, ZERO))
                continue
        covered = (row is not None and int(row.get("covered", 1) or 0)) or (every and (row is None or
                                                                            int(row.get("covered", 1) or 0)))
        if not covered or stock_qty <= 0 or net <= 0:   # a free line: the patient's (a negative line cannot be answered under payer/1)
            res.update(reason="not_covered", message=WORDS["not_covered"].format(item=item, **names))
            out.append((res, net, ZERO, ZERO, ZERO))
            continue
        max_qty = D((row or {}).get("max_qty"))     # over the whole sale: two lots, or two units, of an item are two lines
        cqty = min(stock_qty, max(max_qty - taken.get(item, ZERO), ZERO)) if max_qty > 0 else stock_qty
        taken[item] = taken.get(item, ZERO) + cqty
        if max_qty > 0:
            res["qty_limit"] = str(max_qty)
            if cqty < stock_qty:
                res.update(reason="over_limit", message=WORDS["over_limit"].format(item=item, limit=max_qty, **names))
        n, g = net * cqty / stock_qty, gross * cqty / stock_qty
        x = min(D((row or {}).get("extra_pay")) * cqty, n)
        res.update(covered=cqty > 0, covered_qty=str(cqty), extra_pay=str(_q(x, places)))
        out.append((res, net, n - x, g - x, x))
        if cqty > 0:
            cov.append(len(out) - 1)

    w_n = sum((o[2] for o in out), ZERO)          # covered amount, after the discount, extra-item pay out
    w_g = sum((o[3] for o in out), ZERO)          # the same before the discount
    k = (w_n / w_g) if w_g > 0 else Decimal(1)    # what the sale's discount leaves of each unit covered
    if plan.get("discount_order", BEFORE_LIMIT) == BEFORE_LIMIT:
        in_n = min(w_n, limit) if limit > 0 else w_n
        in_g = in_n / k if k > 0 else in_n
    else:
        in_g = min(w_g, limit) if limit > 0 else w_g
        in_n = in_g * k
    copay = p * (in_g if plan.get("copay_order", BEFORE_DISCOUNT) == BEFORE_DISCOUNT else in_n)
    if cap > 0:
        copay = min(copay, cap)
    copay = min(copay, in_n)
    payer_total = _q(in_n - copay, places)
    if request.get("payer_cap") is not None:      # never more than the sale's rounded total: the rounding is the patient's
        payer_total = max(min(payer_total, _q(D(request["payer_cap"]), places)), ZERO)
    cut = allowed is not None and payer_total > allowed
    if cut:
        payer_total = allowed
    total = _q(sum((o[1] for o in out), ZERO), places)

    # the payer's share spread over the covered lines in proportion to each one's covered amount, to the cent
    shares = [ZERO] * len(out)
    if cov and w_n > 0 and payer_total > 0:
        unit = Decimal(1).scaleb(-places)
        raw = [(i, payer_total * out[i][2] / w_n) for i in cov]
        floor = {i: (v // unit) * unit for i, v in raw}
        left = int((payer_total - sum(floor.values(), ZERO)) / unit)
        room = [iv for iv in raw if floor[iv[0]] + unit <= out[iv[0]][1]]      # a line's share is never more than the line costs
        for i, _ in sorted(room, key=lambda iv: (iv[1] - floor[iv[0]], -iv[0]), reverse=True)[:left]:
            floor[i] += unit
        for i in cov:
            shares[i] = floor[i]
    lines = []
    for i, (res, net, _n, _g, _x) in enumerate(out):
        res["payer_share"] = str(shares[i])
        res["patient_share"] = str(_q(net, places) - shares[i])
        lines.append(res)
    said = _fit("allowance", left=allowed, currency=request.get("currency") or "", **names) if cut else None
    return dict(base, answer="cover", code="allowance" if cut else None, message=said, lines=lines,
                totals={"payer_share": str(payer_total), "patient_share": str(total - payer_total),
                        "total": str(total)},
                rules={"copay_percent": str(D(plan.get("copay_percent"))), "invoice_upper_limit": str(limit),
                       "max_patient_amount": str(cap), "covered_net": str(_q(w_n, places)),
                       "inside_limit": str(_q(in_n, places)), "over_limit": str(_q(w_n - in_n, places)),
                       "copay": str(_q(copay, places))})


def plain(text):
    """A text the door takes: what it refuses taken out, at most 140 characters (None when nothing is left)."""
    text = "".join(c for c in str(text or "") if c not in _REFUSED_CHARS and
                   unicodedata.category(c) not in _REFUSED_KINDS).strip()
    if not text:
        return None
    return text if len(text) <= MESSAGE_MAX else text[:MESSAGE_MAX - 1] + "…"


_message = plain


def door_coverage(context: dict, plan: dict | None, member: dict | None, customer_barred: bool,
                  list_prices: dict | None = None, payer: dict | None = None, left=None) -> dict:
    """The answer the payer door takes for its ``coverage`` ask (``payer/1``, its ``context``): money in whole minor
    units of the sale's currency (``currency_exponent`` digits), quantities in each line's own unit, only the keys the
    contract carries. The split is ``coverage``'s, on the same amounts in decimals.

    ``amount_minor`` is what a line costs, tax and charges included; ``discount_minor`` is on the price's basis.
    Where the prices exclude tax (``tax_included`` false) the discount is put on the amount's basis. A line that
    carries ``net_minor`` (this service asks for it: ``line_net`` in its manifest) gets
    ``discount_minor x amount_minor / net_minor``, the line's own ratio, exact for a discount on the whole sale as
    well as a line's own, when every tax on the line is a percentage of its net; a fixed charge's share over-states
    the discount's tax. A line whose ``net_minor`` is 0 (a free line) has no ratio: its discount is read as sent.
    A line without ``net_minor`` (a till that does not send it) gets ``amount / (rate x qty)``, never by less than 1:
    exact for a line's own discount when the sale has none and its prices are at the currency's places; with a
    discount on the whole sale that ratio cannot be known from what the door sends, and the discount is then read with
    less of its tax, at worst none (a bound: the rules that read the amount before the discount, a co-pay taken before
    it or a limit after it, see a little less than it was).
    The payer's share is never more than the sale's rounded total (``rounding_minor`` is the patient's).
    ``left`` is what is left of the plan's monthly allowance for this customer (None: it has none); a share cut to it
    says so in ``message``, which the till keeps with the sale.
    An answer that would pay nothing is ``no_cover``: the door refuses a cover that pays nothing."""
    exp = int(context["currency_exponent"])

    def major(n):
        return Decimal(int(n)).scaleb(-exp)

    def minor(v):
        return int(D(v).scaleb(exp))

    asked = context["lines"]
    lines = []
    for l in asked:
        amount, discount, rate = major(l["amount_minor"]), major(l["discount_minor"]), major(l["rate_minor"])
        paid = rate * D(l.get("qty"))
        if not context.get("tax_included"):
            if l.get("net_minor") is not None:           # the line's own ratio; a free line (net 0) keeps its discount
                net = major(l["net_minor"])
                if net > 0:
                    discount = _q(discount * amount / net, exp)
            elif paid > 0:
                discount = _q(discount * max(amount / paid, Decimal(1)), exp)
        lines.append(dict(l, amount=amount, discount=discount, rate=rate))
    total = major(context["total_minor"])
    request = {"sale_ref": context.get("sale_ref"), "customer": context.get("customer"), "date": context.get("date"),
               "currency": context.get("currency"), "price_list": context.get("price_list") or "", "precision": exp,
               "lines": lines,
               "payer_cap": total + min(major(context.get("rounding_minor") or 0), ZERO), "payer_left": left}
    out = coverage(request, plan, member, customer_barred, list_prices, payer)
    if out["answer"] == "no_cover":
        return {"answer": "no_cover", "code": out["code"], "message": _message(out["message"])}
    head = {k: out[k] for k in ("payer", "plan", "member", "claim_ref", "code") if out.get(k)}
    if out["message"]:
        head["message"] = _message(out["message"])
    unit = {l["line_id"]: D(l.get("conversion_factor")) or Decimal(1) for l in asked}

    def line(r):
        cf = unit[r["line_id"]]
        return {"line_id": r["line_id"], "covered": bool(r["covered"]), "sellable": bool(r["sellable"]),
                "reason": r["reason"], "message": _message(r["message"]),
                "covered_qty": float(D(r["covered_qty"]) / cf),
                "qty_limit": None if r["qty_limit"] is None else float(D(r["qty_limit"]) / cf),
                "payer_share_minor": minor(r["payer_share"]), "patient_share_minor": minor(r["patient_share"])}

    if minor(out["totals"]["payer_share"]) <= 0:
        names = {"plan": (plan or {}).get("title") or (plan or {}).get("name") or "The plan"}
        return {"answer": "no_cover", "code": "pays_nothing", "message": _message(WORDS["pays_nothing"].format(**names))}
    rows = [line(r) for r in out["lines"]]
    pay = sum(r["payer_share_minor"] for r in rows)
    return dict(head, answer="cover", no_partial_refund=out["no_partial_refund"], lines=rows,
                totals={"payer_share_minor": pay, "patient_share_minor": sum(r["patient_share_minor"] for r in rows),
                        "total_minor": pay + sum(r["patient_share_minor"] for r in rows)})


def claim_ref(sale_ref, payer) -> str | None:
    """The claim's reference: the same for every press of Pay on one sale, so the receipt's and the claim's agree."""
    if not sale_ref or not payer:
        return None
    return f"{payer}-{sale_ref}"[:140]


def return_split(claim_lines: list[dict], returned: list[dict], earlier: list[dict] | None = None,
                 no_partial_refund: bool = False, places: int = 2) -> dict:
    """What a return gives back.

    claim_lines: every line of the sale {line_id, qty, amount, payer_share}, as it was booked, a line the payer paid
        nothing of with payer_share 0 (a filed claim leaves those out, claims.py: add them back, or a return of one alone
        reads as unknown_line);
    returned: this return's lines {line_id, qty} (positive quantities);
    earlier: the quantities earlier returns already gave back {line_id, qty}.
    With ``no_partial_refund`` (the plan's *Returned whole*) only the lines the payer paid a share of count, as the POS
    counts them from build 2.1.0.749: a return that takes any of them must take every one, each in full; a line the
    payer paid nothing of (kept on the sale as the customer's) comes back alone, or stays. Anything else is refused.
    """
    held = {c["line_id"]: D(c["qty"]) for c in claim_lines}
    for e in earlier or []:
        held[e["line_id"]] = held.get(e["line_id"], ZERO) - D(e["qty"])
    back = {r["line_id"]: D(r["qty"]) for r in returned}
    unknown = [lid for lid in back if lid not in held]
    if unknown:
        return {"answer": "refuse", "code": "unknown_line", "message": "A returned line is not on the sale.",
                "lines": []}
    over = [lid for lid, q in back.items() if q > held[lid]]
    if over:
        return {"answer": "refuse", "code": "over_return", "message": "More is returned than the sale still holds.",
                "lines": []}
    shared = {c["line_id"]: D(c["qty"]) for c in claim_lines if D(c["payer_share"]) != 0}
    if no_partial_refund and set(back) & set(shared) and any(back.get(lid, ZERO) != q for lid, q in shared.items()):
        return {"answer": "refuse", "code": "partial_return", "message": WORDS["partial_return"].format(payer="the payer"),
                "lines": []}
    lines, pay_back, pat_back = [], ZERO, ZERO
    for c in claim_lines:
        q = back.get(c["line_id"], ZERO)
        if q <= 0:
            continue
        qty = D(c["qty"])
        held_before = held[c["line_id"]]
        if q == held_before:   # the last of the line: whatever is left, so repeated returns add up exactly
            given_pay = sum((D(e.get("payer_back")) for e in earlier or [] if e["line_id"] == c["line_id"]), ZERO)
            given_amt = sum((D(e.get("amount_back")) for e in earlier or [] if e["line_id"] == c["line_id"]), ZERO)
            pay = D(c["payer_share"]) - given_pay
            amt = D(c["amount"]) - given_amt
        else:
            pay = _q(D(c["payer_share"]) * q / qty, places)
            amt = _q(D(c["amount"]) * q / qty, places)
        lines.append({"line_id": c["line_id"], "qty": str(q), "amount_back": str(amt), "payer_back": str(pay),
                      "patient_back": str(amt - pay)})
        pay_back += pay
        pat_back += amt - pay
    return {"answer": "cover", "code": None, "message": None, "lines": lines,
            "totals": {"payer_back": str(pay_back), "patient_back": str(pat_back)}}

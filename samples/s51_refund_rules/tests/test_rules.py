"""S51's rules (``refunds.on_check``, ``refunds.settings_of``, ``refunds.check_context``): a
refund against a sale goes back by the methods that paid it, its store credit and the always-allowed ones; a return without its
sale by the methods named and its store credit; a line sold at a discount is not refunded; from one amount a manager signs in at
the till, from another a request is approved in Desk first; a sale, a return whose money goes nowhere and no settings are never judged; and every sentence is plain text the till accepts.

    python3 -m unittest discover -s samples/s51_refund_rules/tests -p 'test_*.py'
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import refunds  # noqa: E402

CASH, CARD, CREDIT, ONLINE, VOUCHER = "Cash", "Credit Card", "Store Credit", "Online Refund", "Gift Voucher"
OFFERED = [CASH, CARD, CREDIT, ONLINE]


def rows(*methods):
    return [{"name": f"r{i}", "parentfield": "x", "mode_of_payment": m} for i, m in enumerate(methods)]


# the retailer's record as the record API returns it: the header and its two tables
DOC = {"name": "Default", "title": "Default", "same_methods": 1, "store_credit": CREDIT, "always_allowed": [],
       "without_sale": rows(CREDIT)}


def settings(**kw):
    return refunds.settings_of(dict(DOC, **kw))


def line(n=1, qty=-1, rate=4990):
    return {"line_no": n, "item_code": "CASE", "item_name": "CASE", "item_group": "Accessories", "qty_milli": round(qty * 1000), "uom": "Nos",
            "rate_minor": rate, "amount_minor": round(rate * qty), "discount_minor": 0, "line_attributes": []}


def context(stage="return", channel="pos", paid_by=(CARD,), invoice="ACC-PSINV-1", offered=None, store="Main - S",
            lines=None, grand=None):
    lines = lines if lines is not None else [line()]
    total = sum(x["amount_minor"] for x in lines) if grand is None else grand
    ctx = {"v": 1, "point": "check", "stage": stage, "currency_exponent": 2, "sale_ref": "r-1", "store": store,
           "pos_profile": "Main Counter", "company": "Retailer", "currency": "AED", "lang": "en",
           "operator": "c@retailer.example", "customer": "CUST-1", "customer_group": "Retail",
           "price_list": "Standard Selling", "coupon_codes": [], "sale_attributes": [], "lines": lines,
           "totals": {"net_minor": total, "tax_minor": 0, "discount_minor": 0, "grand_minor": total},
           "offered_tenders": list(OFFERED if offered is None else offered), "pos_opening": "POS-OPE-1",
           "pos_terminal": "Main Counter 2"}
    if stage == "return":
        ctx["return_of"] = {"invoice": "" if channel == "none" else invoice, "channel": channel,
                            "paid_by": [] if channel == "none" else list(paid_by)}
    return ctx


def check(ctx=None, s=None, sale=None):
    return refunds.on_check(ctx or context(), settings() if s is None else s, sale)


def sold(refunded=0, approved=0, handed_over=True):
    """What the service read of the refund's sale."""
    return {"handed_over": handed_over, "refunded": refunded, "approved": approved}


def off(**kw):
    """Settings with the methods rule off, and ``kw``."""
    return settings(**{"same_methods": 0, "without_sale": [], **kw})


def cut(**kw):
    return dict(line(), item_name="Rain jacket", **kw)


def reason_lacks(out: dict, *kept) -> list[str]:
    """What the answer's reason lacks: a reason, as plain text the till takes, naming each method ``kept`` (each once).
    The facts, never the sentence: the words in ``refunds.py`` are yours to change."""
    reason = out.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return [f"no reason given: {out!r}"]
    bad = [] if reason == refunds.plain(reason) else [f"not plain text the till takes: {reason!r}"]
    return bad + [f"{m!r} is not named once: {reason!r}" for m in kept if reason.count(m) != 1]


class SameMethods(unittest.TestCase):
    def test_a_card_sale_is_refunded_by_card_or_store_credit_only(self):
        out = check()
        self.assertEqual((out["verdict"], out["exclude_tenders"]), ("allow", [CASH, ONLINE]))
        self.assertEqual(reason_lacks(out), [])

    def test_every_method_that_paid_the_sale_stays(self):
        out = check(context(paid_by=(CASH, CARD)))
        self.assertEqual(out["exclude_tenders"], [ONLINE])

    def test_the_always_allowed_methods_stay(self):
        out = check(s=settings(always_allowed=rows(CASH)))
        self.assertEqual(out["exclude_tenders"], [ONLINE])

    def test_the_store_credit_method_is_never_taken_off_so_an_exchange_goes_on(self):
        out = check(context(paid_by=(CASH,)))
        self.assertNotIn(CREDIT, out["exclude_tenders"])
        self.assertNotIn(CREDIT, check(context(paid_by=(VOUCHER,)))["exclude_tenders"])

    def test_none_of_the_sales_methods_offered_refuses_the_refund(self):
        out = check(context(paid_by=(VOUCHER,), offered=[CASH, CARD]))
        self.assertEqual((out["verdict"], set(out)), ("refuse", {"verdict", "reason"}))
        self.assertEqual(reason_lacks(out), [])

    def test_nothing_to_take_off_is_a_plain_allow(self):
        self.assertEqual(check(context(paid_by=(CASH, CARD, ONLINE))), {"verdict": "allow"})

    def test_an_order_and_a_plan_refund_by_what_paid_into_them(self):
        for channel in ("order", "layaway"):
            self.assertEqual(check(context(channel=channel, paid_by=(CASH,)))["exclude_tenders"], [CARD, ONLINE], channel)

    def test_a_channel_it_does_not_know_is_judged_by_the_methods_that_paid(self):
        self.assertEqual(check(context(channel="voucher", paid_by=(CASH,)))["exclude_tenders"], [CARD, ONLINE])

    def test_the_rule_switched_off_lets_every_method_through(self):
        self.assertEqual(check(s=settings(same_methods=0)), {"verdict": "allow"})

    def test_a_method_offered_twice_and_nothing_else_still_refuses(self):
        self.assertEqual(check(context(paid_by=(VOUCHER,), offered=[CASH, CASH]))["verdict"], "refuse")

    def test_a_method_offered_twice_is_named_once(self):
        out = check(context(offered=[CASH, CASH, CARD]))
        self.assertEqual(out["exclude_tenders"], [CASH])

    def test_more_methods_to_take_off_than_the_check_may_is_a_refusal(self):
        many = [f"M{i}" for i in range(25)] + [CARD]
        out = check(context(offered=many))
        self.assertEqual(out["verdict"], "refuse")
        self.assertLessEqual(len(check(context(offered=[f"M{i}" for i in range(20)] + [CARD]))["exclude_tenders"]), 20)


class WithoutItsSale(unittest.TestCase):
    def test_a_return_without_its_sale_goes_back_by_the_methods_named(self):
        out = check(context(channel="none"), s=settings(without_sale=rows(CASH)))
        self.assertEqual((out["verdict"], out["exclude_tenders"]), ("allow", [CARD, ONLINE]))
        self.assertEqual(reason_lacks(out, CASH, CREDIT), [])           # the reason names the methods kept

    def test_none_named_with_the_methods_rule_off_leaves_it_as_today(self):
        self.assertEqual(check(context(channel="none"), s=settings(without_sale=[], same_methods=0)), {"verdict": "allow"})

    def test_none_named_with_the_methods_rule_on_keeps_the_always_allowed_and_store_credit(self):
        out = check(context(channel="none"), s=settings(without_sale=[]))      # never the way round the rule
        self.assertEqual(out["exclude_tenders"], [CASH, CARD, ONLINE])
        out = check(context(channel="none"), s=settings(without_sale=[], always_allowed=rows(CASH)))
        self.assertEqual(out["exclude_tenders"], [CARD, ONLINE])
        self.assertEqual(check(context(channel="none", offered=[CASH]), s=settings(without_sale=[]))["verdict"], "refuse")

    def test_nothing_set_for_a_return_without_its_sale_refuses_in_plain_words(self):
        out = check(context(channel="none"), s=settings(without_sale=[], store_credit=""))
        self.assertEqual(out, {"verdict": "refuse", "reason": refunds.NOTHING_SET})     # its own words, whatever they say
        self.assertEqual(reason_lacks(out), [])

    def test_store_credit_named_twice_is_said_once(self):
        out = check(context(channel="none"), s=settings(without_sale=rows(CREDIT)))
        self.assertEqual(reason_lacks(out, CREDIT), [])                  # named once

    def test_none_of_the_named_methods_offered_refuses(self):
        out = check(context(channel="none", offered=[CASH, CARD]), s=settings(without_sale=rows(VOUCHER), store_credit=""))
        self.assertEqual(out["verdict"], "refuse")
        self.assertIn(VOUCHER, out["reason"])



class DiscountedLines(unittest.TestCase):
    ON = {"no_discounted": 1}
    KINDS = ({"discount_minor": -499}, {"promo_qty_milli": -1000}, {"is_free_item": 1})      # a line discount, a coupon or a share of the whole sale's; a promotion's units; its free row

    def test_each_kind_of_discount_refuses_and_names_the_item(self):
        for kind in self.KINDS:
            out = check(context(lines=[line(), cut(**kind)]), off(**self.ON))
            self.assertEqual((out["verdict"], set(out)), ("refuse", {"verdict", "reason"}), kind)
            self.assertEqual(reason_lacks(out, "Rain jacket"), [])
        self.assertNotIn("discount", check(context(lines=[cut(promo_qty_milli=-1000)]), off(**self.ON))["reason"])    # bought at its price, in a promotion

    def test_the_tick_off_refunds_them(self):
        for kind in self.KINDS:
            self.assertEqual(check(context(lines=[cut(**kind)]), off()), {"verdict": "allow"})

    def test_a_line_at_its_price_or_above_is_refunded(self):
        for more in ({}, {"discount_minor": 0, "promo_qty_milli": 0, "is_free_item": 0}, {"discount_minor": None}):
            self.assertEqual(check(context(lines=[cut(**more)]), off(**self.ON)), {"verdict": "allow"})

    def test_a_line_sold_below_its_list_price_is_refused_from_27_1_0(self):
        """A price the cashier typed, or a pricing rule set, says no discount: ``list_minor`` beside ``rate_minor`` does."""
        for kind in ({"rate_minor": 4490, "list_minor": 4990}, {"rate_minor": 4989, "list_minor": 4990}, {"rate_minor": 0, "list_minor": 4990}):
            out = check(context(lines=[line(), cut(**kind)], grand=-9480), off(**self.ON))
            self.assertEqual((out["verdict"], set(out)), ("refuse", {"verdict", "reason"}), kind)
            self.assertEqual(reason_lacks(out, "Rain jacket"), [])
            self.assertEqual(check(context(lines=[cut(**kind)], grand=-4490), off()), {"verdict": "allow"})       # the tick off

    def test_at_its_list_price_or_above_and_where_the_site_sends_none_it_is_refunded(self):
        for kind in ({"list_minor": 4990}, {"rate_minor": 5500, "list_minor": 4990}, {"rate_minor": 4490}, {"rate_minor": 4490, "list_minor": None}, {"list_minor": 0}):
            self.assertEqual(check(context(lines=[cut(**kind)]), off(**self.ON)), {"verdict": "allow"}, kind)

    def test_the_cashier_reads_why_and_a_discount_or_a_promotion_comes_before_the_list_price(self):
        below = {"rate_minor": 4490, "list_minor": 4990}
        why = lambda **kind: check(context(lines=[cut(**kind)]), off(**self.ON))["reason"]  # noqa: E731
        discount, promotion, low = why(discount_minor=-500), why(promo_qty_milli=1000), why(**below)
        self.assertEqual(len({discount, promotion, low}), 3)            # three reasons, whatever they say
        self.assertEqual((why(**below, discount_minor=-500), why(**below, promo_qty_milli=1000), why(**below, is_free_item=1)), (discount, promotion, promotion))

    def test_a_line_being_sold_is_not_one_coming_back(self):
        lines = [line(), dict(line(n=2, qty=1, rate=100), discount_minor=50, promo_qty_milli=1000, list_minor=150)]
        self.assertEqual(check(context(lines=lines), off(**self.ON)), {"verdict": "allow"})

    def test_without_its_sale_nobody_knows_how_it_was_sold(self):
        self.assertEqual(check(context(channel="none", lines=[cut(discount_minor=-499)]), off(**self.ON)), {"verdict": "allow"})

    def test_an_order_or_a_plan_canceled_before_the_goods_were_handed_over_is_paid_back(self):
        for kind in ({"discount_minor": -499}, {"list_minor": 5990}):
            ctx = context(channel="order", lines=[cut(**kind)])
            self.assertTrue(refunds.needs_sale(ctx, off(**self.ON)))
            self.assertEqual(check(ctx, off(**self.ON), sold(handed_over=False)), {"verdict": "allow"})
            self.assertEqual(check(ctx, off(**self.ON), sold())["verdict"], "refuse")
        plan = context(channel="layaway", lines=[cut(discount_minor=-499)])
        self.assertFalse(refunds.needs_sale(plan, off(**self.ON)))
        self.assertEqual(check(plan, off(**self.ON)), {"verdict": "allow"})

    def test_a_return_with_more_lines_than_the_check_sends_is_refused(self):
        self.assertEqual(check(context(lines=[line(n) for n in range(1, 501)]), off(**self.ON))["verdict"], "refuse")
        self.assertEqual(check(context(lines=[line(n) for n in range(1, 500)]), off(**self.ON)), {"verdict": "allow"})

    def test_it_comes_before_the_methods(self):
        self.assertEqual(check(context(lines=[cut(discount_minor=-1)]), settings(**self.ON))["verdict"], "refuse")
        self.assertIn("exclude_tenders", check(context(), settings(**self.ON)))


class DeskLimit(unittest.TestCase):
    """From 250.00 (AED): this refund and the ones the sale has had."""
    S = {"desk_from": 250, "limit_currency": "AED"}

    def ask(self, minor, sale=None, **kw):
        return check(context(grand=-minor, **kw), off(**self.S), sale or sold())

    def test_a_cent_below_at_and_a_cent_above(self):
        self.assertEqual(self.ask(24999), {"verdict": "allow"})
        for amount, words in ((25000, "250.00 AED"), (25001, "250.01 AED")):
            out = self.ask(amount)
            self.assertEqual(out["verdict"], "refuse")
            self.assertEqual(reason_lacks(out, words, "ACC-PSINV-1"), [])        # what to type in the request: the sale and the amount

    def test_the_refunds_the_sale_has_had_count(self):
        self.assertEqual(self.ask(10000, sold(refunded=14999)), {"verdict": "allow"})
        self.assertEqual(reason_lacks(self.ask(10000, sold(refunded=15000)), "250.00 AED"), [])

    def test_an_approved_request_covers_the_sale_up_to_its_amount(self):
        self.assertEqual(self.ask(10000, sold(refunded=30000, approved=40000)), {"verdict": "allow"})
        self.assertEqual(self.ask(10001, sold(refunded=30000, approved=40000))["verdict"], "refuse")

    def test_a_return_without_its_sale_is_never_refused_for_it(self):
        ctx = context(channel="none", grand=-900000)
        self.assertFalse(refunds.needs_sale(ctx, off(**self.S)))
        self.assertEqual(refunds.on_check(ctx, off(**self.S)), {"verdict": "allow"})

    def test_another_currency_is_not_judged(self):
        s = off(desk_from=250, till_from=100, limit_currency="JPY")
        self.assertFalse(refunds.needs_sale(context(grand=-900000), s))
        self.assertEqual((check(context(grand=-900000), s), refunds.on_approval(context(grand=-900000), s)), ({"verdict": "allow"},) * 2)

    def test_no_currency_named_judges_every_refund(self):         # written over the API: never quietly off
        self.assertEqual(check(context(grand=-25000), off(desk_from=250), sold())["verdict"], "refuse")

    def test_a_currency_with_no_or_three_digits(self):
        for exponent, amount, text in ((0, 250, "250 JPY"), (3, 250000, "250.000 KWD")):
            ctx = dict(context(grand=-amount), currency_exponent=exponent, currency=text[-3:])
            s = off(desk_from=250, limit_currency=text[-3:])
            self.assertEqual(reason_lacks(refunds.on_check(ctx, s, sold()), text), [])
            ctx["totals"]["grand_minor"] += 1
            self.assertEqual(refunds.on_check(ctx, s, sold()), {"verdict": "allow"})

    def test_the_methods_rule_still_holds_below_it_and_once_approved(self):
        for sale, amount in ((sold(), 100), (sold(approved=25000), 25000)):
            self.assertEqual(refunds.on_check(context(grand=-amount), settings(**self.S), sale)["exclude_tenders"], [CASH, ONLINE])


class TillLimit(unittest.TestCase):
    """The second check: from 100.00 a manager signs in at the till; from 250.00 a request in Desk."""
    S = {"till_from": 100, "desk_from": 250, "limit_currency": "AED"}

    def ask(self, minor, sale=None, s=None, **kw):
        return refunds.on_approval(context(grand=-minor, **kw), off(**(s or self.S)), sale)

    def test_a_cent_below_at_and_a_cent_above(self):
        self.assertEqual(self.ask(9999, sold()), {"verdict": "allow"})
        for amount in (10000, 10001):
            out = self.ask(amount, sold())
            self.assertEqual((out["verdict"], set(out)), ("approve", {"verdict", "reason"}))
            self.assertIn("100.00 AED", out["reason"])
            self.assertEqual(reason_lacks(out), [])

    def test_the_refunds_the_sale_has_had_count(self):
        out = self.ask(5000, sold(refunded=5001))
        self.assertEqual((out["verdict"], reason_lacks(out, "100.01 AED", "100.00 AED")), ("approve", []))     # a refund of 50 is asked about: why, in figures
        self.assertEqual(self.ask(5000, sold(refunded=4999)), {"verdict": "allow"})

    def test_an_approved_request_stands_in_for_the_sign_in(self):
        self.assertEqual(self.ask(30000, sold(approved=30000)), {"verdict": "allow"})
        self.assertEqual(self.ask(30000, sold(approved=29999))["verdict"], "approve")

    def test_without_its_sale_the_lower_limit_calls_a_manager(self):
        self.assertEqual(self.ask(9999, channel="none"), {"verdict": "allow"})
        self.assertEqual(self.ask(10000, channel="none")["verdict"], "approve")
        only_desk = {"desk_from": 250, "limit_currency": "AED"}
        self.assertEqual(self.ask(24999, s=only_desk, channel="none"), {"verdict": "allow"})
        self.assertEqual(self.ask(25000, s=only_desk, channel="none")["verdict"], "approve")

    def test_blank_and_zero_ask_nobody_and_the_smallest_coin_asks_always(self):
        self.assertEqual(self.ask(900000, sold(), {"till_from": 0}), {"verdict": "allow"})
        self.assertEqual(self.ask(1, sold(), {"till_from": 0.01})["verdict"], "approve")

    def test_a_sale_and_no_settings_are_never_judged(self):
        self.assertEqual(refunds.on_approval(context(stage="sale", lines=[line(qty=1)]), off(**self.S)), {"verdict": "allow"})
        self.assertEqual(refunds.on_approval(context(), None), {"verdict": "allow"})


class NotJudged(unittest.TestCase):
    def test_a_sale_is_never_judged(self):
        self.assertEqual(check(context(stage="sale", lines=[line(qty=1)])), {"verdict": "allow"})
        self.assertFalse(refunds.pays_back(context(stage="sale", grand=-500)))      # goods and a larger return rung on one sale

    def test_a_return_whose_money_goes_nowhere_is_not_judged(self):
        for grand in (0, 500):
            self.assertEqual(check(context(grand=grand)), {"verdict": "allow"}, grand)

    def test_no_settings_record_turns_every_rule_off(self):
        self.assertEqual(refunds.on_check(context(), None), {"verdict": "allow"})
        self.assertIsNone(refunds.settings_of(None))


class Settings(unittest.TestCase):
    def test_the_record_and_its_two_tables(self):
        s = refunds.settings_of(dict(DOC, always_allowed=rows(CASH, CASH, VOUCHER), without_sale=rows(CREDIT)))
        self.assertEqual(s, {"same_methods": True, "store_credit": CREDIT, "always": [CASH, VOUCHER],
                             "without_sale": [CREDIT], "no_discounted": False, "till_from": None, "desk_from": None, "currency": ""})

    def test_a_limit_is_an_amount_above_zero(self):
        for v, want in ((250, 250), ("99.99", Decimal("99.99")), (0, None), ("", None), (None, None), (-5, None), ("abc", None), ("NaN", None), ("Infinity", None)):
            s = refunds.settings_of(dict(DOC, till_from=v, desk_from=v))
            self.assertEqual((s["till_from"], s["desk_from"]), (want, want), repr(v))

    def test_a_tick_reads_as_on_only_when_it_is(self):
        for v, want in ((1, True), ("1", True), (True, True), (0, False), (None, False), ("0", False)):
            self.assertEqual(refunds.settings_of(dict(DOC, same_methods=v))["same_methods"], want, repr(v))

    def test_a_row_without_a_method_is_left_out(self):
        s = refunds.settings_of(dict(DOC, always_allowed=[{"mode_of_payment": None}, {"x": 1}, "junk", {"mode_of_payment": CASH}]))
        self.assertEqual(s["always"], [CASH])

    def test_a_settings_answer_that_is_not_a_record_is_refused(self):
        for bad in ([], "x", 3):
            with self.assertRaises(ValueError):
                refunds.settings_of(bad)


class Context(unittest.TestCase):
    def body(self, ctx):
        return {"point": "check/1", "context": ctx}

    def test_a_good_return_and_a_sale_are_read(self):
        self.assertEqual(refunds.check_context(self.body(context()))["stage"], "return")
        sale = context(stage="sale")
        del sale["offered_tenders"]                  # a sale is answered at once: nothing else is read
        self.assertEqual(refunds.check_context(self.body(sale))["stage"], "sale")

    def test_a_bad_shape_is_refused_before_any_decision(self):
        bad = []
        for key, value in (("offered_tenders", None), ("offered_tenders", [1]), ("return_of", None),
                           ("totals", {"grand_minor": "1"}), ("totals", {"grand_minor": True}), ("lines", None), ("lines", ["x"])):
            ctx = context()
            ctx[key] = value
            bad.append(ctx)
        for key, value in (("paid_by", None), ("paid_by", [3]), ("channel", 1), ("invoice", None)):
            ctx = context()
            ctx["return_of"][key] = value
            bad.append(ctx)
        for ctx in bad:
            with self.assertRaises(ValueError):
                refunds.check_context(self.body(ctx))
        for body in ({"point": "check/2", "context": context()}, {"point": "check/1", "context": dict(context(), v=2)},
                     {"point": "check/1", "context": dict(context(), stage="refund")}, [], None):
            with self.assertRaises(ValueError):
                refunds.check_context(body)


class Words(unittest.TestCase):
    def test_every_sentence_is_plain_and_at_most_140(self):
        long = "S" * 300
        many = rows(*[f"Method {i} " + "x" * 30 for i in range(8)])
        outs = [check(context(channel="none"), s=settings(without_sale=rows("<b>Gift</b> " + long))),
                check(context(channel="none"), s=settings(without_sale=many)),
                check(context(channel="none", offered=["Z"]), s=settings(without_sale=many, store_credit="")),
                check(context(paid_by=(VOUCHER,), offered=[CASH])), check(),
                check(context(offered=[f"M{i}" for i in range(25)] + [CARD])),
                check(context(lines=[dict(line(), item_name="<i>" + long, discount_minor=-1)]), off(no_discounted=1)),
                check(context(lines=[line(n) for n in range(500)]), off(no_discounted=1)),
                check(context(invoice="ACC-PSINV-2026-" + "9" * 40, grand=-10 ** 14), off(desk_from=1), sold()),
                refunds.on_approval(context(grand=-10 ** 14), off(till_from=10 ** 11)),
                refunds.on_approval(context(channel="none", grand=-10 ** 14), off(till_from=10 ** 11))]
        for out in outs:
            reason = out.get("reason")
            self.assertTrue(reason and len(reason) <= 140 and "<" not in reason and ">" not in reason, out)
            self.assertTrue(all(ch.isprintable() for ch in reason))

    def test_the_marks_arabic_and_persian_text_carry_are_kept(self):
        self.assertEqual(refunds.plain("فرع‏ المول"), "فرع‏ المول")


class Verify(unittest.TestCase):
    def test_the_signature_and_the_time_are_checked(self):
        import base64, hashlib, hmac
        raw, ts = b'{"a":1}', "1000"
        sig = base64.b64encode(hmac.new(b"s", b"1000." + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(refunds.verify(ts, sig, raw, "s", now=1000), "")
        self.assertTrue(refunds.verify(ts, sig, raw, "t", now=1000))
        self.assertTrue(refunds.verify(ts, sig, raw + b" ", "s", now=1000))
        self.assertTrue(refunds.verify(ts, sig, raw, "s", now=1400))
        padded = "0" * 9 + "1000"                       # 13 digits that read as the right time: refused, never parsed
        psig = base64.b64encode(hmac.new(b"s", padded.encode() + b"." + raw, hashlib.sha256).digest()).decode()
        self.assertTrue(refunds.verify(padded, psig, raw, "s", now=1000))
        self.assertTrue(refunds.verify(None, sig, raw, "s", now=1000))


if __name__ == "__main__":
    unittest.main()

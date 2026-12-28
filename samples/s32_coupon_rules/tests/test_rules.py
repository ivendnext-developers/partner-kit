"""S32's rules (``coupons.on_check``, ``coupons.rules_of``, ``coupons.check_context``): each rule bites, a coupon with no
rule or a switched-off rule is never refused, the count is asked only when a first-purchase rule needs it, and every
sentence is plain text the till accepts.

    python3 -m unittest discover -s samples/s32_coupon_rules/tests -p 'test_*.py'
"""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import coupons  # noqa: E402
from decimal import Decimal  # noqa: E402

RECORDS = [{"name": "WELCOME10", "coupon": "WELCOME10", "enabled": 1, "first_purchase_only": 1, "customer_group": None},
           {"name": "STAFF15", "coupon": "STAFF15", "enabled": 1, "first_purchase_only": 0, "customer_group": "Staff"},
           {"name": "VIPNEW", "coupon": "VIPNEW", "enabled": 1, "first_purchase_only": 1, "customer_group": "VIP"},
           {"name": "OLD5", "coupon": "OLD5", "enabled": 0, "first_purchase_only": 1, "customer_group": "Staff"},
           {"name": "PLAIN", "coupon": "PLAIN", "enabled": 1, "first_purchase_only": 0, "customer_group": ""}]


def line(n=1, code="BREAD", qty=1, rate=1250):
    return {"line_no": n, "item_code": code, "item_name": code, "item_group": "Bakery", "qty_milli": round(qty * 1000), "uom": "Nos",
            "rate_minor": rate, "amount_minor": round(rate * qty), "discount_minor": 0, "line_attributes": []}


def context(codes=(), customer="CUST-1", group="Retail", stage="sale", lines=None):
    lines = lines if lines is not None else [line()]
    grand = sum(x["amount_minor"] for x in lines)
    return {"v": 1, "point": "check", "stage": stage, "currency_exponent": 2, "sale_ref": "s-1", "store": "Main - S",
            "pos_profile": "Mall", "company": "Shop", "currency": "AED", "lang": "en", "operator": "c@shop.example",
            "customer": customer, "customer_group": group, "price_list": "Standard Selling", "coupon_codes": sorted(codes),
            "sale_attributes": [], "lines": lines,
            "totals": {"net_minor": grand, "tax_minor": 0, "discount_minor": 0, "grand_minor": grand},
            "offered_tenders": ["Cash", "Credit Card"]}


def order(name, instead_of=None, at="10", qty=2):
    """A till order as the shop answers it."""
    return {"name": name, "custom_pos_recall_reference": instead_of, "creation": f"2026-12-24 {at}:00:00", "is_return": 0,
            "return_against": None, "total_qty": qty}


def cancel(of, qty=2, at="20"):
    """An order's cancel, whole or a line of it: a return against it."""
    return dict(order(f"C-{of}", at=at, qty=-qty), is_return=1, return_against=of, custom_pos_recall_reference="")


def sold(name, at):
    return {"name": name, "creation": f"2026-12-24 {at}:00:00"}


class BoughtBefore(unittest.TestCase):
    def test_an_order_that_stands_is_a_purchase(self):
        self.assertFalse(coupons.bought_before([], []))
        self.assertTrue(coupons.bought_before([order("1")], []))
        self.assertTrue(coupons.bought_before([], [sold("S", "10")]))

    def test_a_canceled_order_is_none(self):
        self.assertFalse(coupons.bought_before([order("1"), cancel("1")], []))
        self.assertTrue(coupons.bought_before([order("1"), order("2"), cancel("1")], []))
        self.assertTrue(coupons.bought_before([order("1"), cancel("1")], [sold("S", "10")]))

    def test_an_order_changed_and_then_canceled_is_none(self):
        """Every version stays submitted; the cancel names the last."""
        self.assertTrue(coupons.bought_before([order("1"), order("2", "1")], []))
        self.assertFalse(coupons.bought_before([order("1"), order("2", "1"), order("3", "2"), cancel("3")], []))

    def test_an_order_with_a_line_left_stands(self):
        self.assertTrue(coupons.bought_before([order("1", qty=3), cancel("1", 1)], []))
        self.assertFalse(coupons.bought_before([order("1", qty=3), cancel("1", 1), cancel("1", 2)], []))
        self.assertFalse(coupons.bought_before([order("1", qty=0.8), cancel("1", 0.1), cancel("1", 0.7)], []))


class ChangedOrder(unittest.TestCase):
    """1.2.6: a changed order, named by the till from release 27.1.0."""

    def test_the_first_order_changed_once_and_again(self):
        self.assertFalse(coupons.bought_before([order("1")], [], "1"))
        self.assertFalse(coupons.bought_before([order("1"), order("2", "1", "11")], [], "2"))
        self.assertFalse(coupons.bought_before([order("1"), order("2", "1", "11"), order("3", "2", "12")], [], "3"))

    def test_a_sale_after_the_first_order_was_not_before_it(self):
        self.assertFalse(coupons.bought_before([order("1"), order("2", "1", "12")], [sold("S", "11")], "2"))

    def test_a_second_order_is_refused(self):
        self.assertTrue(coupons.bought_before([order("2", at="11")], [sold("S", "10")], "2"))
        self.assertTrue(coupons.bought_before([order("1"), order("2", at="11")], [], "2"))
        self.assertTrue(coupons.bought_before([order("1"), order("2", at="11"), order("3", "1", "12")], [], "2"))      # 3 is order 1, changed

    def test_an_order_placed_again_after_a_cancel_is_the_first(self):
        self.assertFalse(coupons.bought_before([order("1"), cancel("1", at="11"), order("2", at="12"), order("3", "2", "13")], [], "3"))

    def test_an_order_that_is_not_this_customers_leaves_nothing_out(self):
        self.assertTrue(coupons.bought_before([order("1")], [], "9"))
        self.assertFalse(coupons.bought_before([], [], "9"))
        self.assertTrue(coupons.bought_before([], [sold("SI-1", "10")], "9"))


class Shop:
    """A stand-in for what the service asks the shop: who has bought before, each segment's customers, who used which coupon.
    ``calls`` holds the asks of each look; an answer that is an exception is raised, as a read that fails is."""

    def __init__(self, bought=False, lists=None, used=()):
        self.bought, self.lists, self.used, self.calls = bought, lists or {}, used, []

    def __call__(self, asks):
        self.calls.append(list(asks))
        return [lambda a=a: self.tell(*a) for a in asks]

    def tell(self, kind, name=""):
        got = {"first": self.bought, "once": name in self.used, "list": self.lists.get(name, False)}[kind]
        if isinstance(got, Exception):
            raise got
        return got


FIRST = [("first",)]
WORDS = ("IN_GROUP", "ADD_CUSTOMER", "NEW_CUSTOMER", "ADD_TO_SALE", "ON_REFUND", "ON_REFUND_MANY", "SENT_TO", "USED", "TELL_OFFICE")   # coupons.py's next steps


def cut_short(reason, step):
    """``None``, or, when the till's 140 characters cut a refusal before its next step ends, which word to shorten and
    how many characters that refusal leaves it (the README's *The words the cashier reads*)."""
    if reason.endswith(step) or not reason.endswith("…"):
        return None
    cut = reason[:-1].rstrip()
    start = next((i for i in range(len(cut)) if step.startswith(cut[i:])), len(cut) + 1)
    word = next((k for k in WORDS if getattr(coupons, k) == step), "its next step")
    return (f"The till shows {coupons.TEXT_MAX} characters at most and cut this refusal short: {word} in coupons.py is "
            f"{len(step)} characters, and this refusal leaves it {coupons.TEXT_MAX - start}. Shorten {word}. "
            f"The refusal: {reason}")


def refused(case, out, step, *facts, absent=(), amounts=()):
    """The refusal's facts, never its sentence, so a partner may reword what the cashier reads (README, *What to change*)
    and these tests stay green: the answer refuses; the reason ends with ``step``, the next step named once in
    ``coupons.py`` (a partner who rewords one changes that constant); it names each fact (a coupon, a group, an amount)
    and none in ``absent``; ``amounts`` (what the coupons need, then what the sale is) appear in that order; and it is
    plain text the till accepts, 1 to 140 characters, whole (never cut short with an ellipsis)."""
    case.assertEqual(out["verdict"], "refuse", out)
    reason = out["reason"]
    too_long = cut_short(reason, step)
    if too_long:
        case.fail(too_long)
    case.assertTrue(reason.endswith(step), (step, reason))
    for amount in amounts:
        case.assertIn(amount, reason)
    if len(amounts) == 2:
        case.assertLess(reason.index(amounts[0]), reason.index(amounts[1]), reason)
    case.assertTrue(1 <= len(reason) <= coupons.TEXT_MAX and not reason.endswith("…"), reason)
    case.assertFalse(set("<>") & set(reason), reason)
    word = next((k for k in WORDS if getattr(coupons, k) == step), "its next step")
    for fact in facts:
        if fact not in reason and reason.startswith(("This coupon ", "These ")):
            case.fail(f"{fact} is not in the refusal: to keep the amounts and {word} whole in the till's "
                      f"{coupons.TEXT_MAX} characters, the refusal left the coupon's name out. Shorten {word} in "
                      f"coupons.py ({len(step)} characters) so the name fits. The refusal: {reason}")
        case.assertIn(fact, reason)
    for fact in absent:
        case.assertNotIn(fact, reason)


RULES = coupons.rules_of(RECORDS)


class Rules(unittest.TestCase):
    def test_a_first_purchase_coupon_is_refused_for_a_customer_who_has_bought(self):
        n = Shop(bought=True)
        refused(self, coupons.on_check(context(["WELCOME10"]), RULES, n), coupons.NEW_CUSTOMER, "WELCOME10")
        self.assertEqual(n.calls, [FIRST])

    def test_a_first_purchase_coupon_is_allowed_for_a_new_customer(self):
        n = Shop()
        self.assertEqual(coupons.on_check(context(["WELCOME10"]), RULES, n), {"verdict": "allow"})
        self.assertEqual(n.calls, [FIRST])

    def test_a_first_purchase_coupon_with_no_customer_is_refused_without_a_count(self):
        n = Shop()
        for none in ("", None):      # the contract sends text; a blank customer is no customer
            refused(self, coupons.on_check(context(["WELCOME10"], customer=none), RULES, n), coupons.ADD_CUSTOMER, "WELCOME10")
        self.assertEqual(n.calls, [])

    def test_a_group_coupon_is_refused_outside_its_group(self):
        refused(self, coupons.on_check(context(["STAFF15"], group="Retail"), RULES, Shop()), coupons.IN_GROUP, "STAFF15", "Staff")

    def test_a_group_coupon_is_allowed_in_its_group(self):
        self.assertEqual(coupons.on_check(context(["STAFF15"], group="Staff"), RULES, Shop()), {"verdict": "allow"})

    def test_a_group_matches_exactly_so_a_group_under_it_is_refused(self):
        self.assertEqual(coupons.on_check(context(["STAFF15"], group="Staff - Store 2"), RULES, Shop())["verdict"],
                         "refuse")

    def test_no_customer_group_is_outside_any_group(self):
        self.assertEqual(coupons.on_check(context(["STAFF15"], group=None), RULES, Shop())["verdict"], "refuse")

    def test_the_group_rule_is_judged_before_any_count(self):
        n = Shop()
        out = coupons.on_check(context(["VIPNEW"], group="Retail"), RULES, n)
        refused(self, out, coupons.IN_GROUP, "VIPNEW")          # a new customer (no sale counted) is refused only by the group rule
        self.assertIn("VIP", out["reason"].replace("VIPNEW", ""))
        self.assertEqual(n.calls, [])

    def test_both_rules_on_one_coupon_both_hold(self):
        self.assertEqual(coupons.on_check(context(["VIPNEW"], group="VIP"), RULES, Shop()), {"verdict": "allow"})
        self.assertEqual(coupons.on_check(context(["VIPNEW"], group="VIP"), RULES, Shop(bought=True))["verdict"],
                         "refuse")

    def test_a_coupon_with_no_rule_or_a_switched_off_rule_is_never_refused(self):
        n = Shop(bought=True)
        for code in ("NOTRULED", "OLD5", "PLAIN"):
            self.assertEqual(coupons.on_check(context([code], customer=None, group=None), RULES, n), {"verdict": "allow"},
                             code)
        self.assertEqual(n.calls, [])

    def test_a_sale_with_no_coupon_is_allowed_and_counts_nothing(self):
        n = Shop(bought=True)
        self.assertEqual(coupons.on_check(context([]), RULES, n), {"verdict": "allow"})
        self.assertEqual(n.calls, [])

    def test_a_ruled_coupon_beside_an_unruled_one_is_still_judged(self):
        self.assertEqual(coupons.on_check(context(["NOTRULED", "WELCOME10"]), RULES, Shop(bought=True))["verdict"],
                         "refuse")

    def test_two_first_purchase_coupons_count_once(self):
        rules = coupons.rules_of(RECORDS + [{"coupon": "HELLO", "enabled": 1, "first_purchase_only": 1}])
        n = Shop()
        self.assertEqual(coupons.on_check(context(["HELLO", "WELCOME10"]), rules, n), {"verdict": "allow"})
        self.assertEqual(n.calls, [FIRST])

    def test_a_return_that_sells_is_judged_too(self):
        ctx = context(["WELCOME10"], stage="return", lines=[line(1, qty=-1), line(2, "CAKE")])
        self.assertEqual(coupons.on_check(ctx, RULES, Shop(bought=True))["verdict"], "refuse")

    def test_every_sentence_is_plain_and_at_most_140(self):
        long = "W<b>" * 60
        rules = coupons.rules_of([{"coupon": long, "enabled": 1, "first_purchase_only": 1, "customer_group": long}])
        outs = [coupons.on_check(context([long], group="Retail"), rules, Shop()),
                coupons.on_check(context([long], group=long), rules, Shop(bought=True)),
                coupons.on_check(context([long], group=long, customer=None), rules, Shop())]
        for out, step in zip(outs, (coupons.IN_GROUP, coupons.NEW_CUSTOMER, coupons.ADD_CUSTOMER)):
            refused(self, out, step)      # each keeps its next step whole: the long names are shortened, never the end


SEGMENT = "Lapsing regulars"
HELD = coupons.rules_of([{"coupon": "SPRING10", "enabled": 1, "segment": SEGMENT}, {"coupon": "ONCE5", "enabled": 1, "once_per_customer": 1},
                         {"coupon": "BOTH20", "enabled": 1, "segment": SEGMENT, "once_per_customer": 1},
                         {"coupon": "ALL", "enabled": 1, "segment": SEGMENT, "once_per_customer": 1, "first_purchase_only": 1}])
ON = {SEGMENT: None}          # the customer is on the list; True: others are, not this one; False: nobody is, or there is no such list


class Held(unittest.TestCase):
    """1.4.0: a code for the customers of a segment, and once for each customer."""

    def test_a_customer_on_the_list_is_let_through(self):
        shop = Shop(lists=ON)
        self.assertEqual(coupons.on_check(context(["SPRING10"]), HELD, shop), {"verdict": "allow"})
        self.assertEqual(shop.calls, [[("list", SEGMENT)]])

    def test_a_customer_not_on_the_list_is_refused_and_the_segment_is_never_named(self):
        refused(self, coupons.on_check(context(["SPRING10"]), HELD, Shop(lists={SEGMENT: True})), coupons.SENT_TO, "SPRING10", absent=(SEGMENT,))

    def test_no_customer_is_not_on_the_list_and_nothing_is_read(self):
        shop = Shop(lists=ON)
        refused(self, coupons.on_check(context(["SPRING10"], customer=""), HELD, shop), coupons.SENT_TO, "SPRING10", absent=(SEGMENT,))
        refused(self, coupons.on_check(context(["ONCE5"], customer=None), HELD, shop), coupons.ADD_CUSTOMER, "ONCE5")
        self.assertEqual(shop.calls, [])

    def test_a_list_with_nobody_or_no_such_list_is_the_offices(self):
        refused(self, coupons.on_check(context(["SPRING10"]), HELD, Shop()), coupons.TELL_OFFICE, "SPRING10", absent=(SEGMENT,))

    def test_a_first_use_is_let_through_and_a_second_refused(self):
        self.assertEqual(coupons.on_check(context(["ONCE5"]), HELD, Shop()), {"verdict": "allow"})
        refused(self, coupons.on_check(context(["ONCE5"]), HELD, Shop(used=("ONCE5",))), coupons.USED, "ONCE5")
        self.assertEqual(coupons.on_check(context(["ONCE5"]), HELD, Shop(used=("BOTH20",))), {"verdict": "allow"})       # another code's use

    def test_both_boxes_both_hold(self):
        self.assertEqual(coupons.on_check(context(["BOTH20"]), HELD, Shop(lists=ON)), {"verdict": "allow"})
        refused(self, coupons.on_check(context(["BOTH20"]), HELD, Shop(lists=ON, used=("BOTH20",))), coupons.USED, "BOTH20")
        refused(self, coupons.on_check(context(["BOTH20"]), HELD, Shop(lists={SEGMENT: True})), coupons.SENT_TO, "BOTH20")

    def test_all_is_asked_at_once_and_each_thing_once(self):
        shop = Shop(lists=ON)
        self.assertEqual(coupons.on_check(context(["ALL", "BOTH20", "ONCE5"]), HELD, shop), {"verdict": "allow"})
        self.assertEqual(shop.calls, [[("list", SEGMENT), ("once", "ALL"), ("once", "BOTH20"), ("once", "ONCE5"), ("first",)]])

    def test_a_refusal_stands_whatever_a_later_ask_failed_with(self):
        broken = OSError("the sales were not read")
        self.assertEqual(coupons.on_check(context(["ALL"]), HELD, Shop(broken, lists={SEGMENT: True}))["verdict"], "refuse")
        with self.assertRaises(OSError):
            coupons.on_check(context(["ALL"]), HELD, Shop(broken, lists=ON))

    def test_every_sentence_is_plain_and_at_most_140(self):
        long = "W<b>" * 60
        rules = coupons.rules_of([{"coupon": long, "enabled": 1, "segment": long, "once_per_customer": 1}])
        for shop, step in ((Shop(lists={long: True}), coupons.SENT_TO), (Shop(), coupons.TELL_OFFICE), (Shop(lists={long: None}, used=(long,)), coupons.USED)):
            refused(self, coupons.on_check(context([long]), rules, shop), step)

    def test_what_the_button_says_of_a_list(self):
        for members, level, has in ((0, "warning", "Nobody is on Lapsing regulars"), (1, "success", "1 customer is on"), (1240, "success", "1,240 customers are on")):
            m = coupons.list_answer(SEGMENT, members)["message"]
            self.assertEqual((m["level"], has in m["body"]), (level, True), m)
        for body in (coupons.NOT_READ, coupons.NO_LIST, coupons.list_answer("W" * 140, 0)["message"]["body"], coupons.list_answer("W" * 140, 999999999)["message"]["body"]):
            self.assertTrue(len(body) <= 280 and not body.endswith("…"), (len(body), body))        # Desk's own limit


def doc(name, at="10", mode="Sale", **more):
    """A till document as the shop answers it: a sale, unless told otherwise. Its key is its name's own."""
    return {"name": name, "creation": f"2026-12-24 {at}:00:00", "transaction_mode": mode, "is_return": 0, "return_against": None, "total_qty": 2, "custom_pos_recall_reference": None,
            "custom_deliver_against": None, "custom_mpos_idempotency_key": f"key-{name}", "custom_mpos_exchange_key": None, **more}


def swapped(of, into, at="12", mode="Sale", today=""):
    """The return of an exchange: against ``of``, and naming the key of the sale ``into``."""
    return doc(f"R-{of}-{into}", at, mode, is_return=1, return_against=of, total_qty=-2, custom_mpos_exchange_key=f"{today}key-{into}")


class UsedBefore(unittest.TestCase):
    """What counts as an earlier use, from the customer's till documents with the coupon and what came after them."""

    def used(self, docs, later=(), leave_out=""):
        left, sure = coupons.still_counts(docs, leave_out)
        return sure or bool(left) and coupons.used_before(left, docs, list(later))

    def test_a_sale_is_a_use_at_once(self):
        self.assertEqual(coupons.still_counts([doc("S")]), ([doc("S")], True))
        self.assertEqual(coupons.still_counts([]), ([], False))
        self.assertFalse(coupons.still_counts([doc("O", mode="Order")])[1])

    def test_an_order_is_a_use_while_it_stands(self):
        o = doc("O", mode="Order")
        self.assertTrue(self.used([o]))
        self.assertFalse(self.used([o], [doc("C", "11", "Order", is_return=1, return_against="O", total_qty=-2)]))
        self.assertTrue(self.used([o], [doc("C", "11", "Order", is_return=1, return_against="O", total_qty=-1)]))        # one line of it canceled
        self.assertTrue(self.used([o, doc("D", "11", "Delivery", custom_deliver_against="O")]))

    def test_a_changed_order_is_one_use_and_none_once_it_left_the_coupon_out_or_was_canceled(self):
        one, two = doc("O1", mode="Order"), doc("O2", "11", "Order", custom_pos_recall_reference="O1")
        self.assertTrue(self.used([one, two], [two]))
        self.assertFalse(self.used([one], [two]))                               # the coupon was taken off in the change
        self.assertFalse(self.used([one, two], [two, doc("C", "12", "Order", is_return=1, return_against="O2", total_qty=-2)]))

    def test_an_order_being_changed_is_not_an_earlier_use(self):
        one, two = doc("O1", mode="Order"), doc("O2", "11", "Order", custom_pos_recall_reference="O1")
        self.assertFalse(self.used([one], leave_out="O1"))
        self.assertFalse(self.used([one, two], [two], "O2"))
        self.assertTrue(self.used([one, doc("S", "11")], leave_out="O1"))

    def test_what_an_exchange_gives_back_is_not_an_earlier_use_of_its_replacement(self):
        a, b, c = doc("A"), doc("B", "12"), doc("C", "13")
        self.assertFalse(self.used([a], leave_out="A"))
        for today in ("", "today:"):
            self.assertFalse(self.used([a, b], [swapped("A", "B", today=today)], "B"))                      # swapped again
            self.assertFalse(self.used([a, b, c], [swapped("A", "B", today=today), swapped("B", "C", "13")], "C"))
        self.assertTrue(self.used([a, b], [swapped("A", "B")]))                                              # a sale of their own
        self.assertTrue(self.used([a, b], [swapped("A", "B")], "A"))                                         # the other line of the first, swapped too

    def test_goods_handed_over_and_swapped_are_their_orders(self):
        o, d = doc("O", mode="Order"), doc("D", "11", "Delivery", custom_deliver_against="O")
        self.assertFalse(self.used([o, d], leave_out="D"))
        for against in ("O", "D"):
            self.assertFalse(self.used([o, d, doc("B", "12")], [swapped(against, "B")], "B"), against)

    def test_a_sale_returned_whole_still_counts(self):
        self.assertTrue(self.used([doc("S")], [doc("R", "11", is_return=1, return_against="S", total_qty=-2)]))


class ExchangedFirst(unittest.TestCase):
    """CPNFIRST: the coupon on the new goods of an exchanged first purchase, from release 27.1.0."""

    def test_the_first_sale_exchanged_whatever_they_bought_since(self):
        self.assertFalse(coupons.bought_before_sale([doc("A")], [], "A"))
        self.assertFalse(coupons.bought_before_sale([doc("A"), doc("B", "11")], [sold("SI", "12")], "A"))

    def test_a_later_sale_exchanged_is_no_first_purchase(self):
        self.assertTrue(coupons.bought_before_sale([doc("A"), doc("B", "11")], [], "B"))
        self.assertTrue(coupons.bought_before_sale([doc("B", "11")], [sold("SI", "10")], "B"))
        self.assertTrue(coupons.bought_before_sale([doc("O", "09", "Order"), doc("B", "11")], [], "B"))

    def test_an_order_canceled_before_it_was_no_purchase(self):
        gone = [doc("O", "08", "Order"), doc("C", "09", "Order", is_return=1, return_against="O", total_qty=-2)]
        self.assertFalse(coupons.bought_before_sale([*gone, doc("B", "11")], [], "B"))

    def test_the_new_goods_exchanged_again(self):
        for today in ("", "today:"):
            docs = [doc("A"), swapped("A", "B", "11", today=today), doc("B", "11"), swapped("B", "C"), doc("C", "12")]
            self.assertFalse(coupons.bought_before_sale(docs, [], "C"))
            self.assertTrue(coupons.bought_before_sale([doc("Z", "09"), *docs], [], "C"))

    def test_the_first_order_handed_over_and_exchanged(self):
        docs = [doc("O1", mode="Order"), doc("O2", "11", "Order", custom_pos_recall_reference="O1"), doc("S", "12"), doc("D", "13", "Delivery", custom_deliver_against="O2")]
        self.assertFalse(coupons.bought_before_sale(docs, [], "D"))

    def test_a_sale_that_is_not_this_customers_leaves_nothing_out(self):
        self.assertTrue(coupons.bought_before_sale([doc("A")], [], "X"))
        self.assertTrue(coupons.bought_before_sale([], [sold("SI", "10")], "X"))
        self.assertFalse(coupons.bought_before_sale([], [], "X"))


CAPPED = coupons.rules_of([{"coupon": "C100", "enabled": 1, "spend_per_use": 1000},
                           {"coupon": "C100B", "enabled": 1, "spend_per_use": 1000},
                           {"coupon": "C100C", "enabled": 1, "spend_per_use": 1000},
                           {"coupon": "MIN50", "enabled": 1, "spend_per_use": "50.005"},
                           {"coupon": "FIRSTCAP", "enabled": 1, "first_purchase_only": 1, "spend_per_use": 1000},
                           {"coupon": "GRPCAP", "enabled": 1, "customer_group": "Staff", "spend_per_use": 1000}])


def total(minor, exp=2):
    ctx = context()
    ctx["totals"] = dict(ctx["totals"], grand_minor=minor)
    ctx["currency_exponent"] = exp
    return ctx


def capped(codes, minor, exp=2, stage="sale", group="Retail"):
    ctx = total(minor, exp)
    ctx.update(coupon_codes=sorted(codes), stage=stage, customer_group=group)
    return ctx


class Cap(unittest.TestCase):
    """One coupon for each so much spent: the coupons on a sale may take at most floor(total / slice) uses."""

    def test_one_coupon_needs_its_sale(self):
        refused(self, coupons.on_check(capped(["C100"], 99999), CAPPED, Shop()), coupons.ADD_TO_SALE, "C100",
                amounts=("AED 1,000.00", "AED 999.99"))

    def test_exactly_the_sale_needed_is_allowed(self):
        self.assertEqual(coupons.on_check(capped(["C100"], 100000), CAPPED, Shop()), {"verdict": "allow"})

    def test_two_coupons_need_twice_the_sale(self):
        refused(self, coupons.on_check(capped(["C100", "C100B"], 150000), CAPPED, Shop()),
                coupons.ADD_TO_SALE, "C100", "C100B", amounts=("AED 2,000.00", "AED 1,500.00"))
        self.assertEqual(coupons.on_check(capped(["C100", "C100B"], 200000), CAPPED, Shop()), {"verdict": "allow"})

    def test_floor_of_the_total_over_the_slice(self):
        for n, minor, verdict in ((3, 299999, "refuse"), (3, 300000, "allow"), (2, 299999, "allow")):
            codes = ["C100", "C100B", "C100C"][:n]
            self.assertEqual(coupons.on_check(capped(codes, minor), CAPPED, Shop())["verdict"], verdict, (n, minor))

    def test_an_uncapped_coupon_beside_takes_nothing(self):
        self.assertEqual(coupons.on_check(capped(["C100", "PLAIN", "NOTRULED"], 100000), dict(CAPPED, **RULES), Shop()),
                         {"verdict": "allow"})

    def test_the_amount_rounds_up_in_the_sales_currency(self):
        self.assertEqual(coupons.on_check(capped(["MIN50"], 5000), CAPPED, Shop())["verdict"], "refuse")
        self.assertEqual(coupons.on_check(capped(["MIN50"], 5001), CAPPED, Shop()), {"verdict": "allow"})
        self.assertEqual(coupons.on_check(capped(["MIN50"], 51, exp=0), CAPPED, Shop()), {"verdict": "allow"})  # no minor unit
        refused(self, coupons.on_check(capped(["MIN50"], 50, exp=0), CAPPED, Shop()),   # 50.005 needs 51, not 50
                coupons.ADD_TO_SALE, "MIN50", amounts=("AED 51", "AED 50"))
        refused(self, coupons.on_check(capped(["MIN50"], 49500, exp=3), CAPPED, Shop()), coupons.ADD_TO_SALE, "MIN50",
                amounts=("AED 50.005", "AED 49.500"))

    def test_a_capped_coupon_on_a_refund_is_refused_whatever_the_total(self):
        """A backstop: no coupon reaches a return at today's till (a return's coupons are cleared, and a coupon cannot ride
        beside a returned item); should one arrive, its total is paid back, so a capped coupon there is refused."""
        for minor in (-150000, 0, 500000):
            refused(self, coupons.on_check(capped(["C100"], minor, stage="return"), CAPPED, Shop()), coupons.ON_REFUND,
                    "C100", "AED 1,000.00")
        refused(self, coupons.on_check(capped(["C100", "C100B"], 0, stage="return"), CAPPED, Shop()), coupons.ON_REFUND_MANY,
                "C100", "C100B")
        self.assertEqual(coupons.on_check(capped(["PLAIN"], 0, stage="return"), dict(CAPPED, **RULES), Shop()),
                         {"verdict": "allow"})          # an uncapped coupon on a refund: as before

    def test_a_refusal_names_only_the_capped_coupons(self):
        out = coupons.on_check(capped(["C100", "PLAIN"], 500), dict(CAPPED, **RULES), Shop())
        refused(self, out, coupons.ADD_TO_SALE, "C100", absent=("PLAIN",), amounts=("AED 1,000.00", "AED 5.00"))

    def test_a_negative_total_keeps_its_sign(self):
        self.assertEqual(coupons.money(-1250, 2, "AED"), "AED -12.50")
        refused(self, coupons.on_check(capped(["C100"], -1), CAPPED, Shop()), coupons.ADD_TO_SALE, amounts=("AED 1,000.00", "AED -0.01"))

    def test_the_cap_reads_nothing_and_comes_before_the_count(self):
        n = Shop()
        refused(self, coupons.on_check(capped(["FIRSTCAP"], 500), CAPPED, n), coupons.ADD_TO_SALE, "FIRSTCAP", "AED 1,000.00")
        self.assertEqual(n.calls, [])
        self.assertEqual(coupons.on_check(capped(["FIRSTCAP"], 100000), CAPPED, n), {"verdict": "allow"})
        self.assertEqual(n.calls, [FIRST])

    def test_the_group_rule_comes_first(self):
        refused(self, coupons.on_check(capped(["GRPCAP"], 500), CAPPED, Shop()), coupons.IN_GROUP, "GRPCAP", "Staff", absent=("AED",))
        refused(self, coupons.on_check(capped(["GRPCAP"], 500, group="Staff"), CAPPED, Shop()), coupons.ADD_TO_SALE, "GRPCAP",
                "AED 1,000.00")

    def test_a_switched_off_capped_rule_caps_nothing(self):
        rules = coupons.rules_of([{"coupon": "OFF", "enabled": 0, "spend_per_use": 1000}])
        self.assertEqual(coupons.on_check(capped(["OFF"], 1), rules, Shop()), {"verdict": "allow"})

    def test_long_names_keep_the_amounts_and_the_instruction(self):
        names = ["N" * 60 + str(i) for i in range(5)]
        rules = coupons.rules_of([{"coupon": c, "enabled": 1, "spend_per_use": 999999999} for c in names])
        for codes, need in ((names[:1], "AED 999,999,999.00"), (names, "AED 4,999,999,995.00")):
            refused(self, coupons.on_check(capped(codes, 1), rules, Shop()), coupons.ADD_TO_SALE, amounts=(need, "AED 0.01"))


def walked(lines, sale_discount=0, tax=0, codes=("LMKSAVE5",)):
    """A sale as the till sends it: each line ``(amount after its discounts, its discount)`` in cents, the sale's own
    discount and its tax; the total is what is left to pay."""
    ctx = context(codes, lines=[dict(line(n, rate=amount), discount_minor=cut) for n, (amount, cut) in enumerate(lines, 1)])
    net = sum(amount for amount, _ in lines) - sale_discount
    ctx.update(currency="USD", totals={"net_minor": net, "tax_minor": tax, "discount_minor": sale_discount,
                                       "grand_minor": net + tax})
    return ctx


SAVE5 = coupons.rules_of([{"coupon": "LMKSAVE5", "enabled": 1, "spend_per_use": 30},
                          {"coupon": "SAVE10", "enabled": 1, "spend_per_use": 30}])


class BeforeDiscounts(unittest.TestCase):
    """The sale a coupon needs is the sale before its discounts: a coupon never counts against its own minimum."""

    def test_the_walks_basket_of_33_63_is_allowed(self):
        """Rice x6 (32.94) and bananas (0.69): the coupon took 4.98 off the rice, the total left was 28.65. Refused
        before 1.2.3 (*this sale is USD 28.65*)."""
        ctx = walked([(2796, 498), (69, 0)])
        self.assertEqual(ctx["totals"]["grand_minor"], 2865)
        self.assertEqual(coupons.on_check(ctx, SAVE5, Shop()), {"verdict": "allow"})
        self.assertEqual(coupons.before_discounts(ctx), 3363)

    def test_a_basket_under_the_minimum_is_refused_with_its_figure_before_discounts(self):
        """Towels 9.99, the coupon's 5.00 off, tax 0.41: the till shows Grand Total 5.40 and Discount 5.00."""
        refused(self, coupons.on_check(walked([(499, 500)], tax=41), SAVE5, Shop()), coupons.ADD_TO_SALE, "LMKSAVE5",
                amounts=("USD 30.00", "USD 10.40"))

    def test_exactly_the_minimum_before_discounts_is_allowed(self):
        self.assertEqual(coupons.on_check(walked([(2500, 500)]), SAVE5, Shop()), {"verdict": "allow"})
        refused(self, coupons.on_check(walked([(2499, 500)]), SAVE5, Shop()), coupons.ADD_TO_SALE,
                amounts=("USD 30.00", "USD 29.99"))

    def test_the_sales_own_discount_still_counts_off(self):
        """A discount on the whole sale (a cashier's 20% off, say) is never a coupon's: 30.00 less 5.00 is 25.00."""
        refused(self, coupons.on_check(walked([(3000, 0)], sale_discount=500), SAVE5, Shop()), coupons.ADD_TO_SALE,
                amounts=("USD 30.00", "USD 25.00"))

    def test_a_promotions_line_still_counts_off(self):
        """A free article (or a two-for-one's half) a promotion marked as its own is never a coupon's cut: 20.00 plus
        the coupon's 5.00 is 25.00, the free 20.00 article stays off."""
        ctx = walked([(2000, 500), (0, 2000)])
        ctx["lines"][1]["promo_qty_milli"] = 1000
        refused(self, coupons.on_check(ctx, SAVE5, Shop()), coupons.ADD_TO_SALE, amounts=("USD 30.00", "USD 25.00"))
        ctx["lines"][1].update(promo_qty_milli=0, is_free_item=1)
        self.assertEqual(coupons.before_discounts(ctx), 2500)

    def test_every_other_lines_discount_is_added_back(self):
        """A cut on a line no promotion marked counts back: the check cannot tell it from a coupon's."""
        self.assertEqual(coupons.on_check(walked([(2000, 500), (0, 500)]), SAVE5, Shop()), {"verdict": "allow"})

    def test_a_line_priced_above_its_list_takes_nothing_off(self):
        """The engine books a price above the list as a negative discount; the till's *Discount* shows it as nothing."""
        ctx = walked([(2700, 0), (300, -200)])
        self.assertEqual(coupons.on_check(ctx, SAVE5, Shop()), {"verdict": "allow"})
        self.assertEqual(coupons.before_discounts(ctx), 3000)

    def test_tax_stays_in(self):
        self.assertEqual(coupons.on_check(walked([(2700, 0)], tax=300), SAVE5, Shop()), {"verdict": "allow"})

    def test_two_coupons_need_twice_the_sale_before_both(self):
        both = ("LMKSAVE5", "SAVE10")
        refused(self, coupons.on_check(walked([(4999, 1000)], codes=both), SAVE5, Shop()),
                coupons.ADD_TO_SALE, "LMKSAVE5", "SAVE10", amounts=("USD 60.00", "USD 59.99"))
        self.assertEqual(coupons.on_check(walked([(5000, 1000)], codes=both), SAVE5, Shop()), {"verdict": "allow"})


class RulesOf(unittest.TestCase):
    def test_only_switched_on_records_that_name_a_coupon(self):
        self.assertEqual(sorted(RULES), ["PLAIN", "STAFF15", "VIPNEW", "WELCOME10"])
        self.assertEqual(RULES["WELCOME10"], {"first": True, "group": "", "spend": 0, "list": "", "once": False})
        self.assertEqual(RULES["STAFF15"], {"first": False, "group": "Staff", "spend": 0, "list": "", "once": False})

    def test_a_record_without_a_coupon_or_with_a_bad_group_is_harmless(self):
        out = coupons.rules_of([{"enabled": 1, "first_purchase_only": 1}, {"coupon": "X", "enabled": 1, "customer_group": 7}])
        self.assertEqual(out, {"X": {"first": False, "group": "", "spend": 0, "list": "", "once": False}})

    def test_a_segment_is_a_name_and_once_a_tick(self):
        out = coupons.rules_of([{"coupon": "A", "enabled": 1, "segment": " Spring list ", "once_per_customer": 1}, {"coupon": "B", "enabled": 1, "segment": None, "once_per_customer": 0},
                                {"coupon": "C", "enabled": 1, "segment": 7}])
        self.assertEqual([(r["list"], r["once"]) for r in out.values()], [("Spring list", True), ("", False), ("", False)])

    def test_a_sale_needed_is_a_positive_amount_or_nothing(self):
        for value, want in ((1000, 1000), (1000.5, Decimal("1000.5")), ("250", 250), (0, 0), (None, 0), (-5, 0),
                            (True, 0), ("abc", 0), ("NaN", 0), ("Infinity", 0), ([1], 0)):
            out = coupons.rules_of([{"coupon": "C", "enabled": 1, "spend_per_use": value}])
            self.assertEqual(out["C"]["spend"], want, value)
        self.assertEqual(coupons.rules_of([{"coupon": "C", "enabled": 1}])["C"]["spend"], 0)   # a record from 1.0.1

    def test_anything_but_a_list_of_records_is_refused(self):
        for bad in (None, {"data": []}, ["x"], "[]"):
            with self.assertRaises(ValueError):
                coupons.rules_of(bad)


class Context(unittest.TestCase):
    def test_a_check_is_read(self):
        ctx = context(["WELCOME10"])
        self.assertIs(coupons.check_context({"point": "check/1", "context": ctx}), ctx)

    def test_a_bad_shape_is_refused_before_any_decision(self):
        for bad in ({"point": "capture/1", "context": context()}, {"point": "check/1", "context": {}},
                    {"point": "check/1", "context": dict(context(), coupon_codes="WELCOME10")},
                    {"point": "check/1", "context": dict(context(), coupon_codes=[1])},
                    {"point": "check/1", "context": dict(context(), customer=5)},
                    {"point": "check/1", "context": dict(context(), changes_order={"name": "INV-1"})},
                    {"point": "check/1", "context": dict(context(), exchange_of="INV-1")},
                    {"point": "check/1", "context": dict(context(), exchange_of={"invoice": 5})},
                    {"point": "check/1", "context": dict(context(), stage="layaway")},
                    {"point": "check/1", "context": dict(context(), currency_exponent=True)},
                    {"point": "check/1", "context": dict(context(), currency_exponent=5)},
                    {"point": "check/1", "context": dict(context(), totals={"grand_minor": "1250"})},
                    {"point": "check/1", "context": dict(context(), totals=None)},
                    {"point": "check/1", "context": dict(context(), totals={"grand_minor": 1250})},
                    {"point": "check/1", "context": dict(context(), totals={"grand_minor": 1250, "discount_minor": "0"})},
                    {"point": "check/1", "context": dict(context(), lines=None)},
                    {"point": "check/1", "context": dict(context(), lines=[dict(line(), discount_minor="498")])},
                    {"point": "check/1", "context": dict(context(), lines=[dict(line(), discount_minor=None)])}, []):
            with self.assertRaises(ValueError):
                coupons.check_context(bad)


class Verify(unittest.TestCase):
    def test_the_signature_and_the_time_are_checked(self):
        import base64
        import hashlib
        import hmac
        raw, ts = b'{"a":1}', "1000"
        sig = base64.b64encode(hmac.new(b"s", b"1000." + raw, hashlib.sha256).digest()).decode()
        self.assertEqual(coupons.verify(ts, sig, raw, "s", now=1000), "")
        self.assertTrue(coupons.verify(ts, sig, raw, "t", now=1000))
        self.assertTrue(coupons.verify(ts, sig, raw, "s", now=1000 + 301))
        self.assertTrue(coupons.verify(None, sig, raw, "s", now=1000))


if __name__ == "__main__":
    unittest.main()

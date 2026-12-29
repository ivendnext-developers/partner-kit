"""S80's service against a stand-in for the retailer's iVendNext (``fakeshop.py``): the page opens from either placement
with its own session; a scan finds the item and the till's own price; a save keeps both prices, the gap and both margins
under the checker's name, once per key; only the week's newest check of an item counts; the hourly pass works out a
partner's rows and keeps the index, writing only what changed. Nothing writes a price.

    python3 -m unittest discover -s samples/s80_competitor_prices/tests -p 'test_*.py'
"""

import datetime
import json
import os
import sys
import unittest
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fakeshop as fs  # noqa: E402
from fakeshop import app, cpc  # noqa: E402

ZONE = zoneinfo.ZoneInfo("Africa/Nairobi")
MONDAY = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=ZONE)      # a Monday, 10:00 at the store


class Clock:
    def __init__(self, at=MONDAY):
        self.t = at.timestamp()

    def __call__(self):
        return self.t

    def move(self, **delta):
        self.t += datetime.timedelta(**delta).total_seconds()


def service(clock=None):
    clock = clock or Clock()
    shop = fs.Shop(clock)
    svc = app.Service({"IVN_SHOP_URL": f"https://{fs.SITE}", "IVN_SHOP_KEY": "k:s",
                       "IVN_HANDHELD_SECRET": fs.HANDHELD_SECRET, "IVN_DESK_SECRET": fs.DESK_SECRET},
                      tenant=shop, now=clock, clock=clock)
    return svc, shop, clock


def call(svc, verb, body):
    code, raw, _ = svc.handle("POST", f"/cpc/api/{verb}", {}, json.dumps(body).encode())
    return code, json.loads(raw)


def opened(svc, clock, mode="handheld", user=fs.CLERK, **more):
    secret = fs.HANDHELD_SECRET if mode == "handheld" else fs.DESK_SECRET
    if mode == "handheld":
        more.setdefault("store", fs.STORE)
    code, a = call(svc, "open", {"ctx": fs.context(secret, user, clock(), **more)})
    assert code == 200 and a["state"] == "open", a
    return a


def save(svc, t, key, store=None, **check):
    body = dict({"t": t, "key": key, "competitor": "FreshMart"}, **check)
    if store:
        body["store"] = store
    return call(svc, "save", body)


class OtherUnitTest(unittest.TestCase):
    """A check made with no signal carries the code alone: when the code is another unit's, nobody asked for our unit's price."""

    def setUp(self):
        self.svc, self.shop, self.clock = service()
        self.t = opened(self.svc, self.clock)["t"]

    def save(self, key, **check):
        code, a = save(self.svc, self.t, key, **check)
        self.assertEqual((code, a["state"]), (200, "saved"), a)
        self.clock.move(minutes=5)
        return self.shop.db[cpc.CHECK][a["check"]["name"]], a["check"]

    def test_a_check_for_another_unit_is_kept_out_of_the_index_and_says_so(self):
        right, _ = self.save("k-right-0001", item="TEA-100", price="460")
        wrong, said = self.save("k-wrong-0001", scanned="6001-NOS", price="130")
        self.assertEqual((wrong["item"], wrong["unit"], wrong["our_price"], wrong["their_price"]), ("TEA-100", "Pack", 480, 130))
        self.assertEqual([wrong[f] for f in ("gap", "item_index", "counted", "our_counted", "their_counted", "in_index", "margin_known", "margin_at_theirs")],
                         [0, 0, 0, 0, 0, 0, 0, None])
        self.assertEqual(wrong["note"], "Not compared: the code scanned is for another unit (Nos), and our price is for one Pack. To compare, scan "
                                        "the item again with a signal and type their price for one Pack.")
        self.assertEqual((said["note"], said["in_index"], right["in_index"]), (wrong["note"], 0, 1))    # the page is told, the right check stays
        self.svc.pass_all()
        row = self.shop.index(f"2026-12-14 · {fs.STORE} · FreshMart")
        self.assertEqual((row["items_compared"], row["our_total"], row["their_total"]), (1, 480, 460))

    def test_a_later_check_leaves_the_other_units_one_out_and_a_deleted_right_one_is_not_replaced_by_it(self):
        self.save("k-wrong-0002", scanned="6001-NOS", price="130")
        right, _ = self.save("k-right-0002", scanned="6001", price="455")
        self.assertEqual([r["in_index"] for r in self.shop.checks()], [0, 1])
        self.assertEqual(right["item_index"], 105.5)

    def test_their_promotion_on_another_unit_is_kept_out_too_and_not_stocked_there_is_not(self):
        promo, _ = self.save("k-promo-0001", scanned="6001-NOS", price="99", promotion=1)
        none, _ = self.save("k-none-00001", scanned="6001-NOS", not_stocked=1)
        self.assertEqual((promo["in_index"], promo["item_index"], none["in_index"], none["not_stocked"]), (0, 0, 1, 1))
        self.assertNotIn("Not compared", none["note"])

    def test_a_partners_row_that_names_the_item_too_is_judged_by_its_code_and_a_code_of_another_item_by_nothing(self):
        for name, code in (("CPC-7", "6001-NOS"), ("CPC-8", "5012345678900")):          # a tea bag's code; the milk's
            self.shop.put(cpc.CHECK, name, store=fs.STORE, competitor="FreshMart", item="TEA-100", scanned=code, their_price=450,
                          worked_out=0, checked_at=f"2026-12-14 09:0{name[-1]}:00", source=cpc.ONLINE)
        self.svc.pass_all()
        got = self.shop.db[cpc.CHECK]
        self.assertEqual([(got[n]["item"], got[n]["item_index"], got[n]["in_index"]) for n in ("CPC-7", "CPC-8")], [("TEA-100", 0, 0), ("TEA-100", 106.7, 1)])

    def test_a_partners_row_with_another_units_code_is_kept_out_by_the_pass(self):
        self.shop.put(cpc.CHECK, "CPC-9", store=fs.STORE, competitor="FreshMart", scanned="6001-NOS", their_price=125, worked_out=0,
                      checked_at="2026-12-14 09:00:00", source=cpc.ONLINE)
        self.svc.pass_all()
        row = self.shop.db[cpc.CHECK]["CPC-9"]
        self.assertEqual((row["worked_out"], row["in_index"], row["item_index"], row["item"]), (1, 0, 0, "TEA-100"))
        self.assertIn("another unit (Nos)", row["note"])


class CostCurrencyTest(unittest.TestCase):
    """The cost is kept in the company's currency: beside a till that sells in another one there is no margin."""

    def setUp(self):
        self.svc, self.shop, self.clock = service()
        self.shop.cost_currency = "USD"                     # the till's profile sells in KES
        self.t = opened(self.svc, self.clock)["t"]

    def test_a_till_in_another_currency_than_the_company_has_no_margin_and_says_why(self):
        for key in ("k-first-0001", "k-second-001"):            # the second knows it before the check is saved
            save(self.svc, self.t, key, item="MILK-1L", price="110")
            self.clock.move(minutes=1)
        for row in self.shop.checks():
            self.assertEqual((row["our_margin"], row["margin_at_theirs"], row["margin_known"], row["cost"], row["gap"], row["counted"]),
                             (None, None, 0, 0, -10, 1))
            self.assertEqual(row["note"], "No margin worked out: the store's tills sell in KES and the cost is kept in USD.")
        self.assertEqual([c[0] for c in self.shop.calls if c[1] == cpc.CHECK and c[0] in ("insert", "update")], ["insert", "update", "insert", "update"])
        #                                                        … the last one takes the first check out of the index

    def test_a_check_for_another_unit_there_shows_no_cost_either(self):
        save(self.svc, self.t, "k-first-0002", item="MILK-1L", price="110")
        self.clock.move(minutes=1)
        _, a = save(self.svc, self.t, "k-other-0002", scanned="6001-NOS", price="130")
        row = self.shop.db[cpc.CHECK][a["check"]["name"]]
        self.assertEqual((row["cost"], row["margin_known"], row["in_index"]), (0, 0, 0))
        self.assertIn("another unit (Nos)", row["note"])

    def test_a_partners_row_there_too(self):
        self.shop.put(cpc.CHECK, "CPC-9", store=fs.STORE, competitor="FreshMart", item="MILK-1L", their_price=110, worked_out=0,
                      checked_at="2026-12-14 09:00:00", source=cpc.ONLINE)
        self.svc.pass_all()
        row = self.shop.db[cpc.CHECK]["CPC-9"]
        self.assertEqual((row["our_margin"], row["margin_known"], row["cost"], row["in_index"]), (None, 0, 0, 1))
        self.assertIn("the cost is kept in USD", row["note"])

    def test_an_earlier_versions_margin_worked_out_again_there_is_left_out(self):
        self.shop.put(cpc.CHECK, "CPC-1", store=fs.STORE, competitor="FreshMart", item="MILK-1L", our_price=120, their_price=110, cost=95, currency="KES",
                      our_margin=30, margin_at_theirs=20, margin_known=0, worked_out=1, in_index=1, note="Seen on Sunday.", week="2026-12-14", checked_at="2026-12-14 09:00:00")
        self.svc.pass_all()
        row = self.shop.db[cpc.CHECK]["CPC-1"]
        self.assertEqual((row["our_margin"], row["margin_at_theirs"], row["margin_known"], row["cost"]), (0, 0, 0, 0))
        self.assertEqual(row["note"], "Seen on Sunday. No margin worked out: the store's tills sell in KES and the cost is kept in USD.")
        before = len(self.shop.calls)
        self.svc.pass_all()
        self.assertEqual([c for c in self.shop.calls[before:] if c[0] == "update"], [])

    def test_one_currency_or_a_site_not_updated_keeps_its_margins(self):
        for n, kept_in in enumerate(("KES", None)):
            self.svc, self.shop, self.clock = service()
            self.shop.cost_currency = kept_in
            self.t = opened(self.svc, self.clock)["t"]
            save(self.svc, self.t, f"k-same-000{n}", item="MILK-1L", price="110")
            self.assertEqual([(r["our_margin"], r["margin_known"], r["cost"]) for r in self.shop.checks()], [(20.83, 1, 95)])


class OpenTest(unittest.TestCase):
    def test_the_handheld_opens_at_the_store_chosen_there_with_the_competitors_still_checked(self):
        svc, shop, clock = service()
        a = opened(svc, clock)
        self.assertEqual((a["mode"], a["store"], a["stores"], a["user"]), ("handheld", fs.STORE, [fs.STORE], fs.CLERK))
        self.assertEqual(a["competitors"], ["FreshMart", "ValueStore"])           # the site's own Competitor list
        self.assertEqual(a["today"], "2026-12-14")

    def test_desk_lists_the_stores_an_enabled_till_profile_sells_from(self):
        svc, shop, clock = service()
        a = opened(svc, clock, mode="desk", store="ignored on a Desk page")
        self.assertNotIn("store", a)
        self.assertEqual(a["stores"], [fs.STORE, fs.STORE2])                      # Store 3's only till is disabled

    def test_a_context_signed_otherwise_or_run_out_opens_nothing(self):
        svc, shop, clock = service()
        self.assertEqual(call(svc, "open", {"ctx": fs.context("another secret", fs.CLERK, clock(), store=fs.STORE)})[1],
                         {"state": "unknown"})
        late = fs.context(fs.HANDHELD_SECRET, fs.CLERK, clock() - 2000, store=fs.STORE)
        self.assertEqual(call(svc, "open", {"ctx": late})[1], {"state": "late"})
        self.assertEqual(call(svc, "open", {"ctx": fs.context(fs.DESK_SECRET, None, clock())})[1], {"state": "no_user"})

    def test_the_session_lasts_a_shift_and_no_longer(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        clock.move(hours=11)
        self.assertEqual(call(svc, "find", {"t": t, "code": "5012345678900"})[1]["state"], "ok")
        clock.move(hours=2)
        self.assertEqual(call(svc, "find", {"t": t, "code": "5012345678900"})[1]["state"], "late")

    def test_a_session_whose_body_was_edited_is_refused(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        body, sig = t.split(".")
        claims = json.loads(app._unb64(body))
        claims["u"] = fs.CLERK2                                   # someone else's name on the same signature
        forged = app._b64(json.dumps(claims, separators=(",", ":")).encode()) + "." + sig
        self.assertEqual(call(svc, "find", {"t": forged, "code": "6001"})[1]["state"], "late")

    def test_a_handheld_session_keeps_its_store_whatever_the_page_sends(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        code, a = save(svc, t, "k-store-0001", store=fs.STORE2, item="MILK-1L", price="110")
        self.assertEqual(a["state"], "saved")
        self.assertEqual(shop.checks()[0]["store"], fs.STORE)

    def test_a_desk_page_may_name_only_a_store_with_a_till(self):
        svc, shop, clock = service()
        t = opened(svc, clock, mode="desk")["t"]
        self.assertEqual(call(svc, "find", {"t": t, "store": fs.STORE3, "code": "6001"})[1]["why"], app.NO_STORE)
        self.assertEqual(call(svc, "find", {"t": t, "code": "6001"})[1]["why"], app.NO_STORE)


class FindTest(unittest.TestCase):
    def test_a_scan_finds_the_item_and_the_tills_own_price_for_the_unit_a_tap_rings(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        a = call(svc, "find", {"t": t, "code": "6001"})[1]
        self.assertEqual(a["item"], {"item": "TEA-100", "item_name": "Tea 100 bags", "unit": "Pack", "our_price": 480.0,
                                     "currency": "KES", "note": ""})
        prices = [c for c in shop.calls if c[:2] == ("method", "item_prices")]
        self.assertEqual(json.loads(prices[0][2]), {"pos_profile": "Till 1", "items": ["TEA-100"]})   # never a rate

    def test_an_item_code_picked_from_a_search_is_found_too(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        self.assertEqual(call(svc, "find", {"t": t, "code": "BREAD"})[1]["item"]["our_price"], 60.0)

    def test_a_code_of_another_unit_says_which_unit_to_price(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        a = call(svc, "find", {"t": t, "code": "6001-NOS"})[1]["item"]
        self.assertEqual((a["unit"], a["scanned_unit"]), ("Pack", "Nos"))
        self.assertNotIn("scanned_unit", call(svc, "find", {"t": t, "code": "6001"})[1]["item"])

    def test_a_code_with_no_item_says_so_and_keeps_the_code(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        a = call(svc, "find", {"t": t, "code": "999"})[1]
        self.assertEqual((a["state"], a["scanned"], a["why"]), ("not_found", "999", app.NOT_FOUND))

    def test_a_name_finds_the_items_sold(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        a = call(svc, "find", {"t": t, "text": "milk"})[1]
        self.assertEqual(a["items"], [{"item": "MILK-1L", "item_name": "Milk 1 l"}])

    def test_an_item_with_no_price_on_the_list_is_never_shown_as_free(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        a = call(svc, "find", {"t": t, "code": "6002"})[1]["item"]
        self.assertEqual((a["our_price"], a["note"]), (0.0, cpc.NO_PRICE))

    def test_a_lost_read_tells_the_page_to_send_again(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        shop.fail[("method", "scan_barcode")] = "lose"
        self.assertEqual(call(svc, "find", {"t": t, "code": "6001"}), (503, {"state": "unavailable", "why": app.UNREACHABLE}))
        shop.fail[("method", "scan_barcode")] = "refuse"
        self.assertEqual(call(svc, "find", {"t": t, "code": "6001"})[1], {"state": "not_set_up", "why": app.REFUSED})


class SaveTest(unittest.TestCase):
    def test_a_check_keeps_both_prices_the_gap_and_both_margins_under_the_checkers_name(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        code, a = save(svc, t, "k-0000000001", item="MILK-1L", price="110.00", at="2026-12-14T09:58:00")
        self.assertEqual((code, a["state"]), (200, "saved"))
        (c,) = shop.checks()
        want = {"store": fs.STORE, "competitor": "FreshMart", "item": "MILK-1L", "item_name": "Milk 1 l", "unit": "Nos",
                "their_price": 110.0, "our_price": 120.0, "gap": -10.0, "item_index": 109.1, "cost": 95.0,
                "our_margin": 20.83, "margin_at_theirs": 13.64, "price_list": "Standard Selling", "currency": "KES",
                "checked_by": fs.CLERK, "checked_at": "2026-12-14 09:58:00", "week": "2026-12-14", "in_index": 1,
                "worked_out": 1, "counted": 1, "dearer_here": 1, "cheaper_here": 0, "source": "In store", "note": ""}
        self.assertEqual({k: c.get(k) for k in want}, want)
        self.assertEqual(a["check"]["gap"], -10.0)

    def test_a_pack_is_costed_in_its_own_unit(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000002", scanned="6001", price="500")
        (c,) = shop.checks()
        self.assertEqual((c["unit"], c["our_price"], c["cost"], c["our_margin"]), ("Pack", 480.0, 400.0, 16.67))

    def test_a_check_sent_twice_is_kept_once(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        first = save(svc, t, "k-0000000003", item="MILK-1L", price="110")[1]
        again = save(svc, t, "k-0000000003", item="MILK-1L", price="110")[1]
        self.assertEqual(len(shop.checks()), 1)
        self.assertEqual((again["state"], again["check"]["name"]), ("saved", first["check"]["name"]))

    def test_a_resend_after_a_lost_answer_still_keeps_only_the_newest_in_the_index(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000020", item="MILK-1L", price="110", at="2026-12-14T09:00:00")
        # the first save of the next check was written, but its answer (and its settling) was lost
        shop.put(cpc.CHECK, "CPC-0000050", client_key="k-0000000021", item="MILK-1L", store=fs.STORE, competitor="FreshMart",
                 week="2026-12-14", checked_at="2026-12-14 09:30:00", in_index=1, their_price=112)
        a = save(svc, t, "k-0000000021", item="MILK-1L", price="112", at="2026-12-14T09:30:00")[1]
        self.assertEqual((a["check"]["name"], a["check"]["in_index"]), ("CPC-0000050", 1))
        self.assertEqual([(c["name"], c["in_index"]) for c in shop.checks()], [("CPC-0000001", 0), ("CPC-0000050", 1)])

    def test_the_page_sends_utc_and_the_check_counts_on_the_sites_clock(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000022", item="MILK-1L", price="110", at="2026-12-14T06:58:00Z")    # 09:58 in Nairobi
        self.assertEqual(shop.checks()[0]["checked_at"], "2026-12-14 09:58:00")

    def test_the_same_key_at_the_same_moment_is_kept_once(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        shop.hooks[("insert", cpc.CHECK)] = lambda: shop.put(cpc.CHECK, "CPC-0000099", client_key="k-0000000004",
                                                             item="MILK-1L", their_price=110)
        a = save(svc, t, "k-0000000004", item="MILK-1L", price="110")[1]
        self.assertEqual((a["state"], a["check"]["name"], len(shop.checks())), ("saved", "CPC-0000099", 1))

    def test_only_the_weeks_newest_check_of_an_item_counts(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000005", item="MILK-1L", price="110", at="2026-12-14T09:00:00")
        save(svc, t, "k-0000000006", item="MILK-1L", price="115", at="2026-12-14T09:30:00")
        save(svc, t, "k-0000000007", item="MILK-1L", price="100", at="2026-12-14T09:10:00")   # sent late, made earlier
        self.assertEqual([(c["their_price"], c["in_index"]) for c in shop.checks()], [(110, 0), (115, 1), (100, 0)])
        save(svc, t, "k-0000000008", item="MILK-1L", price="112", competitor="ValueStore")    # another competitor
        self.assertEqual(shop.checks()[-1]["in_index"], 1)

    def test_a_check_made_offline_keeps_its_own_day_and_says_whose_price(self):
        svc, shop, clock = service()
        clock.move(days=1)                                   # Tuesday
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000009", item="MILK-1L", price="110", at="2026-12-13T18:00:00")     # Sunday: last week
        (c,) = shop.checks()
        self.assertEqual((c["week"], c["checked_at"], c["note"]), ("2026-12-07", "2026-12-13 18:00:00", cpc.LATE_PRICE))

    def test_a_stamp_from_the_future_or_long_ago_takes_the_sites_clock(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000010", item="MILK-1L", price="110", at="2027-01-30T08:00:00")
        save(svc, t, "k-0000000011", item="BREAD", price="55", at="2026-11-01T08:00:00")
        self.assertEqual({c["checked_at"] for c in shop.checks()}, {"2026-12-14 10:00:00"})

    def test_not_stocked_there_needs_no_price_and_counts_beside_the_index(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        self.assertEqual(save(svc, t, "k-0000000012", item="MILK-1L", not_stocked=1)[1]["state"], "saved")
        (c,) = shop.checks()
        self.assertEqual((c["their_price"], c["not_stocked"], c["counted"], c["gap"], c["no_price"]), (0.0, 1, 0, 0, 0))

    def test_a_code_with_no_item_is_kept_with_the_code_and_out_of_the_index(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000013", scanned="777", price="10")
        (c,) = shop.checks()
        self.assertEqual((c.get("item"), c["scanned"], c["in_index"], c["note"], c["no_price"]),
                         (None, "777", 0, app.NOT_FOUND_KEPT, 0))

    def test_a_store_with_no_price_counts_as_no_price_of_ours_never_free(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000014", item="SALT-1K", price="30")
        (c,) = shop.checks()
        self.assertEqual((c["our_price"], c["gap"], c["item_index"], c["counted"], c["no_price"], c["note"]),
                         (0.0, 0, 0, 0, 1, cpc.NO_PRICE))

    def test_a_price_that_is_not_one_or_a_missing_competitor_is_refused_in_words(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        self.assertEqual(save(svc, t, "k-0000000015", item="MILK-1L", price="abc")[1]["why"],
                         "Type their price, for example 19.99.")
        self.assertEqual(save(svc, t, "k-0000000016", item="MILK-1L", price="1", competitor="Nobody")[1]["why"],
                         app.GONE_COMPETITOR)
        self.assertEqual(save(svc, t, "bad", item="MILK-1L", price="1")[1]["state"], "refused")
        self.assertEqual(shop.checks(), [])

    def test_nothing_writes_a_price(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        save(svc, t, "k-0000000017", item="MILK-1L", price="110")
        svc.pass_all()
        written = {c[1] for c in shop.calls if c[0] in ("insert", "update")}
        self.assertEqual(written, {cpc.CHECK, cpc.INDEX})


class MarginTest(unittest.TestCase):
    """The margins are without the tax in the price, as the till charges it; where that is not known, there is none."""

    def check(self, price="23", item="TEA", store=fs.STORE, setup=None, **more):
        svc, shop, clock = service()
        shop.head("VAT 15 - QC", ("VAT", 15, 1))
        for till in ("Till 1", "Till 1b"):
            shop.db["POS Profile"][till]["taxes_and_charges"] = "VAT 15 - QC"
        shop.item("TEA", "Tea", "Nos", price=26.9, cost=17.93)
        shop.prices[("Store 2 Prices", "TEA")] = 26.9
        shop.put("Bin", "b2", item_code="TEA", warehouse=fs.STORE2, valuation_rate=17.93)
        shop.item_tax("Zero", VAT=0)
        shop.item_tax("Five", VAT=5)
        if setup:
            setup(shop)
        t = opened(svc, clock, store=store)["t"]
        self.assertEqual(save(svc, t, "k-m000000001", item=item, price=price, **more)[1]["state"], "saved")
        self.svc, self.shop, self.clock = svc, shop, clock
        return shop.checks()[0]

    def both(self, c):
        return c["our_margin"], c["margin_at_theirs"], c["margin_known"]

    def none(self, c, why):
        self.assertEqual((self.both(c), c["note"]), ((None, None, 0), f"No margin worked out: {why}."))
        self.assertEqual((c["gap"], c["counted"], c["cost"]), (-3.9, 1, 17.93))          # the gap and the index stay

    def test_a_tax_in_the_price_is_taken_out_of_both(self):
        c = self.check()                               # 26.90 is 23.39 without 15%: the listed version said 33.35%
        self.assertEqual(self.both(c), (23.35, 10.35, 1))
        self.assertEqual(c["note"], "The margins are without the 15% tax in the price.")

    def test_the_items_own_tax_then_its_groups_then_the_stores_warehouse(self):
        def zero(shop): shop.db["Item"]["TEA"]["taxes"] = [{"item_tax_template": "Zero"}]  # noqa: E704
        def group(shop): shop.db["Item Group"]["All Item Groups"]["taxes"] = [{"item_tax_template": "Five"}]  # noqa: E704
        def house(shop): shop.db["Warehouse"][fs.STORE]["custom_item_tax_template"] = "Zero"  # noqa: E704
        self.assertEqual(self.both(self.check(setup=zero)), (33.35, 22.04, 1))
        self.assertEqual(self.shop.checks()[0]["note"], "")
        self.assertEqual(self.both(self.check(setup=group)), (30.01, 18.15, 1))
        self.assertEqual(self.both(self.check(setup=house)), (33.35, 22.04, 1))
        self.assertEqual(self.both(self.check(setup=lambda s: (group(s), house(s))))[0], 30.01)
        self.assertEqual(self.both(self.check(setup=lambda s: (zero(s), group(s))))[0], 33.35)

    def test_each_store_by_its_own_template_and_a_tax_added_on_top_is_not_in_the_price(self):
        self.assertEqual(self.both(self.check(store=fs.STORE2)), (33.35, 22.04, 1))      # Store 2 adds its tax

    def test_the_row_iVendNext_picks(self):
        rows = lambda *r: (lambda shop: shop.db["Item"]["TEA"].update(taxes=list(r)))    # noqa: E731
        five, zero = {"item_tax_template": "Five"}, {"item_tax_template": "Zero"}
        for want, r in ((30.01, (zero, dict(five, valid_from="2026-12-01"))), (33.35, (zero, dict(five, valid_from="2026-12-15"))),
                        (30.01, (zero, dict(five, custom_warehouse=fs.STORE))), (33.35, (zero, dict(five, custom_warehouse=fs.STORE2)))):
            self.assertEqual(self.check(setup=rows(*r))["our_margin"], want, r)
        off = lambda shop: (rows(zero)(shop), shop.db["Item Tax Template"]["Zero"].update(disabled=1))    # noqa: E731
        self.assertEqual(self.check(setup=off)["our_margin"], 23.35)
        other = lambda shop: (rows(zero)(shop), shop.db["Item Tax Template"]["Zero"].update(company="Another"))   # noqa: E731
        self.assertEqual(self.check(setup=other)["our_margin"], 23.35)

    def test_a_tax_not_known_for_sure_gives_no_margin_and_says_why(self):
        rows = lambda *r: (lambda shop: shop.db["Item"]["TEA"].update(taxes=list(r)))    # noqa: E731
        five = {"item_tax_template": "Five"}
        self.none(self.check(setup=rows(dict(five, tax_category="Exempt"))), "the item's tax goes by the tax category of the sale")
        self.none(self.check(setup=rows(dict(five, minimum_net_rate=0, maximum_net_rate=26))), "the item's tax goes by its price")
        def till(**v): return lambda shop: [shop.db["POS Profile"][n].update(v) for n in ("Till 1", "Till 1b")]  # noqa: E704
        mode = lambda s: (rows({"item_tax_template": "Zero", "tax_category": "Take away"})(s), till(    # noqa: E731
            tax_category="Eat in", custom_mpos_service_modes=[{"tax_category": "Take away"}])(s))
        self.none(self.check(setup=mode), "the item's tax goes by the tax category of the sale")
        self.none(self.check(setup=till(taxes_and_charges=None)), "the store's till profile names no tax template")
        self.none(self.check(setup=lambda s: s.db["POS Profile"]["Till 1b"].update(taxes_and_charges="Added on top - QC")),
                  "the store's tills are taxed differently")
        self.none(self.check(setup=lambda s: s.head("VAT 15 - QC", ("VAT", 15, 1), charge_type="On Previous Row Total")),
                  "a tax in the price is worked out on another tax")
        self.none(self.check(setup=lambda s: (s.item_tax("Levy", Levy=5), rows({"item_tax_template": "Levy"})(s))),
                  "the item's tax is not among the store's own taxes")

    def test_a_till_with_no_template_where_no_template_puts_tax_in_the_price(self):
        def bare(s):                                    # a US chain: a Tax Rule brings a template, each adds its tax on top
            s.db["Sales Taxes and Charges Template"].pop("VAT 15 - QC")
            for n in ("Till 1", "Till 1b"):
                s.db["POS Profile"][n]["taxes_and_charges"] = None
        self.assertEqual((self.both(self.check(setup=bare)), self.shop.checks()[0]["note"]), ((33.35, 22.04, 1), ""))
        self.none(self.check(setup=lambda s: (bare(s), s.db["Item"]["TEA"].update(taxes=[{"item_tax_template": "Five"}]))),
                  "the item's tax is not among the store's own taxes")

    def test_a_tax_that_does_not_apply_a_price_band_and_a_disabled_default(self):
        rows = lambda *r: (lambda shop: shop.db["Item"]["TEA"].update(taxes=list(r)))    # noqa: E731
        self.assertEqual(self.check(setup=lambda s: (s.item_tax("NA", VAT=None), rows({"item_tax_template": "NA"})(s)))["our_margin"], 33.35)
        band = rows({"item_tax_template": "Zero"}, {"item_tax_template": "Five", "maximum_net_rate": 100})     # the band's row first
        self.assertEqual(self.check(setup=band)["our_margin"], 30.01)
        off = lambda s: (s.db["Item Tax Template"]["Zero"].update(disabled=1), s.db["Warehouse"][fs.STORE].update(custom_item_tax_template="Zero"))    # noqa: E731
        self.assertEqual(self.check(setup=off)["our_margin"], 33.35)       # the till asks nothing of a warehouse's default

    def test_not_stocked_there_and_no_price_of_ours(self):
        c = self.check(price="", not_stocked=1)
        self.assertEqual((c["our_margin"], c["margin_at_theirs"], c["margin_known"]), (23.35, None, 1))
        c = self.check(setup=lambda s: s.prices.pop(("Standard Selling", "TEA")))
        self.assertEqual((c["our_margin"], c["margin_at_theirs"], c["margin_known"]), (None, 10.35, 1))

    def test_a_cache_that_fills_and_clears_never_takes_the_tills_away(self):
        most, app.CACHE_MAX = app.CACHE_MAX, 1
        try:
            self.assertEqual(self.both(self.check()), (23.35, 10.35, 1))
        finally:
            app.CACHE_MAX = most

    def test_a_category_that_changes_nothing_and_the_profiles_own_category_still_give_a_margin(self):
        same = lambda s: (s.item_tax("Fifteen", VAT=15), s.db["Item"]["TEA"].update(    # noqa: E731
            taxes=[{"item_tax_template": "Fifteen", "tax_category": "Out of state"}]))
        self.assertEqual(self.check(setup=same)["our_margin"], 23.35)
        own = lambda s: ([s.db["POS Profile"][n].update(tax_category="Zone") for n in ("Till 1", "Till 1b")],    # noqa: E731
                         s.db["Item"]["TEA"].update(taxes=[{"item_tax_template": "Zero", "tax_category": "Zone"}, {"item_tax_template": "Five"}]))
        self.assertEqual(self.check(setup=own)["our_margin"], 33.35)

    def test_a_site_that_refuses_a_tax_field_gets_no_margin(self):
        svc_rows = fs.Shop.rows
        def rows(shop, doctype, *a, **k):
            if doctype == "Item Tax Template":
                raise app.TenantError("GET Item Tax Template -> HTTP 417", 417, "DataError")
            return svc_rows(shop, doctype, *a, **k)
        fs.Shop.rows = rows
        try:
            self.none(self.check(setup=lambda s: s.db["Item"]["TEA"].update(taxes=[{"item_tax_template": "Five"}])), app.NO_TAX_READ)
        finally:
            fs.Shop.rows = svc_rows

    def test_a_site_not_updated_yet_gets_no_margin_and_everything_else(self):
        for dt in app.TAX_READS:
            self.none(self.check(setup=lambda s: s.refused.add(dt)
                                 or s.db["Item"]["TEA"].update(taxes=[{"item_tax_template": "Five"}])), app.NO_TAX_READ)

    def test_only_the_fields_used_are_asked_for(self):
        self.check(setup=lambda s: s.db["Warehouse"][fs.STORE].update(phone_no="020 555", address_line_1="1 High St"))
        self.assertEqual(self.shop.asked["Warehouse"], {"name", "custom_item_tax_template"})      # never its address or phone
        self.assertEqual(self.shop.asked["Item"], {"name", "item_name", "stock_uom", "sales_uom", "has_serial_no", "custom_is_weighted_item", "item_group", "valuation_rate", "uoms.idx", "uoms.uom", "uoms.conversion_factor", "taxes.idx",
                                                   *(f"taxes.{c}" for c in app.OWN_TAX)})
        self.assertFalse([c for c in self.shop.calls if c[0] == "doc" and c[1] != "System Settings"])

    def test_tax_rows_left_out_without_a_word_are_not_read_as_no_tax(self):
        self.none(self.check(setup=lambda s: s.silent.add("Item Group")), app.NO_TAX_READ)

    def test_no_cost_no_margin_and_no_words_on_tax(self):
        c = self.check(setup=lambda s: s.db["Bin"].pop(f"bin-TEA-{fs.STORE}"))
        self.assertEqual((self.both(c), c["note"]), ((None, None, 0), ""))

    def test_a_lost_tax_read_keeps_the_check_on_the_device(self):
        self.check()
        t = opened(self.svc, self.clock)["t"]
        self.clock.move(seconds=app.KEEP_S + 1)
        self.shop.fail[("rows", "Warehouse")] = "lose"
        self.assertEqual(save(self.svc, t, "k-m000000002", item="TEA", price="23")[0], 503)
        self.assertEqual(len(self.shop.checks()), 1)

    def test_the_pass_works_an_earlier_versions_margins_out_again_once(self):
        c = self.check()
        c.update(our_margin=33.35, margin_at_theirs=22.04, margin_known=0, note="")      # as 0.1.0 left it
        kept = {k: c[k] for k in ("our_price", "their_price", "gap", "item_index", "in_index", "their_counted")}
        self.shop.lacks.add("margin_known")                                              # the site before its update
        self.assertEqual(self.svc.pass_all()[fs.SITE]["margins_again"], 0)
        self.shop.lacks.clear()
        self.assertEqual(self.svc.pass_all()[fs.SITE]["margins_again"], 1)
        self.assertEqual(self.both(self.shop.checks()[0]), (23.35, 10.35, 1))
        self.assertEqual({k: self.shop.checks()[0][k] for k in kept}, kept)
        self.assertEqual(self.shop.checks()[0]["note"], "The margins are without the 15% tax in the price.")
        self.assertEqual(self.svc.pass_all()[fs.SITE]["margins_again"], 0)

    def test_an_earlier_check_takes_the_tax_of_its_day_and_keeps_its_note(self):
        c = self.check()
        c.update(our_margin=33.35, margin_at_theirs=22.04, margin_known=0, note=cpc.LATE_PRICE)
        self.shop.db["Item"]["TEA"]["taxes"] = [{"item_tax_template": "Five", "valid_from": "2026-12-15"}]     # from tomorrow
        self.clock.move(days=2)
        self.svc.pass_all()
        self.assertEqual((c["our_margin"], c["note"]), (23.35, cpc.LATE_PRICE + " The margins are without the 15% tax in the price."))

    def test_a_check_saved_before_the_update_gets_its_margin_after_it(self):
        self.none(self.check(setup=lambda s: s.refused.add("Warehouse")), app.NO_TAX_READ)
        before = len(self.shop.calls)
        self.assertEqual(self.svc.pass_all()[fs.SITE]["margins_again"], 0)                 # still refused: nothing written
        self.assertFalse([c for c in self.shop.calls[before:] if c[:2] == ("update", cpc.CHECK)])
        self.shop.refused.clear()
        self.svc.pass_all()
        c = self.shop.checks()[0]
        self.assertEqual((self.both(c), c["note"]), ((23.35, 10.35, 1), "The margins are without the 15% tax in the price."))

    def test_a_long_feed_leaves_time_for_the_other_retailers(self):
        self.check()
        for n in range(2, 402):
            self.shop.put(cpc.CHECK, f"CPC-{n:07d}", store=fs.STORE, competitor="ValueStore", item="BREAD", their_price=50,
                          source="Online", checked_at="2026-12-14 07:00:00", worked_out=0, their_promotion=0, not_stocked=0)
        self.shop.hooks[("update", cpc.CHECK)] = lambda: self.clock.move(seconds=800)
        self.assertEqual(self.svc.pass_all(900)[fs.SITE]["worked_out"], app.WORK_MAX)       # one round, then the index

    def test_an_earlier_check_changed_meanwhile_waits_for_the_next_pass(self):
        c = self.check()
        c.update(our_margin=33.35, margin_known=0)
        self.shop.hooks[("update", cpc.CHECK)] = lambda: c.update(modified=self.shop.stamp())
        self.svc.pass_all()
        self.assertEqual(c["our_margin"], 33.35)
        self.svc.pass_all()
        self.assertEqual(c["our_margin"], 23.35)


class PassTest(unittest.TestCase):
    def week(self):
        svc, shop, clock = service()
        t = opened(svc, clock)["t"]
        t2 = opened(svc, clock, store=fs.STORE2)["t"]
        save(svc, t, "k-p000000001", item="MILK-1L", price="110")       # ours 120: dearer
        save(svc, t, "k-p000000002", item="BREAD", price="66")          # ours 60: cheaper
        save(svc, t, "k-p000000003", item="TEA-100", price="400", promotion=1)
        save(svc, t, "k-p000000004", item="SALT-1K", price="25")        # no price of ours
        save(svc, t2, "k-p000000005", item="MILK-1L", price="125")      # ours 125 at store 2: the same
        return svc, shop, clock

    def test_the_week_index_by_store_and_for_the_whole_chain(self):
        svc, shop, clock = self.week()
        out = svc.pass_all()
        s1 = shop.index(cpc.index_key("2026-12-14", "FreshMart", fs.STORE))
        self.assertEqual({k: s1[k] for k in cpc.FIGURES},
                         {"items_compared": 2, "our_total": 180.0, "their_total": 176.0, "price_index": 102.3,
                          "dearer_here": 1, "cheaper_here": 1, "same_price": 0, "promotions": 1, "not_stocked": 0,
                          "no_price": 1})
        chain = shop.index(cpc.index_key("2026-12-14", "FreshMart", "", "KES"))
        self.assertEqual((chain["store"], chain["whole_chain"], chain["items_compared"], chain["our_total"],
                          chain["their_total"], chain["price_index"], chain["same_price"]),
                         (None, 1, 3, 305.0, 301.0, 101.3, 1))
        self.assertEqual(out[fs.SITE]["index_rows"], 3)

    def test_a_second_pass_writes_nothing_and_a_new_check_rewrites_only_its_rows(self):
        svc, shop, clock = self.week()
        svc.pass_all()
        clock.move(hours=1)
        self.assertEqual(svc.pass_all()[fs.SITE]["index_rows"], 0)
        t = opened(svc, clock)["t"]
        save(svc, t, "k-p000000006", item="MILK-1L", price="118")       # the newest milk now
        self.assertEqual(svc.pass_all()[fs.SITE]["index_rows"], 2)      # store 1's row and the chain's
        s1 = shop.index(cpc.index_key("2026-12-14", "FreshMart", fs.STORE))
        self.assertEqual((s1["their_total"], s1["price_index"]), (184.0, 97.8))

    def test_a_week_with_no_check_changed_for_a_day_is_left_alone(self):
        svc, shop, clock = self.week()
        svc.pass_all()
        clock.move(hours=27)
        calls = len(shop.calls)
        self.assertEqual(svc.pass_all()[fs.SITE]["weeks"], 0)
        self.assertFalse([c for c in shop.calls[calls:] if c[:2] == ("rows", cpc.INDEX)])

    def test_a_partners_online_price_is_worked_out_by_the_pass(self):
        svc, shop, clock = service()
        shop.put(cpc.CHECK, "CPC-0000001", store=fs.STORE, competitor="ValueStore", item="MILK-1L", their_price=99,
                 source="Online", checked_at="2026-12-14 07:00:00", worked_out=0, their_promotion=0, not_stocked=0)
        out = svc.pass_all()
        (c,) = shop.checks()
        self.assertEqual((c["our_price"], c["gap"], c["in_index"], c["week"], c["worked_out"], c.get("checked_by")),
                         (120.0, -21.0, 1, "2026-12-14", 1, None))
        self.assertEqual(out[fs.SITE]["worked_out"], 1)
        self.assertIsNotNone(shop.index(cpc.index_key("2026-12-14", "ValueStore", fs.STORE)))

    def test_a_partners_whole_catalogue_is_worked_out_in_one_pass(self):
        svc, shop, clock = service()
        for n in range(1, 251):
            shop.put(cpc.CHECK, f"CPC-{n:07d}", store=fs.STORE, competitor="ValueStore", item="BREAD", their_price=50 + n,
                     source="Online", checked_at="2026-12-14 07:00:00", worked_out=0, their_promotion=0, not_stocked=0)
        self.assertEqual(svc.pass_all()[fs.SITE]["worked_out"], 250)
        self.assertEqual(sum(c["in_index"] for c in shop.checks()), 1)

    def test_a_row_whose_checks_are_gone_is_set_to_nothing(self):
        svc, shop, clock = self.week()
        svc.pass_all()
        for c in shop.checks():
            if c["store"] == fs.STORE2:
                c["in_index"], c["modified"] = 0, shop.stamp()
        svc.pass_all()
        s2 = shop.index(cpc.index_key("2026-12-14", "FreshMart", fs.STORE2))
        self.assertEqual((s2["items_compared"], s2["price_index"]), (0, 0))

    def test_a_lost_read_leaves_that_retailer_for_the_next_pass(self):
        svc, shop, clock = self.week()
        shop.fail[("rows", cpc.CHECK)] = "lose"
        self.assertIn("error", svc.pass_all()[fs.SITE])
        self.assertEqual(svc.pass_all()[fs.SITE]["index_rows"], 3)


class PageServedTest(unittest.TestCase):
    def test_both_placements_serve_the_page_with_its_own_policy(self):
        svc, shop, clock = service()
        for p in ("/cpc/hh/", "/cpc/desk/", "/cpc/hh/page.js"):
            code, body, hdrs = svc.handle("GET", p, {}, b"")
            self.assertEqual(code, 200)
            self.assertIn("frame-ancestors https:", hdrs["Content-Security-Policy"])
        self.assertEqual(svc.handle("GET", "/cpc/hh/app.py", {}, b"")[0], 404)
        self.assertEqual(svc.handle("GET", "/health", {}, b"")[0], 200)


if __name__ == "__main__":
    unittest.main()

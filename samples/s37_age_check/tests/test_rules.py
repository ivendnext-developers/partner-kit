"""S37's rules, pure: each item's age (its own, else the nearest group with one), the date of birth shown at the scan, the
check recorded on the sale and the refusal at Pay, the remembered asks, the shop's settings and the shapes.

    python3 -m unittest discover -s samples/s37_age_check/tests -p 'test_*.py'
"""

import datetime
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
import agecheck  # noqa: E402

NOW = datetime.datetime(2026, 10, 22, 12, 0, tzinfo=datetime.timezone.utc).timestamp()
TODAY = datetime.date(2026, 10, 22)
GROUPS = [   # the tree: All > Drinks > Alcohol > Spirits; Alcohol > Beer (its own 16); All > Tobacco > Vapes (21); All > Food
    {"name": "All Item Groups", "lft": 1, "rgt": 18, "pp_age_min_age": 0},
    {"name": "Drinks", "lft": 2, "rgt": 9, "pp_age_min_age": None},
    {"name": "Alcohol", "lft": 3, "rgt": 8, "pp_age_min_age": 18},
    {"name": "Spirits", "lft": 4, "rgt": 5, "pp_age_min_age": 0},
    {"name": "Beer", "lft": 6, "rgt": 7, "pp_age_min_age": 16},
    {"name": "Tobacco", "lft": 10, "rgt": 13, "pp_age_min_age": 18},
    {"name": "Vapes", "lft": 11, "rgt": 12, "pp_age_min_age": 21},
    {"name": "Food", "lft": 14, "rgt": 17, "pp_age_min_age": 0},
]
ITEMS = [{"name": "WHISKY", "pp_age_min_age": 0}, {"name": "KNIFE", "pp_age_min_age": 18},
         {"name": "BREAD", "pp_age_min_age": None}, {"name": "VAPE", "pp_age_min_age": 0}, {"name": "LAGER", "pp_age_min_age": 0},
         {"name": "COLA", "pp_age_min_age": 0},
         {"name": "POD", "pp_age_min_age": 21, "variant_of": None},             # a template in a group of no age
         {"name": "POD-MINT", "pp_age_min_age": 0, "variant_of": "POD"},        # its variant: the field was not copied
         {"name": "POD-MILD", "pp_age_min_age": 18, "variant_of": "POD"}]       # a variant with its own age
SETTINGS = {"hours_from_utc": 4, "look_under": 25}
G, I = agecheck.groups_of(GROUPS, "PP AGE"), agecheck.items_of(ITEMS, "PP AGE")


def line(code, group, qty=1, n=1, name=None):
    return {"line_no": n, "item_code": code, "item_name": name or code, "item_group": group, "qty_milli": int(qty * 1000), "uom": "Nos",
            "rate_minor": 100, "amount_minor": 100, "discount_minor": 0, "line_attributes": []}


def context(lines=None, checked=None, stage="sale", prefix="PP AGE"):
    lines = [line("WHISKY", "Spirits")] if lines is None else lines
    attrs = [{"name": f"{prefix} ID Checked", "value": checked}] if checked is not None else []
    return {"v": 1, "point": "check", "stage": stage, "currency_exponent": 2, "sale_ref": "sale-1", "store": "Stores - DXB",
            "pos_profile": "Main", "company": "Shop LLC", "currency": "AED", "lang": "en", "operator": "cashier@shop.example",
            "customer": "Walk In", "customer_group": "Individual", "price_list": "Standard Selling", "coupon_codes": [],
            "sale_attributes": attrs, "lines": lines,
            "totals": {"net_minor": 100, "tax_minor": 0, "discount_minor": 0, "grand_minor": 100},
            "offered_tenders": ["Cash"], "pos_opening": "POS-OPE-1", "pos_terminal": "T1"}


def lacks(reason: str, *facts) -> list:
    """The facts a refusal must name, never its sentence (``on_check``'s words are the partner's to change): each text
    (the item's name or code) in it, and each number (the line, an age) standing on its own."""
    return [f for f in facts if not (re.search(rf"(?<!\d){f}(?!\d)", reason) if isinstance(f, int) else f in reason)]


def scan(code="WHISKY", group="Spirits", sale_ref="sale-1"):
    return {"v": 1, "point": "capture", "event": "scan", "sale_ref": sale_ref, "store": "Stores - DXB", "pos_profile": "Main",
            "operator": "cashier@shop.example", "customer": None, "lang": "en",
            "line": {"item_code": code, "item_group": group, "qty_milli": 1000, "uom": "Nos", "batch_no": "", "serial_no": "",
                     "scanned_code": "5000000000001"}}


def ages(ctx):
    return [agecheck.age_of(x["item_code"], x["item_group"], I, G) for x in ctx["lines"]]


class Ages(unittest.TestCase):
    def test_a_groups_age_covers_the_groups_below_it(self):
        self.assertEqual(agecheck.age_of("WHISKY", "Spirits", I, G), 18)

    def test_the_nearest_group_with_an_age_wins(self):
        self.assertEqual(agecheck.age_of("LAGER", "Beer", I, G), 16)      # Beer 16 inside Alcohol 18
        self.assertEqual(agecheck.age_of("VAPE", "Vapes", I, G), 21)      # Vapes 21 inside Tobacco 18

    def test_an_items_own_age_wins_over_its_group(self):
        self.assertEqual(agecheck.age_of("KNIFE", "Food", I, G), 18)

    def test_a_variant_with_no_age_of_its_own_takes_its_templates(self):
        self.assertEqual(agecheck.age_of("POD-MINT", "Food", I, G), 21)
        self.assertEqual(agecheck.age_of("POD-MILD", "Food", I, G), 18)
        self.assertEqual(I["POD-MINT"], (0, "POD"))

    def test_no_age_anywhere_is_zero(self):
        self.assertEqual(agecheck.age_of("BREAD", "Food", I, G), 0)
        self.assertEqual(agecheck.age_of("COLA", "Unknown group", I, G), 0)

    def test_an_age_that_is_not_a_whole_age_is_no_age(self):
        got = agecheck.groups_of([{"name": "X", "lft": 1, "rgt": 2, "pp_age_min_age": v} for v in (0,)], "PP AGE")
        self.assertEqual(got["X"][2], 0)
        for v in (-1, 0.5, 121, "18", True, None):
            self.assertEqual(agecheck._age(v), 0, v)
        self.assertEqual(agecheck._age(18.0), 18)

    def test_groups_that_are_not_records_are_refused(self):
        for bad in (None, {"data": []}, [{"name": "X", "lft": "1", "rgt": 2}]):
            with self.assertRaises(ValueError):
                agecheck.groups_of(bad, "PP AGE")
        with self.assertRaises(ValueError):
            agecheck.items_of([{"item": "X"}], "PP AGE")

    def test_the_prefix_names_the_field(self):
        got = agecheck.groups_of([{"name": "X", "lft": 1, "rgt": 2, "ivendnext_age_min_age": 21, "pp_age_min_age": 18}],
                                 "IVENDNEXT AGE")
        self.assertEqual(got["X"][2], 21)


class Scan(unittest.TestCase):
    def test_a_restricted_item_shows_the_date_and_records_the_check(self):
        s = agecheck.settings_of(SETTINGS)
        out = agecheck.on_scan(scan(), 18, s, TODAY, "PP AGE")
        self.assertEqual(out["verdict"], "notice")
        self.assertEqual(out["sale_attributes"], [{"sale_attribute": "PP AGE ID Checked", "attribute_value": "18 or over"}])
        msg = out["message"]                                       # the facts the cashier needs, not the sentence
        self.assertNotIn("WHISKY", msg); self.assertRegex(msg, r"\b18\b")           # the age; the till names the item, never its code
        self.assertIn("22 Oct 2008", msg)                                                  # the born-on-or-before date
        self.assertRegex(msg, r"\b25\b")                                                   # the look-under age

    def test_the_scan_is_at_most_140_whatever_the_item(self):
        out = agecheck.on_scan(scan("W" * 200, "Spirits"), 18, agecheck.settings_of(SETTINGS), TODAY, "PP AGE")
        self.assertLessEqual(len(out["message"]), 140)
        self.assertIn("22 Oct 2008", out["message"])

    def test_see_their_id_when_the_shop_has_no_policy_or_it_is_not_above_the_age(self):
        for look in (0, None, 21):
            out = agecheck.on_scan(scan("VAPE", "Vapes"), 21, agecheck.settings_of({"look_under": look}), TODAY, "PP AGE")
            msg = out["message"]
            self.assertRegex(msg, r"\b21\b")
            self.assertIn("22 Oct 2005", msg)
            self.assertEqual(sorted(re.findall(r"\d+", msg)), sorted(["21", "22", "2005"]), msg)   # the age and the date only: no look-under age

    def test_no_age_is_allow_with_nothing_shown(self):
        self.assertEqual(agecheck.on_scan(scan("BREAD", "Food"), 0, agecheck.settings_of(SETTINGS), TODAY, "PP AGE"),
                         {"verdict": "allow"})

    def test_born_by_is_the_same_day_that_many_years_ago_and_29_february_is_the_28th(self):
        self.assertEqual(agecheck.born_by(datetime.date(2026, 10, 22), 18), datetime.date(2008, 10, 22))
        self.assertEqual(agecheck.born_by(datetime.date(2028, 2, 29), 21), datetime.date(2007, 2, 28))

    def test_today_is_the_shops_own_day(self):
        late = NOW + 9.5 * 3600                  # 21:30 UTC on the 22nd: already the 23rd in Dubai, still the 22nd in Mexico
        self.assertEqual(agecheck.today_at(4, late), datetime.date(2026, 10, 23))
        self.assertEqual(agecheck.today_at(-6, late), datetime.date(2026, 10, 22))

    def test_every_sentence_is_plain_and_at_most_140(self):
        out = agecheck.on_scan(scan("W<b>" * 30), 120, agecheck.settings_of({"look_under": 120}), TODAY, "PP AGE")
        self.assertLessEqual(len(out["message"]), 140)
        self.assertNotIn("<", out["message"])
        reason = agecheck.on_check(context([line("W", "Vapes", name="W<b>" * 30)]), [21], 0)["reason"]   # a name the shop typed
        self.assertLessEqual(len(reason), 140)
        self.assertNotIn("<", reason)


class Check(unittest.TestCase):
    def test_a_restricted_line_with_no_check_is_refused_naming_it_and_the_age(self):
        ctx = context([line("BREAD", "Food", n=1), line("WHISKY", "Spirits", n=2, name="Glen Moray 12 Year")])
        out = agecheck.on_check(ctx, ages(ctx), agecheck.checked_age(ctx, "PP AGE"))
        self.assertEqual(out["verdict"], "refuse")
        reason = out["reason"]
        self.assertEqual(lacks(reason, "Glen Moray 12 Year", 2, 18), [])   # the name, its line, the age to check
        self.assertNotIn("WHISKY", reason)                                                                    # not the code

    def test_a_recorded_check_at_the_age_or_above_allows(self):
        for checked in ("18 or over", "18", " 21 ", "25 or over"):
            ctx = context(checked=checked)
            self.assertEqual(agecheck.on_check(ctx, ages(ctx), agecheck.checked_age(ctx, "PP AGE")), {"verdict": "allow"}, checked)

    def test_a_lower_check_is_refused_naming_the_highest_age_needed(self):
        ctx = context([line("LAGER", "Beer", n=1), line("WHISKY", "Spirits", n=2), line("VAPE", "Vapes", n=3)], checked="16 or over")
        reason = agecheck.on_check(ctx, ages(ctx), agecheck.checked_age(ctx, "PP AGE"),
                                   agecheck.checked_as_read(ctx, "PP AGE"))["reason"]
        self.assertEqual(lacks(reason, "VAPE", 3, 21, 16), [])           # the line, the age it needs, the check recorded
        self.assertFalse(agecheck.checked_as_read(ctx, "PP AGE"))        # a band was confirmed, not an age read

    def test_an_age_typed_alone_under_the_lines_age_says_take_it_off_first(self):
        ctx = context([line("EHW-RW-001", "Spirits", n=1, name="Cabernet Sauvignon 750ml")], checked="19")
        self.assertTrue(agecheck.checked_as_read(ctx, "PP AGE"))
        out = agecheck.on_check(ctx, [21], agecheck.checked_age(ctx, "PP AGE"), agecheck.checked_as_read(ctx, "PP AGE"))
        reason = out["reason"]
        self.assertEqual(out["verdict"], "refuse")
        self.assertEqual(lacks(reason, "Cabernet Sauvignon 750ml", 1, 21, 19), [])   # the whole name, the age typed
        self.assertNotIn("EHW-RW-001", reason)

    def test_only_an_age_typed_alone_is_an_age_read_on_the_id(self):
        for checked, read in (("19", True), (" 19 ", True), ("19 or over", False), ("19+", False), ("yes", False), ("", False)):
            self.assertEqual(agecheck.checked_as_read(context(checked=checked), "PP AGE"), read, checked)
        self.assertFalse(agecheck.checked_as_read(context(), "PP AGE"))

    def test_only_a_whole_age_alone_is_a_check(self):
        for checked, age in (("18 or over", 18), ("18", 18), (" 21+ ", 21), ("21 OR OVER", 21), ("18/03/2010", 0),
                             ("DOB 25.11.2009", 0), ("1999", 0), ("2010-03-18", 0), ("over 18", 0), ("121", 0)):
            self.assertEqual(agecheck.checked_age(context(checked=checked), "PP AGE"), age, checked)

    def test_a_check_that_is_not_a_number_counts_as_none(self):
        for checked in ("yes", "", "ok seen"):
            ctx = context(checked=checked)
            self.assertEqual(agecheck.checked_age(ctx, "PP AGE"), 0, checked)
            self.assertEqual(agecheck.on_check(ctx, ages(ctx), 0)["verdict"], "refuse")

    def test_another_apps_sale_detail_is_not_this_apps_check(self):
        ctx = context(checked="21", prefix="OTHER")
        self.assertEqual(agecheck.checked_age(ctx, "PP AGE"), 0)

    def test_a_sale_of_nothing_restricted_is_allowed(self):
        ctx = context([line("BREAD", "Food")])
        self.assertEqual(agecheck.on_check(ctx, ages(ctx), 0), {"verdict": "allow"})

    def test_a_return_is_judged_only_for_what_it_sells(self):
        ctx = context([line("WHISKY", "Spirits", -1)], stage="return")
        self.assertFalse(agecheck.sells(ctx))
        self.assertEqual(agecheck.on_check(ctx, ages(ctx), 0), {"verdict": "allow"})
        ctx = context([line("WHISKY", "Spirits", -1, n=1), line("VAPE", "Vapes", 1, n=2)], stage="return")
        reason = agecheck.on_check(ctx, ages(ctx), 0)["reason"]
        self.assertEqual(lacks(reason, "VAPE", 2), [])
        self.assertNotIn("WHISKY", reason)

    def test_a_line_with_no_number_is_named_by_its_place(self):
        ctx = context([dict(line("BREAD", "Food"), line_no=None), dict(line("WHISKY", "Spirits"), line_no=None)])
        self.assertEqual(lacks(agecheck.on_check(ctx, ages(ctx), 0)["reason"], "WHISKY", 2), [])

    def test_every_refusal_is_plain_and_at_most_140(self):
        long = "W" * 200
        for checked, as_read in ((0, False), (18, False), (18, True), (119, True)):
            ctx = context([line(long, "Vapes", n=123)])
            reason = agecheck.on_check(ctx, [120 if checked == 119 else 21], checked, as_read)["reason"]
            self.assertLessEqual(len(reason), 140)
            short = agecheck.on_check(context([line("QQ", "Vapes", n=123)]), [120 if checked == 119 else 21], checked, as_read)["reason"]
            before, after = short.split("QQ", 1)            # the same words around a short name, whatever they say
            self.assertTrue(reason.startswith(before + "W") and reason.endswith(after), reason)   # the name is cut, never what to do
            self.assertEqual(lacks(reason, 123), [])


class Asked(unittest.TestCase):
    def setUp(self):
        self.t = [1000.0]
        self.a = agecheck.Asked(lambda: self.t[0])

    def test_a_sale_asked_about_at_an_age_is_covered_for_that_age_and_below(self):
        self.a.remember("shop", "sale-1", 21)
        self.assertTrue(self.a.covered("shop", "sale-1", 18))
        self.assertTrue(self.a.covered("shop", "sale-1", 21))
        self.assertFalse(self.a.covered("shop", "sale-1", 25))
        self.a.remember("shop", "sale-1", 18)                 # a lower ask never lowers what was asked
        self.assertTrue(self.a.covered("shop", "sale-1", 21))

    def test_another_sale_or_shop_is_not_covered(self):
        self.a.remember("shop", "sale-1", 18)
        self.assertFalse(self.a.covered("shop", "sale-2", 18))
        self.assertFalse(self.a.covered("other", "sale-1", 18))

    def test_a_sale_with_no_reference_is_never_remembered(self):
        self.a.remember("shop", "", 18)
        self.assertFalse(self.a.covered("shop", "", 18))
        self.assertEqual(self.a.seen, {})

    def test_it_is_forgotten_after_four_hours_and_an_old_age_does_not_carry_over(self):
        self.a.remember("shop", "sale-1", 21)
        self.t[0] += agecheck.ASKED_TTL + 1
        self.assertFalse(self.a.covered("shop", "sale-1", 18))
        self.a.remember("shop", "sale-1", 18)
        self.assertFalse(self.a.covered("shop", "sale-1", 21))

    def test_the_oldest_go_first_past_the_cap(self):
        n = agecheck.ASKED_MAX
        for i in range(n + 2):
            self.a.remember("shop", f"s{i}", 18)
        self.assertEqual(len(self.a.seen), n)
        self.assertFalse(self.a.covered("shop", "s0", 18))
        self.assertTrue(self.a.covered("shop", f"s{n + 1}", 18))


class Settings(unittest.TestCase):
    def test_no_record_is_utc_and_see_their_id(self):
        self.assertEqual(agecheck.settings_of(None), {"hours": 0.0, "look_under": 0, "selling": {}})

    def test_hours_past_14_read_0(self):
        self.assertEqual(agecheck.settings_of({"hours_from_utc": 15})["hours"], 0.0)
        self.assertEqual(agecheck.settings_of({"hours_from_utc": -5.5})["hours"], -5.5)


def hrow(group, frm, until, store="", day=""):
    return {"item_group": group, "store": store, "day": day, "sell_from": frm, "sell_until": until}


def at(day, hh, mm=0):
    """A store's clock on a day of the week of 19 to 25 Oct 2026 (Monday the 19th)."""
    return datetime.datetime(2026, 10, 19 + agecheck.DAYS.index(day), hh, mm)


HOURS = agecheck.settings_of({"selling_hours": [
    hrow("Alcohol", "10:00:00", "22:00:00"),                                 # every store, every day
    hrow("Alcohol", "12:00:00", "22:00:00", day="Sunday"),                   # but Sunday from noon
    hrow("Alcohol", None, None, store="Stores - AIR"),                       # a store without the licence
    hrow("Alcohol", "08:00:00", "02:00:00", store="Stores - BAR"),           # a bar: past midnight
    hrow("Alcohol", "14:00:00", "20:00:00", store="Stores - SUN", day="Sunday"),   # one store's own Sunday only
    hrow("Beer", "09:00:00", "23:00:00"),                                    # a group below with its own hours
    hrow("", "09:00:00", "10:00:00"), hrow("Vapes", "09:00", "10:00", day="Someday")]})   # no group, no such day: skipped


class Hours(unittest.TestCase):
    def shut(self, group, store, local):
        return agecheck.closed(group, G, HOURS, store, local)

    def test_the_table_is_read_row_by_row_and_bad_rows_are_skipped(self):
        self.assertEqual(sorted(HOURS["selling"]), ["Alcohol", "Beer"])
        self.assertEqual(HOURS["selling"]["Alcohol"][1], {"store": "", "day": 6, "from": 720, "until": 1320})
        self.assertEqual(agecheck.settings_of({"hours_from_utc": 4})["selling"], {})       # a record from before 0.3

    def test_a_groups_hours_cover_the_groups_below_it_and_the_nearest_wins(self):
        self.assertEqual(agecheck.hours_groups("Spirits", G, HOURS["selling"]), ["Alcohol"])
        self.assertEqual(agecheck.hours_groups("Beer", G, HOURS["selling"]), ["Beer", "Alcohol"])
        self.assertEqual(agecheck.hours_groups("Food", G, HOURS["selling"]), [])

    def test_a_group_below_with_a_day_row_keeps_its_parents_hours_and_licence_otherwise(self):
        s = agecheck.settings_of({"selling_hours": [
            hrow("Alcohol", "10:00:00", "22:00:00"), hrow("Alcohol", None, None, store="Stores - AIR"),
            hrow("Spirits", "12:00:00", "22:00:00", day="Sunday")]})
        self.assertEqual(agecheck.closed("Spirits", G, s, "Stores - DXB", at("Monday", 23, 30)), ("Alcohol", "10:00 to 22:00"))
        self.assertEqual(agecheck.closed("Spirits", G, s, "Stores - AIR", at("Monday", 12)), ("Alcohol", ""))
        self.assertEqual(agecheck.closed("Spirits", G, s, "Stores - DXB", at("Sunday", 11)), ("Spirits", "12:00 to 22:00"))
        self.assertIsNone(agecheck.closed("Spirits", G, s, "Stores - DXB", at("Sunday", 13)))

    def test_inside_the_hours_is_open_and_outside_is_shut_with_todays_hours(self):
        self.assertIsNone(self.shut("Spirits", "Stores - DXB", at("Monday", 10)))
        self.assertIsNone(self.shut("Spirits", "Stores - DXB", at("Monday", 21, 59)))
        self.assertEqual(self.shut("Spirits", "Stores - DXB", at("Monday", 22)), ("Alcohol", "10:00 to 22:00"))
        self.assertEqual(self.shut("Spirits", "Stores - DXB", at("Monday", 9, 59)), ("Alcohol", "10:00 to 22:00"))

    def test_a_days_own_rows_replace_the_every_day_rows(self):
        self.assertEqual(self.shut("Spirits", "Stores - DXB", at("Sunday", 11)), ("Alcohol", "12:00 to 22:00"))
        self.assertIsNone(self.shut("Spirits", "Stores - DXB", at("Sunday", 12)))

    def test_a_stores_own_rows_replace_the_every_store_rows_and_no_times_is_not_sold(self):
        self.assertEqual(self.shut("Spirits", "Stores - AIR", at("Monday", 12)), ("Alcohol", ""))
        self.assertIsNone(self.shut("Food", "Stores - AIR", at("Monday", 12)))

    def test_a_stores_row_for_one_day_keeps_the_chains_hours_on_the_other_days(self):
        self.assertEqual(self.shut("Spirits", "Stores - SUN", at("Monday", 3)), ("Alcohol", "10:00 to 22:00"))
        self.assertIsNone(self.shut("Spirits", "Stores - SUN", at("Monday", 12)))
        self.assertEqual(self.shut("Spirits", "Stores - SUN", at("Sunday", 13)), ("Alcohol", "14:00 to 20:00"))
        self.assertIsNone(self.shut("Spirits", "Stores - SUN", at("Sunday", 15)))

    def test_past_midnight_counts_on_the_next_day(self):
        self.assertIsNone(self.shut("Spirits", "Stores - BAR", at("Monday", 23)))
        self.assertIsNone(self.shut("Spirits", "Stores - BAR", at("Tuesday", 1, 59)))
        self.assertEqual(self.shut("Spirits", "Stores - BAR", at("Tuesday", 2)), ("Alcohol", "08:00 to 02:00"))
        self.assertIsNone(self.shut("Spirits", "Stores - BAR", at("Tuesday", 8)))

    def test_a_group_below_with_its_own_hours_is_judged_by_them_and_a_stores_licence_row_still_holds(self):
        self.assertIsNone(self.shut("Beer", "Stores - DXB", at("Monday", 22, 30)))
        self.assertEqual(self.shut("Beer", "Stores - DXB", at("Monday", 23)), ("Beer", "09:00 to 23:00"))
        self.assertEqual(self.shut("Beer", "Stores - AIR", at("Monday", 12)), ("Alcohol", ""))      # no licence there

    def test_a_blank_time_is_midnight_and_no_rule_today_is_open(self):
        s = agecheck.settings_of({"selling_hours": [hrow("Alcohol", None, "20:00:00", day="Friday"),
                                                    hrow("Alcohol", "06:00:00", None, day="Saturday")]})
        self.assertIsNone(agecheck.closed("Spirits", G, s, "X", at("Friday", 0, 5)))
        self.assertEqual(agecheck.closed("Spirits", G, s, "X", at("Friday", 20)), ("Alcohol", "00:00 to 20:00"))
        self.assertEqual(agecheck.closed("Spirits", G, s, "X", at("Saturday", 5)), ("Alcohol", "06:00 to 00:00"))
        self.assertIsNone(agecheck.closed("Spirits", G, s, "X", at("Saturday", 23, 59)))
        self.assertIsNone(agecheck.closed("Spirits", G, s, "X", at("Monday", 3)))

    def test_the_stores_own_time_zone_wins_over_the_hours_from_utc(self):
        s = agecheck.settings_of({"hours_from_utc": 4})
        self.assertEqual(agecheck.local_now(s, "", NOW).hour, 16)
        self.assertEqual(agecheck.local_now(s, "America/New_York", NOW).hour, 8)          # EDT on 22 Oct
        self.assertEqual(agecheck.local_now(s, "Mars/Olympus", NOW).hour, 16)             # not a zone: the hours from UTC

    def test_the_scan_refuses_outside_the_hours_and_says_when(self):
        out = agecheck.on_scan_closed("Alcohol", "10:00 to 22:00")
        self.assertEqual(out["verdict"], "refuse")
        self.assertIn("Alcohol", out["reason"]); self.assertIn("10:00 to 22:00", out["reason"])
        self.assertEqual(agecheck.on_scan_closed("Alcohol", "")["verdict"], "refuse")

    def test_pay_refuses_the_first_sold_line_outside_its_hours_and_never_a_return_line(self):
        ctx = context([line("BREAD", "Food", n=1), line("WHISKY", "Spirits", qty=-1, n=2),
                       line("WHISKY", "Spirits", n=3, name="Glen Moray 12 Year")])
        shut = [None, ("Alcohol", "10:00 to 22:00"), ("Alcohol", "10:00 to 22:00")]
        out = agecheck.on_check_closed(ctx, shut)
        self.assertEqual(out["verdict"], "refuse")
        self.assertEqual(lacks(out["reason"], 3, "Glen Moray 12 Year", "Alcohol", "10:00 to 22:00"), [])
        self.assertIsNone(agecheck.on_check_closed(ctx, [None, ("Alcohol", ""), None]))
        two = agecheck.on_check_closed(context([line("WINE", "Spirits", n=1), line("BEER", "Beer", n=2)]),
                                       [("Alcohol", "10:00 to 22:00"), ("Beer", "09:00 to 23:00")])
        self.assertEqual(lacks(two["reason"], 1, "WINE", "1 more"), [])               # every line off in one go
        self.assertIn("them", two["reason"])
        long = context([line("X", "Spirits", n=1, name="A" * 300)])
        cut = agecheck.on_check_closed(long, [("B" * 200, "")])["reason"]
        self.assertLessEqual(len(cut), 140)
        self.assertTrue(cut.endswith("Take it off."), cut)                     # the name is cut, never what to do


class Context(unittest.TestCase):
    def test_a_bad_shape_is_refused_before_any_decision(self):
        good = {"point": "check/1", "context": context()}
        self.assertEqual(agecheck.check_context(good)["stage"], "sale")
        for bad in ({"point": "capture/1", "context": context()}, {"point": "check/1", "context": dict(context(), v=2)},
                    {"point": "check/1", "context": dict(context(), lines=[{"item_code": "X", "item_group": "Y"}])},
                    {"point": "check/1", "context": dict(context(), sale_attributes=[{"name": "X"}])}):
            with self.assertRaises(ValueError):
                agecheck.check_context(bad)

    def test_a_scan_is_read_only_for_the_scan_event(self):
        self.assertEqual(agecheck.scan_context({"point": "capture/1", "context": scan()})["line"]["item_code"], "WHISKY")
        for bad in ({"point": "capture/1", "context": dict(scan(), event="qty_change")},
                    {"point": "check/1", "context": scan()},
                    {"point": "capture/1", "context": dict(scan(), line={"item_code": ""})},
                    {"point": "capture/1", "context": dict(scan(), sale_ref=7)}):
            with self.assertRaises(ValueError):
                agecheck.scan_context(bad)


if __name__ == "__main__":
    unittest.main()

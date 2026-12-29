"""The figures and the words, by hand: no site, no network."""

import os
import sys
import unittest
from decimal import Decimal as D

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import standin  # noqa: E402,F401 — it puts the sample on the path
import gold  # noqa: E402

LISTS = {"USD": {"name": "USD", "currency": "USD", "selling": 1, "enabled": 1}, "JPY": {"name": "JPY", "currency": "JPY", "selling": 1, "enabled": 1}, "KWD": {"name": "KWD", "currency": "KWD", "selling": 1, "enabled": 1},
         "Off": {"name": "Off", "currency": "USD", "selling": 1, "enabled": 0}, "Buy": {"name": "Buy", "currency": "USD", "selling": 0, "enabled": 1}}


def terms(*names, **kw):
    return gold.Terms({"price_lists": [{"price_list": n} for n in names], **kw}, LISTS)


def item(weight=10, making=0, unit="Gram", units=None, **kw):
    return gold.Item({"name": "X", "stock_uom": "Nos", gold.F_PURITY: "24K", gold.F_MAKING: making, "weight_per_unit": weight, "weight_uom": unit, **kw}, units or {})


class Price(unittest.TestCase):
    def test_to_the_smallest_unit_in_three_currencies(self):
        # 4.375 g at 71.23 = 311.63125, and 12.5 for the making
        i = item(4.375, 12.5)
        for name, want in (("USD", "324.13"), ("JPY", "324"), ("KWD", "324.131")):
            self.assertEqual(gold.prices(D("71.23"), i, terms(name))["Nos"], D(want), name)

    def test_rounded_once_to_the_step_in_the_direction(self):
        i = item(4.375, 12.5)                                  # 324.13125
        for step, way, want in (("0.05", "Nearest", "324.15"), ("0.05", "Down", "324.10"), ("1", "Up", "325"), ("5", "Nearest", "325"), ("0", "Nearest", "324.13")):
            self.assertEqual(gold.prices(D("71.23"), i, terms("USD", rounding_step=step, rounding=way))["Nos"], D(want), (step, way))
        self.assertEqual(gold.prices(D("0.005"), item(1), terms("USD"))["Nos"], D("0.01"))      # a half goes up, never to the even one

    def test_a_second_unit_is_the_rounded_piece_times_its_factor(self):
        got = gold.prices(D("71.23"), item(4.375, 12.5, units={"Box": D(10), "Half": D("0.5")}), terms("USD"))
        self.assertEqual(got, {"Nos": D("324.13"), "Box": D("3241.30"), "Half": D("162.07")})

    def test_a_price_of_nothing_is_no_price(self):
        self.assertEqual(gold.prices(D(5), item(1, -5), terms("USD")), {})
        self.assertEqual(gold.prices(D("0.001"), item(1), terms("USD")), {})

    def test_why_an_item_is_not_priced(self):
        for i, words in ((item(0), "its weight is 0"), (item(1, unit="Ounce"), "weight in Ounce, rate per gram"), (item(1, unit=""), "no weight unit, rate per gram"), (item(custom_is_weighted_item=1), "sold by weight"),
                         (item(disabled=1), "disabled"), (item(has_variants=1), "a template: its variants are priced one by one")):
            self.assertEqual(i.why_not(), words)
        for unit in ("Gram", "gram", "g", "Grams"):
            self.assertEqual(item(unit=unit).why_not(), "")


class Settings(unittest.TestCase):
    def test_the_first_lists_currency_is_the_apps(self):
        t = terms("USD", "KWD", "Off", "Buy", "Gone")
        self.assertEqual((t.lists, t.currency, t.stop), (["USD"], "USD", ""))
        self.assertEqual(t.says(), "Off is not a selling price list that is switched on: not written.\nBuy is not a selling price list that is switched on: not written.\n"
                         "Gone is not a selling price list that is switched on: not written.\nKWD is in KWD; gold is priced in USD: not written.")

    def test_no_list_and_a_step_too_fine_stop_the_app_in_words(self):
        self.assertEqual(terms().stop, "No price list is named in Gold pricing settings. An administrator adds them there.")
        self.assertEqual(terms("USD", rounding_step="0.001").stop, "The rounding step in Gold pricing settings, 0.001, is finer than USD allows: use 0.01 or a multiple of it. No price is written until then.")
        self.assertIn("finer than JPY allows: use 1", terms("JPY", rounding_step="0.5").stop)
        self.assertEqual(terms("KWD", rounding_step="0.001").stop, "")
        self.assertTrue(terms("USD", rounding_step="-1").stop)


def row(name, uom="Nos", rate=1, frm=None, to=None, pack=0):
    return {"name": name, "uom": uom, "price_list_rate": rate, "valid_from": frm, "valid_upto": to, "packing_unit": pack}


T, Y, TM = "2026-12-24", "2026-12-23", "2026-12-25"


class Plan(unittest.TestCase):
    def body(self, price, on=T):
        return {"price_list_rate": price, "valid_from": on, "valid_upto": on, "packing_unit": 0}

    def test_an_old_row_is_ended_and_a_new_one_made(self):
        w, e = gold.plan([row("old", rate=700)], {("Nos", T): D(740)}, {"Nos"}, T)
        self.assertEqual((w, e), ([(None, {"uom": "Nos", **self.body(740.0)})], [("old", {"valid_from": Y, "valid_upto": Y})]))

    def test_a_row_that_starts_today_is_taken_over_whatever_its_packing_unit(self):
        w, e = gold.plan([row("theirs", rate=700, frm=T, pack=10)], {("Nos", T): D(740)}, {"Nos"}, T)
        self.assertEqual((w, e), ([("theirs", self.body(740.0))], []))
        w, e = gold.plan([row("a", rate=700, frm=T, pack=10), row("b", rate=701, frm=T)], {("Nos", T): D(740)}, {"Nos"}, T)
        self.assertEqual((w, [n for n, _ in e]), ([("b", self.body(740.0))], ["a"]))

    def test_yesterdays_row_is_used_again(self):
        w, e = gold.plan([row("mine", rate=730, frm=Y, to=Y)], {("Nos", T): D(740)}, {"Nos"}, T)
        self.assertEqual((w, e), ([("mine", self.body(740.0))], []))

    def test_what_is_right_is_left_alone(self):
        self.assertEqual(gold.plan([row("mine", rate=740.0, frm=T, to=T)], {("Nos", T): D("740.00")}, {"Nos"}, T), ([], []))

    def test_two_rows_ended_never_start_on_one_day_nor_on_a_day_taken(self):
        rows = [row("a"), row("b", frm="2026-06-01"), row("past", frm="2026-12-22", to="2026-12-30"), row("mine", rate=740, frm=T, to=T)]
        w, e = gold.plan(rows, {("Nos", T): D(740)}, {"Nos"}, T)
        days = [b["valid_from"] for _, b in e]
        self.assertEqual((w, len(e), len(set(days))), ([], 3, 3))
        self.assertTrue(all(d < T for d in days) and "2026-12-22" not in days and "2026-06-01" not in days)

    def test_a_rate_for_tomorrow_alone_leaves_todays_price_until_tonight(self):
        w, e = gold.plan([row("old", rate=700), row("coming", rate=710, frm="2027-01-05")], {("Nos", TM): D(745)}, {"Nos"}, T)
        self.assertEqual(w, [(None, {"uom": "Nos", **self.body(745.0, TM)})])
        self.assertEqual(e, [("old", {"valid_upto": T}), ("coming", {"valid_from": Y, "valid_upto": Y})])

    def test_nothing_is_ended_for_an_item_with_no_price_of_ours(self):
        self.assertEqual(gold.plan([row("old", rate=700), row("typed", rate=720, frm=T, to=T)], {}, {"Nos"}, T), ([], []))

    def test_an_item_we_can_no_longer_price_loses_our_days_only(self):
        w, e = gold.plan([row("old", rate=700, frm="2026-01-01"), row("mine", rate=740, frm=T, to=T), row("next", rate=745, frm=TM, to=TM)], {}, {"Nos"}, T, gone=True)
        self.assertEqual((w, [n for n, _ in e]), ([], ["mine", "next"]))

    def test_a_day_taken_back_is_ended_and_today_is_not(self):
        rows = [row("mine", rate=740, frm=T, to=T), row("next", rate=745, frm=TM, to=TM)]
        self.assertEqual([n for n, _ in gold.plan(rows, {("Nos", T): D(740)}, {"Nos"}, T, withdrawn={TM})[1]], ["next"])
        self.assertEqual([n for n, _ in gold.plan(rows, {}, {"Nos"}, T, withdrawn={TM})[1]], ["next"])

    def test_a_row_whose_unit_left_the_item_cannot_be_saved_and_is_left(self):
        self.assertEqual(gold.plan([row("box", uom="Box")], {("Nos", T): D(740)}, {"Nos"}, T)[1], [])


def rec(rows, tick=0, **kw):
    return {"change_is_right": tick, "rates": [{"name": str(i), "purity": p, "rate": r, "checked_rate": c, "checked_purity": p if c else ""} for i, (p, r, c) in enumerate(rows)], **kw}


class Check(unittest.TestCase):
    last = {"24K": D(72), "22K": D(66)}

    def go(self, rows, tick=0, last=None, count=None, says=None):
        """``says``: what the record already told the person; with a tick, what the check of the same rows without it said."""
        says = "\n".join(self.go(rows, 0, last, count)["problems"]) if tick and says is None else says
        return gold.check(rec(rows, tick, says=says), self.last if last is None else last, count or {"24K": 3, "22K": 1})

    def test_the_change_and_the_items_are_shown(self):
        got = self.go([("24K", 72.5, 0), ("22K", 65, 0)])
        self.assertEqual([(r["checked_rate"], r["last_rate"], r["items"], r["words"]) for r in got["rates"]], [(72.5, 72.0, 3, "Up 0.69%"), (65.0, 66.0, 1, "Down 1.52%")])
        self.assertEqual((got["checked_rows"], got["problems"]), (2, []))

    def test_a_far_figure_is_stopped_at_one_twentieth(self):
        for rate, ok in ((75.6, True), (75.601, False), (68.4, True), (68.399, False), (720, False), (7.2, False), (27, False)):
            self.assertEqual(self.go([("24K", rate, 0), ("22K", 66, 0)])["checked_rows"], 2 if ok else 1, rate)
        self.assertIn("24K is about ten times the last confirmed rate, 72. Fix the figure and save. If it is right, tick This change is right and save.", self.go([("24K", 720, 0), ("22K", 66, 0)])["problems"])
        self.assertIn("24K is about a tenth of the last", self.go([("24K", 7.2, 0), ("22K", 66, 0)])["problems"][0])
        self.assertIn("22K is up 9.09% on the last confirmed rate, 66.", self.go([("24K", 72, 0), ("22K", 72, 0)])["problems"][0])

    def test_the_tick_passes_these_figures_once(self):
        got = self.go([("24K", 720, 0), ("22K", 66, 0)], tick=1)
        self.assertEqual((got["checked_rows"], got["change_is_right"], got["rates"][0]["words"]), (2, 0, "Up 900.00%, said to be right"))
        self.assertEqual(self.go([("24K", 720, 720), ("22K", 66, 66)])["checked_rows"], 2)                  # checked with the tick: still checked
        self.assertEqual(self.go([("24K", 721, 720), ("22K", 66, 66)])["checked_rows"], 1)                  # another figure: not
        self.assertEqual(self.go([("24K", 72, 0), ("22K", 66, 0)], tick=1)["change_is_right"], 0)           # not needed: it does not wait for a later slip

    def test_the_tick_passes_no_figure_the_person_was_not_told_of(self):
        told = self.go([("24K", 78, 0), ("22K", 66, 0)])["problems"][0]
        got = self.go([("24K", 78, 0), ("22K", 669, 0)], tick=1, says=told)           # a slip on another row in the save that ticks
        self.assertEqual(([r["checked_rate"] for r in got["rates"]], got["change_is_right"]), ([78.0, 0], 0))
        self.assertIn("22K is about ten times", got["problems"][0])
        self.assertEqual(self.go([("24K", 780, 0), ("22K", 66, 0)], tick=1, says=told)["checked_rows"], 1)      # nor another figure on the same row

    def test_a_rate_checked_for_one_purity_is_checked_again_for_another(self):
        rows = rec([("22K", 72, 72)])
        rows["rates"][0]["checked_purity"] = "24K"
        self.assertEqual(gold.check(rows, self.last, {})["checked_rows"], 0)

    def test_no_tick_passes_a_blank_or_a_double(self):
        for tick in (0, 1):
            got = self.go([("24K", 0, 0), ("22K", 66, 0)], tick)
            self.assertEqual((got["checked_rows"], got["problems"][0]), (1, "24K has no rate. Type one, or delete the row."))
            self.assertEqual(self.go([("24K", -72, 0), ("22K", 66, 0)], tick)["checked_rows"], 1)
            got = self.go([("24K", 72, 72), ("24K", 72, 72), ("22K", 66, 66)], tick)
            self.assertEqual((got["checked_rows"], got["problems"]), (1, ["24K is on two rows. Delete one."]))

    def test_a_purity_left_off_is_said_and_not_stopped(self):
        got = self.go([("24K", 72, 0)])
        self.assertEqual((got["checked_rows"], got["problems"]), (1, ["No rate for 22K: 1 item will have no price that day."]))

    def test_the_first_rate_asks_for_the_tick_and_shows_a_price(self):
        rows, costs = [("24K", 7.25, 0)], {"24K": ("COIN", D("87.50"))}
        got = gold.check(rec(rows), {}, {}, costs)
        self.assertEqual((got["checked_rows"], got["rates"][0]["checked_rate"], got["rates"][0]["last_rate"]), (0, 0, 0))
        self.assertEqual(got["problems"], ["24K has no last rate to compare 7.25 with. COIN would cost 87.50. If that is right, tick This change is right and save. If not, fix the figure and save."])
        self.assertEqual(self.go(rows, last={}, count={"24K": 1})["problems"], ["24K has no last rate to compare 7.25 with. If that is right, tick This change is right and save. If not, fix the figure and save."])
        self.assertEqual(self.go([("24K", 72.5, 0)], tick=1, last={}, says=got["problems"][0])["checked_rows"], 0)           # another figure than the one told of
        got = self.go(rows, tick=1, last={}, count={})
        self.assertEqual((got["checked_rows"], got["change_is_right"], got["rates"][0]["words"]), (1, 0, "The first rate, said to be right"))
        self.assertEqual(self.go([("24K", 7.25, 7.25)], last={}, count={})["checked_rows"], 1)                               # ticked once: still checked

    def test_the_first_day_the_rows_are_held_against_each_other(self):
        got = self.go([("24K", 7.25, 0), ("22K", 66.4, 0)], last={})
        self.assertIn("24K has no last rate to compare 7.25 with. It is about a tenth of 72.44, which the 22K rate here makes it. If", got["problems"][0])
        self.assertIn("22K has no last rate to compare 66.4 with. It is about ten times 6.65, which the 24K rate here makes it. If", got["problems"][1])
        got = self.go([("24K", 72.5, 0), ("22K", 66.4, 0)], last={})                                                         # they agree: nobody confirmed either
        self.assertEqual((got["checked_rows"], [p for p in got["problems"] if "It is" in p]), (0, []))

    def test_a_purity_added_later_is_held_against_the_others_last_rate(self):
        for rate, ok in ((54, True), (56.7, True), (51.3, True), (56.71, False), (51.29, False), (543, False)):              # 18/24 of 72 is 54
            got = self.go([("24K", 72, 0), ("22K", 66, 0), ("18K", rate, 0)])
            self.assertEqual((got["checked_rows"], got["rates"][2]["words"]), (3, "The first rate, in line with 24K") if ok else (2, "Not checked: see below"), rate)
        self.assertIn("18K has no last rate to compare 543 with. It is about ten times 54, which the last 24K rate makes it. If", got["problems"][0])
        self.assertEqual(self.go([("24K", 72, 0), ("22K", 66, 0), ("18K", 543, 0)], tick=1)["checked_rows"], 3)
        got = self.go([("24K", 72, 0), ("22K", 66, 0), ("Old gold", 54, 0)])                                                 # no karats in its name
        self.assertEqual(got["problems"], ["Old gold has no last rate to compare 54 with. If that is right, tick This change is right and save. If not, fix the figure and save."])

    def test_the_karats_a_name_says(self):
        for name, want in (("24K", 24), ("22 kt", 22), ("18 Carat", 18), ("9ct", 9), ("23.5K", 23.5), ("916", 0), ("999.9", 0), ("0K", 0), ("99K", 0), ("22K hallmarked", 0), ("", 0)):
            self.assertEqual(gold.karats(name), D(str(want)), name)

    def test_a_correction_says_which_last_rate(self):
        got = gold.check(rec([("24K", 725, 0)]), self.last, {}, {}, True)
        self.assertEqual(got["problems"][0], "24K is about ten times the last confirmed rate before today, 72. Fix the figure and save. If it is right, tick This change is right and save.")

    def test_a_row_checked_for_another_purity_does_not_count(self):
        r = rec([("24K", 72, 72)], checked_rows=1)
        self.assertTrue(gold.as_checked(r))
        r["rates"][0]["purity"] = "22K"
        self.assertFalse(gold.as_checked(r))
        self.assertFalse(gold.as_checked(rec([("24K", 72, 72), ("22K", 66, 66)], checked_rows=1)))
        self.assertFalse(gold.as_checked(rec([], checked_rows=0)))


class Words(unittest.TestCase):
    def test_every_sentence_fits_the_till_whatever_the_name(self):
        for words in (gold.BACK, gold.NO_PRICE, gold.NO_RATE, gold.WRITING, gold.OTHER, gold.NAMED, gold.STALE):
            for name in ("", "Coin", "x" * 140, "<b>Ring</b> " * 12, "خاتم ذهب " * 15, "💍" * 140, "a\u202eb\nc\ue000"):
                for code in ("C-1", "y" * 140, "<>"):
                    said = gold.said(words, {"item_name": name, "item_code": code}, why="weight in " + "Troy ounce " * 12 + "<", purity="22K<")
                    self.assertTrue(1 <= len(said) <= 140, (words, name, len(said)))
                    self.assertFalse([c for c in said if c in "<>\u202e\n\ue000"], said)

    def test_the_name_where_it_fits_else_the_code(self):
        self.assertEqual(gold.said(gold.STALE, {"item_name": "Gold coin 10 g", "item_code": "C-10"}), "Gold coin 10 g is not at today's gold price. Ring it again as a new line, or in a new sale. If refused again, ask head office.")
        self.assertTrue(gold.said(gold.STALE, {"item_name": "A gold coin of ten grams, minted 2026", "item_code": "C-10"}).startswith("C-10 is not"))


if __name__ == "__main__":
    unittest.main()

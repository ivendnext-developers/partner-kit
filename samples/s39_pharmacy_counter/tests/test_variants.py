"""S39, a medicine sold in strengths (1.4.6): a strength (a variant) with a schedule of its own still follows its medicine (the
template), through the whole service: the front's till, the dispensary's and a Sales Invoice in Desk, for a cashier and for a
pharmacist. Up to 1.4.5 the service read a template only for a variant with no row, so a limit given to one strength took its
medicine's prescription check away. The other set-ups here are right as they were, and the wrong mend (adding up every row, or
reading every group above) breaks them.

``Limits`` (1.5.0): a schedule that only sets a limit is added to the medicine's class and never takes its place, on the class's own
*Classification axis* and on an item group too; *Any cashier may sell it* makes one with a limit a class of general sale. On a site
that has not updated (``Before``) every answer is the one it had."""
import unittest

from test_service import NOW, P, Base, desk_body, till_body

CLASS = dict(needs_prescription=1, pharmacist_only=1, validity_days=90, returnable=0, return_gives_back=1)
PH, CASH = "ph@shop", "cash@shop"
SELLS, ONLY_PH, DISP, NEEDS_RX = "sells", "Only a pharmacist", "Sell this at the dispensary", "needs a prescription"
#        a cashier: front, dispensary, Desk · a pharmacist: the same
REFUSED = [DISP, ONLY_PH, ONLY_PH, DISP, NEEDS_RX, NEEDS_RX]        # a prescription medicine, no prescription named
FREE = [SELLS] * 6
PH_ONLY = [DISP, ONLY_PH, ONLY_PH, DISP, SELLS, SELLS]


class Medicines(Base):
    def setUp(self):
        super().setUp()
        self.schedule("Class", **CLASS)
        self.schedule("Cap", qty_cap=20, returnable=1)
        self.item("MED")
        self.item("MED 500", of="MED")

    def schedule(self, name, axis="", **rule):
        self.shop.add(f"{P} Drug Schedule", name=name, axis=axis, **rule)

    def item(self, code, of=None):
        self.shop.add("Item", name=code, stock_uom="Nos", variant_of=of, pp_rxc_directions="")

    def under(self, code, *names, since=None):
        for n in names:
            self.shop.add(f"{P} Item Schedule", parent=code, schedule=n, effective_from=since)

    def group(self, name, lft, rgt, schedule=""):
        self.shop.add("Item Group", name=name, lft=lft, rgt=rgt, pp_rxc_schedule=schedule, pp_rxc_needs_directions=0)

    def answers(self, code="MED 500", qty=1, group="Food", rx=None, customer="Ann"):
        """What each of the two people is told, at each of the three places, for one line."""
        self.svc.kept.clear()
        out = []
        for who in (CASH, PH):
            for route in ("/rxc/front", "/rxc/dispensary", "/rxc/desk/invoice"):
                ref = f"{who}{route}{len(self.shop.calls)}"
                body = desk_body("Sales Invoice", ref, [{"item_code": code, "item_group": group, "stock_qty": qty * 1000}], user=who, rx=rx or "",
                                 customer=customer) if "desk" in route else till_body([(code, group, qty)], operator=who, rx=rx, sale_ref=ref, customer=customer)
                status, said = self.call(route, body)
                self.assertEqual(status, 200, (route, said))
                out.append(SELLS if said["verdict"] in ("allow", "fill") else said["reason"])
        return out

    def same(self, got, want):
        self.assertEqual([w if w in g else g for g, w in zip(got, want)], want)


class Strengths(Medicines):
    # ── the fault, and the set-up that was right ─────────────────────────────

    def test_a_limit_on_one_strength_keeps_its_medicines_prescription(self):
        self.under("MED", "Class")
        self.under("MED 500", "Cap")
        self.same(self.answers(), REFUSED)
        self.assertTrue(all("20" in x or DISP in x or ONLY_PH in x for x in self.answers(qty=25)), "the limit still counts")
        self.shop.prescription("RX1", "Ann", "MED 500", 1, fills=9)     # and with its prescription a pharmacist sells it
        self.same(self.answers(rx="RX1"), [DISP, ONLY_PH, ONLY_PH, DISP, SELLS, SELLS])

    def test_a_strength_with_a_later_date_follows_its_medicine_before_and_after_it(self):
        self.under("MED", "Class")
        self.under("MED 500", "Cap", since="2026-11-01")
        self.same(self.answers(), REFUSED)
        self.svc.now = lambda: NOW + 20 * 86400          # 11 November: the limit counts now, and the class still does
        self.same(self.answers(), REFUSED)
        self.assertIn("20", self.sell(("MED 500", "Food", 25), sale_ref="many")[1]["reason"])

    def test_one_item_with_both_is_refused_as_it_was(self):
        self.item("ALONE")
        self.under("ALONE", "Class", "Cap")
        self.same(self.answers("ALONE"), REFUSED)

    def test_a_strengths_unit_comes_from_its_medicine_beside_a_row_of_its_own(self):
        self.under("MED 500", "Cap")
        self.shop.add("UOM Conversion Detail", parent="MED", uom="Strip", conversion_factor=7)
        body = till_body([("MED 500", "Food", 3)])
        body["context"]["lines"][0]["uom"] = "Strip"
        self.assertIn("No more than 20", self.call("/rxc/front", body)[1]["reason"])        # 3 strips are 21
        body["context"]["lines"][0]["qty_milli"] = 2000
        self.assertEqual(self.call("/rxc/front", body), (200, {"verdict": "allow"}))

    # ── what the mend changes for a strength set apart on purpose, and its cure ──

    def test_a_strength_put_in_a_lighter_class_follows_its_medicine_too(self):
        self.schedule("General sale", returnable=1)
        self.schedule("Pharmacist only", pharmacist_only=1, returnable=1)
        self.item("MED 100", of="MED")
        self.under("MED", "Class")
        self.under("MED 500", "General sale")
        self.under("MED 100", "Pharmacist only")
        self.same(self.answers(), REFUSED)
        self.same(self.answers("MED 100"), REFUSED)

    def test_the_cure_for_a_lighter_strength_frees_that_strength_alone(self):
        """A new schedule for the class that must not count, on its axis (the class's own name where that is blank)."""
        self.item("OTHER")
        self.under("MED", "Class")
        self.under("OTHER", "Class")
        self.item("MED 100", of="MED")
        self.schedule("MED 500 general sale", axis="Class", returnable=1)
        self.schedule("MED 100 pharmacist", axis="Class", pharmacist_only=1)
        self.under("MED 500", "MED 500 general sale")
        self.under("MED 100", "MED 100 pharmacist")
        self.same(self.answers(), FREE)
        self.same(self.answers("MED 100"), PH_ONLY)
        self.same(self.answers("OTHER"), REFUSED)

    def test_with_two_classes_the_cure_needs_one_new_schedule_for_each(self):
        self.schedule("Poison", axis="Poisons Act", pharmacist_only=1)
        self.item("OTHER")
        self.under("MED", "Class", "Poison")
        self.under("OTHER", "Class", "Poison")
        self.schedule("MED 500 general sale", axis="Class", returnable=1)
        self.schedule("MED 500 no poison", axis="Poisons Act", returnable=1)
        self.under("MED 500", "MED 500 general sale")
        self.same(self.answers(), PH_ONLY)
        self.under("MED 500", "MED 500 no poison")
        self.same(self.answers(), FREE)
        self.same(self.answers("OTHER"), REFUSED)

    def test_a_strength_taken_back_needs_its_medicines_yes_too(self):
        self.under("MED", "Class")
        self.schedule("Comes back", returnable=1)
        self.under("MED 500", "Comes back")
        line = [{"item_code": "MED 500", "item_group": "Food", "stock_qty": -1000}]
        for who in (CASH, PH):
            for route in ("/rxc/front", "/rxc/dispensary"):
                self.assertIn("cannot be taken back", self.sell(("MED 500", "Food", -1), route=route, operator=who, stage="return", sale_ref="ret",
                                                                return_of="INV-0")[1]["reason"])
            note = desk_body("Sales Invoice", "SI-9", line, is_return=1, against="SI-1", user=who)
            self.assertIn("cannot be taken back", self.call("/rxc/desk/invoice", note)[1]["reason"])
        self.schedule("MED 500 comes back", axis="Class", returnable=1, needs_prescription=1, pharmacist_only=1)       # its cure
        self.under("MED 500", "MED 500 comes back")
        self.svc.kept.clear()
        self.assertEqual(self.sell(("MED 500", "Food", -1), stage="return", sale_ref="ret", return_of="INV-0"), (200, {"verdict": "allow"}))
        self.same(self.answers(), REFUSED)

    def test_a_strengths_own_limit_and_its_medicines_count_together(self):
        self.schedule("Cap 40", qty_cap=40)
        self.schedule("Asks for an ID", qty_cap=20, needs_id_number=1)
        self.under("MED", "Asks for an ID")
        self.under("MED 500", "Cap 40")
        self.assertTrue(all("20" in x for x in self.answers(qty=25)))
        self.same(self.answers(qty=5), FREE)                                                    # Ann's ID is on record
        self.assertTrue(all("ID" in x for x in self.answers(qty=5, customer="Bob")))            # Bob's is not

    def test_a_medicine_that_cannot_be_read_is_not_judged(self):
        self.under("MED 500", "Cap")
        self.shop.tables["Item"] = [r for r in self.shop.rows("Item") if r["name"] != "MED"]
        for who in (CASH, PH):
            for route in ("/rxc/front", "/rxc/dispensary"):
                self.assertEqual(self.sell(("MED 500", "Food", 1), route=route, operator=who)[0], 503)
            invoice = desk_body("Sales Invoice", "SI-1", [{"item_code": "MED 500", "item_group": "Food", "stock_qty": 1000}], user=who)
            self.assertEqual(self.call("/rxc/desk/invoice", invoice)[0], 503)

    # ── right as it was: the wrong mend breaks each of these ─────────────────

    def test_a_lighter_strength_on_its_medicines_axis_sells(self):
        self.schedule("POM 2026", axis="Act", **CLASS)
        self.schedule("General 2026", axis="Act", returnable=1)
        self.under("MED", "POM 2026")
        self.under("MED 500", "General 2026")
        self.same(self.answers(), FREE)

    def test_a_medicine_reclassified_follows_its_newer_row(self):
        self.schedule("Old class", axis="Act", **CLASS)
        self.schedule("New class", axis="Act", returnable=1)
        self.under("MED", "Old class")
        self.under("MED", "New class", since="2026-10-01")
        self.same(self.answers(), FREE)
        self.under("MED 500", "Cap")
        self.same(self.answers(), FREE)

    def test_a_free_group_under_a_prescription_group_stays_free(self):
        self.schedule("Free", returnable=1)
        self.group("Medicine", 60, 69, "Class")
        self.group("Vitamins", 61, 62, "Free")
        self.item("VITC")
        self.item("PILL")
        self.same(self.answers("VITC", group="Vitamins"), FREE)
        self.same(self.answers("PILL", group="Medicine"), REFUSED)

    def test_a_medicine_freed_from_its_groups_class_frees_a_strength_with_a_limit_too(self):
        self.schedule("Act class", axis="Act", **CLASS)
        self.schedule("Act free", axis="Act", returnable=1)
        self.group("Medicine", 60, 69, "Act class")
        self.under("MED", "Act free")
        self.under("MED 500", "Cap")
        self.same(self.answers(group="Medicine"), FREE)
        self.assertTrue(all("20" in x for x in self.answers(qty=25, group="Medicine")))

    def test_rows_copied_from_the_medicine_to_its_strengths(self):
        self.under("MED", "Class")
        self.under("MED 500", "Class")
        self.same(self.answers(), REFUSED)


class StrengthsBefore(Strengths):
    """Each of the above, on a site that has not updated."""
    def setUp(self):
        super().setUp()
        self.shop.lacks = {"any_cashier"}


class Limits(Medicines):
    def setUp(self):
        super().setUp()
        self.schedule("Act class", axis="Act", **CLASS)
        self.schedule("Act cap", axis="Act", qty_cap=20)
        self.group("Medicine", 60, 69, "Class")
        self.group("Pain", 61, 66, "Cap")
        self.group("Tablets", 62, 63)

    def capped(self, code, **k):
        self.assertTrue(all("No more than 20" in x or DISP in x or ONLY_PH in x for x in self.answers(code, qty=25, **k)), "the limit still counts")
        self.assertIn("No more than 20", self.answers(code, qty=25, **k)[1 if self.answers(code, **k)[1] == SELLS else 4])

    # ── the ways a limit hid the class ───────────────────────────────────────

    def test_a_limit_on_the_classs_own_axis_keeps_the_class(self):
        for code, rows in (("READ LAST", (("Act class", None), ("Act cap", None))), ("READ FIRST", (("Act cap", None), ("Act class", None))),
                           ("NEWER", (("Act class", "2026-01-01"), ("Act cap", "2026-06-01"))), ("UNDATED", (("Act class", "2026-01-01"), ("Act cap", None)))):
            self.item(code)
            for n, since in rows:
                self.under(code, n, since=since)
            self.same(self.answers(code), REFUSED)
            self.capped(code)
        self.shop.prescription("RX1", "Ann", "NEWER", 1, fills=9)
        self.same(self.answers("NEWER", rx="RX1"), PH_ONLY)

    def test_a_limit_on_an_item_keeps_its_groups_class_on_the_same_axis(self):
        self.group("Acts", 70, 73, "Act class")
        self.item("PILL")
        self.under("PILL", "Act cap")
        self.same(self.answers("PILL", group="Acts"), REFUSED)
        self.capped("PILL", group="Acts")

    def test_a_limit_on_a_strength_keeps_its_medicines_class_on_the_same_axis(self):
        self.under("MED", "Act class")
        self.under("MED 500", "Act cap")
        self.same(self.answers(), REFUSED)
        self.capped("MED 500")

    def test_a_limit_on_a_group_keeps_the_class_of_the_group_above(self):
        self.item("PILL")
        for group in ("Pain", "Tablets"):
            self.same(self.answers("PILL", group=group), REFUSED)
            self.capped("PILL", group=group)

    def test_two_limits_below_the_class_both_count(self):
        self.schedule("Cap 5", qty_cap=5)
        self.shop.rows("Item Group")[-1]["pp_rxc_schedule"] = "Cap 5"             # Tablets
        self.item("PILL")
        self.same(self.answers("PILL", group="Tablets"), REFUSED)
        self.assertIn("No more than 5 ", self.answers("PILL", qty=6, group="Tablets")[4])
        self.assertEqual(self.answers("PILL", qty=6, group="Pain")[4], self.answers("PILL", group="Pain")[4])

    def test_every_box_that_does_not_say_who_may_sell_is_an_addition(self):
        for n, rule in enumerate((dict(dispensary_only=1), dict(needs_id_number=1), dict(needs_directions=1), dict(freq_qty=9), dict(validity_days=9), dict(own_sale_without_rx=1))):
            self.schedule(f"More {n}", axis="Act", **rule)
            self.item(f"M{n}")
            self.under(f"M{n}", "Act class", f"More {n}")
            self.same(self.answers(f"M{n}"), REFUSED)

    # ── a class of general sale, with a limit ────────────────────────────────

    def test_general_sale_with_a_limit_frees_a_group_once_it_says_so(self):
        self.schedule("General sale, 20", qty_cap=20, any_cashier=1)
        self.group("Vitamins", 67, 68, "General sale, 20")
        self.item("VITC")
        self.same(self.answers("VITC", group="Vitamins"), FREE)
        self.capped("VITC", group="Vitamins")
        self.shop.rows(f"{P} Drug Schedule")[-1]["any_cashier"] = 0
        self.same(self.answers("VITC", group="Vitamins"), REFUSED)

    def test_the_tick_on_an_item_frees_it_on_the_classs_axis_alone(self):
        self.schedule("General", qty_cap=20, any_cashier=1)
        self.schedule("General, same axis", axis="Class", qty_cap=20, any_cashier=1)
        for code, name, want in (("I1", "General", REFUSED), ("I2", "General, same axis", FREE)):
            self.item(code)
            self.under(code, name)
            self.same(self.answers(code, group="Medicine"), want)

    def test_any_cashier_at_the_dispensary_alone(self):
        self.schedule("Dispensary", dispensary_only=1, any_cashier=1)
        self.group("Creams", 67, 68, "Dispensary")
        self.item("CREAM 1")
        self.same(self.answers("CREAM 1", group="Creams"), [DISP, SELLS, SELLS] * 2)

    def test_general_sale_with_a_limit_replaces_the_older_class_and_a_strengths(self):
        self.schedule("Act general", axis="Act", qty_cap=20, any_cashier=1)
        self.item("RECL")
        self.under("RECL", "Act class", since="2026-01-01")
        self.under("RECL", "Act general", since="2026-06-01")
        self.under("MED", "Act class")
        self.under("MED 500", "Act general")
        for code in ("RECL", "MED 500"):
            self.same(self.answers(code), FREE)
            self.capped(code)

    def test_an_empty_schedule_is_general_sale_as_it_was(self):
        self.schedule("Free")
        self.group("Vitamins", 67, 68, "Free")
        self.item("VITC")
        self.same(self.answers("VITC", group="Vitamins"), FREE)

    # ── what a limit still gives way to ──────────────────────────────────────

    def test_a_limit_older_than_the_class_on_its_axis_is_replaced(self):
        self.schedule("Act free", axis="Act")
        self.item("LIFTED")
        self.under("LIFTED", "Act cap", since="2026-01-01")
        self.under("LIFTED", "Act free", since="2026-06-01")
        self.same(self.answers("LIFTED", qty=25), FREE)

    def test_a_class_or_a_limit_nearer_the_item_replaces_a_limit_on_its_axis(self):
        self.schedule("Cap 40", axis="Cap", qty_cap=40)
        self.schedule("No cap", axis="Cap")
        self.under("MED", "Cap")
        self.item("MED 100", of="MED")
        self.under("MED 500", "Cap 40")
        self.under("MED 100", "No cap")
        self.same(self.answers(qty=25), FREE)
        self.assertTrue(all("40" in x for x in self.answers(qty=45)))
        self.same(self.answers("MED 100", qty=45), FREE)

    def test_a_limit_above_the_nearest_class_does_not_reach_below_it(self):
        self.schedule("Free")
        self.group("Food supplements", 80, 89, "Cap")
        self.group("Vitamins", 81, 82, "Free")
        self.item("VITC")
        self.same(self.answers("VITC", qty=25, group="Vitamins"), FREE)

    # ── its return boxes ─────────────────────────────────────────────────────

    def back(self, code, group="Food"):
        """A return of one, at the front, at the dispensary and on the Desk."""
        self.svc.kept.clear()
        note = desk_body("Sales Invoice", "SI-9", [{"item_code": code, "item_group": group, "stock_qty": -1000}], is_return=1, against="SI-1")
        got = [self.sell((code, group, -1), route=r, stage="return", sale_ref="ret", return_of="INV-0") for r in ("/rxc/front", "/rxc/dispensary")]
        return [g[1].get("reason") or SELLS for g in (*got, self.call("/rxc/desk/invoice", note))]

    def test_a_medicines_class_decides_a_return_and_its_limit_has_no_say(self):
        self.schedule("Comes back", needs_prescription=1, returnable=1, return_gives_back=1)
        self.schedule("Cap back", qty_cap=20, returnable=1)
        self.schedule("In the book", own_sale_without_rx=1, qty_cap=20)
        for code, rows, want in (("A", ("Comes back", "Act cap"), [SELLS] * 3), ("B", ("Class", "Cap back"), ["cannot be taken back"] * 3),
                                 ("C", ("Cap back",), [SELLS] * 3), ("D", ("Act cap",), ["cannot be taken back"] * 3),
                                 ("E", ("Comes back", "In the book"), ["cannot be taken back"] * 3)):
            self.item(code)
            self.under(code, *rows)
            self.same(self.back(code), want)

    def test_a_limit_does_not_keep_a_returned_fill_from_its_prescription(self):
        self.schedule("Comes back", needs_prescription=1, returnable=1, return_gives_back=1)
        self.item("PILL")
        self.under("PILL", "Comes back", "Act cap")
        self.shop.prescription("RX1", "Ann", "PILL", 1)
        self.assertEqual(self.sell(("PILL", "Food", 1), rx="RX1", sale_ref="s-1"), (200, {"verdict": "allow"}))
        self.shop.booked("s-1", name="INV-1")
        self.assertIn("nothing left", self.sell(("PILL", "Food", 1), rx="RX1", sale_ref="s-2")[1]["reason"])
        self.assertEqual(self.sell(("PILL", "Food", -1), stage="return", sale_ref="r-1", return_of="INV-1"), (200, {"verdict": "allow"}))
        self.shop.booked("", name="INV-2", is_return=1, key="r-1")
        self.assertEqual(self.sell(("PILL", "Food", 1), rx="RX1", sale_ref="s-3"), (200, {"verdict": "allow"}))


class Before(Medicines):
    def test_a_site_that_has_not_updated_is_answered_as_it_was(self):
        self.shop.lacks = {"any_cashier"}
        self.schedule("Act class", axis="Act", **CLASS)
        self.schedule("Act cap", axis="Act", qty_cap=20, returnable=1)
        self.group("Medicine", 60, 69, "Class")
        self.group("Pain", 61, 66, "Cap")
        self.item("PILL")
        self.item("BOTH")
        self.under("BOTH", "Act class", "Act cap")
        self.under("MED", "Act class")
        self.under("MED 500", "Act cap")
        for code, group in (("PILL", "Pain"), ("BOTH", "Food"), ("MED 500", "Food")):
            self.same(self.answers(code, group=group), FREE)
        self.same(self.answers("PILL", group="Medicine"), REFUSED)


if __name__ == "__main__":
    unittest.main()

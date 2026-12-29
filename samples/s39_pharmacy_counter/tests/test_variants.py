"""S39, a medicine sold in strengths (1.4.6): a strength (a variant) with a schedule of its own still follows its medicine (the
template), through the whole service: the front's till, the dispensary's and a Sales Invoice in Desk, for a cashier and for a
pharmacist. Up to 1.4.5 the service read a template only for a variant with no row, so a limit given to one strength took its
medicine's prescription check away. The other set-ups here are right as they were, and the wrong mend (adding up every row, or
reading every group above) breaks them."""
import unittest

from test_service import NOW, P, Base, desk_body, till_body

CLASS = dict(needs_prescription=1, pharmacist_only=1, validity_days=90, returnable=0, return_gives_back=1)
PH, CASH = "ph@shop", "cash@shop"
SELLS, ONLY_PH, DISP, NEEDS_RX = "sells", "Only a pharmacist", "Sell this at the dispensary", "needs a prescription"
#        a cashier: front, dispensary, Desk · a pharmacist: the same
REFUSED = [DISP, ONLY_PH, ONLY_PH, DISP, NEEDS_RX, NEEDS_RX]        # a prescription medicine, no prescription named
FREE = [SELLS] * 6
PH_ONLY = [DISP, ONLY_PH, ONLY_PH, DISP, SELLS, SELLS]


class Strengths(Base):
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


if __name__ == "__main__":
    unittest.main()

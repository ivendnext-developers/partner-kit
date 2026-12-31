"""S39 1.6.0, one medicine in place of another: what makes two medicines the same, the shop's *Item Alternative* rows kept in
step with it, a pharmacist who sells one in place of the one prescribed, and its dose at the scan."""
import json
import unittest

from test_service import CONF, NOW, P, Base, app, desk_body, rxrules, scan_body, sign, till_body   # it sets the path
import substitutes as S

ALT = "Item Alternative"
FACTS = dict(pp_rxc_ingredients="Amoxicillin", pp_rxc_strength="500 mg", pp_rxc_form="Capsule")


class Facts(unittest.TestCase):
    def same(self, a, b):
        self.assertIsNotNone(S.key(*a))
        self.assertEqual(S.key(*a), S.key(*b))

    def other(self, a, b):
        self.assertNotEqual(S.key(*a), S.key(*b))

    def test_the_ways_people_type_one_thing(self):
        self.same(("Amoxicillin", "500 mg", "Capsule"), (" amoxicillin ", "500MG", "capsule"))
        self.same(("Paracetamol", "1 g", "Tablet"), ("Paracetamol", "1000 mg", "Tablet"))
        self.same(("Digoxin", "0.125 mg", "Tablet"), ("Digoxin", "125 µg", "Tablet"))
        self.same(("Ibuprofen", "0,5 g", "Tablet"), ("Ibuprofen", "500 mg", "Tablet"))
        self.same(("أموكسيسيلين", "٥٠٠ مجم", "كبسولة"), ("اموكسيسيلين", "500 مجم", "كبسوله"))

    def test_two_ingredients_in_either_order_keep_their_own_strengths(self):
        a = ("Amoxicillin + Clavulanic acid", "875 mg + 125 mg", "Tablet")
        self.same(a, ("Clavulanic acid; Amoxicillin", "125 mg/875 mg", "Tablet"))
        self.same(a, ("Amoxicillin/Clavulanic acid", "875/125 mg", "Tablet"))
        self.other(a, ("Clavulanic acid + Amoxicillin", "875 mg + 125 mg", "Tablet"))
        self.other(a, ("Amoxicillin", "875 mg", "Tablet"))

    def test_strengths_that_cannot_be_told_apart_match_in_the_same_order_alone(self):
        for typed in ("10/20 mg/5 ml", "10 mg, 20 mg", "10 mg - 20 mg", "10 mg and 20 mg", "10 مجم و 20 مجم"):
            self.same(("A + B", typed, "Syrup"), ("a+b", typed, "syrup"))
            self.other(("A + B", typed, "Syrup"), ("B + A", typed, "Syrup"))

    def test_what_can_be_read_two_ways_is_never_a_match_by_guess(self):
        for typed in ("1,000 mg", "1.000 mg"):
            self.other(("Paracetamol", typed, "Tablet"), ("Paracetamol", "1 mg", "Tablet"))
        self.same(("Paracetamol", "1,000 mg", "Tablet"), ("Paracetamol", "1,000mg", "Tablet"))

    def test_each_fact_counts_and_a_missing_one_matches_nothing(self):
        a = ("Amoxicillin", "500 mg", "Capsule", "Pack")
        for b in (("Ampicillin", "500 mg", "Capsule", "Pack"), ("Amoxicillin", "250 mg", "Capsule", "Pack"),
                  ("Amoxicillin", "500 mg", "Suspension", "Pack"), ("Amoxicillin", "500 mg", "Capsule", "Nos")):
            self.other(a, b)
        # one strength for two ingredients does not say whose it is
        self.assertIsNone(S.key("Amoxicillin + Clavulanic acid", "1 g", "Tablet"))
        for b in (("", "500 mg", "Capsule"), ("Amoxicillin", None, "Capsule"), ("Amoxicillin", "500 mg", "  "), (" + ", "500 mg", "Capsule")):
            self.assertIsNone(S.key(*b))


class Medicines(Base):
    def setUp(self):
        super().setUp()
        self.svc = app.Service(dict(CONF, IVN_SECRET_DOSE="secret-dose"), api=self.shop, now=lambda: NOW)
        self.shop.tables["Item"] = [r for r in self.shop.rows("Item") if r["name"] != "AMOX"]
        for code in ("AMOX", "AMOX-B", "AMOX-C"):
            self.med(code, item_group="Rx")

    def med(self, code, **k):
        return self.shop.add("Item", **{**dict(name=code, stock_uom="Nos", variant_of=None, has_variants=0, disabled=0, is_stock_item=1,
                                               is_sales_item=1, allow_alternative_item=0), **FACTS, **k})

    def item(self, code):
        return next(r for r in self.shop.rows("Item") if r["name"] == code)

    def pairs(self, ours=True):
        return sorted((r["item_code"], r["alternative_item_code"]) for r in self.shop.rows(ALT) if bool(r.get("pp_rxc_matched")) == ours)


ALL = [("AMOX", "AMOX-B"), ("AMOX", "AMOX-C"), ("AMOX-B", "AMOX-C")]


class Match(Medicines):
    def test_every_pair_becomes_one_two_way_row_marked_as_the_apps(self):
        self.assertEqual(app.scheduled(self.svc, "match", 300), {"-": 6})          # three items ticked, three rows
        self.assertEqual(self.pairs(), ALL)
        self.assertTrue(all(r["two_way"] == 1 and r["custom_match_factor"] == 100 for r in self.shop.rows(ALT)))
        self.assertEqual([self.item(c).get("allow_alternative_item") for c in ("AMOX", "AMOX-B", "AMOX-C", "PARA")], [1, 1, 1, None])
        self.shop.calls.clear()
        self.assertEqual(self.svc.match(self.svc.shop), 0)                         # a second pass writes nothing
        self.assertFalse([c for c in self.shop.calls if c[0] in ("insert", "update", "delete")])

    def test_a_fact_changed_or_an_item_disabled_takes_the_apps_rows_away(self):
        self.svc.match(self.svc.shop)
        self.item("AMOX-B")["pp_rxc_strength"] = "250 mg"
        self.item("AMOX-C")["disabled"] = 1
        self.svc.match(self.svc.shop)
        self.assertEqual(self.pairs(), [])

    def test_the_last_facts_cleared_take_the_last_rows_away(self):
        self.svc.match(self.svc.shop)
        for c in ("AMOX", "AMOX-B", "AMOX-C"):
            self.item(c)["pp_rxc_ingredients"] = ""
        self.svc.match(self.svc.shop)
        self.assertEqual(self.shop.rows(ALT), [])

    def test_a_row_somebody_typed_is_never_touched_nor_doubled(self):
        mine = dict(name="HAND-1", item_code="AMOX-B", alternative_item_code="AMOX", two_way=0, pp_rxc_matched=0)
        other = dict(name="HAND-2", item_code="BREAD", alternative_item_code="PARA", two_way=1, pp_rxc_matched=0)
        for r in (mine, other):
            self.shop.add(ALT, **r)
        self.svc.match(self.svc.shop)
        self.assertEqual(self.pairs(), ALL[1:])
        self.assertEqual([r for r in self.shop.rows(ALT) if r["name"].startswith("HAND")], [mine, other])

    def test_what_the_till_does_not_sell_is_no_alternative(self):
        self.med("TEMPLATE", has_variants=1)
        self.med("NOT-SOLD", is_sales_item=0)
        self.med("SERVICE", is_stock_item=0)
        self.med("BLANK", pp_rxc_form="")
        self.svc.match(self.svc.shop)
        self.assertEqual(self.pairs(), ALL)

    def test_a_variant_takes_the_facts_of_its_template(self):
        self.med("PEN", has_variants=1, pp_rxc_strength="", pp_rxc_form="Capsule")
        self.med("PEN-500", variant_of="PEN", pp_rxc_ingredients="", pp_rxc_form="")
        self.svc.match(self.svc.shop)
        self.assertIn(("AMOX", "PEN-500"), self.pairs())

    def test_an_item_the_site_refuses_to_save_holds_up_no_other(self):
        update = self.shop.update

        def refuse(url, key, doctype, name, values, timeout=None):
            if name == "AMOX-B":
                raise app.ShopUnreadable("the shop answered 417", 417)
            return update(url, key, doctype, name, values, timeout)
        self.shop.update = refuse
        self.svc.match(self.svc.shop)
        self.assertEqual(self.pairs(), [("AMOX", "AMOX-C")])

    def test_a_site_that_has_not_updated_is_left_alone(self):
        self.shop.lacks = {"pp_rxc_ingredients", "pp_rxc_form", "pp_rxc_matched", "substitution_allowed"}
        self.assertEqual(self.svc.match(self.svc.shop), 0)
        self.assertEqual(self.shop.rows(ALT), [])

    def test_a_long_list_is_read_whole(self):
        kept, app.MATCH_PAGE = app.MATCH_PAGE, 2
        try:
            self.svc.match(self.svc.shop)
            self.assertEqual(self.pairs(), ALL)
            self.assertEqual(self.svc.match(self.svc.shop), 0)
        finally:
            app.MATCH_PAGE = kept


class InPlaceOf(Medicines):
    """The prescription names AMOX; the pharmacist sells AMOX-B."""
    def setUp(self):
        super().setUp()
        self.schedule = next(r for r in self.shop.rows(f"{P} Drug Schedule") if r["name"] == "POM")
        self.schedule["substitution_allowed"] = 1
        self.shop.prescription("RX1", "Ann", "AMOX", 21, directions="1 capsule three times a day")

    def pay(self, *lines, ref="s1", **k):
        self.svc.kept.clear()
        code, out = self.call("/rxc/dispensary", till_body([(c, "Rx", q) for c, q in lines], rx="RX1", sale_ref=ref, **k))
        self.assertEqual(code, 200, out)
        return out["verdict"] if out["verdict"] == "allow" else out["reason"]

    def test_a_pharmacist_sells_it_and_the_dispensing_keeps_both_names(self):
        self.assertEqual(self.pay(("AMOX-B", 21)), "allow")
        d = self.shop.dispensings()[0]
        self.assertEqual(d["summary"], "AMOX-B 21 in place of AMOX (RX1)")
        self.assertEqual(json.loads(d["lines_json"])["lines"][0]["for"], "AMOX")
        self.assertEqual(d["directions"], "AMOX-B: 1 capsule three times a day")

    def test_the_two_use_up_one_prescription(self):
        self.assertEqual(self.pay(("AMOX-B", 20)), "allow")
        self.shop.booked("s1")
        self.assertIn("has only 1 of this left", self.pay(("AMOX", 2), ref="s2"))
        self.assertEqual(self.pay(("AMOX", 1), ref="s2"), "allow")
        self.shop.booked("s2")
        self.assertIn("nothing left", self.pay(("AMOX-C", 1), ref="s3"))

    def test_both_in_one_sale_are_counted_together(self):
        self.assertIn("has only 21 of this left", self.pay(("AMOX", 11), ("AMOX-B", 11)))
        self.assertEqual(self.pay(("AMOX", 10), ("AMOX-B", 11)), "allow")

    def test_off_by_default_and_every_prescription_class_must_allow_it(self):
        self.shop.add(f"{P} Drug Schedule", name="POM2", axis="Second", needs_prescription=1)
        self.shop.add(f"{P} Item Schedule", parent="AMOX-C", schedule="POM", effective_from=None)
        self.shop.add(f"{P} Item Schedule", parent="AMOX-C", schedule="POM2", effective_from=None)
        said = "is not the one prescribed, and its drug schedule allows no other maker's."
        self.assertIn(said, self.pay(("AMOX-C", 1)))
        self.schedule["substitution_allowed"] = 0
        self.assertIn(said, self.pay(("AMOX-B", 1)))

    def test_the_medicine_prescribed_may_be_the_one_that_allows_none(self):
        self.shop.add(f"{P} Drug Schedule", name="SAME", axis="Brand", needs_prescription=1, substitution_allowed=0)
        self.shop.add(f"{P} Item Schedule", parent="AMOX", schedule="SAME", effective_from=None)
        self.assertIn("allows no other maker's", self.pay(("AMOX-B", 1)))
        self.assertEqual(self.scan("AMOX-B"), {"verdict": "allow"})
        self.assertEqual(self.pay(("AMOX", 1)), "allow")

    def test_the_cap_of_a_sale_counts_both_makers(self):
        self.schedule["qty_cap"] = 10
        self.assertIn("No more than 10 may be sold at once", self.pay(("AMOX", 10), ("AMOX-B", 10)))
        self.assertEqual(self.pay(("AMOX", 5), ("AMOX-B", 5)), "allow")

    def test_the_newest_prescription_gives_the_dose_whichever_maker_it_names(self):
        self.shop.prescription("OLD", "Ann", "AMOX-B", 7, written="2026-06-01", directions="once a day")
        self.assertEqual(self.scan("AMOX-B")["line_attributes"][0]["value"], "1 capsule three times a day")
        self.shop.prescription("NEW", "Ann", "AMOX-B", 7, written="2026-10-21", directions="twice a day")
        got = self.scan("AMOX-B")
        self.assertEqual((got["line_attributes"][0]["value"], "In place of" in got["message"]), ("twice a day", False))

    def test_a_site_that_has_not_updated_is_answered_as_before(self):
        self.shop.lacks = {"pp_rxc_ingredients", "pp_rxc_form", "substitution_allowed"}
        self.assertIn("is not on the prescription this sale names", self.pay(("AMOX-B", 1)))
        self.assertEqual(self.pay(("AMOX", 1)), "allow")
        self.assertEqual(self.scan("AMOX-B"), {"verdict": "allow"})

    def test_another_medicine_is_never_sold_in_its_place(self):
        self.item("AMOX-B")["pp_rxc_strength"] = "250 mg"
        self.assertIn("is not on the prescription", self.pay(("AMOX-B", 1)))
        self.item("AMOX-B").update(pp_rxc_strength="500 mg", pp_rxc_form="")
        self.assertIn("is not on the prescription", self.pay(("AMOX-B", 1)))

    def test_only_a_pharmacist_even_where_any_cashier_may_fill_the_prescription(self):
        self.schedule["pharmacist_only"] = 0
        self.assertEqual(self.pay(("AMOX", 1), operator="cash@shop"), "allow")
        self.assertEqual(self.pay(("AMOX-B", 1), operator="cash@shop", ref="s2"),
                         "Line 1: AMOX-B: Only a pharmacist may sell this in place of AMOX.")
        self.shop.sent(items=(("AMOX-B", 5),))              # a pharmacist rang it and sent it to this till
        self.assertEqual(self.pay(("AMOX-B", 5), operator="cash@shop", ref="s3"), "allow")
        self.assertEqual(self.shop.dispensings()[-1]["pharmacist_name"], "P. Pharmacist")
        self.assertIn("in place of AMOX", self.pay(("AMOX-B", 6), operator="cash@shop", ref="s3"))

    def test_its_return_gives_back_the_medicine_prescribed(self):
        self.schedule["returnable"] = 1
        self.assertEqual(self.pay(("AMOX-B", 21)), "allow")
        self.shop.booked("s1", name="INV-A")
        self.assertEqual(self.pay(("AMOX-B", -21), stage="return", return_of="INV-A", ref="r1"), "allow")
        self.shop.booked("", name="RET-A", is_return=1, key="r1")
        self.assertEqual(self.pay(("AMOX", 21), ref="s2"), "allow")

    def test_the_desk_follows_the_same_rule(self):
        body = desk_body("Sales Invoice", "SI-1", [{"item_code": "AMOX-B", "item_group": "Rx", "stock_qty": 21000}], rx="RX1")
        self.assertEqual(self.call("/rxc/desk/invoice", body)[1], {"verdict": "fill", "fields": {"pp_rxc_rx_date": "2026-10-20"}})

    def test_a_medicine_that_is_prescribed_makes_no_new_read(self):
        self.pay(("AMOX", 1))
        self.assertFalse([c for c in self.shop.calls if c[0] == "list" and "pp_rxc_ingredients" in c[3]])

    def scan(self, code):
        raw = json.dumps(scan_body(code)).encode()
        return self.svc.handle("POST", "/rxc/dose", sign(raw, "secret-dose"), raw)[1]

    def test_the_scan_fills_its_dose_and_names_the_medicine_prescribed(self):
        self.item("AMOX")["item_name"] = "Amoxil 500 mg"          # the box names the medicine and the number on the paper
        self.assertEqual(self.scan("AMOX-B"), {
            "verdict": "notice", "message": "In place of Amoxil 500 mg. Directions from prescription PAPER-RX1 of 20 Oct 2026, Dr Who.",
            "line_attributes": [{"name": rxrules.DOSE, "value": "1 capsule three times a day"}]})
        self.assertEqual(self.scan("PARA"), {"verdict": "allow"})
        self.svc.kept.clear()
        self.schedule["substitution_allowed"] = 0
        self.assertEqual(self.scan("AMOX-B"), {"verdict": "allow"})


if __name__ == "__main__":
    unittest.main()

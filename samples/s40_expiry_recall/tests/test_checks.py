"""S40's two document checks against the stand-in shop: the goods receipt (shelf life, the pack's expiry, the Letter of
Undertaking, the supplier's number, the ERP's own receipts) and the stock entry (a disposal needs the regulator's visit).

    python3 -m unittest discover -s samples/s40_expiry_recall/tests -p 'test_*.py'
"""

import copy
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakeshop import DISP, QUAR, FakeTenant, call, check_body, day, service  # noqa: E402

import app  # noqa: E402
import recall  # noqa: E402


def receipt(lines, **kw):
    out = {"name": "PR-9", "supplier": "Dawa Ltd", "posting_date": day(0), "is_return": 0,
           "supplier_delivery_note": "INV-4471", "items": []}
    out.update(kw)
    for ln in lines:
        out["items"].append(dict({"item_code": "PARA", "qty": 10000, "batch_no": None, "serial_and_batch_bundle": None,
                                  "pp_rcl_pack_expiry": None, "pp_rcl_lou_days": None}, **ln))
    return out


class Receipt(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.svc = service(self.shop)

    def check(self, fields, user="receiver@shop"):
        code, out = call(self.svc, "/check/receipt", check_body("Purchase Receipt", fields, user))
        self.assertEqual(code, 200)
        return out

    def add_lot(self, name, item, expiry, made=None):
        self.shop.lots[name] = {"item": item, "expiry_date": expiry, "manufacturing_date": made, "disabled": 0,
                                "batch_qty": 0, "modified": "x"}

    def test_c1_a_lot_with_a_long_life_passes(self):
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-B"}])), {"verdict": "allow"})

    def test_c2_a_short_dated_lot_is_refused(self):
        out = self.check(receipt([{"batch_no": "PARA-A"}]))
        self.assertEqual(out["verdict"], "refuse")
        self.assertIn("lot PARA-A has 30 days left, under 180", out["reason"])
        self.assertLessEqual(len(out["reason"]), 140)

    def test_c3_a_letter_of_undertaking_is_its_days_on_the_line(self):
        """The walk (PH-AF2B A1): one box in the grid, the days the letter names; no tick to find first."""
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-A", "pp_rcl_lou_days": 30}])), {"verdict": "allow"})
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-A", "pp_rcl_lou": 1, "pp_rcl_lou_days": 30}])),
                         {"verdict": "allow"})

    def test_c4_a_letter_of_undertaking_for_more_days_than_the_lot_has_is_refused(self):
        out = self.check(receipt([{"batch_no": "PARA-A", "pp_rcl_lou_days": 60}]))
        self.assertIn("the Letter of Undertaking accepts 60", out["reason"])

    def test_c5_a_tick_with_no_days_is_no_letter(self):
        out = self.check(receipt([{"batch_no": "PARA-A", "pp_rcl_lou": 1, "pp_rcl_lou_days": 0}]))
        self.assertIn("fill Letter of Undertaking (days), or reject.", out["reason"])

    def test_c6_an_expired_lot_is_refused_even_exempt_or_with_a_letter(self):
        self.shop.items["TRAM"]["pp_rcl_shelf_life_exempt"] = 1
        out = self.check(receipt([{"item_code": "TRAM", "batch_no": "TRAM-X", "pp_rcl_lou_days": 1}]))
        self.assertIn("lot TRAM-X expired on", out["reason"])

    def test_c7_an_exempt_item_skips_the_minimum(self):
        self.shop.items["PARA"]["pp_rcl_shelf_life_exempt"] = 1
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-A"}])), {"verdict": "allow"})

    def test_c8_the_items_own_minimum_wins(self):
        self.shop.items["PARA"]["pp_rcl_min_shelf_days"] = 20
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-A"}])), {"verdict": "allow"})

    def test_c9_the_lots_own_expiry_is_judged_when_no_pack_date_is_typed(self):
        """The Handheld walk (PH-AF2B A5): the Handheld has no Pack expiry box and the lot holds its date, so a blank pack
        date asks for nothing, whatever the item's shelf life or the lot's made date."""
        for lot, made in (("AMOX-G", day(0)), ("AMOX-E", day(-10)), ("AMOX-H", None)):     # worked out, edited, no made date
            self.add_lot(lot, "AMOX", day(730), made)
            self.assertEqual(self.check(receipt([{"item_code": "AMOX", "batch_no": lot}])), {"verdict": "allow"}, lot)
        self.add_lot("AMOX-S", "AMOX", day(30), day(-700))
        self.assertIn("lot AMOX-S has 30 days left", self.check(receipt([{"item_code": "AMOX", "batch_no": "AMOX-S"}]))["reason"])

    def test_c9b_a_handheld_receipt_is_allowed(self):
        """What the Handheld sends (PH-AF2B A5): the lot in a bundle, no Pack expiry, the supplier's number typed."""
        self.add_lot("CD-GIN", "TRAM", day(540), day(0))
        self.shop.bundles.append({"name": "HH-1", "voucher_type": "Purchase Receipt", "voucher_no": "PR-HH", "warehouse": DISP,
                                  "docstatus": 0, "is_cancelled": 0, "entries": [{"batch_no": "CD-GIN", "qty": 5}]})
        line = {"item_code": "TRAM", "qty": 5000, "serial_and_batch_bundle": "HH-1"}
        line.pop("pp_rcl_pack_expiry", None)
        fields = receipt([line])
        for row in fields["items"]:
            row.pop("pp_rcl_pack_expiry"), row.pop("pp_rcl_lou_days")
        self.assertEqual(self.check(fields), {"verdict": "allow"})

    def test_c9d_a_backdated_receipt_counts_from_today(self):
        out = self.check(receipt([{"item_code": "TRAM", "batch_no": "TRAM-X"}], posting_date=day(-400)))
        self.assertIn("lot TRAM-X expired on", out["reason"])
        self.assertIn("30 days left", self.check(receipt([{"batch_no": "PARA-A"}], posting_date=day(-300)))["reason"])

    def test_c9e_a_line_rejected_whole_is_not_judged(self):
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-A", "qty": 0, "rejected_qty": 10000}])),
                         {"verdict": "allow"})

    def test_c9f_a_tick_left_on_a_long_dated_lot_asks_for_nothing(self):
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-B", "pp_rcl_lou": 1, "pp_rcl_lou_days": 0}])),
                         {"verdict": "allow"})

    def test_c9h_the_erps_receipt_is_never_asked_for_a_pack_date_and_still_flags_an_expired_lot(self):
        out = self.check(receipt([{"item_code": "TRAM", "batch_no": "TRAM-X"}]), user="sap@shop")
        self.assertIn("expired on", out["fields"]["pp_rcl_short_dated"])
        self.add_lot("AMOX-G", "AMOX", day(30), day(-700))
        out = self.check(receipt([{"item_code": "AMOX", "batch_no": "AMOX-G"}]), user="sap@shop")
        self.assertIn("30 days left", out["fields"]["pp_rcl_short_dated"])

    def test_c9g_the_erp_user_is_matched_whatever_its_case(self):
        out = self.check(receipt([{"batch_no": "PARA-A"}]), user="SAP@Shop")
        self.assertEqual(out["verdict"], "fill")

    def test_c10_a_pack_expiry_that_differs_from_the_lot_is_refused(self):
        out = self.check(receipt([{"batch_no": "PARA-B", "pp_rcl_pack_expiry": day(200)}]))
        self.assertIn("the pack says", out["reason"])

    def test_c11_a_line_with_no_lot_or_a_lot_with_no_expiry_is_refused(self):
        self.assertIn("name the lot of PARA", self.check(receipt([{}]))["reason"])
        self.assertIn("lot AMOX-N has no expiry date", self.check(receipt([{"item_code": "AMOX", "batch_no": "AMOX-N"}]))["reason"])

    def test_c12_the_bundles_lots_are_judged(self):
        out = self.check(receipt([{"serial_and_batch_bundle": "B11"}]))       # PARA-B and PARA-A, a draft bundle
        self.assertIn("lot PARA-A has 30 days left", out["reason"])

    def test_c13_an_item_with_no_expiry_date_is_not_judged(self):
        self.assertEqual(self.check(receipt([{"item_code": "SOAP", "batch_no": "SOAP-N"}])), {"verdict": "allow"})

    def test_c14_the_suppliers_number_is_required_when_the_settings_say_so(self):
        out = self.check(receipt([{"batch_no": "PARA-B"}], supplier_delivery_note=""))
        self.assertIn("Supplier Delivery Note", out["reason"])
        self.shop.settings["supplier_note_required"] = 0
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-B"}], supplier_delivery_note="")), {"verdict": "allow"})

    def test_c14b_a_short_dated_lot_comes_before_the_missing_suppliers_number(self):
        """The check's title is *Goods receipt check*: the reason shown is the shelf-life one, the note after it."""
        out = self.check(receipt([{"batch_no": "PARA-A"}], supplier_delivery_note=""))
        self.assertTrue(out["reason"].startswith("Row 1: lot PARA-A has 30 days left"), out["reason"])
        self.assertLessEqual(len(out["reason"]), 140)

    def test_c14d_the_short_dated_reason_names_the_box_whole_with_a_walk_length_lot(self):
        """The Kenyan walk's lot names run to 21 characters: the reason must arrive whole, naming the box to fill."""
        self.add_lot("RX-001-SHD-20261202b", "PARA", day(120), day(-200))
        out = self.check(receipt([{"batch_no": "RX-001-SHD-20261202b"}]))
        self.assertEqual(out["reason"], "Row 1: lot RX-001-SHD-20261202b has 120 days left, under 180: fill Letter of "
                                        "Undertaking (days), or reject.")

    def test_c14c_every_reason_that_fits_is_shown_never_a_bare_plus_one_more(self):
        """Both walks (PH-AF2B A1, A5) met *(+1 more)* with no way to open it: two reasons that fit are both shown,
        and only what does not fit is counted."""
        out = self.check(receipt([{"item_code": "AMOX"}], supplier_delivery_note=""))
        self.assertEqual(out["reason"], "Row 1: name the lot of AMOX in Batch No. Type the supplier's invoice number in "
                                        "Supplier Delivery Note.")
        out = self.check(receipt([{"batch_no": "PARA-A"}, {"batch_no": "PARA-A"}, {"item_code": "AMOX"}],
                                 supplier_delivery_note=""))
        self.assertTrue(out["reason"].startswith("Row 1: lot PARA-A has 30 days left"), out["reason"])
        self.assertRegex(out["reason"], r"\(\+[123] more\)$")
        self.assertLessEqual(len(out["reason"]), 140)

    def test_c15_a_return_is_not_judged_for_shelf_life(self):
        self.assertEqual(self.check(receipt([{"batch_no": "TRAM-X", "item_code": "TRAM"}], is_return=1)),
                         {"verdict": "allow"})

    def test_c16_the_erps_own_receipt_is_flagged_never_refused(self):
        out = self.check(receipt([{"batch_no": "PARA-A"}, {"item_code": "TRAM", "batch_no": "TRAM-X"}]), user="sap@shop")
        self.assertEqual(out["verdict"], "fill")
        v = out["fields"]["pp_rcl_short_dated"]
        self.assertTrue(v.startswith("Row 1: lot PARA-A has 30 days left") and v.endswith("Row 2: lot TRAM-X expired on "
                                                                                          "2026-10-19."), v)
        self.assertLessEqual(len(v), 140)
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-B"}]), user="sap@shop"), {"verdict": "allow"})

    def test_c18_no_settings_allows(self):
        self.shop.settings = None
        self.assertEqual(self.check(receipt([{"batch_no": "PARA-A"}])), {"verdict": "allow"})

    def test_c18b_ticks_left_off_ask_for_no_supplier_number(self):
        self.shop.settings.pop("supplier_note_required")
        self.add_lot("AMOX-E", "AMOX", day(730), day(-10))
        self.assertEqual(self.check(receipt([{"item_code": "AMOX", "batch_no": "AMOX-E"}], supplier_delivery_note="")),
                         {"verdict": "allow"})

    def test_c20_a_line_whose_item_is_not_known_is_never_let_through(self):
        out = recall.judge_receipt(receipt([{"item_code": None, "batch_no": "PARA-B"}]), {}, {}, {}, {}, datetime.date(2026, 10, 22))
        self.assertIn("could not read item", out[0])

    def test_c19_a_check_must_be_signed_with_its_own_secret(self):
        raw = check_body("Purchase Receipt", receipt([{"batch_no": "PARA-A"}]))
        self.assertEqual(call(self.svc, "/check/receipt", raw, "s40-block")[0], 401)


def entry(lines, **kw):
    out = {"name": "STE-9", "purpose": "Material Issue", "posting_date": day(0), "pp_rcl_disposal_record": None,
           "items": []}
    out.update(kw)
    for ln in lines:
        out["items"].append(dict({"item_code": "TRAM", "qty": 4000, "s_warehouse": QUAR, "batch_no": "TRAM-X",
                                  "serial_and_batch_bundle": None}, **ln))
    return out


VISIT = {"workflow_state": "PP RCL Visit recorded", "officer_name": "J. Mwangi", "authority": "PPB",
         "visit_date": day(0), "signed_form": "/private/files/ppb-form.pdf", "store": QUAR, "reason": "Expired",
         "lines": [{"item": "TRAM", "batch": "TRAM-X", "qty": 4}]}


class Disposal(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.svc = service(self.shop)

    def check(self, fields):
        code, out = call(self.svc, "/check/disposal", check_body("Stock Entry", fields))
        self.assertEqual(code, 200)
        return out

    def test_d1_a_controlled_disposal_with_no_record_is_refused(self):
        out = self.check(entry([{}]))
        self.assertEqual(out["verdict"], "refuse")
        self.assertIn("only with the regulator's visit", out["reason"])

    def test_d2_a_record_whose_visit_is_not_recorded_is_refused(self):
        self.shop.put_own("Disposal Record", "DSP-00001", dict(VISIT, workflow_state="PP RCL Draft"))
        self.assertIn("no regulator's visit", self.check(entry([{}], pp_rcl_disposal_record="DSP-00001"))["reason"])
        self.shop.put_own("Disposal Record", "DSP-00002", dict(VISIT, signed_form=""))
        self.assertIn("no regulator's visit", self.check(entry([{}], pp_rcl_disposal_record="DSP-00002"))["reason"])

    def test_d3_a_recorded_visit_that_covers_the_lot_lets_it_through(self):
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))
        self.assertEqual(self.check(entry([{}], pp_rcl_disposal_record="DSP-00001")), {"verdict": "allow"})

    def test_d4_a_record_that_does_not_cover_the_quantity_or_the_lot_is_refused(self):
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))
        self.assertIn("does not cover TRAM lot TRAM-X x 5",
                      self.check(entry([{"qty": 5000}], pp_rcl_disposal_record="DSP-00001"))["reason"])
        self.assertIn("does not cover", self.check(entry([{}, {}], pp_rcl_disposal_record="DSP-00001"))["reason"])

    def test_d5_an_item_without_the_schedule_field_is_refused_loudly(self):
        for item in self.shop.items.values():
            del item["pp_rxc_schedules"]
        out = self.check(entry([{}]))
        self.assertEqual(out["verdict"], "refuse")
        self.assertIn("cannot read TRAM's schedules (no field pp_rxc_schedules)", out["reason"])

    def test_d6_an_expired_lot_issued_from_the_dispensary_is_a_disposal_too(self):
        self.assertEqual(self.check(entry([{"s_warehouse": DISP}]))["verdict"], "refuse")

    def test_d7_a_disabled_lot_issued_anywhere_is_a_disposal(self):
        self.shop.lots["TRAM-A"]["disabled"] = 1
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}]))["verdict"], "refuse")

    def test_d8_a_transfer_of_good_stock_between_stores_and_into_quarantine_and_a_receipt_are_allowed(self):
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "t_warehouse": "Front - ICG", "batch_no": "TRAM-A"}],
                                          purpose="Material Transfer")), {"verdict": "allow"})
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "t_warehouse": QUAR, "batch_no": "TRAM-X"}],
                                          purpose="Material Transfer")), {"verdict": "allow"})
        n = len(self.shop.reads)
        self.assertEqual(self.check(entry([{"s_warehouse": None, "t_warehouse": DISP}], purpose="Material Receipt")),
                         {"verdict": "allow"})
        self.assertEqual([r[1] for r in self.shop.reads[n:]], ["PP RCL Settings"])   # a Desk receipt: the settings only

    def test_d7b_a_recalled_lot_moved_to_a_selling_store_is_left_to_the_tills_own_refusal(self):
        # the till refuses a recalled lot's move anywhere but a quarantine store, in words that say so; the
        # app adds no second sentence about a disposal. An issue of it is still a disposal (d7), an expired lot still is
        self.shop.lots["TRAM-A"]["disabled"] = 1
        for src in (DISP, QUAR):
            self.assertEqual(self.check(entry([{"s_warehouse": src, "t_warehouse": "Front - ICG", "batch_no": "TRAM-A"}],
                                              purpose="Material Transfer")), {"verdict": "allow"}, src)
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "t_warehouse": QUAR, "batch_no": "TRAM-A"}],
                                          purpose="Material Transfer")), {"verdict": "allow"})
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}]))["verdict"], "refuse")
        self.assertEqual(self.check(entry([{"t_warehouse": DISP}], purpose="Material Transfer"))["verdict"], "refuse")

    def test_d8b_any_issue_of_a_witnessed_item_is_a_disposal_damaged_good_stock_too(self):
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}]))["verdict"], "refuse")

    def test_d8c_stock_leaving_quarantine_for_anywhere_else_is_a_disposal_whatever_the_purpose(self):
        for purpose, t in (("Material Transfer", DISP), ("Material Transfer", "Scrap - ICG"), ("Repack", None)):
            self.assertEqual(self.check(entry([{"t_warehouse": t}], purpose=purpose))["verdict"], "refuse", purpose)
        self.assertEqual(self.check(entry([{"t_warehouse": "Quarantine 2 - ICG"}], purpose="Material Transfer")),
                         {"verdict": "allow"})                             # between quarantine stores

    def test_d8d_one_visit_covers_its_lines_once(self):
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))
        self.assertEqual(self.check(entry([{}], pp_rcl_disposal_record="DSP-00001")), {"verdict": "allow"})
        self.shop.entries.append({"name": "STE-1", "docstatus": 1, "pp_rcl_disposal_record": "DSP-00001",
                                  "item_code": "TRAM", "batch_no": "TRAM-X", "transfer_qty": 4.0,
                                  "serial_and_batch_bundle": None})
        out = self.check(entry([{}], pp_rcl_disposal_record="DSP-00001"))
        self.assertIn("does not cover TRAM lot TRAM-X x 4", out["reason"])

    def test_d8e_the_record_is_for_the_lines_store_and_its_visit_not_after_the_disposal(self):
        self.shop.put_own("Disposal Record", "DSP-00001", dict(VISIT, store=DISP))
        self.assertIn("is for", self.check(entry([{}], pp_rcl_disposal_record="DSP-00001"))["reason"])
        self.shop.put_own("Disposal Record", "DSP-00002", dict(VISIT, visit_date=day(3)))
        self.assertIn("after this disposal", self.check(entry([{}], pp_rcl_disposal_record="DSP-00002"))["reason"])

    def test_d8f_records_not_locked_refuse_every_disposal(self):
        self.shop.lock_rule_on = False
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))
        self.assertIn("switch on the save rule",
                      self.check(entry([{}], pp_rcl_disposal_record="DSP-00001"))["reason"])

    def test_d8g_quantities_are_compared_in_the_stock_unit(self):
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))      # 4 units
        out = self.check(entry([{"qty": 4000, "transfer_qty": 40000}], pp_rcl_disposal_record="DSP-00001"))
        self.assertIn("x 40", out["reason"])                                        # 4 boxes of 10

    def test_d9_an_item_with_no_schedule_needs_no_visit(self):
        self.assertEqual(self.check(entry([{"item_code": "PARA", "batch_no": "PARA-A"}])), {"verdict": "allow"})

    def test_d10_only_the_listed_schedules_need_the_visit(self):
        self.shop.settings["witness_schedules"] = "POM\n"
        self.assertEqual(self.check(entry([{}])), {"verdict": "allow"})
        self.shop.settings["witness_schedules"] = "CD Schedule 2\nCD Schedule 3"
        self.assertEqual(self.check(entry([{}]))["verdict"], "refuse")

    def test_d11_a_schedule_not_yet_in_force_does_not_count(self):
        self.shop.items["TRAM"]["pp_rxc_schedules"][0]["effective_from"] = day(10)
        self.assertEqual(self.check(entry([{}])), {"verdict": "allow"})

    def test_d12_every_disposal_and_no_disposal(self):
        self.shop.settings["witness_rule"] = "Every disposal"
        for item in self.shop.items.values():
            del item["pp_rxc_schedules"]                          # never read under this rule
        self.assertEqual(self.check(entry([{"item_code": "PARA", "batch_no": "PARA-A"}]))["verdict"], "refuse")
        self.shop.settings["witness_rule"] = "No disposal"
        self.assertEqual(self.check(entry([{}])), {"verdict": "allow"})

    def test_d13_the_bundles_lots_are_judged(self):
        self.shop.bundles.append({"name": "B20", "voucher_type": "Stock Entry", "voucher_no": "STE-9", "warehouse": DISP,
                                  "docstatus": 0, "is_cancelled": 0, "entries": [{"batch_no": "TRAM-X", "qty": -4}]})
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "batch_no": None,
                                             "serial_and_batch_bundle": "B20"}]))["verdict"], "refuse")

    def test_d8h_a_visit_after_a_backdated_disposal_is_refused(self):
        self.shop.put_own("Disposal Record", "DSP-00001", dict(VISIT, visit_date=day(-1)))
        out = self.check(entry([{}], pp_rcl_disposal_record="DSP-00001", posting_date=day(-30)))
        self.assertIn("after this disposal", out["reason"])

    def test_d8i_a_consumption_writes_off_and_only_a_repack_into_a_witnessed_item_transforms(self):
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}],
                                          purpose="Material Consumption for Manufacture"))["verdict"], "refuse")
        laundered = entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}, {"s_warehouse": None, "t_warehouse": DISP,
                                                                         "item_code": "PARA", "batch_no": "PARA-B"}],
                          purpose="Repack")
        self.assertEqual(self.check(laundered)["verdict"], "refuse")       # controlled out, an unscheduled item in
        part_pack = entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}, {"s_warehouse": None, "t_warehouse": DISP,
                                                                         "batch_no": "TRAM-A"}], purpose="Repack")
        self.assertEqual(self.check(part_pack), {"verdict": "allow"})
        mixed = entry([{"s_warehouse": DISP, "batch_no": "TRAM-A", "qty": 10000},
                       {"s_warehouse": None, "t_warehouse": DISP, "batch_no": "TRAM-A", "qty": 1000},
                       {"s_warehouse": None, "t_warehouse": DISP, "item_code": "PARA", "batch_no": "PARA-B", "qty": 9000}],
                      purpose="Repack")
        self.assertEqual(self.check(mixed)["verdict"], "refuse")           # one unscheduled finished line

    def test_d8j_no_quarantine_store_named_refuses_a_disposal_loudly_and_nothing_else(self):
        self.shop.settings["quarantine_stores"] = ""
        self.assertIn("names no quarantine store", self.check(entry([{"s_warehouse": DISP, "batch_no": "TRAM-A"}]))["reason"])
        self.assertEqual(self.check(entry([{"s_warehouse": DISP, "t_warehouse": "Front - ICG", "batch_no": "TRAM-A"}],
                                          purpose="Material Transfer")), {"verdict": "allow"})
        self.assertEqual(self.check(entry([{"item_code": "PARA", "s_warehouse": DISP, "batch_no": "PARA-A"}])),
                         {"verdict": "allow"})

    def test_d8k_a_lock_rule_left_on_but_made_to_flag_or_emptied_or_bypassed_locks_nothing(self):
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))
        every = "store\nnotice\nreason\nlines\nofficer_name\nauthority\nofficer_id\nvisit_date\nsigned_form\nattested_by\nmethod"
        for edit in ({"mode": "flag"}, {"states": ""}, {"locked_fields": "officer_name"}, {"bypass_roles": "Stock Manager"},
                     {"locked_fields": every}):                           # every field but the prior notice's date
            self.shop.lock_rule_edit = edit
            self.assertIn("switch on the save rule",
                          self.check(entry([{}], pp_rcl_disposal_record="DSP-00001"))["reason"], edit)

    def test_d8l_earlier_draws_are_read_in_units_and_this_entry_never_counts_against_itself(self):
        self.shop.put_own("Disposal Record", "DSP-00001", copy.deepcopy(VISIT))      # 4
        self.shop.entries.append({"name": "STE-9", "docstatus": 1, "pp_rcl_disposal_record": "DSP-00001",
                                  "item_code": "TRAM", "batch_no": "TRAM-X", "transfer_qty": 4.0,
                                  "serial_and_batch_bundle": None})                   # itself, resubmitted
        self.assertEqual(self.check(entry([{}], pp_rcl_disposal_record="DSP-00001")), {"verdict": "allow"})
        self.shop.entries.append({"name": "STE-1", "docstatus": 1, "pp_rcl_disposal_record": "DSP-00001",
                                  "item_code": "TRAM", "batch_no": "TRAM-X", "transfer_qty": 2.0,
                                  "serial_and_batch_bundle": None})
        self.assertIn("does not cover", self.check(entry([{"qty": 3000}], pp_rcl_disposal_record="DSP-00001"))["reason"])

    def test_d8m_the_erps_stock_entries_are_flagged_never_refused(self):
        """SAP brings its receipts and disposals as stock entries, as its own user, in the background."""
        code, out = call(self.svc, "/check/disposal", check_body("Stock Entry", entry([{}]), user="sap@shop"))
        self.assertEqual(out["verdict"], "fill")
        self.assertIn("regulator's visit", out["fields"]["pp_rcl_erp_check"])
        rec = entry([{"s_warehouse": None, "t_warehouse": DISP, "item_code": "PARA", "batch_no": "PARA-A"}],
                    purpose="Material Receipt")
        code, out = call(self.svc, "/check/disposal", check_body("Stock Entry", rec, user="sap@shop"))
        self.assertIn("30 days left", out["fields"]["pp_rcl_erp_check"])
        code, out = call(self.svc, "/check/disposal", check_body("Stock Entry", rec))
        self.assertEqual(out, {"verdict": "allow"})                                  # a Desk receipt into stock

    def test_d15_no_settings_allows_a_disposal_and_a_count(self):
        self.shop.settings = None
        self.assertEqual(self.check(entry([{}])), {"verdict": "allow"})
        code, out = call(self.svc, "/check/count", check_body("Stock Reconciliation", count([{}])))
        self.assertEqual(out, {"verdict": "allow"})

    def test_d15b_with_no_rule_chosen_no_disposal_needs_the_visit(self):
        self.shop.settings.pop("witness_rule")
        for item in self.shop.items.values():
            del item["pp_rxc_schedules"]                          # a chain with no Pharmacy counter: never read
        self.assertEqual(self.check(entry([{}])), {"verdict": "allow"})

    def test_d16_a_record_that_is_not_there_is_refused(self):
        self.assertIn("no regulator's visit", self.check(entry([{}], pp_rcl_disposal_record="DSP-404"))["reason"])


PRIVATE = {"valuation_rate": 41.5, "supplier_items": [{"supplier": "Dairy Co", "supplier_part_no": "D-9"}],
           "customer_items": [{"customer_name": "Weaverbird Clinic", "ref_code": "WB-77"}]}


class Schedules(unittest.TestCase):
    """The two checks that ask for the visit, on a shop whose items keep their schedules in a table or in a plain field."""
    KINDS = {"table": lambda s: [{"schedule": s, "effective_from": day(-9)}] if s else [], "plain": lambda s: s}

    def shop_with(self, kind, tram="CD Schedule 2"):
        shop = FakeTenant()
        for code, item in shop.items.items():
            item.update(copy.deepcopy(PRIVATE), pp_rxc_schedules=self.KINDS[kind](tram if code == "TRAM" else None))
        shop.tables = {"pp_rxc_schedules"} if kind == "table" else set()
        shop.doc = lambda dt, name, doc=shop.doc: self.fail("an item read whole") if dt == "Item" else doc(dt, name)
        return shop, service(shop)

    def ask(self, svc, route, doctype, fields):
        code, out = call(svc, route, check_body(doctype, fields))
        self.assertEqual(code, 200)
        return out

    def both(self, svc, lines):
        """(the stock entry's answer, the count's) for the same lines."""
        return (self.ask(svc, "/check/disposal", "Stock Entry", entry(lines)),
                self.ask(svc, "/check/count", "Stock Reconciliation", count([{k: v for k, v in ln.items() if k != "s_warehouse"} for ln in lines])))


class OnlyTheSchedule(Schedules):
    """A stock entry and a count, where the visit is needed for items with a listed schedule: the item's schedule field, and the
    name of its template, are all that leaves the site of it, whichever kind of field it is, and each is stopped or let through as before."""

    def test_s1_a_listed_item_an_unlisted_one_and_both_together(self):
        plain = {"item_code": "PARA", "batch_no": "PARA-A"}
        for kind in self.KINDS:
            with self.subTest(kind):
                shop, svc = self.shop_with(kind)
                for out in self.both(svc, [{}]) + self.both(svc, [plain, {}]):
                    self.assertEqual(out["verdict"], "refuse")
                    self.assertIn("TRAM", out["reason"])
                    self.assertNotIn("PARA", out["reason"])
                self.assertEqual(self.both(svc, [plain]), ({"verdict": "allow"},) * 2)
                self.assertIn("Row 2", self.both(svc, [plain, {}])[0]["reason"])

    def test_s2_nothing_else_of_the_item_leaves_the_site(self):
        for kind, fields in (("table", {"name", "schedule", "effective_from"}), ("plain", {"name", "pp_rxc_schedules"})):
            with self.subTest(kind):
                shop, svc = self.shop_with(kind)
                self.both(svc, [{}, {"item_code": "PARA", "batch_no": "PARA-A"}])
                self.assertEqual({f for r in shop.item_answers for f in r}, fields | {"variant_of"})
                self.assertNotIn("Weaverbird", str(shop.item_answers))

    def test_s3_a_field_that_no_longer_exists_is_refused_in_words_never_left_waiting(self):
        for name in ("pp_gone_schedules", "customer_items.customer_name", "two words"):
            with self.subTest(name):
                shop, svc = self.shop_with("table")
                shop.settings["schedule_field"] = name
                shop.columns = {"customer_items": ("customer_name", "ref_code")}
                for out in self.both(svc, [{}]):
                    self.assertIn(f"cannot read TRAM's schedules (no field {name})", out["reason"])
                self.assertNotIn("Weaverbird", str(shop.item_answers))

    def test_s4_a_table_that_names_no_schedule_is_refused_in_words(self):
        shop, svc = self.shop_with("table")
        shop.settings["schedule_field"] = "customer_items"
        shop.columns = {"customer_items": ("customer_name", "ref_code")}
        for out in self.both(svc, [{}]):
            self.assertIn("cannot read TRAM's schedules (no field customer_items)", out["reason"])
        self.assertNotIn("Weaverbird", str(shop.item_answers))

    def test_s4b_a_table_with_no_first_day_lists_its_schedules(self):
        shop, svc = self.shop_with("table")
        shop.items["TRAM"]["pp_rxc_schedules"] = [{"schedule": "CD Schedule 2"}]
        shop.columns = {"pp_rxc_schedules": ("schedule",)}
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["refuse"] * 2)
        self.assertEqual(self.both(svc, [{"item_code": "PARA", "batch_no": "PARA-A"}]), ({"verdict": "allow"},) * 2)

    def test_s4c_a_field_the_apps_role_may_not_read_is_refused_in_words_never_let_through(self):
        for kind, columns in (("table", None), ("plain", 404)):
            with self.subTest(kind):
                shop, svc = self.shop_with(kind)
                shop.hidden = {"pp_rxc_schedules": columns}
                for out in self.both(svc, [{}]):
                    self.assertIn("cannot read TRAM's schedules (no field pp_rxc_schedules)", out["reason"])

    def test_s6_a_schedule_not_yet_in_force_and_two_on_one_item(self):
        shop, svc = self.shop_with("table")
        shop.items["TRAM"]["pp_rxc_schedules"] = [{"schedule": "POM", "effective_from": None}, {"schedule": "CD", "effective_from": day(9)}]
        shop.settings["witness_schedules"] = "CD"
        self.assertEqual(self.both(svc, [{}]), ({"verdict": "allow"},) * 2)
        shop.settings["witness_schedules"] = "CD\nPOM"
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["refuse"] * 2)
        shop.items["TRAM"]["pp_rxc_schedules"][1]["effective_from"] = day(-1)       # the second row of the item, in force
        shop.settings["witness_schedules"] = "CD"
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["refuse"] * 2)

    def test_s8_a_site_that_does_not_answer_the_second_read_is_no_missing_field(self):
        shop, svc = self.shop_with("table")
        rows = shop.rows
        def slow(dt, fields, filters):
            if any("." in f for f in fields) and dt == "Item":
                raise app.TenantError("GET Item -> TimeoutError")
            return rows(dt, fields, filters)
        shop.rows = slow
        self.assertEqual(call(svc, "/check/count", check_body("Stock Reconciliation", count([{}])))[0], 502)     # the check's down answer

    def test_s7_a_long_entry_is_read_in_pieces_a_site_accepts(self):
        shop, svc = self.shop_with("table")
        codes = [f"PARACETAMOL-500MG-TABLETS-BLISTER-{i:04d}" for i in range(300)]
        shop.items.update({c: dict(copy.deepcopy(PRIVATE), pp_rxc_schedules=[]) for c in codes})
        lines = [{"item_code": c, "batch_no": None, "s_warehouse": DISP} for c in codes] + [{}]
        out = self.ask(svc, "/check/disposal", "Stock Entry", entry(lines))     # the stand-in refuses a line over 4,094 bytes
        self.assertIn("Row 301: TRAM", out["reason"])


class WhatStandsOverTheItem(Schedules):
    """1.3.12: a class given to the medicine (the template), to its item group or to a group above it needs the visit as one given to
    the item does, and a limit of the item's own never hides it. Before, such stock left quarantine with no visit on record."""
    CD, CAP = "CD Schedule 2", "No more than 20"

    def set_up(self, own=(), template=None, group=None, over=(), listed=None):
        """TRAM alone, as set up: its own schedules, its template's (None: no template), its group, and {group: schedule}."""
        shop, svc = self.shop_with("table", tram=None)
        table = lambda names: [{"schedule": n, "effective_from": None} for n in names]     # noqa: E731
        shop.items["TRAM"].update(pp_rxc_schedules=table(own), item_group=group or "Toiletries")
        if template is not None:
            shop.items["TRAM"]["variant_of"] = "TRAM-ALL"
            shop.items["TRAM-ALL"] = dict(copy.deepcopy(PRIVATE), pp_rxc_schedules=table(template), item_group="Toiletries")
        for g, name in dict(over).items():
            shop.groups[g]["pp_rxc_schedule"] = name
        shop.settings["witness_schedules"] = self.CD if listed is None else listed
        return shop, svc

    def verdicts(self, *a, **kw):
        return [o["verdict"] for o in self.both(self.set_up(*a, **kw)[1], [{}])]

    NEEDED = {"the item": dict(own=[CD]), "its template": dict(template=[CD]), "its template, a limit on the strength": dict(own=[CAP], template=[CD]),
              "its group": dict(group="Narcotics", over={"Narcotics": CD}), "a group above": dict(group="Narcotic Tablets", over={"Controlled Medicines": CD}),
              "a group above, a limit on the item": dict(own=[CAP], group="Narcotic Tablets", over={"Narcotics": CD}),
              "a group above, a limit on its own group": dict(group="Narcotic Tablets", over={"Narcotics": CD, "Narcotic Tablets": CAP}),
              "a strength by its group": dict(template=[], group="Narcotics", over={"Narcotics": CD})}
    NOT = {"nothing anywhere": {}, "a limit alone": dict(own=[CAP]), "a template with nothing": dict(template=[]), "a template with a limit": dict(template=[CAP]),
           "a group beside it": dict(group="Sleeping Tablets", over={"Narcotics": CD}), "a group below its own": dict(group="Controlled Medicines", over={"Narcotics": CD}),
           "a group with another schedule": dict(group="Narcotics", over={"Narcotics": "POM"})}

    def test_o1_the_class_on_the_item_its_template_or_a_group_over_it(self):
        for name, how in {**self.NEEDED, **self.NOT}.items():
            with self.subTest(name):
                self.assertEqual(self.verdicts(**how), ["refuse" if name in self.NEEDED else "allow"] * 2)

    def test_o1b_the_refusal_says_where_the_schedule_is(self):
        for name, words in (("the item", "Name its Disposal Record."), ("its template, a limit on the strength", "Name its Disposal Record. (Its template has the schedule.)"),
                            ("a group above", "Name its Disposal Record. (Its group Controlled Medicines has the schedule.)")):
            issue, count_ = self.both(self.set_up(**self.NEEDED[name])[1], [{}])
            self.assertTrue(issue["reason"].endswith(words), issue)
            self.assertTrue(count_["reason"].endswith(words.replace("Name", "naming").replace("naming its", "issue it naming its")), count_)

    def test_o1c_what_cannot_be_read_is_never_no_schedule(self):
        shop, svc = self.set_up(template=[self.CD])
        del shop.items["TRAM-ALL"]                                              # a template the app is not shown
        self.assertEqual(call(svc, "/check/count", check_body("Stock Reconciliation", count([{}])))[0], 403)
        shop, svc = self.set_up(group="Narcotics", over={"Narcotics": self.CD})
        shop.hidden = {"pp_rxc_schedules": None}                                # the field itself, beside a group with a listed schedule
        for out in self.both(svc, [{}]):
            self.assertIn("cannot read TRAM's schedules (no field pp_rxc_schedules)", out["reason"])

    def test_o2_with_no_schedule_listed_any_schedule_over_the_item_counts(self):
        for how in (dict(template=[self.CAP]), dict(group="Narcotic Tablets", over={"Controlled Medicines": "POM"})):
            self.assertEqual(self.verdicts(listed="", **how), ["refuse"] * 2)
        for how in ({}, dict(template=[]), dict(group="Toiletries", over={"Narcotics": self.CD})):
            self.assertEqual(self.verdicts(listed="", **how), ["allow"] * 2)

    def test_o3_a_templates_schedule_counts_from_its_day(self):
        shop, svc = self.set_up(template=[self.CD])
        shop.items["TRAM-ALL"]["pp_rxc_schedules"][0]["effective_from"] = day(9)
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["allow"] * 2)
        shop.items["TRAM-ALL"]["pp_rxc_schedules"][0]["effective_from"] = day(0)
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["refuse"] * 2)

    def test_o4_the_visit_on_record_lets_it_through_as_it_does_the_items_own(self):
        shop, svc = self.set_up(template=[self.CD], own=[self.CAP])
        shop.put_own("Disposal Record", "DSP-1", VISIT)
        self.assertEqual(self.ask(svc, "/check/disposal", "Stock Entry", entry([{}], pp_rcl_disposal_record="DSP-1")), {"verdict": "allow"})

    def test_o5_a_plain_field_of_the_shops_own_follows_the_template_and_asks_nothing_of_a_group(self):
        shop, svc = self.shop_with("plain", tram=None)
        shop.items["TRAM"]["variant_of"] = "TRAM-ALL"
        shop.items["TRAM-ALL"] = dict(copy.deepcopy(PRIVATE), pp_rxc_schedules=self.CD)
        for item in shop.items.values():
            item["ward_class"] = item.pop("pp_rxc_schedules")
        shop.settings.update(schedule_field="ward_class", witness_schedules=self.CD)
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["refuse"] * 2)
        self.assertNotIn("Item Group", {what[1] for what in shop.reads})

    def test_o6_groups_with_no_such_field_are_as_before_and_a_lost_right_judges_nothing(self):
        shop, svc = self.set_up(own=[self.CD])
        for g in shop.groups.values():
            del g["pp_rxc_schedule"]
        self.assertEqual([o["verdict"] for o in self.both(svc, [{}])], ["refuse"] * 2)
        self.assertEqual([o["verdict"] for o in self.both(svc, [{"item_code": "PARA", "batch_no": "PARA-A"}])], ["allow"] * 2)
        shop, svc = self.set_up(group="Narcotics", over={"Narcotics": self.CD})
        shop.no_read = {"Item Group"}
        for route, dt, f in (("/check/disposal", "Stock Entry", entry([{}])), ("/check/count", "Stock Reconciliation", count([{}]))):
            self.assertEqual(call(svc, route, check_body(dt, f))[0], 403)                # down: the retailer's own setting decides

    def test_o7_a_long_entry_and_no_group_asked_where_every_disposal_needs_it(self):
        shop, svc = self.set_up(group="Narcotic Tablets", over={"Narcotics": self.CD})
        codes = [f"PARACETAMOL-500MG-TABLETS-BLISTER-{i:04d}" for i in range(300)]
        shop.items.update({c: dict(copy.deepcopy(PRIVATE), pp_rxc_schedules=[], variant_of=f"PARACETAMOL-ALL-THE-STRENGTHS-{c[-4:]}", item_group="Toiletries") for c in codes})
        shop.items.update({f"PARACETAMOL-ALL-THE-STRENGTHS-{c[-4:]}": dict(copy.deepcopy(PRIVATE), pp_rxc_schedules=[], item_group="Toiletries") for c in codes})
        lines = [{"item_code": c, "batch_no": None, "s_warehouse": DISP} for c in codes] + [{}]
        self.assertIn("Row 301: TRAM", self.ask(svc, "/check/disposal", "Stock Entry", entry(lines))["reason"])
        for rule in ("Every disposal", "No disposal"):
            shop.settings["witness_rule"], shop.reads = rule, []
            self.both(svc, [{}])
            self.assertFalse({"Item", "Item Group"} & {what[1] for what in shop.reads}, rule)


class NothingJudged(unittest.TestCase):
    """The site has handed over no key, refuses it, or took a right away: each check is down (403), whatever the document holds and whoever submits it,
    so the retailer's own *When the service is down* decides. Once it is back, each is judged as before."""
    BAD = {"receipt": receipt([{"batch_no": "PARA-B"}, {"item_code": "TRAM", "batch_no": "TRAM-X"}, {"serial_and_batch_bundle": "SBB-404"}]),
           "disposal": entry([{}, {"serial_and_batch_bundle": "SBB-404"}], pp_rcl_disposal_record="DSP-404"),
           "count": {"name": "SR-1", "posting_date": day(0), "items": [{"item_code": "TRAM", "warehouse": QUAR, "qty": 0, "current_qty": 4000, "batch_no": "TRAM-X",
                                                                               "current_serial_and_batch_bundle": "SBB-404"}]}}
    GOOD = {"receipt": receipt([{"batch_no": "PARA-B"}]), "disposal": entry([{"item_code": "PARA", "batch_no": "PARA-A", "s_warehouse": DISP}]),
            "count": {"name": "SR-2", "posting_date": day(0), "items": [{"item_code": "PARA", "warehouse": DISP, "qty": 0, "current_qty": 4000, "batch_no": "PARA-A"}]}}
    TYPES = {"receipt": "Purchase Receipt", "disposal": "Stock Entry", "count": "Stock Reconciliation"}
    ALL = {"PP RCL Settings", "Item", "Batch", "Serial and Batch Bundle"}
    READS = {"receipt": ALL, "disposal": ALL | {"PP RCL Disposal Record", "Stock Entry", "Retail Save Rule"}, "count": ALL}
    DOWN = (403, {"error": app.testcall.NOT_CONNECTED})

    def setUp(self):
        self.shop = FakeTenant()
        self.svc = service(self.shop)

    def ask(self, sub, fields, user="clerk@shop"):
        return call(self.svc, f"/check/{sub}", check_body(self.TYPES[sub], fields, user=user))

    def judged(self):
        for sub in self.TYPES:
            self.assertEqual(self.ask(sub, self.BAD[sub])[1]["verdict"], "refuse", sub)
            self.assertEqual(self.ask(sub, self.GOOD[sub]), (200, {"verdict": "allow"}), sub)

    def test_n1_no_key_or_a_refused_one_is_down_for_every_document_and_the_erps_too(self):
        self.judged()
        for state in ("none", 401, 403):
            for sub in self.TYPES:
                for fields in (self.BAD[sub], self.GOOD[sub]):
                    for user in ("clerk@shop", "sap@shop"):
                        with self.subTest(state=state, sub=sub, user=user):
                            self.svc.tenant, self.shop.refuse = (None, None) if state == "none" else (self.shop, state)
                            self.assertEqual(self.ask(sub, fields, user), self.DOWN)
        self.svc.tenant, self.shop.refuse = self.shop, None
        self.judged()

    def test_n2_a_read_taken_away_is_down_never_a_refusal_and_never_a_pass(self):
        """*Read* on Item among them: its rows still come, with the name alone, and an expired lot then passed as one of an item with no expiry date."""
        for sub, types in self.READS.items():
            for dt in types:
                with self.subTest(sub=sub, right=dt):
                    self.shop.no_read = {dt}
                    self.assertEqual(self.ask(sub, self.BAD[sub]), self.DOWN)
        self.shop.no_read = set()
        self.judged()

    def test_n3_one_item_the_app_may_not_read_is_down(self):
        for sub in self.TYPES:
            fields = copy.deepcopy(self.GOOD[sub])
            fields["items"].append(dict(fields["items"][0], item_code="GONE"))
            self.assertEqual(self.ask(sub, fields), self.DOWN, sub)

    def test_n4_a_site_that_answers_an_error_is_down_too(self):
        for code in (404, 417, 500, None):
            self.shop.rows = lambda dt, *a, code=code, **k: (_ for _ in ()).throw(app.TenantError("GET -> no", code))
            self.assertEqual(self.ask("receipt", self.BAD["receipt"])[0], 502, code)


class ARetailersOwnStep(unittest.TestCase):
    """The workflow is the customer's to change: stock leaves only at *Visit recorded*, never from a state of their own."""
    OWN = "Area manager checked"

    def setUp(self):
        self.shop = FakeTenant()
        self.svc = service(self.shop)
        self.shop.put_own("Disposal Record", "DSP-00001", dict(copy.deepcopy(VISIT), workflow_state=self.OWN))

    def check(self):
        code, out = call(self.svc, "/check/disposal", check_body("Stock Entry", entry([{}], pp_rcl_disposal_record="DSP-00001")))
        self.assertEqual(code, 200)
        return out

    def test_o1_a_record_waiting_in_the_added_state_lets_nothing_leave_and_says_where_it_is(self):
        self.assertEqual(self.check(), {"verdict": "refuse", "reason": "Row 1: Disposal Record DSP-00001 is at Area manager "
                                                                       "checked: stock leaves only at Visit recorded."})

    def test_o2_nor_when_the_save_rule_locks_that_state_too(self):
        """Its counts may not change while it waits, and still nothing leaves before the customer's own people have agreed."""
        self.shop.lock_rule_edit = {"states": f"PP RCL Visit recorded\n{self.OWN}"}
        self.assertEqual(self.check()["verdict"], "refuse")


def count(lines):
    return {"name": "SR-1", "purpose": "Stock Reconciliation", "posting_date": day(0),
            "items": [dict({"item_code": "TRAM", "warehouse": QUAR, "qty": 0, "current_qty": 4000, "batch_no": "TRAM-X",
                            "serial_and_batch_bundle": None, "current_serial_and_batch_bundle": None}, **ln) for ln in lines]}


class Count(unittest.TestCase):
    def setUp(self):
        self.shop = FakeTenant()
        self.svc = service(self.shop)

    def check(self, fields):
        code, out = call(self.svc, "/check/count", check_body("Stock Reconciliation", fields))
        self.assertEqual(code, 200)
        return out

    def test_k1_a_count_never_disposes_of_witnessed_quarantined_or_blocked_stock(self):
        self.assertIn("may not dispose of TRAM", self.check(count([{}]))["reason"])
        self.assertEqual(self.check(count([{"warehouse": DISP, "batch_no": "TRAM-X"}]))["verdict"], "refuse")

    def test_k2_a_count_up_or_of_good_or_unscheduled_stock_is_allowed(self):
        self.assertEqual(self.check(count([{"qty": 5000}])), {"verdict": "allow"})
        self.assertEqual(self.check(count([{"warehouse": DISP, "batch_no": "TRAM-A"}])), {"verdict": "allow"})
        self.assertEqual(self.check(count([{"item_code": "PARA", "batch_no": "PARA-A"}])), {"verdict": "allow"})


if __name__ == "__main__":
    unittest.main()

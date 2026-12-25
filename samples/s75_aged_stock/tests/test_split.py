"""S75 0.5.1: an item split over several lines by hand keeps every line at the nightly refresh. Together they are for no more
than the store has; a quantity left at 0 is what the other lines leave; an approved review drafts no unit twice.

    python3 -m unittest discover -s samples/s75_aged_stock/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_service import BOSS, NOW, Shop, ags, app  # noqa: E402

TODAY = datetime.date(2025, 12, 16)
SAW = {"item": "SAW", "item_group": "Tools", "stock": 10, "aged_qty": 10, "oldest_days": 400}


def line(name, treatment, qty, to=None, item="SAW", **more):
    return dict({"name": name, "item": item, "item_group": "Tools", "stock": 10, "aged_qty": 10, "oldest_days": 399, "treatment": treatment, "qty": qty,
                 "to_store": to, "act_by": "2025-12-30", "note": ""}, **more)


def night(kept, new=True, **fresh):
    return ags.refresh(kept, [dict(SAW, **fresh)], TODAY, new)


def said(lines):
    return [(ln["name"], ln["treatment"], ln["qty"]) for ln in lines]


class NightTest(unittest.TestCase):
    def test_a_line_split_in_two_keeps_both_decisions_night_after_night(self):
        shop = Shop()
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        shop.ageing["Store A"][0].update(qty=2, range2=2)
        svc.review_site(shop)
        r = next(iter(shop.all(ags.REVIEW).values()))
        first = r["lines"][0]
        first.update(treatment=ags.MARK_DOWN, qty=1)
        r["lines"].append(dict(first, name="copy", treatment=ags.KEEP))
        for _night in range(2):
            shop.ageing["Store A"][0]["earliest"] += 1
            self.assertEqual(svc.review_site(shop)["refreshed"], 1)
            self.assertEqual(said(r["lines"]), [(first["name"], ags.MARK_DOWN, 1), ("copy", ags.KEEP, 1)])

    def test_a_line_split_in_three_and_the_other_items_beside_it(self):
        kept = [line("a", ags.TRANSFER, 4, "Store B"), line("x", ags.KEEP, 0, item="BOX"), line("b", ags.MARK_DOWN, 3, note="40 percent"), line("c", ags.KEEP, 3)]
        got = ags.refresh(kept, [dict(SAW), dict(SAW, item="BOX")], TODAY, True)
        self.assertEqual(said(got), [("a", ags.TRANSFER, 4), ("b", ags.MARK_DOWN, 3), ("c", ags.KEEP, 3), ("x", ags.KEEP, 0)])
        self.assertEqual([(ln["to_store"], ln["note"], ln["oldest_days"]) for ln in got[:3]], [("Store B", "", 400), ("", "40 percent", 400), ("", "", 400)])

    def test_an_item_sold_out_between_the_nights_takes_every_line_of_it_off(self):
        self.assertEqual(ags.refresh([line("a", ags.MARK_DOWN, 1), line("b", ags.KEEP, 1)], [], TODAY, True), [])

    def test_when_some_was_sold_the_last_give_way_and_one_with_nothing_left_goes(self):
        kept = [line("a", ags.TRANSFER, 4, "Store B"), line("b", ags.MARK_DOWN, 3), line("c", ags.KEEP, 3)]
        self.assertEqual(said(night(kept, stock=8, aged_qty=8)), [("a", ags.TRANSFER, 4), ("b", ags.MARK_DOWN, 3), ("c", ags.KEEP, 1)])
        self.assertEqual(said(night(kept, stock=6, aged_qty=6)), [("a", ags.TRANSFER, 4), ("b", ags.MARK_DOWN, 2)])

    def test_the_part_not_decided_yet_stays_and_is_for_what_the_others_leave(self):
        got = night([line("a", "", 0), line("b", ags.MARK_DOWN, 6)])
        self.assertEqual((said(got), got[0]["part"]), ([("a", "", 0), ("b", ags.MARK_DOWN, 6)], 4))
        got = night([line("a", "", 0), line("b", ags.MARK_DOWN, 0)])                                  # the decided one first, wherever it stands
        self.assertEqual([(ln["name"], ln.get("part")) for ln in got], [("a", 0), ("b", None)])

    def test_two_treatments_with_no_quantity_yet_both_stay_overnight(self):
        got = night(night([line("a", ags.MARK_DOWN, 0), line("b", ags.KEEP, 0, note="for the window")]))
        self.assertEqual([(ln["treatment"], ln["qty"], ln["note"], ln.get("part")) for ln in got], [(ags.MARK_DOWN, 0, "", None), (ags.KEEP, 0, "for the window", 0)])

    def test_a_copy_whose_first_line_was_not_lowered_stays_as_it_was_typed(self):
        self.assertEqual(said(night([line("a", ags.MARK_DOWN, 10), line("b", ags.KEEP, 4)])), [("a", ags.MARK_DOWN, 10), ("b", ags.KEEP, 4)])

    def test_a_half_left_at_0_never_pushes_out_a_figure_somebody_typed(self):
        lines = night([line("a", ags.KEEP, 0), line("b", ags.MARK_DOWN, 1)])
        self.assertEqual(said(night(lines, stock=9, aged_qty=9)), [("a", ags.KEEP, 0), ("b", ags.MARK_DOWN, 1)])
        lines = night([line("a", ags.KEEP, 0), line("b", ags.MARK_DOWN, 6)])
        self.assertEqual([(ln["qty"], ln.get("part")) for ln in night(lines, stock=7, aged_qty=7)], [(0, 1), (6, None)])

    def test_the_typed_lines_give_way_in_the_order_they_stand(self):
        self.assertEqual(said(night([line("a", ags.MARK_DOWN, 6), line("b", ags.TRANSFER, 4, "Store B")], stock=8, aged_qty=8)), [("a", ags.MARK_DOWN, 6), ("b", ags.TRANSFER, 2)])

    def test_a_half_left_at_0_is_worth_what_the_others_leave(self):
        shop = Shop()
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=shop, now=lambda: NOW)
        shop.prices = [{"item_code": "SAW", "price_list": "Retail", "uom": "Nos", "price_list_rate": 5, "currency": "USD"}]
        shop.tills = [{"name": "Till A", "warehouse": "Store A", "selling_price_list": "Retail"}]
        shop.ageing["Store A"][0].update(qty=10, range2=10)
        svc.review_site(shop)
        r = next(iter(shop.all(ags.REVIEW).values()))
        first = r["lines"][0]
        r["lines"].append(dict(first, name="copy", treatment=ags.MARK_DOWN, qty=6))
        for _night in range(2):
            svc.review_site(shop)
            self.assertEqual([(ln["qty"], ln["value"], "part" in ln) for ln in r["lines"]], [(0, 20, False), (6, 30, False)])
            self.assertEqual(r["value"], 50)

    def test_a_site_on_the_first_version_keeps_every_line_too(self):
        self.assertEqual(said(night([line("a", ags.MARK_DOWN, 6), line("b", ags.KEEP, 4)], new=False)), [("a", ags.MARK_DOWN, 6), ("b", ags.KEEP, 4)])


class ApprovedTest(unittest.TestCase):
    def setUp(self):
        self.shop = Shop()
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop, now=lambda: NOW)
        self.shop.prices = [{"item_code": "SAW", "price_list": "Retail", "uom": "Nos", "price_list_rate": 5, "currency": "USD"}]
        self.shop.tills = [{"name": "Till A", "warehouse": "Store A", "selling_price_list": "Retail"}]

    def review(self, state, *lines, stock=10):
        self.shop.bins[("SAW", "Store A")] = stock
        self.shop.all(ags.REVIEW)["AGS-1"] = {
            "name": "AGS-1", "store": "Store A", "owner": "app@integration", "modified_by": BOSS, "modified": "2025-12-01", "workflow_state": state,
            "finished_as": ags.APPROVED if state == ags.R_APPROVED else "", "actions_made": 0, "currency": "USD", "company": "Co", "lines": list(lines)}
        self.svc.pass_site(self.shop)
        return self.shop.all(ags.REVIEW)["AGS-1"]["lines"], [(a["treatment"], a["qty"]) for a in self.shop.all(ags.ACTION).values()]

    ROOM = {"suggested_store": "Store B", "could_send": 4, "sold_there": 9}

    def test_left_at_0_the_second_line_is_for_the_rest_when_proposed_and_when_approved(self):
        for state in (ags.R_PROPOSED, ags.R_APPROVED):
            self.setUp()
            lines, acts = self.review(state, line("b", ags.MARK_DOWN, 0), line("a", ags.TRANSFER, 0, **self.ROOM))
            self.assertEqual([(ln["treatment"], ln["qty"], ln["to_store"], ln["value"]) for ln in lines], [(ags.MARK_DOWN, 6, None, 30), (ags.TRANSFER, 4, "Store B", 20)])
            self.assertEqual(sorted(acts), [] if state == ags.R_PROPOSED else [(ags.MARK_DOWN, 6), (ags.TRANSFER, 4)])

    def test_two_typed_lines_for_more_than_there_is_stay_for_head_office_to_read(self):
        for state in (ags.R_PROPOSED, ags.R_APPROVED):
            self.setUp()
            lines, acts = self.review(state, line("a", ags.MARK_DOWN, 6), line("b", ags.RETURN, 6))
            self.assertEqual([ln["qty"] for ln in lines], [6, 6])
        self.assertEqual(acts, [(ags.MARK_DOWN, 6), (ags.RETURN, 6)])

    def test_sent_back_what_the_app_wrote_on_a_split_item_is_0_again_and_what_was_typed_stays(self):
        for typed, want in (((0, 0, 0), [0, 0]), ((0, 3, 0), [0, 3])):
            self.setUp()
            self.review(ags.R_PROPOSED, line("a", ags.TRANSFER, typed[0], **self.ROOM), line("b", ags.KEEP, typed[1]))
            r = self.shop.all(ags.REVIEW)["AGS-1"]
            self.assertEqual([ln["qty"] for ln in r["lines"]], [4, typed[1] or 6])
            r.update(workflow_state=ags.R_SENT_BACK, head_office_note="Again")
            self.svc.pass_site(self.shop)
            self.assertEqual([ln["qty"] for ln in r["lines"]], want)

    def test_a_half_its_other_lines_leave_nothing_goes_and_no_action_is_made_for_it(self):
        for state in (ags.R_PROPOSED, ags.R_APPROVED):
            self.setUp()
            lines, acts = self.review(state, line("a", ags.TRANSFER, 0, **dict(self.ROOM, could_send=10)), line("b", ags.MARK_DOWN, 0))
            self.assertEqual([(ln["treatment"], ln["qty"]) for ln in lines], [(ags.TRANSFER, 10)])
            self.assertEqual(acts, [] if state == ags.R_PROPOSED else [(ags.TRANSFER, 10)])

    def test_two_moves_of_one_item_never_draft_a_unit_twice(self):
        lines, acts = self.review(ags.R_APPROVED, line("a", ags.TRANSFER, 6, "Store B"), line("b", ags.WRITE_OFF, 4), stock=8)
        self.assertEqual(acts, [(ags.TRANSFER, 6), (ags.WRITE_OFF, 2)])
        self.assertEqual([ln["qty"] for ln in lines], [6, 4])                       # what was approved stays as it was approved

    def test_an_approved_reviews_split_lines_are_left_alone_at_night(self):
        self.review(ags.R_APPROVED, line("a", ags.MARK_DOWN, 1), line("b", ags.KEEP, 9))
        was = [dict(ln) for ln in self.shop.all(ags.REVIEW)["AGS-1"]["lines"]]
        self.svc.review_site(self.shop, now=True)
        self.assertEqual(self.shop.all(ags.REVIEW)["AGS-1"]["lines"], was)


if __name__ == "__main__":
    unittest.main()

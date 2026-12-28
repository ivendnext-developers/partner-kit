"""S98: what the store receives is exactly what was sent, by item, stock quantity, batch and serial number, and another shipment's batch does not move."""

import unittest

import standin  # noqa: I001
from standin import KEENE, ROAD, UTICA, Standin
import app
import atr


def shop(on=True):
    s = Standin(on)
    s.on(KEENE)
    for item, kinds in (("rake", (0, 0)), ("seed", (1, 0)), ("drill", (0, 1)), ("lamp", (1, 1)), ("bulb", (0, 0))):
        s.kinds[item] = tuple(map(bool, kinds))
    return s


class FigureTest(unittest.TestCase):
    def test_every_kind_of_goods_is_received_as_sent_and_nothing_else_moves(self):
        for on in (True, False):
            with self.subTest(fields=on):
                s = shop(on)
                other = s.ship([{"item": "seed", "qty": 9, "batch": "L1"}, {"item": "drill", "qty": 2, "serials": ["D1", "D2"]}, {"item": "rake", "qty": 11}], store=UTICA, hours=300)
                n = s.ship([{"item": "rake", "qty": 7}, {"item": "seed", "qty": 5, "batch": "L2"}, {"item": "drill", "qty": 2, "serials": ["D3", "D4"]}, {"item": "lamp", "qty": 2, "batch": "B1", "serials": ["S1", "S2"]},
                            {"item": "bulb", "qty": 3, "uom": "Box", "factor": 12}])
                self.assertEqual(s.work()["received"], 1)
                self.assertEqual(s.at(n), ("To check", "", 1))
                self.assertEqual([s.units(i, KEENE) for i in ("rake", "seed", "drill", "lamp", "bulb")], [{"": 7}, {"L2": 5}, {"D3": 1, "D4": 1}, {"S1": 1, "S2": 1}, {"": 36}])
                self.assertEqual([s.units(i, ROAD) for i in ("rake", "seed", "drill", "lamp", "bulb")], [{"": 11}, {"L1": 9}, {"D1": 1, "D2": 1}, {}, {}])
                self.assertEqual((s.at(other), s.receipts(other)), (None, []))

    def test_the_record_says_what_was_sent_in_the_unit_it_was_sent_in(self):
        s = shop()
        n = s.ship([{"item": "bulb", "qty": 3, "uom": "Box", "factor": 12}, {"item": "lamp", "qty": 1, "batch": "B1", "serials": ["S1"]}])
        s.work()
        r = s.record(n)
        self.assertEqual([(g["item"], g["qty"], g["uom"], g["batch"], g["serial_numbers"]) for g in r["goods"]], [("bulb", 3, "Box", "", ""), ("lamp", 1, "Nos", "B1", "S1")])
        self.assertEqual((r["store"], r["sender"], r["hours"], r["told"], r["receipt"]), (KEENE, standin.DEPOT, 72, [{"user": "maya@store.example"}], s.receipts(n)[0]))

    def test_the_receipt_is_the_sites_own_with_four_things_set(self):
        s = shop()
        n = s.ship([{"item": "rake", "qty": 7}], costs=10)
        s.work()
        r = s.t[app.ENTRY][s.receipts(n)[0]]
        self.assertEqual((r["docstatus"], r["set_posting_time"], r["to_warehouse"], r["owner"]), (1, 0, KEENE, standin.ME))
        self.assertEqual(r["remarks"], f"Received automatically after 72 hours: nobody at {KEENE} had received it. Auto-receive transfers.")
        self.assertEqual((r["additional_costs"], r["total_additional_costs"]), ([], 0))           # the freight is in the goods' value already
        self.assertFalse({"posting_date", "posting_time"} & set(r))                                 # the site dates it when it books it
        self.assertEqual(atr.to_post({"items": []}, KEENE, 1)["remarks"][:36], "Received automatically after 1 hour:")

    def test_goods_whose_batch_the_lines_do_not_say_are_left(self):
        for what, line in (("picked in Desk's window", {"item": "seed", "qty": 3, "batch": "L2", "hidden": 1}), ("over two batches", {"item": "seed", "qty": 4, "units": [("L1", None, 1), ("L2", None, 3)]}),
                           ("a batch typed, its numbers picked", {"item": "lamp", "qty": 1, "batch": "B1", "units": [("B1", "S9", 1)]})):
            with self.subTest(what):
                s = shop()
                s.ship([{"item": "seed", "qty": 9, "batch": "L1"}], store=UTICA, hours=300)
                n = s.ship([line])
                s.work()
                self.assertEqual((s.at(n), s.held(line["item"], KEENE)), (("Left to the store", "Left to the store", 0), 0))
                self.assertIn("do not say which batches or serial numbers", s.record(n)["why"])
                s = shop(False)                                                                       # where the site keeps them in bundles alone, its entry carries them
                n = s.ship([line])
                s.work()
                self.assertEqual(s.at(n), ("To check", "", 1))

    def test_a_line_is_carried_only_when_it_says_the_very_units(self):
        held = {"X": ({"S1", "S2"}, {"B1": 2.0}), "Y": (set(), {"L1": 5.0}), "Z": ({"S1", "S3"}, {"B1": 2.0}), "W": (set(), {"L1": 4.0})}
        cases = [({"serial_and_batch_bundle": "X"}, {"serial_no": "S1\nS2", "batch_no": "B1"}, True), ({"serial_and_batch_bundle": "X"}, {"serial_no": "S1, S2"}, True), ({"serial_and_batch_bundle": "X"}, {"serial_no": "S1\nS2", "batch_no": "B2"}, False),
                 ({"serial_and_batch_bundle": "X"}, {"batch_no": "B1"}, False), ({"serial_and_batch_bundle": "X"}, {"serial_no": "S1"}, False), ({"serial_and_batch_bundle": "X"}, {"serial_no": "S1\nS2\nS3"}, False),
                 ({"serial_and_batch_bundle": "X"}, {"serial_no": "S1\nS2\nS2"}, False), ({"serial_and_batch_bundle": "Y"}, {"batch_no": "L1"}, True), ({"serial_and_batch_bundle": "Y"}, {"batch_no": "L2"}, False), ({"serial_and_batch_bundle": "Y"}, {}, False),
                 ({"serial_and_batch_bundle": "Y"}, {"serial_and_batch_bundle": "Y"}, True), ({"serial_and_batch_bundle": "Y"}, {"serial_and_batch_bundle": "W"}, False), ({"serial_and_batch_bundle": "X"}, {"serial_and_batch_bundle": "Z"}, False),
                 ({"serial_and_batch_bundle": "gone"}, {"batch_no": "L1"}, False), ({}, {}, True), ({}, {"batch_no": "L1"}, False), ({"batch_no": "L1"}, {}, False)]
        for sent, line, want in cases:
            with self.subTest(sent=sent, line=line):
                self.assertEqual(atr.carries(sent, line, held), want)

    def test_an_offered_receipt_that_is_not_the_shipment_is_not_posted(self):
        for what, change in (("less", lambda d: d["items"][0].update(transfer_qty=6)), ("another store", lambda d: d["items"][0].update(t_warehouse=UTICA)), ("from elsewhere", lambda d: d["items"][0].update(s_warehouse=UTICA)),
                             ("another item", lambda d: d["items"][0].update(item_code="bulb")), ("a line short", lambda d: d["items"].pop()), ("a line more", lambda d: d["items"].append(dict(d["items"][0], ste_detail="?"))),
                             ("a line twice", lambda d: d["items"].append(dict(d["items"][0])))):
            with self.subTest(what):
                s = shop()
                n = s.ship([{"item": "rake", "qty": 7}, {"item": "seed", "qty": 1, "batch": "L1"}])
                offer = s._offer
                s._offer = lambda x, race=False: (lambda d: (change(d), d)[1])(offer(x))               # noqa: B023
                s.work()
                self.assertEqual((s.at(n), s.held("rake", KEENE)), (("Left to the store", "Left to the store", 0), 0))
                self.assertIn("was not what was sent", s.record(n)["why"])

    def test_a_receipt_that_was_booked_otherwise_is_canceled(self):
        for what, change in (("less", lambda b: b["items"][0].update(transfer_qty=4, qty=4)), ("freight", lambda b: b.update(additional_costs=[{"amount": 10}])), ("another batch", lambda b: b["items"][1].update(batch_no="L1"))):
            with self.subTest(what):
                s = shop()
                s.ship([{"item": "seed", "qty": 9, "batch": "L1"}], store=UTICA, hours=300)
                n = s.ship([{"item": "rake", "qty": 7}, {"item": "seed", "qty": 5, "batch": "L2"}])
                book = s._book
                s._book = lambda body, owner, race=False: (change(body), book(body, owner, race))[1]   # noqa: B023
                s.work()
                self.assertEqual((s.at(n), s.held("rake", KEENE), s.units("seed", KEENE), s.units("seed", ROAD)), (("Left to the store", "Left to the store", 0), 0, {}, {"L1": 9, "L2": 5}))
                self.assertIn("the app canceled its receipt", s.record(n)["why"])


if __name__ == "__main__":
    unittest.main()

"""S73 0.3.0: the retailer adds a step of its own to the workflow (*Area manager checked* before *Closed*, *Filed* after it).
A line in a state the app does not know is open: it keeps its units and its place and is followed until the app closes it;
a closed line moved on stays finished.

    python3 -m unittest discover -s samples/s73_orders_waiting/tests -p 'test_*.py'
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_service as base  # noqa: E402
from test_service import app, wfs  # noqa: E402

CHECKED, FILED, PUT = "Area manager checked", "Filed", "Put aside"


def with_steps(steps: dict) -> dict:
    """The workflow with a check before *Closed* (every *Close* starts from it) and a state after *Closed*."""
    close = steps[(wfs.TOLD, wfs.CLOSED)]
    out = {k: t for k, t in steps.items() if k[1] != wfs.CLOSED}
    for a in wfs.OPEN:
        out[(a, CHECKED)] = {"action": "Approve", "allowed": "Area manager"}
    out[(CHECKED, wfs.CLOSED)] = dict(close, state=CHECKED)
    for a, b in ((CHECKED, wfs.WAITING), (wfs.CLOSED, FILED), (FILED, wfs.WAITING)):
        out[(a, b)] = {"action": "Reject", "allowed": "Area manager"}
    return out


class Steps(unittest.TestCase):
    """An order of two items with the check in the workflow: the phone is *In stock*, the case still *Waiting*."""

    def setUp(self):
        self.shop = base.Shop()
        self.shop.steps = with_steps(self.shop.steps)
        self.svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s"}, tenant=self.shop,
                               now=lambda: base.NOW)
        self.shop.order("SO1", "r1", "PHONE", 1, inv="PI1")
        self.shop.order("SO1", "r2", "CASE", 1)
        self.svc.pass_site(self.shop)
        self.shop.bins[("PHONE", "Store A")] = 1
        self.svc.pass_site(self.shop)

    def line(self, row="r1"):
        got = [ln for ln in self.shop.lines.values() if ln["order_line"] == row]
        self.assertEqual(len(got), 1)
        return got[0]

    def person(self, state, row="r1"):
        """A person's step in Desk, as the retailer's workflow gives it."""
        user, self.shop.user = self.shop.user, "boss@shop.example"
        self.shop.update(wfs.LINE, self.line(row)["name"], {"workflow_state": state})
        self.shop.user = user

    def collect(self, row="r1"):
        next(r for r in self.shop.so if r["row"] == row)["delivered_qty"] = 1


class RetailerStepsTest(Steps):
    def test_a_line_waiting_at_the_added_step_is_left_there_and_made_once(self):
        self.person(CHECKED)
        self.shop.writes.clear()
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["made"], out["failed"], out["open"], self.shop.writes), (0, 0, 2, []))
        self.assertEqual((self.line()["workflow_state"], self.line("r2")["workflow_state"]), (CHECKED, wfs.WAITING))

    def test_it_keeps_its_unit_and_its_place(self):
        self.person(CHECKED)
        self.shop.order("SO2", "r3", "PHONE", 1, inv="PI2", day="2026-12-11")
        self.shop.reserved[("PHONE", "Store A")] = 2
        self.svc.pass_site(self.shop)
        self.assertEqual(self.line("r3")["workflow_state"], wfs.WAITING)
        self.shop.bins[("PHONE", "Store A")] = 2
        self.svc.pass_site(self.shop)
        self.assertEqual(self.line("r3")["workflow_state"], wfs.IN_STOCK)

    def test_it_closes_from_the_added_step_once_collected(self):
        self.person(CHECKED)
        self.collect()
        self.assertEqual(self.svc.pass_site(self.shop)["closed"], 1)
        self.assertEqual((self.line()["workflow_state"], self.line()["closed_why"]), (wfs.CLOSED, wfs.DELIVERED))

    def test_the_service_does_not_get_round_the_added_step(self):
        self.collect()                                                        # collected before the manager checked
        self.assertEqual(self.svc.pass_site(self.shop)["closed"], 0)
        self.assertEqual((self.line()["workflow_state"], self.line().get("closed_why")), (wfs.IN_STOCK, None))
        self.person(CHECKED)
        self.assertEqual(self.svc.pass_site(self.shop)["closed"], 1)

    def test_another_role_on_the_persons_step_changes_nothing_for_the_service(self):
        steps = dict(base.STEPS)
        steps[(wfs.IN_STOCK, wfs.TOLD)] = dict(steps[(wfs.IN_STOCK, wfs.TOLD)], allowed="Area manager")
        self.shop.steps = steps
        self.person(wfs.TOLD)
        self.collect()
        self.assertEqual((self.svc.pass_site(self.shop)["closed"], self.line()["closed_why"]), (1, wfs.DELIVERED))

    def test_a_closed_line_moved_on_stays_finished(self):
        self.person(CHECKED)
        self.collect()
        self.svc.pass_site(self.shop)
        self.person(FILED)
        self.shop.writes.clear()
        self.shop.so[0]["delivered_qty"] = 0                              # brought back after: its order line is open again
        out = self.svc.pass_site(self.shop)
        self.assertEqual((out["made"], out["failed"], out["open"], self.shop.writes), (0, 0, 1, []))
        self.assertEqual((self.line()["workflow_state"], self.line()["closed_why"]), (FILED, wfs.DELIVERED))

    def test_a_closed_line_sent_back_to_the_first_state_is_followed_again(self):
        self.person(CHECKED)
        self.collect()
        self.svc.pass_site(self.shop)
        self.person(FILED)
        self.shop.so[0]["delivered_qty"] = 0
        self.shop.bins[("PHONE", "Store A")] = 0
        self.person(wfs.WAITING)
        self.svc.pass_site(self.shop)
        self.assertEqual((self.line()["workflow_state"], self.line()["closed_why"]), (wfs.WAITING, None))
        self.person(CHECKED)                                                # its old reason would read as finished here
        self.assertEqual(self.svc.pass_site(self.shop)["open"], 2)



class PutAsideTest(Steps):
    """The recipe's own example: *Put aside* between *In stock* and *Customer told*, with its way back and its *Close*."""

    def setUp(self):
        super().setUp()
        steps = dict(base.STEPS)
        steps[(PUT, wfs.TOLD)] = dict(steps.pop((wfs.IN_STOCK, wfs.TOLD)), state=PUT)
        steps[(PUT, wfs.CLOSED)] = dict(steps[(wfs.TOLD, wfs.CLOSED)], state=PUT)
        steps[(wfs.IN_STOCK, PUT)] = steps[(PUT, wfs.WAITING)] = {"action": "Approve", "allowed": wfs.STAFF}
        self.shop.steps = steps

    def test_put_aside_then_collected_before_the_call(self):
        self.person(PUT)
        self.shop.unbooked[("PHONE", "Store A")] = 1                       # the shelf reads none: the line stays put aside
        self.assertEqual((self.svc.pass_site(self.shop)["failed"], self.line()["workflow_state"]), (0, PUT))
        self.collect()
        self.assertEqual(self.svc.pass_site(self.shop)["closed"], 1)

    def test_sent_back_with_the_stock_corrected_it_waits_and_is_announced_again(self):
        self.person(PUT)
        self.shop.bins[("PHONE", "Store A")] = 0                           # not found: the count corrected, then sent back
        self.person(wfs.WAITING)
        self.svc.pass_site(self.shop)
        self.assertEqual(self.line()["workflow_state"], wfs.WAITING)
        self.shop.bins[("PHONE", "Store A")] = 1
        self.assertEqual(self.svc.pass_site(self.shop)["in_stock"], 1)


if __name__ == "__main__":
    unittest.main()

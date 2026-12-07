"""S14 is one workflow on the sample's own price change request, with no service: approving runs iVendNext's own task
*Apply the approved price*, which sets the new price on the price list in the same step (v16 sites). These tests hold
what the sample promises: who may approve what, that nobody approves their own request, and the store manager's limit.
An app made from it keeps them and runs them on its copy of the sample as it was made.

    python3 -m unittest discover -s samples/s14_approvals_stores/tests -p 'test_*.py'
"""
import json
import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "manifest"))
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text("utf-8"))
FLOW = MANIFEST["workflows"][0]
PREFIX = MANIFEST["prefix"]
REQUESTED, APPROVED, REJECTED = (f"{PREFIX} {s}" for s in ("Requested", "Approved", "Rejected"))
STORE, HEAD = f"{PREFIX} Store Manager", f"{PREFIX} Head Office"
APPROVE = f"{PREFIX} Approve"
FIELDS = {f["fieldname"]: f for f in MANIFEST["doctypes"][0]["fields"]}


def steps(action, role=None):
    return [t for t in FLOW["transitions"] if t["action"] == action and role in (None, t["allowed"])]


class Doc(dict):
    __getattr__ = dict.get


def store_manager_may_approve(price_now, new_rate) -> bool:
    """The store manager's step offered or not, as iVendNext reads its condition: on the request's own fields."""
    cond = steps(APPROVE, STORE)[0]["condition"]
    return bool(eval(cond, {"__builtins__": {}}, {"doc": Doc(price_now=price_now, new_rate=new_rate)}))  # noqa: S307


class S14(unittest.TestCase):
    def test_the_checker_takes_it(self):
        self.assertEqual(validate.validate(MANIFEST), [])

    def test_approving_sets_the_price_and_nothing_else_does(self):
        for t in FLOW["transitions"]:
            if t["action"] == APPROVE:
                self.assertEqual(t["tasks"], [{"task": "Apply the approved price"}], t["allowed"])
                self.assertEqual(t["next_state"], APPROVED)
            else:
                self.assertNotIn("tasks", t)
        self.assertEqual({t["allowed"] for t in steps(APPROVE)}, {STORE, HEAD})

    def test_the_task_finds_its_fields(self):  # it reads item, price_list and new_rate, in the price list's currency
        for f in ("item", "price_list", "new_rate"):
            self.assertIn(f, FIELDS)
        self.assertEqual(FIELDS["new_rate"]["options"], "currency")
        self.assertEqual(FIELDS["currency"]["fetch_from"], "price_list.currency")

    def test_nobody_approves_their_own_request(self):
        for t in steps(APPROVE):
            self.assertEqual(t["allow_self_approval"], 0, t["allowed"])

    def test_a_store_manager_approves_within_ten_percent_of_the_price_now(self):
        self.assertEqual(len(steps(APPROVE, STORE)), 1)
        self.assertTrue(store_manager_may_approve(100, 110))
        self.assertTrue(store_manager_may_approve(100, 90))
        self.assertTrue(store_manager_may_approve(100, 100))
        self.assertFalse(store_manager_may_approve(100, 110.01))
        self.assertFalse(store_manager_may_approve(100, 89.99))

    def test_exactly_ten_percent_off_is_within_the_limit(self):  # 13 * 0.9 is 11.700000000000001 in floating point
        for now, new in ((13, 11.7), (26, 23.4), (99.9, 89.91), (1.1, 0.99), (13, 14.3)):
            self.assertTrue(store_manager_may_approve(now, new), (now, new))
        self.assertFalse(store_manager_may_approve(13, 11.69))
        self.assertFalse(store_manager_may_approve(13, 14.31))

    def test_a_first_price_goes_to_head_office(self):
        self.assertFalse(store_manager_may_approve(0, 5))
        self.assertFalse(store_manager_may_approve(0, 0))

    def test_head_office_approves_any_change(self):
        self.assertNotIn("condition", steps(APPROVE, HEAD)[0])

    def test_the_limit_reads_the_request_alone(self):  # a plain comparison of its own fields, no call
        cond = steps(APPROVE, STORE)[0]["condition"]
        self.assertNotIn("(", cond)
        self.assertTrue(set(re.findall(r"doc\.(\w+)", cond)) <= set(FIELDS))

    def test_either_approver_may_reject_and_the_approvers_are_mailed(self):
        self.assertEqual({t["allowed"] for t in steps(f"{PREFIX} Reject")}, {STORE, HEAD})
        self.assertEqual({t["next_state"] for t in steps(f"{PREFIX} Reject")}, {REJECTED})
        self.assertEqual(FLOW["send_email_alert"], 1)

    def test_an_approved_or_rejected_request_is_closed(self):  # editing it would change no price
        edit = {s["state"]: s["allow_edit"] for s in FLOW["states"]}
        writers = {p["role"] for p in MANIFEST["doctypes"][0]["permissions"] if p.get("write")}
        self.assertNotIn(edit[APPROVED], writers)
        self.assertNotIn(edit[REJECTED], writers)

    def test_each_store_sees_its_own_and_a_request_keeps_its_store(self):
        store = FIELDS["store"]
        self.assertEqual((store["options"], store["reqd"], store["set_only_once"]), ("POS Profile", 1, 1))
        self.assertNotIn("ignore_user_permissions", store)

    def test_a_price_is_asked_for_on_a_selling_list(self):
        self.assertIn('"selling", "=", 1', FIELDS["price_list"]["link_filters"])

    def test_it_opens_laid_out(self):
        boxes = {b["id"] for b in FLOW["workflow_data"]}
        for row in FLOW["states"] + FLOW["transitions"]:
            self.assertIn(row["workflow_builder_id"], boxes)


if __name__ == "__main__":
    unittest.main()

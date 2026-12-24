"""S35's answers, and the presses the bench recorded, against the published Desk action contract
(``desk_action.v1.schema.json`` in ``contracts/``, read by ``tools/contracts/check.py``)."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "service"), os.path.join(ROOT, "tools", "contracts")]
import app  # noqa: E402
import check  # noqa: E402
import route  # noqa: E402
from test_service import order  # noqa: E402


@unittest.skipUnless(check.available(), "the contracts folder is missing from this copy of the kit")
class ContractTest(unittest.TestCase):
    def test_every_answer_the_service_gives_holds(self):
        long = "S" * 140
        cases = {"sent": route.sent(order(), "Maadi Store - S", "Maadi"),
                 "sent from above": route.sent(order(territory="Heliopolis"), "Cairo Store - S", "Cairo"),
                 "sent, long names": route.sent(order(territory=long), long, long),
                 "sent, total moved": route.sent(order(), long, long, {"grand_total": 10 ** 9, "rounded_total": 10 ** 9}),
                 "already": route.already("Maadi Store - S", "Maadi"), "not saved": app._warning(app.NOT_SAVED), "already, long": route.already(long, long),
                 "not set up": app._warning(app.NOT_SET_UP), "refused": app._warning(app.REFUSED + app.CONNECT_AGAIN),
                 "no right": app._warning(app.NO_RIGHT),
                 "no territory": app._warning(app.NO_TERRITORY), "submitted": app._warning(app.SUBMITTED),
                 "gone": app._warning(app.GONE), "changed": app._warning(app.CHANGED),
                 "no store": app._warning(app.no_store(long)), "not taken": app._warning(app.not_taken(long)), "not read again": app._warning(app.unread(long)),
                 "a fee not read again": app._warning(app.unread_fee(long))}
        rule, was = {"account": long, "label": long, "cost_center": long}, order()
        on = dict(was, taxes=[{"charge_type": "Actual", "account_head": long, "description": long, "tax_amount": 10.0 ** 9}] * 2, grand_total=10 ** 9)
        for why in ("set", "kept", "none", "unused", "refused", "uncovered"):
            words = route.fee_words({"why": why, "rule": long, "row": rule, "bad": "another company's", "next": True}, was, on, off=False)
            cases.update({f"sent, {why}": route.sent(was, long, long, on, fee=words), f"already, {why}": route.already(long, long, order=on, fee=words, was=was),
                          f"put right, {why}": route.put_right(was, long, on, words)})
        for name, value in cases.items():
            self.assertEqual(check.errors("desk_action", "answer", value), [], name)

    def test_a_bad_answer_is_caught_by_the_contract(self):
        bad = {"message": {"title": "x", "body": "y" * 281, "level": "success"}, "refresh": True}
        self.assertTrue(check.errors("desk_action", "answer", bad))   # a body over 280: the checker is live


if __name__ == "__main__":
    unittest.main()

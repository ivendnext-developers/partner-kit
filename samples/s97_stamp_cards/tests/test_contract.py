"""S97's answers against the published contracts (``contracts/``, read by ``tools/contracts/check.py``)."""

import os
import sys
import unittest

import standin  # noqa: I001
import stc
from standin import World, campaign

sys.path.insert(0, os.path.join(standin.KIT, "tools", "contracts"))
import check  # noqa: E402


@unittest.skipUnless(check.available(), "the contracts folder is missing from this copy of the kit")
class ContractTest(unittest.TestCase):
    def test_every_answer_holds(self):
        w = World(campaign(), campaign(name="B", title="Coffee"))
        s, t = w.sale(180), w.sale(5, customer=standin.STORE_CUSTOMER)
        c = stc.campaign_of(campaign())
        for answer in ({"verdict": "allow"}, stc.too_few(4, ["HALF6"], 6), *(stc.refuse(x, code="C" * 200, title="T" * 200)
                       for x in (stc.ADD_CUSTOMER, stc.NOT_GIVING, stc.NOT_HERE, stc.TWO_RUNNING, stc.IN_USE))):
            self.assertEqual(check.errors("partner_check", "answer", answer), [], answer)
        for answer in (w.earn(s), w.earn(t, walk_in=True), stc.earn_answer([(c, stc.Card(), (0, ""))], "x")):
            self.assertEqual(check.errors("earn", "answer", answer), [], answer)
        for answer in (stc.key_answer([], stc.date_of("2026-07-10")), stc.key_answer([], stc.date_of("2026-07-10"), False), stc.key_answer([(c, stc.Card(), (0, ""))] * 2, stc.date_of("2026-07-10")), stc.message(stc.NO_CUSTOMER),
                       stc.message("x" * 400, "warning")):
            self.assertEqual(check.errors("remote_till_key", "answer", answer), [], answer)

    def test_the_button_in_desk(self):
        w = World(campaign(), campaign(name="B", title="B" * 80))
        w.earn(w.sale(180))
        w.looking = True
        for name in ("Spring stamps", "B"):
            code, out = w.post("look", {"point": "desk_action/1", "context": {"records": [{"name": name}]}})
            self.assertEqual((code, check.errors("desk_action", "answer", out)), (200, []))

    def test_a_bad_answer_is_caught(self):
        self.assertTrue(check.errors("earn", "answer", {"verdict": "earned", "lines": ["x" * 49]}))
        self.assertTrue(check.errors("partner_check", "answer", {"verdict": "refuse"}))


if __name__ == "__main__":
    unittest.main()

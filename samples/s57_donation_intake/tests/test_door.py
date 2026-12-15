"""S57 0.2.0's laptop tests: what the donation door's walk asked for (W236f, Goodwill, 28 Nov). A way in from Desk (the
Donations page: the list, No receipt yet, the report, today's count); a Receipt choice (never a tick) that keeps a donor
who wanted none off No receipt yet; the receipt's words (Donation, Door, 1 Box); a count of today's donations. No
receipt for no goods is in test_manifest; the donor's name stays typed (test_manifest).

    python3 -m unittest discover -s samples/s57_donation_intake/tests -p 'test_*.py'
"""
import json
import os
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())
P = MANIFEST["prefix"]
DONATION = f"{P} Donation"
DT = {d["name"]: d for d in MANIFEST["doctypes"]}
F = {f["fieldname"]: f for f in DT[DONATION]["fields"]}
REPORTS = {r["name"]: r for r in MANIFEST["reports"]}
HTML = MANIFEST["print_formats"][0]["html"]
WORDS = MANIFEST["translations"][0]["words"]

try:
    import jinja2
    from jinja2.sandbox import SandboxedEnvironment
except ImportError:
    if os.environ.get("S57_REQUIRE_JINJA"):
        raise
    jinja2 = None


def render(doc, letter_head="<b>The charity</b>"):
    """The donor receipt as a site renders it: the record, its letter head, and _() as the identity."""
    env = SandboxedEnvironment(autoescape=True)
    return env.from_string(HTML).render(doc=doc, letter_head=letter_head, no_letterhead=0, _=lambda s: s)


class Doc(dict):
    __getattr__ = dict.get

    def get_formatted(self, f):
        return self.get(f) or ""


class DoorTest(unittest.TestCase):
    def test_a_way_in_from_desk(self):
        (ws,) = MANIFEST["workspaces"]
        cards = [b["data"]["number_card_name"] for b in ws["blocks"] if b["type"] == "number_card"]
        self.assertEqual(cards, [f"{P} Donations today"])            # the day's count, on the page
        self.assertEqual(ws["number_cards"], [{"number_card_name": f"{P} Donations today"}])   # the page's own card row: no row, no number
        links = [(s["type"], s["link_to"]) for s in ws["shortcuts"]]
        self.assertEqual(links, [("DocType", DONATION), ("Report", f"{P} No receipt yet"), ("Report", f"{P} Donations")])
        shown = {b["data"]["shortcut_name"] for b in ws["blocks"] if b["type"] == "shortcut"}
        self.assertEqual(shown, {s["label"] for s in ws["shortcuts"]})   # every shortcut on the page, none hidden
        self.assertTrue(set(l for t, l in links if t == "Report") <= set(REPORTS))

    def test_no_receipt_yet_lists_the_donors_waiting_oldest_first(self):
        r = REPORTS[f"{P} No receipt yet"]
        self.assertEqual(r["filters"], [["workflow_state", "=", f"{P} Received"], ["receipt", "=", "Wanted"]])
        self.assertEqual(r["order_by"], "received_on asc")
        self.assertLessEqual(set(r["columns"]) - {"name"}, set(F))

    def test_receipt_wanted_is_a_choice_never_a_tick(self):
        f = F["receipt"]
        self.assertEqual((f["fieldtype"], f["options"].split("\n"), f["default"]), ("Select", ["Wanted", "Not wanted"], "Wanted"))

    @unittest.skipUnless(jinja2, "jinja2 is not installed: the receipt's rendering test did not run")
    def test_one_box_is_a_box(self):
        goods = [Doc(category="Clothing", description="coats", quantity=1, unit="Boxes"), Doc(category="Books", quantity=2, unit="Boxes"),
                 Doc(category="Toys", quantity=1, unit="Bags"), Doc(category="Shoes", quantity=1, unit="Items")]
        out = render(Doc(name="DON-00001", store_name="North door", received_on="2026-12-15", goods=goods,
                         workflow_state=f"{P} Receipt given"))
        for text in ("1 Box<", "2 Boxes<", "1 Bag<", "1 Item<", "Donation receipt · DON-00001", "Door North door", "an anonymous donor"):
            self.assertIn(text, out)
        self.assertNotIn("Boxe<", out)
        self.assertIn("no value is stated", out)

    def test_the_door_s_own_words(self):
        self.assertEqual((WORDS[DONATION], WORDS[f"{P} Donations"]), ("Donation", "Donations"))
        self.assertEqual((F["store"]["label"], F["received_on"]["label"]), ("Door", "Day"))
        self.assertIn('_("Door")', HTML)
        self.assertNotIn("Received at", HTML)
        for name in [r for r in REPORTS] + [c["name"] for c in MANIFEST["number_cards"]] + [w["name"] for w in MANIFEST["workspaces"]]:
            self.assertIn(name, WORDS)

    def test_a_count_of_today_s_donations(self):
        (c,) = MANIFEST["number_cards"]
        self.assertEqual((c["document_type"], c["function"]), (DONATION, "Count"))
        self.assertIn(["received_on", "Timespan", "today"], c["filters"])
        self.assertIn(["workflow_state", "!=", f"{P} Cancelled"], c["filters"])   # a door's own count: its roles' door permissions narrow it


if __name__ == "__main__":
    unittest.main()

"""S70's manifest: the funding (terms the team fills, figures only the service writes), the claim (written only by the
service, then the buyer's workflow: Purchase Manager sends, agrees and reopens), the lock on a claim once sent, the
print, the two lists, the button for the team and the buyer, and the roles' rights.

    python3 -m unittest discover -s samples/s70_supplier_funding/tests -p 'test_*.py'
"""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
MANIFEST = os.path.join(SAMPLE, "manifest.json")
sys.path[:0] = [SAMPLE, os.path.join(SAMPLE, "service"), HERE]
import coupons  # noqa: E402
import offer  # noqa: E402
import result  # noqa: E402
import spf  # noqa: E402

sys.path.insert(0, os.path.join(SAMPLE, "..", "..", "tools", "manifest"))
from validate import validate  # noqa: E402

FEED = {"name": "PP SPF Supplier funding feed",
        "description": "the supplier funding service reads promotions and their sales and writes the results and the claim as this user",
        "events": ["PP SPF Funding"], "reads_events": False}
SERVICE = {"key": "work", "point": "desk_action", "label": "Supplier funding",
           "endpoint_url": "https://host.docker.internal:8125/spf/work", "timeout_seconds": 10}
SEND = {"key": "send", "point": "desk_action", "label": "Supplier funding: check and send",
        "endpoint_url": "https://host.docker.internal:8125/spf/send", "timeout_seconds": 10}
COUPON = {"key": "coupon", "point": "desk_action", "label": "Promotion funding: coupon results",
          "endpoint_url": "https://host.docker.internal:8125/spf/coupon", "timeout_seconds": 10}
INT, TEAM, BUYER = "PP SPF Integration", "PP SPF Promotions", "Purchase Manager"
MASTER = "Promotion Bonus Buys Master"
TERMS = {"promotion", "supplier", "status", "basis", "per_unit", "share", "fixed_sum", "cap", "items", "like_funding"}


class ManifestTest(unittest.TestCase):
    def setUp(self):
        with open(MANIFEST) as f:
            self.m = json.load(f)
        self.types = {d["name"]: d for d in self.m["doctypes"]}
        self.funding = {f["fieldname"]: f for f in self.types[spf.FUNDING]["fields"]}
        self.claim = {f["fieldname"]: f for f in self.types[spf.CLAIM]["fields"]}

    def test_the_planning_page_lists_the_two_reports_and_the_coming_offers_short_of_stock(self):
        says = {s["name"]: s.pop("says", "") for s in self.m["planning_screens"]}
        self.assertTrue(all(0 < len(says[s["name"]]) <= 75 for s in self.m["planning_screens"] if not s.get("set_up")))      # what its box says it is for
        for t in self.m["translations"][1:]:                 # and in the languages the till speaks
            self.assertEqual(set(t["words"]), {v for v in says.values() if v} | {s["line"]["text"] for s in self.m["planning_screens"] if s.get("line")}, t["language"])
        self.assertEqual([t["language"] for t in self.m["translations"]], ["en", "es", "fr", "ar"])
        self.assertEqual(self.m["planning_screens"], [
            {"kind": "report", "name": "PP SPF Offer checks", "line": {"number_card": "PP SPF Offers short of stock", "text": "Coming offers short of stock: {0}"}},
            {"kind": "report", "name": "PP SPF Promotion results"}])
        (c,) = self.m["number_cards"]
        self.assertEqual((c["document_type"], c["function"], c["filters"]), (spf.FUNDING, "Count", [["check_short", ">", 0], ["start_date", "Timespan", "next 30 days"]]))
        self.assertEqual((self.funding["check_short"]["fieldtype"], self.funding["start_date"]["fieldtype"]), ("Int", "Date"))

    def test_the_kits_checker_passes_it(self):
        self.assertEqual(validate(self.m), [])

    def test_the_team_fills_the_terms_and_every_figure_is_the_services(self):
        data = {k for k, f in self.funding.items() if f["fieldtype"] not in ("Section Break", "Column Break")}
        self.assertEqual({k for k in data if not self.funding[k].get("read_only")}, TERMS)
        written = set(spf.RESULTS) | {"clashes", "worked_out_at"} | set(offer.FIELDS + offer.TABLES) | {"checked_at"} | set(result.FIELDS + result.TABLES)
        self.assertEqual(data - TERMS, written)
        self.assertEqual(self.funding["basis"]["options"].split("\n"), ["", *spf.BASES, spf.OWN])      # nothing chosen for her: a claim is never forgotten, nor made, without a word
        self.assertEqual(self.funding["status"]["options"].split("\n"), [spf.PROPOSED, spf.AGREED_TERMS, spf.ENDED, spf.OWN_STATUS])
        self.assertFalse(self.funding["items"].get("reqd"))       # a child table that may be empty is never reqd
        self.assertEqual(self.funding["promotion"]["options"], MASTER)

    def test_the_claim_is_the_services_but_its_credit_note(self):
        data = {k for k, f in self.claim.items() if f["fieldtype"] not in ("Section Break", "Column Break")}
        self.assertEqual({k for k in data if not self.claim[k].get("read_only")}, {"credit_note"})
        self.assertTrue(set(spf.CLAIM_FIGURES) | {"lines", "funding", "promotion", "supplier"} <= data)
        line = {f["fieldname"] for f in self.types[self.claim["lines"]["options"]]["fields"]}
        self.assertEqual(line, {"store", "item", "units", "discount", "returned_units", "amount"})
        clash = {f["fieldname"] for f in self.types[self.funding["clashes"]["options"]]["fields"]}
        self.assertEqual(clash, {"promotion", "title", "starts", "ends", "items", "stores"})

    def test_the_buyer_sends_agrees_and_reopens(self):
        (wf,) = self.m["workflows"]
        self.assertEqual(wf["document_type"], spf.CLAIM)
        self.assertEqual([s["state"] for s in wf["states"]], [spf.DRAFT, spf.SENT, spf.AGREED])
        self.assertEqual(sorted((t["state"], t["next_state"], t["allowed"]) for t in wf["transitions"]),
                         sorted([(spf.DRAFT, spf.SENT, INT), (spf.SENT, spf.AGREED, BUYER), (spf.SENT, spf.DRAFT, BUYER)]))

    def test_no_person_is_offered_the_unchecked_step_to_sent(self):
        # 0.5: a claim went to the supplier on old figures, because Send was a person's step that checked nothing
        (to_sent,) = [t for t in self.m["workflows"][0]["transitions"] if t["next_state"] == spf.SENT]

        class Doc:
            def __init__(self, mark, by):
                self.checked_move, self.modified_by = mark, by
        for mark, by, offered in ((spf.SEND_MOVE, "pp_spf@integration.example", True), (None, "pp_spf@integration.example", False),
                                  (spf.SEND_MOVE, "Administrator", False), (spf.SEND_MOVE, "buyer@shop.example", False),
                                  (spf.SEND_MOVE, None, False)):
            self.assertEqual(bool(eval(to_sent["condition"], {"doc": Doc(mark, by)})), offered, (mark, by))
        self.assertLessEqual(len(to_sent["condition_words"]), 140)
        mark = self.claim["checked_move"]
        self.assertEqual((mark["hidden"], mark["read_only"], mark["no_copy"]), (1, 1, 1))
        # 0.6, what a sent claim finished as: written by the service with its own step, for the site writes a state's Update
        # Field only for a step taken under Actions. So the workflow is as it was, and an update keeps the retailer's steps
        done = self.claim[spf.MARK]
        self.assertEqual((done["fieldtype"], done["hidden"], done["read_only"], done["no_copy"]), ("Data", 1, 1, 1))
        self.assertFalse([s for s in self.m["workflows"][0]["states"] if "update_field" in s])

    def test_a_claim_sent_is_locked_but_its_credit_note(self):
        (rule,) = self.m["save_rules"]
        self.assertEqual((rule["kind"], rule["record_type"], rule["states"], rule["mode"]),
                         ("locked_in_state", spf.CLAIM, [spf.SENT, spf.AGREED], "refuse"))
        figures = {k for k, f in self.claim.items() if f["fieldtype"] not in ("Section Break", "Column Break")} - {"credit_note", "checked_move", "finished_as", *spf.CLAIM_NOTES}
        self.assertEqual(set(rule["locked_fields"]), figures)

    def test_the_print_says_a_claim_not_sent_is_not_sent(self):
        (p,) = self.m["print_formats"]
        self.assertEqual(p["doc_type"], spf.CLAIM)
        try:
            import jinja2
        except ImportError:
            self.skipTest("jinja2 is not installed")

        class Doc(dict):
            __getattr__ = dict.get

            def get_formatted(self, k):
                return str(self.get(k))

        def says(state, mark=None):
            html = jinja2.Environment().from_string(p["html"]).render(doc=Doc(lines=[], workflow_state=state, finished_as=mark), _=lambda x: x)
            return next((w for w in ("Draft: not yet sent to the supplier.", "Not yet sent to the supplier.") if w in html), "")
        self.assertEqual([says(spf.DRAFT), says(spf.DRAFT, "Sent"), says(None)], ["Draft: not yet sent to the supplier."] * 3)
        self.assertEqual([says("Area manager checked"), says("Area manager Agreed")], ["Not yet sent to the supplier."] * 2)
        self.assertEqual([says(spf.SENT, "Sent"), says(spf.SENT), says(spf.AGREED), says("Part paid", "Sent")], [""] * 4)
        self.assertIn("letter_head and not no_letterhead", p["html"])
        self.assertIn('dir="auto"', p["html"])

    def test_print_on_a_claim_opens_the_statement(self):
        self.assertIn(("PP SPF Claim", "default_print_format", "PP SPF Supplier claim"), [(p["doc_type"], p["property"], p["value"]) for p in self.m["property_setters"]])

    def test_the_buyer_alone_checks_and_sends_a_claim_until_it_is_sent(self):
        b = self.m["desk_actions"][1]
        self.assertEqual((b["record_type"], b["label"], b["service"], b["send_fields"], b["roles"]),
                         (spf.CLAIM, "Check and send", "send", "name", [BUYER]))
        self.assertEqual(b["conditions"], [{"field": "workflow_state", "operator": "!=", "value": s} for s in (spf.SENT, spf.AGREED)])

    def test_the_button_on_the_funding_for_the_team_and_the_buyer(self):
        b, _send, _coupon = self.m["desk_actions"]
        self.assertEqual((b["record_type"], b["label"], b["service"], b["send_fields"]), (spf.FUNDING, "Work out", "work", "name"))
        self.assertEqual(sorted(b["roles"]), sorted([TEAM, BUYER]))
        self.assertEqual(self.m["allowed_urls"], [s["endpoint_url"] for s in self.m["extension_subscriptions"]])

    def test_the_rights(self):
        rights = {(r["role"], r["doctype"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual(rights[(INT, "POS Invoice")], ["read", "report"])
        self.assertEqual(rights[(INT, "Sales Invoice")], ["read", "report"])
        for dt in (MASTER, "Item", "Item Price", "Bin", "Warehouse", "Company", "System Settings"):
            self.assertEqual(rights[(INT, dt)], ["read"], dt)
        for dt in (MASTER, "Supplier", "Item"):
            self.assertEqual(rights[(TEAM, dt)], ["select"], dt)          # the funding's links, nothing more
        perms = {p["role"]: p for p in self.types[spf.FUNDING]["permissions"]}
        self.assertEqual(sorted(k for k, v in perms[INT].items() if v == 1), ["read", "write"])
        claim = {p["role"]: p for p in self.types[spf.CLAIM]["permissions"]}
        self.assertEqual(sorted(k for k, v in claim[INT].items() if v == 1), ["create", "read", "write"])
        self.assertFalse(claim[TEAM].get("create"))                       # only the press makes a claim

    def test_the_check_before_the_first_day(self):
        # 0.8: shown once there is one, between the terms and the results on a new site and an updated one alike
        fields = self.types[spf.FUNDING]["fields"]
        names = [f["fieldname"] for f in fields]
        for k in ("section_check", "section_check_figures", "section_check_items", "section_check_stores"):
            self.assertEqual(self.funding[k]["depends_on"], "eval:doc.checked_at", k)
            self.assertTrue(names.index("like_funding") < names.index(k) < names.index("section_results"), k)
        (order,) = [p for p in self.m["property_setters"] if p["property"] == "field_order"]
        self.assertEqual((order["doc_type"], json.loads(order["value"])), (spf.FUNDING, names))
        self.assertTrue(all(self.funding[k]["read_only"] and self.funding[k]["no_copy"] for k in offer.FIELDS + offer.TABLES))    # Duplicate asks again
        made = offer.check_of(offer.offer_of({"table_get_items": [{"source_type": "Item", "source_key": "X", "quantity": 1}]}),
                              {"basis": spf.OWN, "rate": 0, "cap": 0}, {"X": {}}, ["A"], {}, {}, {}, lambda i, s: 1, {}, {}, {}, None, "2026-12-20", "")
        self.assertEqual(set(made) - {"_"}, set(offer.FIELDS + offer.TABLES) - {"check_summary", "check_days", "check_like"})
        for table in offer.TABLES:
            cols = self.types[self.funding[table]["options"]]["fields"]
            self.assertEqual({f["fieldname"] for f in cols}, set(made[table][0]), table)
            self.assertLessEqual(sum(f.get("columns", 0) for f in cols if f.get("in_list_view")), 10, table)
            self.assertTrue(all(f["options"] == "currency" for f in cols if f["fieldtype"] == "Currency"), table)     # the promotion's, not the site's
        report = next(x for x in self.m["reports"] if x["name"] == "PP SPF Offer checks")
        self.assertEqual((report["filters"], report["columns"][:4]), ([["checked_at", "is", "set"]], ["promotion", "start_date", "check_below", "check_short"]))

    def test_after_the_offer(self):
        # 0.9: the result by store, last year's days, the counts; no new right, and the service never keeps who
        self.assertTrue(all(self.funding[k]["read_only"] and self.funding[k]["no_copy"] for k in result.FIELDS + result.TABLES))
        made = result.result_of([], [], {}, (1, 1), [], [], {"stores": {}, "promo_sales": 0, "customers": 0, "nameless": 0}, {}, ["A"], "")
        self.assertEqual(set(made), set(result.FIELDS + result.TABLES))
        self.assertEqual(set(result.not_yet("")), set(made))
        cols = self.types[self.funding["result_stores"]["options"]]["fields"]
        self.assertEqual({f["fieldname"] for f in cols}, set(made["result_stores"][0]))
        self.assertLessEqual(sum(f.get("columns", 0) for f in cols if f.get("in_list_view")), 10)
        self.assertTrue(all(f["options"] == "currency" for f in cols if f["fieldtype"] == "Currency"))
        self.assertFalse([f for t in self.types.values() for f in t["fields"] if f.get("options") == "Customer"])
        self.assertNotIn("Customer", {r["doctype"] for r in self.m["role_rights"]})
        money = {t["name"]: {f["fieldname"] for f in t["fields"] if f["fieldtype"] == "Currency" and f.get("options") == "currency"} for t in self.types.values()}
        for r in self.m["reports"]:         # a list without the currency column shows the site's own sign on another currency's money
            self.assertTrue("currency" in r["columns"] or not money[r["ref_doctype"]] & set(r["columns"]), r["name"])
        results = next(r for r in self.m["reports"] if r["name"] == "PP SPF Promotion results")["columns"]
        self.assertEqual(results[8:12], ["lift_words", "lift_year_words", "promo_sales", "customers"])

    def test_a_coupon_result_is_the_teams_to_ask_and_the_services_to_fill(self):
        fields = {f["fieldname"]: f for f in self.types[coupons.RESULT]["fields"] if f["fieldtype"] not in ("Section Break", "Column Break")}
        asked = {k for k, f in fields.items() if not f.get("read_only")}
        self.assertEqual(asked, {"coupon", "from_date", "to_date"})
        for k in asked:                 # once it is worked out, its figures are of that coupon and those days: another result for others
            self.assertEqual((fields[k]["reqd"], fields[k]["read_only_depends_on"]), (1, "eval:doc.worked_out_at"), k)
        self.assertEqual(set(fields) - asked, set(coupons.FIGURES) | {"stores", "worked_out_at"})
        self.assertTrue(all(fields[k].get("no_copy") for k in set(fields) - asked))       # Duplicate asks for other days
        self.assertEqual([f["fieldname"] for f in self.types[fields["stores"]["options"]]["fields"]], ["store", "used", "sales", "taken_off", "currency"])
        for k in ("section_results", "section_given", "section_stores"):        # no 0 that reads as "nobody used it"
            self.assertEqual(next(f for f in self.types[coupons.RESULT]["fields"] if f["fieldname"] == k)["depends_on"], "eval:doc.worked_out_at")
        self.assertEqual(fields["given_used"]["default"], "Press Work out")
        b = self.m["desk_actions"][2]
        self.assertEqual((b["record_type"], b["label"], b["service"], sorted(b["roles"])), (coupons.RESULT, "Work out", "coupon", sorted([TEAM, BUYER])))
        perms = {p["role"]: sorted(k for k, v in p.items() if v == 1) for p in self.types[coupons.RESULT]["permissions"]}
        self.assertEqual(perms[INT], ["read", "write"])
        self.assertIn("create", perms[TEAM])
        self.assertNotIn("write", perms[BUYER])
        rights = {(r["role"], r["doctype"]): r["rights"] for r in self.m["role_rights"]}
        self.assertEqual((rights[(INT, "Coupon")], rights[(INT, "Coupon Ledger")], rights[(TEAM, "Coupon")]), (["read"], ["read"], ["select"]))
        report = next(r for r in self.m["reports"] if r["ref_doctype"] == coupons.RESULT)
        self.assertEqual(report["columns"][:7], ["coupon", "from_date", "to_date", "used", "given_used", "sales", "taken_off"])

    def test_the_claim_shows_under_its_funding(self):
        self.assertEqual(self.m["links"], [{"doctype": spf.FUNDING, "link_doctype": spf.CLAIM, "link_fieldname": "funding",
                                            "group": "Claim"}])
        self.assertEqual(self.claim["funding"]["options"], spf.FUNDING)

    def test_history_is_kept(self):
        self.assertTrue(self.types[spf.FUNDING]["track_changes"])
        self.assertTrue(self.types[spf.CLAIM]["track_changes"])

    def test_the_feed_registration_is_frozen(self):
        self.assertEqual(self.m["registered_applications"], [FEED])

    def test_what_a_person_reads_names_no_code(self):
        self.assertEqual(self.m["title"], "Promotion funding")
        self.assertNotIn(spf.PREFIX, self.m["description"])
        words = self.m["translations"][0]["words"]
        self.assertEqual((words["PP SPF"], words[TEAM]), ("Promotion funding", "Promotions"))      # Desk's side menu; the role
        self.assertEqual(words[spf.FUNDING], "Promotion review")      # a check, a result and a claim alike: its button reads Add Promotion review

    def test_the_service_entries_are_frozen(self):
        # an update compares the whole entry: a changed one is switched off and its consent cleared on every site. The
        # claim's button has a service of its own (0.5), because a new button that names a listed service clears its consent,
        # and so has a coupon result's (0.7)
        self.assertEqual(self.m["extension_subscriptions"], [SERVICE, SEND, COUPON])

    def test_our_own_promotion_needs_no_supplier(self):
        # 0.2: the supplier, its status and its cap are asked only when a supplier pays
        need = f"eval:doc.basis && doc.basis!='{spf.OWN}'"      # before she chose, neither a supplier nor an amount is asked for
        # 0, never left out: an update keeps a property the new manifest leaves out (the bench's first run, 15 Dec)
        self.assertEqual(self.funding["supplier"]["reqd"], 0)
        self.assertEqual(self.funding["supplier"]["mandatory_depends_on"], need)
        for k in ("supplier", "status", "cap"):
            self.assertEqual(self.funding[k]["depends_on"], need, k)
        self.assertTrue(self.funding["basis"]["reqd"])
        # own and funded promotions told apart in the list, its filter and the results report
        self.assertTrue(self.funding["basis"]["in_list_view"] and self.funding["basis"]["in_standard_filter"])
        for results in (r for r in self.m["reports"] if r["ref_doctype"] == spf.FUNDING):
            self.assertIn("basis", results["columns"])

    def test_the_lift_reads_in_words(self):
        # 0.3 (the walk of 19 Dec, V1): a Percent field is never blank on the site, so a new item's lift read 0%
        words, number = self.funding["lift_words"], self.funding["lift"]
        self.assertEqual((words["fieldtype"], words["label"], words["read_only"]), ("Data", "Lift in units", 1))
        self.assertIn("No sales before", words["description"])
        # never blank on a site that has it: the service tells it from a site still on an earlier version
        self.assertEqual(words["default"], "Press Work out")
        self.assertEqual(spf.NEWER, ("lift_words", "promo_units"))
        # 1, never left out: an update keeps a property the new manifest leaves out
        self.assertEqual((number["fieldtype"], number["hidden"]), ("Percent", 1))
        names = list(self.funding)
        self.assertEqual(names.index("lift_words"), names.index("lift") + 1)

    def test_our_own_promotion_is_marked_so_not_proposed(self):
        # 0.3 (V2): the form's header and the list read the mark, never the hidden Status's Proposed
        self.assertEqual(self.m["list_marks"], [{
            "record_type": spf.FUNDING, "label": "Our own promotion", "colour": "gray", "sequence": 10,
            "conditions": [{"field": "basis", "operator": "=", "value": spf.OWN}]}])

    def test_the_results_list_shows_the_money_first(self):
        # 0.3 (V5): at 1440 px the list showed up to Units sold. Measured on a 26.12.0 site: after Desk's own ID
        # column there is room for seven columns, so the promotion and the six figures come first
        results = next(r for r in self.m["reports"] if r["name"] == "PP SPF Promotion results")
        self.assertEqual(results["columns"][:9], ["promotion", "units", "promo_units", "sales", "discount", "funding",
                                                  "net_cost", "margin", "lift_words"])
        self.assertNotIn("lift", results["columns"])

    def test_the_units_on_the_promotion_stand_beside_the_units_sold(self):
        # 0.4: Units sold counts every unit of the items, so it stood beside the promotion's own discount unexplained
        names = list(self.funding)
        self.assertEqual(names.index("promo_units"), names.index("units") + 1)
        self.assertEqual((self.funding["promo_units"]["label"], self.funding["promo_units"]["read_only"]),
                         ("Units on the promotion", 1))

    def test_promotions_by_lift_sorts_by_the_number_and_shows_the_words(self):
        # 0.4: the words sort as text; the hidden number would read 0% where nothing sold before, so it sorts unseen
        r = next(r for r in self.m["reports"] if r["name"] == "PP SPF Promotions by lift")
        self.assertEqual(r["order_by"], "lift desc")
        self.assertEqual(r["columns"][:2], ["promotion", "lift_words"])
        self.assertNotIn("lift", r["columns"])


if __name__ == "__main__":
    unittest.main()

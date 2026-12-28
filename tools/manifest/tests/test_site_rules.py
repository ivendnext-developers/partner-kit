"""tools/manifest/site_rules.py: what the shop's install stops on that its checker passes — stdlib only:
    python3 -m unittest discover -s tools/manifest/tests -v

The base is S33's manifest, which passes both."""

import copy
import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from site_rules import refusals as site  # noqa: E402
from validate import validate  # noqa: E402

BASE = json.loads((HERE.parents[2] / "samples" / "s33_click_and_collect" / "manifest.json").read_text())
ADDED = "pp_ccb_handed_over"           # a field BASE adds to the shop's Delivery Note


class WhatItNoLongerStops(unittest.TestCase):
    def test_the_base_passes_both(self):
        self.assertEqual((validate(BASE), site(BASE)), ([], []))

    def test_a_report_on_a_field_it_adds_and_a_workspace_on_its_own_report_pass(self):
        # both installed on the test bench at POS build 2.1.0.679
        m = copy.deepcopy(BASE)
        m["reports"].append({"name": "PP CCB Waiting", "ref_doctype": "Delivery Note", "columns": ["name", ADDED], "filters": [[ADDED, "=", 0]]})
        m["workspaces"] = [{"name": "PP CCB Home", "shortcuts": [{"type": "Report", "link_to": "PP CCB Waiting"}]}]
        m["number_cards"] = [{"name": "PP CCB Count", "document_type": "Delivery Note", "aggregate_function_based_on": ADDED}]
        m["dashboard_charts"] = [{"name": "PP CCB Chart", "document_type": "Delivery Note", "based_on": ADDED}]
        self.assertEqual(site(m), [])


class LongNames(unittest.TestCase):
    def test_a_record_types_name_over_61_characters_is_refused_and_61_passes(self):
        m = copy.deepcopy(BASE)
        m["doctypes"] = [{"name": "X" * 61, "fields": []}]
        self.assertEqual(site(m), [])
        m["doctypes"][0]["name"] = "X" * 62
        self.assertIn("limited to 61", site(m)[0]["reason"])


class HiddenAndRequired(unittest.TestCase):
    def test_a_hidden_required_field_with_no_default_is_refused_and_shown_or_defaulted_passes(self):
        m = copy.deepcopy(BASE)
        m["doctypes"] = [{"name": "PP CCB Row", "fields": [{"fieldname": "key", "fieldtype": "Data", "label": "Key",
                                                            "reqd": 1, "hidden": 1}]}]
        self.assertIn("cannot be hidden and mandatory without default", site(m)[0]["reason"])
        m["doctypes"][0]["fields"][0]["default"] = "x"
        self.assertEqual(site(m), [])
        m["doctypes"][0]["fields"][0].pop("default")
        m["doctypes"][0]["fields"][0]["hidden"] = 0
        self.assertEqual(site(m), [])

    def test_no_sample_has_one(self):
        for f in sorted((HERE.parents[2] / "samples").glob("*/manifest.json")):
            bad = [r for r in site(json.loads(f.read_text())) if "hidden" in r["reason"]]
            self.assertEqual(bad, [], f.parent.name)


class AnyRecordTypeLink(unittest.TestCase):
    """A Dynamic Link's options name the field that says which record type: a Link to DocType, or a Select."""

    def bad(self, *kind, options="kind"):
        m = copy.deepcopy(BASE)
        m["doctypes"] = [{"name": "PP CCB Row", "fields": [
            {"fieldname": "kind", "label": "Kind", **dict(zip(("fieldtype", "options"), kind))},
            {"fieldname": "ref", "fieldtype": "Dynamic Link", "label": "Record", "options": options}]}]
        self.assertEqual([r for r in validate(m) if "Dynamic" in r["reason"]], [])      # only the install refuses it
        return [r["where"] for r in site(m) if "Dynamic Link" in r["reason"]]

    def test_a_link_to_doctype_and_a_select_pass_and_any_other_field_is_refused(self):
        self.assertEqual(self.bad("Link", "DocType"), [])
        self.assertEqual(self.bad("Select", "Sales Invoice\nPOS Invoice"), [])
        self.assertEqual(self.bad("Data"), ["doctypes[0].fields[1]"])
        self.assertEqual(self.bad("Link", "Stock Entry"), ["doctypes[0].fields[1]"])
        self.assertEqual(self.bad("Link", "DocType", options="other"), ["doctypes[0].fields[1]"])       # no such field
        self.assertEqual(self.bad("Link", "DocType", options=None), ["doctypes[0].fields[1]"])

    def test_no_sample_has_one(self):
        for f in sorted((HERE.parents[2] / "samples").glob("*/manifest.json")):
            bad = [r for r in site(json.loads(f.read_text())) if "Dynamic Link" in r["reason"]]
            self.assertEqual(bad, [], f.parent.name)


class FeedDescription(unittest.TestCase):
    """The shop's Registered Application keeps 140 characters of description."""

    def test_a_feed_description_over_140_characters_is_refused_and_140_passes(self):
        m = copy.deepcopy(BASE)
        reg = m.setdefault("registered_applications", [{"name": "PP CCB feed", "events": ["Delivery Note"]}])[0]
        reg["description"] = "x" * 140
        self.assertEqual([r for r in site(m) if "description" in r["reason"]], [])
        reg["description"] = "x" * 141
        self.assertEqual(validate(m), [])                 # the shop's checker passes it: only the install refuses it
        self.assertTrue(any("141 characters" in r["reason"] for r in site(m)))

    def test_every_sample_feed_description_fits(self):
        for f in sorted((HERE.parents[2] / "samples").glob("*/manifest.json")):
            bad = [r for r in site(json.loads(f.read_text())) if "description" in r["reason"]]
            self.assertEqual(bad, [], f.parent.name)

class MarkOnAWorkflow(unittest.TestCase):
    """The shop's list mark refuses a record type with a workflow (list_mark.py validate_mark), at the install."""

    def test_a_mark_on_a_record_type_with_a_workflow_is_refused_and_without_one_passes(self):
        m = json.loads((HERE.parents[2] / "samples" / "s73_orders_waiting" / "manifest.json").read_text())
        line = m["doctypes"][0]["name"]
        m["list_marks"] = [{"record_type": line, "label": "Open", "colour": "blue", "sequence": 10,
                            "conditions": [{"field": "item", "operator": "is", "value": "set"}]}]
        self.assertEqual(validate(m), [])                 # the shop's checker passes it: only the install refuses it
        self.assertTrue(any(r["where"] == "list_marks[0]" for r in site(m)))
        m["workflows"][0]["is_active"] = 0
        self.assertEqual([r for r in site(m) if r["where"] == "list_marks[0]"], [])

    def test_no_sample_has_one(self):
        for f in sorted((HERE.parents[2] / "samples").glob("*/manifest.json")):
            bad = [r for r in site(json.loads(f.read_text())) if r["where"].startswith("list_marks")]
            self.assertEqual(bad, [], f.parent.name)


class ServiceLabel(unittest.TestCase):
    """A till service's label of 1 to 40 characters is the shop's checker's own refusal since POS build 2.1.0.798, so it
    left this list: ``validate.py`` says it, in the installer's words."""

    def test_the_checker_refuses_41_and_this_list_says_nothing(self):
        m = copy.deepcopy(BASE)
        m["extension_subscriptions"] = [{"key": "k", "point": "check", "label": "x" * 41}]
        self.assertEqual([r for r in site(m) if "label" in r["reason"]], [])
        self.assertTrue(any("1 to 40 characters" in r["reason"] for r in validate(m)))


class NotificationCalls(unittest.TestCase):
    """A call in a notification is the shop's checker's own refusal since POS build 2.1.0.798, so it left this list."""

    def note(self, **kw):
        m = copy.deepcopy(BASE)
        m["notifications"] = [dict({"name": "PP CCB Ready", "document_type": "Purchase Order", "event": "New",
                                    "subject": "Ready: {{ doc.name }}", "message": "<p>{{ doc.customer or doc.name }}</p>"}, **kw)]
        self.assertEqual(site(m), [])
        return [r["where"] for r in validate(m)]

    def test_fields_compared_and_shown_pass_and_a_call_is_refused_by_the_checker(self):
        # the refusal met on the v16 test bench on 2026-12-10 (S67)
        self.assertEqual(self.note(), [])
        self.assertEqual(self.note(condition="doc.grand_total > 50000"), [])
        self.assertEqual(self.note(message="<p>(see {{ doc.name }})</p>"), [])          # a bracket outside the tags
        self.assertEqual(self.note(message="<p>{{ (doc.why or '') | replace('a', 'b') }}</p>"), ["notifications[0].message"])
        self.assertTrue(self.note(condition="doc.get('x')"))
        self.assertEqual(self.note(subject="{% if len(doc.items) %}x{% endif %}"), ["notifications[0].subject"])


class TheSubjectLength(unittest.TestCase):
    def test_a_notification_subject_over_140_characters_is_refused_and_at_140_passes(self):
        m = copy.deepcopy(BASE)
        m["notifications"] = [{"name": "PP CCB Note", "document_type": "Delivery Note", "event": "Save", "channel": "Email",
                               "subject": "x" * 141, "message": "m"}]
        (r,) = site(m)
        self.assertEqual(r["where"], "notifications[0]")
        m["notifications"][0]["subject"] = "x" * 140
        self.assertEqual(site(m), [])



class FiveMarks(unittest.TestCase):
    def test_a_sixth_mark_on_one_record_type_is_refused_and_five_pass(self):
        m = copy.deepcopy(BASE)
        mark = lambda dt, n: {"record_type": dt, "label": f"M{n}", "colour": "gray", "sequence": n,  # noqa: E731
                              "conditions": [{"field": "name", "operator": "=", "value": str(n)}]}
        m["list_marks"] = [mark("Item", n) for n in range(5)] + [mark("Customer", n) for n in range(5)]
        self.assertEqual([r for r in site(m) if r["where"].startswith("list_marks")], [])
        m["list_marks"].append(mark("Item", 5))
        self.assertEqual([r["where"] for r in site(m) if r["where"].startswith("list_marks")], ["list_marks[10]"])


if __name__ == "__main__":
    unittest.main()

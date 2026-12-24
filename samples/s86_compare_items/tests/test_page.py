"""S86's page, run under node through ``tests/page_harness.js`` (a small stand-in for the browser): what a second scan
does, how the rows line up, and what the page says. Skipped where node is not installed."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")


def col(item, **more):
    return dict({"item": item, "item_name": f"Item {item}", "image": "", "price": 10, "currency": "USD", "unit": "", "on_hand": 1, "stock_unit": "",
                 "unread": 0, "warranty": 0, "attributes": [], "details": []}, **more)


def found(item, **more):
    return {"state": "ok", "column": col(item, **more)}


def beside(*cols):
    return {"state": "ok", "columns": list(cols)}


def page(steps=(), **opts):
    out = subprocess.run([NODE, os.path.join(HERE, "page_harness.js"), json.dumps(dict(opts, steps=list(steps)))], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class PageTest(unittest.TestCase):
    def heads(self, steps, **answers):
        return [a["head"] for a in page(steps, answers=answers)["after"]]

    def test_it_takes_the_context_out_of_the_address_and_waits_for_a_scan(self):
        out = page([{"scan": "A"}], answers={"find": [found("A")]})
        self.assertEqual((out["to"], out["applied"][0]), ("/cmp/", {"mode": "dark"}))
        self.assertEqual([s["verb"] for s in out["sent"]], ["open", "find", "with"])
        self.assertTrue(all(s["ctx"].endswith(".sig") for s in out["sent"]))
        self.assertEqual((out["sent"][1]["text"], out["sent"][1]["at"]), ("A", "chain.example.com"))
        self.assertEqual((out["after"][0]["box"], out["after"][0]["focused"]), ("", "box"))          # ready for the next scan

    def test_with_no_context_it_says_what_to_do(self):
        self.assertEqual(page(hash="")["first"]["note"], "Close this page and press Compare again.")

    def test_a_tap_anywhere_puts_the_cursor_in_the_box(self):
        out = page([{"tap": 1}])
        self.assertEqual(out["focused"], ["box", "box"])

    def test_the_first_items_alternatives_open_beside_it(self):
        self.assertEqual(self.heads([{"scan": "A"}], find=[found("A")], **{"with": [beside(col("B"), col("C"))]}), [["Item A", "Item B", "Item C"]])

    def test_a_second_scan_takes_the_place_of_the_apps_own_alternative(self):
        got = self.heads([{"scan": x} for x in "AXYZ"], find=[found(x) for x in "AXYZ"], **{"with": [beside(col("B"), col("C"))]})
        self.assertEqual(got, [["Item A", "Item B", "Item C"], ["Item A", "Item X", "Item B"], ["Item A", "Item X", "Item Y"], ["Item A", "Item X", "Item Z"]])

    def test_the_same_item_twice_changes_nothing_and_an_alternative_scanned_stays(self):
        got = self.heads([{"scan": x} for x in "AACX"], find=[found(x) for x in "AACX"], **{"with": [beside(col("B"), col("C"))]})
        self.assertEqual(got[1:], [["Item A", "Item B", "Item C"], ["Item A", "Item B", "Item C"], ["Item A", "Item C", "Item X"]])

    def test_a_scan_before_the_alternatives_come_is_never_pushed_out(self):
        steps = [{"scan": "A"}, {"scan": "X"}, {"answer": "late"}]
        got = self.heads(steps, find=[found("A"), found("X")], **{"with": [{"hold": "late", "then": beside(col("X"), col("B"), col("C"))}]})
        self.assertEqual(got, [["Item A"], ["Item A", "Item X"], ["Item A", "Item X", "Item B"]])

    def test_alternatives_of_an_item_taken_off_do_not_come_back(self):
        steps = [{"scan": "A"}, {"off": 0}, {"answer": "late"}]
        self.assertEqual(self.heads(steps, find=[found("A")], **{"with": [{"hold": "late", "then": beside(col("B"))}]})[-1], [])

    def test_two_scans_at_once_show_both_items(self):
        out = page([{"scan": "A", "quick": 1}, {"scan": "B"}, {"answer": "slow"}], answers={"find": [{"hold": "slow", "then": found("A")}, found("B")]})
        self.assertEqual(out["after"][-1]["head"], ["Item B", "Item A"])
        self.assertEqual((out["after"][0]["box"], out["after"][0]["note"]), ("", "Looking…"))      # ready before the answer

    def test_an_earlier_scans_list_or_refusal_never_covers_a_later_item(self):
        for old in ({"state": "ok", "items": [{"item": "P1", "item_name": "Phone one"}], "more": 0}, {"state": "not_found", "why": "No item with this code or name."}):
            out = page([{"scan": "phone", "quick": 1}, {"scan": "B"}, {"answer": "slow"}], answers={"find": [{"hold": "slow", "then": old}, found("B")]})["after"][-1]
            self.assertEqual((out["head"], out["pick"], out["note"]), (["Item B"], [], ""))

    def test_an_answer_never_empties_what_is_being_typed(self):
        out = page([{"scan": "A"}, {"type": "8801"}, {"answer": "slow"}], answers={"find": [{"hold": "slow", "then": found("A")}]})["after"][-1]
        self.assertEqual((out["head"], out["box"]), (["Item A"], "8801"))

    def test_a_tablets_keyboard_comes_up_only_for_a_tap_on_the_box(self):
        out = page([{"scan": "A"}, {"press": 1}, {"scan": "B"}], answers={"find": [found("A"), found("B")]})["after"]
        self.assertEqual([a["keyboard"] for a in out], ["none", "search", "none"])

    def test_a_column_is_taken_off(self):
        out = page([{"scan": "A"}, {"off": 1}], answers={"find": [found("A")], "with": [beside(col("B"), col("C"))]})
        self.assertEqual((out["after"][1]["head"], out["after"][1]["focused"]), (["Item A", "Item C"], "box"))

    def test_names_line_up_whatever_their_capitals_and_spaces(self):
        a = found("A", attributes=[["Storage", "128 GB"]], details=[["Screen size", "6.1 in"], ["Battery", "6 h"]])
        b = found("B", details=[["battery", "9 h"], ["Weight", "250 g"], ["screen  Size", "6.6 in"]])
        rows = page([{"scan": "A"}, {"scan": "B"}], answers={"find": [a, b]})["after"][1]["rows"]
        self.assertEqual(rows[2:], [["Storage", "128 GB", "—"], ["Screen size", "6.1 in", "6.6 in"], ["Battery", "6 h", "9 h"], ["Weight", "—", "250 g"]])

    def test_one_name_is_one_row_as_an_attribute_and_as_a_typed_line(self):
        a = found("A", attributes=[["Storage", "128 GB"]], warranty=365, details=[["Battery", "6 h"]])
        b = found("B", details=[["warranty", "2 years"], ["storage", "256 GB"], ["constructor", "Yes"]])
        rows = page([{"scan": "A"}, {"scan": "B"}], answers={"find": [a, b]})["after"][1]["rows"]
        self.assertEqual(rows[2:], [["Warranty", "365 days", "2 years"], ["Storage", "128 GB", "256 GB"], ["Battery", "6 h", "—"], ["constructor", "—", "Yes"]])

    def test_the_rows_and_the_words(self):
        a = found("A", price=1199, on_hand=3, warranty=365, details=[["Battery", "6 h"]])
        b = found("B", price=0, on_hand=None, unit="Pack")
        out = page([{"scan": "A"}, {"scan": "B"}], answers={"find": [a, b]})["after"][1]
        self.assertEqual(out["rows"], [["Price", "$1,199.00", "No price hereper Pack"], ["On hand here", "3", "—"], ["Warranty", "365 days", "—"], ["Battery", "6 h", "—"]])
        self.assertEqual(out["line"], "List price. Offers, a customer's own price and any added tax are worked out at the till.")
        self.assertEqual((out["none"], out["missing"]), ([False, True], True))

    def test_a_row_shows_only_when_a_column_has_something_in_it(self):
        one = page([{"scan": "A"}], answers={"find": [found("A", on_hand=0)]})["after"][0]
        self.assertEqual((one["rows"], one["missing"]), ([["Price", "$10.00"], ["On hand here", "0"]], False))
        a_set = page([{"scan": "S"}], answers={"find": [found("S", on_hand=None)]})["after"][0]
        self.assertEqual(a_set["rows"], [["Price", "$10.00"]])
        unread = page([{"scan": "A"}, {"scan": "B"}], answers={"find": [found("A"), found("B", on_hand=None, unread=1)]})["after"][1]
        self.assertEqual([r[0] for r in unread["rows"]], ["Price"])

    def test_units_other_than_the_stock_unit_are_named(self):
        rows = page([{"scan": "A"}], answers={"find": [found("A", price=480, unit="Pack", on_hand=12, stock_unit="Nos")]})["after"][0]["rows"]
        self.assertEqual(rows, [["Price", "$480.00per Pack"], ["On hand here", "12Nos"]])

    def test_a_list_to_pick_from(self):
        items = {"state": "ok", "items": [{"item": "P1", "item_name": "Phone one"}, {"item": "P2", "item_name": "Phone two"}], "more": 0}
        out = page([{"scan": "phone"}, {"pick": 1}], answers={"find": [items, found("P2")]})
        self.assertEqual((out["after"][0]["pick"], out["after"][0]["help"]), (["Phone one", "Phone two"], "Pick the item:"))
        self.assertEqual((out["sent"][2]["item"], out["after"][1]["head"], out["after"][1]["pick"]), ("P2", ["Item P2"], []))
        more = page([{"scan": "phone"}], answers={"find": [dict(items, more=1)]})["after"][0]
        self.assertEqual(more["help"], "Pick the item. These are the first 2. To see others, type the name again with one more word.")

    def test_what_was_typed_stays_when_nothing_is_found(self):
        out = page([{"scan": "galxy"}], answers={"find": [{"state": "not_found", "why": "No item with this code or name."}]})["after"][0]
        self.assertEqual((out["note"], out["box"]), ("No item with this code or name.", "galxy"))

    def test_no_answer_and_a_page_that_ran_out_are_said(self):
        self.assertEqual(page([{"scan": "A"}], answers={"find": ["lost"]})["after"][0]["note"], "iVendNext did not answer. Try again.")
        late = {"state": "late", "why": "This page has been open for a while. Close it and press Compare again."}
        self.assertEqual(page([{"scan": "A"}], answers={"find": [late]})["after"][0]["note"], late["why"])
        self.assertEqual(page(answers={"open": late})["first"]["note"], late["why"])

    def test_alternatives_that_do_not_load_leave_the_item(self):
        out = page([{"scan": "A"}], answers={"find": [found("A")], "with": ["lost"]})["after"][0]
        self.assertEqual((out["head"], out["note"]), (["Item A"], "Its alternatives did not load. Scan the other item."))

    def test_a_picture_that_does_not_load_gives_its_place_to_words(self):
        out = page([{"scan": "A"}, {"broken": 0}], answers={"find": [found("A", image="https://chain.example.com/files/a.jpg")]})["after"]
        self.assertEqual([a["pictures"] for a in out], [["https://chain.example.com/files/a.jpg"], ["none"]])


if __name__ == "__main__":
    unittest.main()

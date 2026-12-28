#!/usr/bin/env python3
"""S86's canaries: each check that guards who may ask, what is read, the units on hand, a variant's details, the
alternatives' order and what a second scan does must go RED when that check is removed. For each mutation this copies the
sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass,
else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test
again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S80's: a defect here is a defect there.

    python3 samples/s86_compare_items/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J, PJ = "service/app.py", "cmp.py", "manifest.json", "service/page.js"
C, F, K, A, D = ("test_service." + c for c in ("ContextTest.", "FindTest.", "ColumnTest.", "AlternativesTest.", "DoorTest."))
RU, P, M = "test_rules.RulesTest.", "test_page.PageTest.", "test_manifest.ManifestTest."

CANARIES = [
    ("a report moved to the background is run now", S, ', "ignore_prepared_report": 1}', "}", D + "test_a_report_moved_to_the_background_is_run_now"),
    ("a context signed with another secret opens nothing", S,
     "    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):\n        return None, \"unknown\"", "    pass",
     C + "test_an_altered_context_is_refused_in_words_and_reads_nothing"),
    ("a context that ran out opens nothing", S, "or now > payload[\"exp\"] or", "or", C + "test_after_fifteen_minutes_it_asks_for_the_key_again"),
    ("an unset secret signs nothing", S, "([self.secret.encode()] if self.secret else [], self.tenant, self.url)", "([self.secret.encode()], self.tenant, self.url)",
     C + "test_an_unset_secret_signs_nothing"),
    ("a context with no till is refused", S, "for k in (\"store\", \"pos_profile\")", "for k in (\"store\",)", C + "test_a_context_that_names_no_store_or_till_is_refused"),
    ("the retailer is looked for where the page says first", S, "self._at(ctx, first) if isinstance(first, str) and first else (None, False)", "(None, False)",
     C + "test_many_retailers_each_with_its_own_secret"),
    ("only what the till sells is found", S, "        got = self.items(door, [picked], *FOR_SALE)\n", "        got = self.items(door, [picked])\n", F + "test_only_what_the_till_sells_is_found"),
    ("a template is not found", S, ", [\"has_variants\", \"=\", 0])", ")", F + "test_only_what_the_till_sells_is_found"),
    ("every word must be in the name", S, "for w in cmp.words(text)", "for w in [text]", F + "test_every_word_in_any_order"),
    ("part of a code finds an item", S, "rows + codes}", "rows}", F + "test_part_of_an_item_code"),
    ("the total row is not counted", S, " if r.get(\"item_code\") == name and r.get(\"warehouse\") == store]", "]", K + "test_on_hand_is_the_tills_figure_and_the_total_row_is_not_counted"),
    ("units sold today are taken off", R, "num(actual) - num(sold) - num(reserved)", "num(actual) - num(reserved)", RU + "test_on_hand_takes_off_what_was_sold_and_what_is_held"),
    ("units an order holds are taken off", R, "num(actual) - num(sold) - num(reserved)", "num(actual) - num(sold)", K + "test_on_hand_is_the_tills_figure_and_the_total_row_is_not_counted"),
    ("a silent report leaves the rest", S, "            print(json.dumps({\"report\": STOCK_REPORT, \"status\": e.code or 0}), flush=True)\n            return None", "            raise",
     K + "test_a_report_that_does_not_answer_leaves_the_rest"),
    ("the price is the till's own profile's", S, "{\"pos_profile\": profile, ", "{\"pos_profile\": \"\", ", K + "test_the_price_its_currency_and_its_unit"),
    ("a variant takes its template's picture", S, "it.get(\"image\") or top.get(\"image\")", "it.get(\"image\")", K + "test_a_variant_takes_its_templates_details_and_picture"),
    ("a private picture is not asked for", S, "((\"//\", \"/private/\"))", "((\"//\",))", K + "test_where_a_picture_is"),
    ("attributes in the item's own order", S, "sorted(it.pop(\"lines\"), key=lambda x: x[0])", "it.pop(\"lines\")", K + "test_a_variant_takes_its_templates_details_and_picture"),
    ("a line named as an attribute is left out", R, " if key(n) not in shown]", "]", RU + "test_a_line_named_as_an_attribute_is_left_out"),
    ("a variant's own line wins", R, "mine.pop(key(n), (n, v))", "(n, v)", RU + "test_a_variants_own_line_wins_over_its_templates"),
    ("a line with no value is skipped", R, "        if not name or not value:", "        if not name:", RU + "test_a_line_is_a_name_a_colon_and_a_value"),
    ("names match whatever their capitals", R, "\"\".join(str(name or \"\").split()).casefold()", "\"\".join(str(name or \"\").split())", RU + "test_a_variants_own_line_wins_over_its_templates"),
    ("1 year is no number of days", R, " if s.isascii() and s.isdigit() and len(s) <= 6 else 0", " if s.isascii() and s.isdigit() and len(s) <= 6 else 365", RU + "test_only_a_whole_number_of_days_is_a_warranty"),
    ("alternatives only on hand here", S, "if units.get(n, 0) > 0}", "}", A + "test_only_those_on_hand_here_closest_first_two_at_most"),
    ("the higher match factor first", R, "key=lambda c: (-factors[c], ", "key=lambda c: (", RU + "test_the_alternatives_in_the_tills_order"),
    ("only a two-way row leads back", S, "links(\"alternative_item_code\", item, [\"two_way\", \"=\", 1])", "links(\"alternative_item_code\", item)", A + "test_a_two_way_row_from_both_sides_a_one_way_row_from_one"),
    ("a variant's own rows before its template's", R, "for code, r in pairs or [", "for code, r in pairs + [", RU + "test_an_items_own_rows_else_its_templates"),
    ("eight reports at most", S, "[:CLOSEST]", "", A + "test_the_report_is_asked_for_eight_at_most"),
    ("long lists of names are read in parts", S, "size + long > NAMES_BYTES", "False", A + "test_long_names_are_read_in_parts"),
    ("the site's test call needs the secret", S, "            if stamp and hmac.compare_digest(want, sig):", "            if True:", D + "test_the_sites_test_call_needs_the_pages_secret"),
    ("page: an item already shown changes nothing", PJ, "    if (there) { there.own = false; return; }", "", P + "test_the_same_item_twice_changes_nothing_and_an_alternative_scanned_stays"),
    ("page: an alternative the person scanned is theirs", PJ, "there.own = false; return;", "return;", P + "test_the_same_item_twice_changes_nothing_and_an_alternative_scanned_stays"),
    ("page: a scan takes the place of the app's own", PJ, "if (state.columns[i].own) { at = i; break; }", "{ at = i; break; }",
     P + "test_the_same_item_twice_changes_nothing_and_an_alternative_scanned_stays"),
    ("page: three columns at most", PJ, "if (state.columns.length < MOST && !shown(c.item))", "if (!shown(c.item))", P + "test_a_scan_before_the_alternatives_come_is_never_pushed_out"),
    ("page: alternatives of an item taken off stay away", PJ, " || !shown(col.item)) return;", ") return;", P + "test_alternatives_of_an_item_taken_off_do_not_come_back"),
    ("page: an earlier scan's item still counts", PJ, "        if (a.column) { put(a.column); draw(); }\n", "", P + "test_two_scans_at_once_show_both_items"),
    ("page: an earlier scan's words do not", PJ, "      if (turn !== state.turn) {", "      if (false) {", P + "test_an_earlier_scans_list_or_refusal_never_covers_a_later_item"),
    ("page: the box is ready before the answer", PJ, "close(); $(\"box\").value = \"\"; wait();", "close(); wait();", P + "test_two_scans_at_once_show_both_items"),
    ("page: an answer never empties the box", PJ, "draw(); $(\"box\").focus();", "draw(); $(\"box\").value = \"\"; $(\"box\").focus();", P + "test_an_answer_never_empties_what_is_being_typed"),
    ("page: one name is one row", PJ, "    [\"attributes\", \"details\"].forEach(function (kind) {\n", "    [\"attributes\", \"details\"].forEach(function (kind) {\n      by = {};\n", P + "test_one_name_is_one_row_as_an_attribute_and_as_a_typed_line"),
    ("page: the keyboard stays down until the box is tapped", PJ, "$(\"box\").inputMode = \"none\"; ", "", P + "test_a_tablets_keyboard_comes_up_only_for_a_tap_on_the_box"),
    ("a pasted tab parts a name from its value", R, "[:\\uff1a\\t]", "[:\\uff1a]", RU + "test_two_cells_pasted_from_a_sheet_and_a_full_width_colon"),
    ("a unit the item's table lacks is not named", S, "cmp.unit_of(it, tables.get(it[\"name\"]))", "cmp.unit_of(it)", K + "test_the_price_its_currency_and_its_unit"),
    ("a report that did not answer is not asked again", S, "            if units is not NOT_ASKED:", "            if units is not NOT_ASKED and units is not None:", A + "test_with_no_report_the_match_factor_alone_decides"),
    ("page: a figure not read shows no row", PJ, " && !cols.some(function (c) { return c.unread; })", "", P + "test_a_row_shows_only_when_a_column_has_something_in_it"),
    ("page: a tap anywhere", PJ, "wait(); });\n  window", "}); \n  window", P + "test_a_tap_anywhere_puts_the_cursor_in_the_box"),
    ("the page is sent no sale", J, "\"page_send_sale\": 0", "\"page_send_sale\": 1", M + "test_one_till_key_that_is_sent_no_user_and_no_sale"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s86-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local", "screenshots"))
        for sub in ("tools/manifest", "tools/app_template"):
            shutil.copytree(os.path.join(kit, sub), os.path.join(tmp, "r", sub), ignore=shutil.ignore_patterns("__pycache__"))
        base = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                              capture_output=True, text=True, timeout=120)
        if base.returncode:              # the test must pass on the unmutated copy, or a RED below proves nothing
            return "BROKEN", "fails before the mutation: " + ((base.stderr.strip().splitlines() or [""])[-1])
        f = os.path.join(dest, path)
        src = open(f, encoding="utf-8").read()
        if src.count(anchor) != 1:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        open(f, "w", encoding="utf-8").write(src.replace(anchor, mutant))
        if f.endswith(".py"):
            py_compile.compile(f, doraise=True)
        p = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                           capture_output=True, text=True, timeout=120)
        last = (p.stderr.strip().splitlines() or [""])[-1]
        return ("RED" if p.returncode else "GREEN"), last
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    bad = 0
    for c in CANARIES:
        verdict, last = run(*c)
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)

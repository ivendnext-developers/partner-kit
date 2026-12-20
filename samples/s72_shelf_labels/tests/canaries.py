#!/usr/bin/env python3
"""S72's canaries: each test that guards a store's price list and format, what counts as a change (since the last list,
a dated price on its day and not before, a price that ended, a customer's, supplier's or lot's price never), the till's
own price for a one-unit item, the dated rule for another unit, the stock record, the barcode, the list's mark, where
the next list starts, the site's own clock, a refused write, the read without the Handheld's field, the Store column, the
role's one name and the library copy's prefix, must go RED when that check is removed. For each mutation this copies the sample (and the kit folders it
uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE
change (the anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the
test caught it) or GREEN (a dead test). The runner is S64's (by way of S71's): a defect here is a defect there.

    python3 samples/s72_shelf_labels/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "slp.py"
T = "test_service.ServiceTest."
RU = "test_rules."

CANARIES = [
    ("the warehouse's own list wins when a profile uses it", R,
     "        chosen = own if own in {p[\"selling_price_list\"] for p in mine} else mine[0][\"selling_price_list\"]",
     "        chosen = mine[0][\"selling_price_list\"]",
     RU + "StoreTest.test_a_store_sells_from_its_profiles_list_and_the_warehouses_own_wins_when_a_profile_uses_it"),
    ("a disabled profile is not the store's", R, "and not int(p.get(\"disabled\") or 0)", "",
     RU + "StoreTest.test_a_disabled_profile_is_not_the_stores_and_with_no_profile_the_warehouses_list_has_no_till"),
    ("the Handheld's format wins", R, "    if store.get(HH_FORMAT):", "    if False:",
     RU + "StoreTest.test_the_handhelds_format_wins_else_the_only_item_format_else_none"),
    ("only the only format is taken", R, "    return items[0] if len(items) == 1 else \"\"", "    return items[0] if items else \"\"",
     RU + "StoreTest.test_the_handhelds_format_wins_else_the_only_item_format_else_none"),
    ("a store is marked or sold from", R, "                int(w.get(\"custom_is_retail_store\") or 0) or w[\"name\"] in selling):",
     "                True):", RU + "StoreTest.test_a_store_is_marked_retail_or_sold_from_by_a_profile_and_not_disabled"),
    ("a disabled profile sells from no store", R, "    selling = {p.get(\"warehouse\") for p in profiles if not int(p.get(\"disabled\") or 0)}",
     "    selling = {p.get(\"warehouse\") for p in profiles}",
     RU + "StoreTest.test_a_store_is_marked_retail_or_sold_from_by_a_profile_and_not_disabled"),
    ("the app's own format wins", R, "    if store.get(FORMAT_FIELD):", "    if False:",
     RU + "StoreTest.test_the_apps_own_format_wins_over_the_handhelds"),
    ("a change is after the last list", R,
     "        changed = (when(r.get(\"modified\")) or datetime.datetime.min) > edge and",
     "        changed = (when(r.get(\"modified\")) or datetime.datetime.min) > datetime.datetime.min and",
     RU + "ChangeTest.test_a_row_changed_since_the_last_list_counts"),
    ("a change just before the mark is read again", R,
     "    first, edge = since.date(), since - datetime.timedelta(seconds=OVERLAP_S)", "    first, edge = since.date(), since",
     RU + "ListTest.test_a_change_saved_just_before_the_last_mark_is_read_again"),
    ("a row dated for a later day waits", R, " and (start is None or start <= today)", "",
     RU + "ChangeTest.test_a_dated_row_counts_on_its_first_day_and_not_before"),
    ("a dated row counts on its day", R, "        started = start is not None and first < start <= today",
     "        started = False", RU + "ChangeTest.test_a_dated_row_counts_on_its_first_day_and_not_before"),
    ("an ended row counts", R, "        ended = end is not None and first <= end < today", "        ended = False",
     RU + "ChangeTest.test_a_row_that_ended_yesterday_counts_and_one_ending_today_does_not_yet"),
    ("a listed dated row counts once", R, "        started = start is not None and first < start <= today",
     "        started = start is not None and start <= today",
     RU + "ChangeTest.test_a_dated_row_already_listed_today_does_not_count_again"),
    ("a customer's, supplier's or lot's price never counts", R,
     "    return bool(row.get(\"item_code\")) and not (row.get(\"customer\") or row.get(\"supplier\") or row.get(\"batch_no\"))",
     "    return bool(row.get(\"item_code\"))", RU + "ChangeTest.test_a_customers_suppliers_or_lots_price_never_counts"),
    ("a first list looks back a day", R, "    return when(last) or now - datetime.timedelta(seconds=FIRST_LOOK_S)",
     "    return when(last) or datetime.datetime.min", RU + "ChangeTest.test_a_store_with_no_list_looks_back_a_day"),
    ("the till's own price", R, "    if one_unit(item, uom) and item[\"name\"] in till_prices:", "    if False:",
     RU + "PriceTest.test_a_one_unit_item_takes_the_tills_own_price_and_zero_there_is_no_price"),
    ("zero from the till is no price", R, "        return rate if rate else None", "        return rate",
     RU + "PriceTest.test_a_one_unit_item_takes_the_tills_own_price_and_zero_there_is_no_price"),
    ("the newest row in force", R, "            and (day(r.get(\"valid_upto\")) or datetime.date.max) >= today]", "]",
     RU + "PriceTest.test_another_unit_takes_the_newest_row_in_force_today"),
    ("a box is not the till's tap unit", R, "and (item.get(\"sales_uom\") or stock) == stock", "",
     RU + "PriceTest.test_another_unit_takes_the_newest_row_in_force_today"),
    ("the unit's barcode first", R, "        if (b.get(\"uom\") or \"\") == uom and uom:", "        if False:",
     RU + "PriceTest.test_the_barcode_for_the_unit_else_the_one_with_no_unit"),
    ("only stocked items", R, " or code not in stocked:", ":",
     RU + "ListTest.test_one_row_an_item_the_store_stocks_with_a_price_today"),
    ("the list carries its mark", R, "\"source\": \"None\", FIELD: up_to.strftime(STAMP),", "\"source\": \"None\",",
     RU + "ListTest.test_the_list_carries_the_store_its_format_and_its_mark"),
    ("the next list starts where the last ended", S,
     "                s[\"since\"] = slp.since_of(last.get(s[\"name\"]), now)",
     "                s[\"since\"] = slp.since_of(None, now)",
     T + "test_two_stores_on_one_list_each_from_its_own_last_list"),
    ("the site's own clock decides", S,
     "        now = datetime.datetime.fromtimestamp(self.now(), zone_of(zone)).replace(tzinfo=None)",
     "        now = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).replace(tzinfo=None)",
     T + "test_a_dated_price_is_listed_on_its_first_morning"),
    ("a store with no format is named", S, "                out[\"no_format\"].append(s[\"name\"])", "                pass",
     T + "test_a_changed_price_makes_one_list_for_the_store_at_the_tills_own_price"),
    ("a site without the Handheld is read again", S, "            if e.code in (401, 403) or e.code is None:",
     "            if True:", T + "test_a_site_without_the_handheld_takes_its_only_label_format"),
    ("one refused list does not stop the others", S,
     "                except TenantError as e:\n                    print(json.dumps({\"list_failed\"",
     "                except KeyError as e:\n                    print(json.dumps({\"list_failed\"",
     T + "test_a_refused_list_is_counted_and_the_pass_goes_on"),
    ("a row with no unit prices any unit", R, "    for match in ((uom,), (\"\",)):", "    for match in ((uom,),):",
     RU + "PriceTest.test_a_row_with_no_unit_prices_any_unit_and_the_units_own_row_wins"),
    ("a box with no row rings the unit price times its size", R, "    if uom != stock and factor:", "    if False:",
     RU + "PriceTest.test_a_box_with_no_price_of_its_own_rings_the_unit_price_times_its_size"),
    ("a variant takes its template's row", R, "    for code in (item[\"name\"], item.get(\"variant_of\") or \"\"):",
     "    for code in (item[\"name\"],):", RU + "PriceTest.test_a_variant_with_no_row_of_its_own_takes_its_templates"),
    ("the last list's rows are not listed again", R, " or (code, unit, money(price)) in already:", ":",
     RU + "ListTest.test_what_the_last_list_holds_at_the_same_price_is_not_listed_again"),
    ("a template is never a label", R, " or int(item.get(\"has_variants\") or 0)", "",
     RU + "ListTest.test_one_row_an_item_the_store_stocks_with_a_price_today"),
    ("a POST is cut by count only", R, "        if cur and ((by_bytes and len(json.dumps(cur + [c])) > CHUNK_BYTES)",
     "        if cur and ((len(json.dumps(cur + [c])) > CHUNK_BYTES)", RU + "ListTest.test_a_long_in_list_is_cut_by_bytes_and_by_count"),
    ("the label takes the till's price", S, "            priced[pl] = self.till_prices(door, profile, sorted(ones))",
     "            priced[pl] = {}", T + "test_the_label_takes_the_tills_own_price_not_the_rows"),
    ("an ended row is read", S, "            [\"valid_upto\", \">=\", firsts[pl].date().isoformat()]]) for pl in lists])))",
     "            ]) for pl in lists])))", T + "test_a_row_that_ended_yesterday_brings_the_price_back_on_the_mornings_list"),
    ("a list's read starts at its earliest store", S,
     "        firsts = {pl: min(s[\"since\"] for s in todo if s[\"price_list\"] == pl) for pl in lists}",
     "        firsts = {pl: max(s[\"since\"] for s in todo if s[\"price_list\"] == pl) for pl in lists}",
     T + "test_two_stores_on_one_list_each_from_its_own_last_list"),
    ("variants are listed", S, "            pairs[s[\"name\"]] = slp.with_variants(pairs[s[\"name\"]], variants)", "            pass",
     T + "test_a_price_set_on_a_template_lists_its_variants"),
    ("the last list is read", S, "        already = self.last_lists(door, todo, last)", "        already = {}",
     T + "test_a_save_just_before_the_last_mark_is_read_again_and_not_listed_twice"),
    ("the label list shows the store", "manifest.json", "   \"value\": 1,", "   \"value\": 0,",
     "test_manifest.ManifestTest.test_the_label_list_shows_each_lists_store"),
    ("the role has one name", "manifest.json", " \"role_rights\": [",
     " \"translations\": [{\"language\": \"en\", \"words\": {\"PP SLP Labels\": \"Shelf label printing\"}}],\n \"role_rights\": [",
     "test_manifest.ManifestTest.test_the_role_has_one_name_everywhere"),
    ("the library copy needs its prefix", S, "        if self.app and not prefix:", "        if False:",
     T + "test_the_library_app_needs_its_prefix"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s72-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local", "screenshots"))
        for sub in ("tools/manifest", "tools/app_template", "tools/contracts", "contracts"):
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

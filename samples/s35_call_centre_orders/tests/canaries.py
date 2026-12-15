#!/usr/bin/env python3
"""S35's canaries: each test that guards a shop's secret, its key, the order's other fields, a concurrent edit or the
service's words must go RED when that check is removed. For each mutation this copies the sample (and the kit folders it
uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change
(the anchor must match exactly once, and the mutant must compile), runs the test again, and reports RED (the test caught
it) or GREEN (a dead test). The runner is S16's.

    python3 samples/s35_call_centre_orders/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, M, S, R = "test_service.ServiceTest.", "test_many_shops.", "service/app.py", "route.py"
B, K = "test_by_stock.ByStockTest.", "test_by_stock.TreeTest."

CANARIES = [
    # 1.2.0: Ship from, the nearest store with the stock
    ("the region's own store before a neighbour", R, "        keyed.append(((step, below, name), row[FIELD]))",
     "        keyed.append(((step, name), row[FIELD]))",
     K + "test_a_regions_own_store_comes_before_a_neighbouring_districts_whatever_their_names"),
    ("a call-back after no store had it still warns", R, "        if why == SHORT:            # a call-back",
     "        if False:            # a call-back", B + "test_k5b_a_call_back_after_no_store_had_it_still_warns"),
    ("an own store that cannot ship is said", S, "route.STOCKED if home in ok or not home else route.OWN_OUT",
     "route.STOCKED", B + "test_k23_its_own_store_cannot_ship_and_a_neighbour_has_it_is_said"),
    ("another store's stock is never counted", S, "                if k[1] in mine:\n                    out[k] = route._n",
     "                if True:\n                    out[k] = route._n", M + "ShopApi.test_stock_is_in_stock_less_reserved_read_in_one_list"),
    ("the tills' unbooked sales are not free", S, "                        out[k] = out.get(k, 0.0) - route._n(r.get(qty))",
     "                        pass", M + "ShopApi.test_stock_is_in_stock_less_reserved_read_in_one_list"),
    ("a supplier's or a service part needs no stock", R,
     '        if p.get("item_code") and not p.get("delivered_by_supplier") and p["item_code"] not in non_stock:',
     '        if p.get("item_code"):', B + "test_k20_a_bundles_supplier_part_or_service_part_needs_no_stock"),
    ("the old store's stock figures are left out", R, 'OLD_STORE = ("actual_qty", "projected_qty")', "OLD_STORE = ()",
     B + "test_k21_the_old_stores_stock_figures_are_left_for_the_save_to_fill"),
    ("a long list is read in parts", S, "        if part and len(urllib.parse.quote(json.dumps(part + [n]))) > URL_PART:",
     "        if False:", M + "ShopApi.test_a_chains_long_list_of_stores_keeps_every_address_short_and_three_reads"),
    ("Ship from is read above the store", R, "and not (store and how):", "and not store:",
     B + "test_k2_short_at_its_store_it_goes_to_the_nearest_store_with_every_line"),
    ("the closest territory's Ship from wins", R, "        how = how or (row.get(FROM) if row.get(FROM) in (OWN, NEAREST) else \"\")",
     "        how = (row.get(FROM) if row.get(FROM) in (OWN, NEAREST) else \"\") or how",
     B + "test_k6b_the_closest_territorys_ship_from_wins_even_below_the_store"),
    ("a retailer without Ship from reads no stock", S, "        if how == route.NEAREST:\n            parts",
     "        if True:\n            parts", B + "test_k7_a_retailer_not_yet_updated_routes_as_before_and_reads_no_stock"),
    ("reserved stock is not free", S, '_n(r.get("actual_qty")) - route._n(r.get("reserved_qty"))', '_n(r.get("actual_qty"))',
     M + "ShopApi.test_stock_is_in_stock_less_reserved_read_in_one_list"),
    ("a supplier's line needs no stock", R, '        if ln.get("delivered_by_supplier") or not ln.get("is_stock_item", 1)',
     '        if not ln.get("is_stock_item", 1)', B + "test_k2_short_at_its_store_it_goes_to_the_nearest_store_with_every_line"),
    ("the stock unit counts", R, "        q = _n(q) if q is not None else", "        q = _n(ln.get(\"qty\")) if q is not None else",
     B + "test_k9_the_stock_unit_counts_and_the_same_item_on_two_lines_adds_up"),
    ("a bundle's parts need stock", R, '            need[p["item_code"]] = need.get(p["item_code"], 0.0) + _n(p.get("qty"))',
     "            pass", B + "test_k10_a_bundle_needs_its_parts_and_a_service_needs_nothing"),
    ("a store that cannot ship is never chosen", S, "ok = [s for s in near if s in whs and route.can_ship(whs[s], order)]",
     "ok = [s for s in near if s in whs]", B + "test_k11_a_store_that_cannot_ship_is_never_chosen_for_its_stock"),
    ("its own store first", R, "    if home and holds(home, need, stock):", "    if False:",
     B + "test_k19_its_own_store_with_the_stock_comes_before_a_store_below_it"),
    ("near is the shop's tree", R, "        step = next((i for i, t in enumerate(mine) if t in up), len(mine))",
     "        step = 0", K + "test_near_is_the_shops_own_tree"),
    ("no store with every line is said", R, "    elif why == SHORT:", "    elif False:",
     B + "test_k5_no_store_holds_every_line_keeps_its_own_store_and_says_so"),
    ("a double click on a stock move answers Already", S,
     "                    return route.already(store, named_by, why)",
     "                    return _warning(CHANGED)", B + "test_k13b_a_double_click_on_a_stock_move_answers_already"),
    ("the signature is checked", S, "        if not secrets or all(route.verify(ts, sig, raw, s) for s in secrets):",
     "        if not secrets:", M + "ManyShops.test_another_shops_secret_an_unknown_site_and_no_site_are_refused"),
    ("each shop's own secret", S, "record = self.store.get(site) if site else None",
     "record = self.store.get(self.store.sites()[0]) if site else None",
     M + "ManyShops.test_another_shops_secret_an_unknown_site_and_no_site_are_refused"),
    ("each shop's own user key", S, 'if k.startswith("user:"))', 'if ":" in k)',
     M + "ManyShops.test_each_shop_is_written_with_its_own_key_under_the_librarys_field"),
    ("a press before the shop's key arrives is answered in words", S, "        if door is None:\n            return 200, _warning(NOT_SET_UP)\n",
     "", M + "ManyShops.test_a_press_before_connect_again_is_answered_in_words_and_writes_nothing"),
    ("a refused key is named in words", S, "            if e.code == 401:", "            if False:",
     T + "test_s9_the_apps_user_refused_by_the_shop_is_said_in_words"),
    ("a missing right says to update the app", S, "            if e.code == 403:", "            if False:",
     T + "test_s9_the_apps_user_refused_by_the_shop_is_said_in_words"),
    ("the write names the order as it was read", R, '    out = {"set_warehouse": store, "items": lines, "modified": order["modified"]}',
     '    out = {"set_warehouse": store, "items": lines}', T + "test_s1_an_order_goes_to_its_districts_own_store_on_the_header_and_every_line"),
    ("a stale write is answered in words, never written over", S, "            if e.kind == STALE:", "            if False:",
     T + "test_s7_an_edit_saved_between_the_read_and_the_write_is_never_written_over"),
    ("a double click answers Already", S, "                if route.routed(door.order(name), store):", "                if False:",
     T + "test_s7b_a_double_click_answers_already_never_changed"),
    ("a total the store changes is told", R, "    if moved:", "    if False:", T + "test_s3b_a_total_the_store_changes_is_told_to_the_agent"),
    ("a record name is one path segment", S, 'urllib.parse.quote(p, safe="")', "urllib.parse.quote(p)",
     M + "ShopApi.test_a_record_name_is_one_path_segment"),
    ("only a draft is written", S, "        if order.get(\"docstatus\") != 0:", "        if False:",
     T + "test_s6_a_submitted_order_is_never_written"),
    ("a territory gone from the tree", S, "                if e.code == 404:\n                    return {}", "                if False:\n                    return {}",
     T + "test_a_territory_gone_from_the_tree_names_no_store"),
    ("every line takes the store", R, "    lines = [_moved(ln, store) for ln in order.get(\"items\") or []]",
     "    lines = [_moved(ln, store) if not ln.get(\"delivered_by_supplier\") else dict(ln) for ln in order.get(\"items\") or []]",
     T + "test_s1_an_order_goes_to_its_districts_own_store_on_the_header_and_every_line"),
    ("a bundle's parts take the store", R, '        out["packed_items"] = [_moved(p, store) for p in order["packed_items"]]',
     '        out["packed_items"] = [dict(p) for p in order["packed_items"]]', T + "test_s1c_a_bundles_parts_ship_from_the_store_too"),
    ("the walk goes up the tree", R, '        name = row.get("parent_territory")', "        name = None",
     T + "test_s2_a_district_without_a_store_takes_the_store_above_it"),
    ("a routed order is not written again", S, "        if route.routed(order, store):", "        if False:",
     T + "test_s3_a_second_press_changes_nothing_and_says_where_the_order_is"),
    ("a store that cannot ship is never written", S, "        if not route.can_ship(wh, order):", "        if False:",
     T + "test_s8b_a_group_a_disabled_or_another_companys_store_is_never_written"),
    ("a group is not a store", R, '    return (not warehouse.get("is_group") and not warehouse.get("disabled")',
     '    return (not warehouse.get("disabled")', T + "test_s8b_a_group_a_disabled_or_another_companys_store_is_never_written"),
    ("another company's store is not this order's", R, '            and warehouse.get("company") == order.get("company"))',
     "            and True)", T + "test_s8b_a_group_a_disabled_or_another_companys_store_is_never_written"),
    ("an order the shop will not save is named in words", S, "            if e.code == 417:", "            if False:",
     T + "test_s8_an_order_the_shop_will_not_save_is_said_in_the_services_own_words"),
    ("one order a press", R, "    if len(ctx[\"records\"]) != 1:", "    if not ctx[\"records\"]:",
     T + "test_a_press_must_name_exactly_one_sales_order"),
    ("a long name is cut to the answer's limit", R, "    return text if len(text) <= most else text[: most - 1] + \"…\"",
     "    return text", T + "test_a_long_store_name_is_cut_to_the_answers_limit"),
    ("the prefix names the field", R, '    FIELD, FROM = base + "_store", base + "_from"', "    FIELD, FROM = FIELD, FROM",
     M + "Prefix.test_the_field_follows_the_prefix_and_the_manifest_names_it"),
    ("a redirect is not followed", S, "urllib.request.build_opener(_NoRedirect)", "urllib.request.build_opener()",
     M + "ShopApi.test_a_redirect_is_not_followed_and_the_key_goes_nowhere_else"),
    ("a cut answer is an unknown outcome", S, "(OSError, ValueError, http.client.HTTPException) as e:     # OSError",
     "(OSError, ValueError) as e:     # OSError", M + "ShopApi.test_an_answer_cut_short_is_an_unknown_outcome_never_a_crash"),
    ("the shop's error type is read", S, "            kind = _kind(e)", "            kind = \"\"",
     M + "ShopApi.test_a_stale_write_is_named_by_the_shops_error_type_and_its_message_is_dropped"),
    ("the function checks the signature too", S, "    code, out = svc.handle(method, path, headers, raw)\n",
     "    code, out = (200, {'ok': 1}) if path != '/health' else svc.handle(method, path, headers, raw)\n",
     M + "AsAFunction.test_health_a_signed_press_either_body_form_and_a_refusal"),
    # the test call (X-iVendNext-Test: 1, tools/app_template/service/testcall.py): checked as a real call, never the handler
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_service.TestCall.test_a_signed_test_call_is_answered_ok_without_the_handler"),
    ("a test call is answered only where its route matches", "service/app.py",
     '        if path == "/press/route":\n',
     '        if testcall.is_test(headers):\n            return testcall.answer("x")\n        if path == "/press/route":\n',
     "test_service.TestCall.test_a_signed_test_call_to_a_route_the_service_does_not_have_is_404"),
]

def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s35-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("__pycache__", ".env.local"))
        for sub in ("tools/manifest", "tools/app_template", "tools/contracts", "contracts"):
            shutil.copytree(os.path.join(kit, sub), os.path.join(tmp, "r", sub), ignore=shutil.ignore_patterns("__pycache__"))
        base = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                              capture_output=True, text=True, timeout=120)
        if base.returncode:              # the test must pass on the unmutated copy, or a RED below proves nothing
            return "BROKEN", "fails before the mutation: " + ((base.stderr.strip().splitlines() or [""])[-1])
        f = os.path.join(dest, path)
        src = open(f).read()
        if src.count(anchor) != 1:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        open(f, "w").write(src.replace(anchor, mutant))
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

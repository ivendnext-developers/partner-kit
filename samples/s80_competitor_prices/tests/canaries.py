#!/usr/bin/env python3
"""S80's canaries: each test that guards the site's signed context, the page's own session and its store, the till's
own price and never a rate, a check kept once per key, only the week's newest counted, a promotion left out of the
index, the chain's rows by currency, an index row written only when it changed, a partner's row worked out, and a check
kept on the device before it is sent, must go RED when that check is removed. For each mutation this copies the sample
(and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else
BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test
again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S66's: a defect here is a defect there.

    python3 samples/s80_competitor_prices/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, PJ = "service/app.py", "cpc.py", "service/page.js"
T, RU, PT = "test_service.", "test_rules.RulesTest.", "test_page.PageTest."

CANARIES = [
    ("another unit's price is compared with nothing", S, "other = bool(scanned and scanned != o[\"unit\"] and not none)", "other = False",
     T + "OtherUnitTest.test_a_check_for_another_unit_is_kept_out_of_the_index_and_says_so"),
    ("it takes no right check's place", "cpc.py", " and not not_compared(r)]", "]",
     T + "OtherUnitTest.test_a_check_for_another_unit_is_kept_out_of_the_index_and_says_so"),
    ("not stocked there needs no unit", S, "scanned != o[\"unit\"] and not none)", "scanned != o[\"unit\"])",
     T + "OtherUnitTest.test_their_promotion_on_another_unit_is_kept_out_too_and_not_stocked_there_is_not"),
    ("an earlier margin there is left out too", S, "                if self.cost_apart(site, rec):\n                    says =", "                if False:\n                    says =",
     T + "CostCurrencyTest.test_an_earlier_versions_margin_worked_out_again_there_is_left_out"),
    ("a code of another item says no unit", S, "or item[\"name\"] != r[\"item\"]):", "):", T + "OtherUnitTest.test_a_partners_row_that_names_the_item_too_is_judged_by_its_code_and_a_code_of_another_item_by_nothing"),
    ("a partner's row brings its code's unit", S, "self.item(door, r[\"scanned\"], units)", "self.item(door, r[\"scanned\"])",
     T + "OtherUnitTest.test_a_partners_row_with_another_units_code_is_kept_out_by_the_pass"),
    ("a cost in another currency gives no margin", S, "return bool(kept_in and sold_in and kept_in != sold_in and cpc.num(rec.get(\"cost\")) > 0)", "return False",
     T + "CostCurrencyTest.test_a_till_in_another_currency_than_the_company_has_no_margin_and_says_why"),
    ("the store's next check knows it", S, "        if kept_in:\n            self._keep((\"cost currency\"", "        if False:\n            self._keep((\"cost currency\"",
     T + "CostCurrencyTest.test_a_till_in_another_currency_than_the_company_has_no_margin_and_says_why"),
    ("the page says that it is not compared", "service/page.js", "if (apart(c)) return", "if (false) return", "test_page.PageTest.test_a_check_for_another_unit_says_that_it_is_not_compared"),
    ("a context signed with another secret opens nothing", S,
     "    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):\n        return None, \"unknown\"",
     "    pass", T + "OpenTest.test_a_context_signed_otherwise_or_run_out_opens_nothing"),
    ("a context that ran out opens nothing", S, "or now > payload[\"exp\"] or", "or",
     T + "OpenTest.test_a_context_signed_otherwise_or_run_out_opens_nothing"),
    ("the session runs out after a shift", S, "        if self.now() > claims[\"x\"]:", "        if False:",
     T + "OpenTest.test_the_session_lasts_a_shift_and_no_longer"),
    ("a Handheld session keeps its store", S,
     "            store = hh_store or (body.get(\"store\") if isinstance(body.get(\"store\"), str) else \"\")",
     "            store = (body.get(\"store\") if isinstance(body.get(\"store\"), str) else \"\") or hh_store",
     T + "OpenTest.test_a_handheld_session_keeps_its_store_whatever_the_page_sends"),
    ("a Desk page names only a store with a till", S, "            if mode == \"desk\" and store and store not in self.profiles(door, site):",
     "            if False:", T + "OpenTest.test_a_desk_page_may_name_only_a_store_with_a_till"),
    ("a disabled till profile is not a store", S, "[[\"disabled\", \"=\", 0]], limit=2000, order_by=\"name asc\")",
     "[], limit=2000, order_by=\"name asc\")", T + "OpenTest.test_desk_lists_the_stores_an_enabled_till_profile_sells_from"),
    ("our price is the till's own read, with the store's profile and no rate", S,
     "{\"pos_profile\": profile, \"items\": [item[\"name\"]]}", "{\"pos_profile\": profile, \"items\": [item[\"name\"]], \"rate\": 1}",
     T + "FindTest.test_a_scan_finds_the_item_and_the_tills_own_price_for_the_unit_a_tap_rings"),
    ("the same key at the same moment is kept once", S,
     "            if e.kind in TWICE:                       # sent before (its answer lost), or twice at once: kept once", "            if False:",
     T + "SaveTest.test_a_check_sent_twice_is_kept_once"),
    ("only the newest check counts", S, "            want = int(r.get(\"name\") == keep)", "            want = 1",
     T + "SaveTest.test_only_the_weeks_newest_check_of_an_item_counts"),
    ("newest by when it was made, not when it arrived", R,
     "key=lambda r: (str(r.get(\"checked_at\") or \"\"), str(r.get(\"name\"))))", "key=lambda r: str(r.get(\"name\")))",
     T + "SaveTest.test_only_the_weeks_newest_check_of_an_item_counts"),
    ("a stamp ahead of the site's clock is not taken", R, "<= t <= here + datetime.timedelta(minutes=10):", "<= t:",
     RU + "test_the_devices_stamp_is_taken_within_a_week_and_never_ahead"),
    ("a promotion is left out of the index", R, "    counted = both and not promotion and not not_stocked",
     "    counted = both and not not_stocked", RU + "test_the_figures_of_a_check"),
    ("no price of ours is never free", R, "    both = ours > 0 and theirs > 0", "    both = theirs > 0",
     T + "SaveTest.test_a_store_with_no_price_counts_as_no_price_of_ours_never_free"),
    ("a pack is costed in its own unit", R, "            return sales, num(row.get(\"conversion_factor\"))",
     "            return sales, 1.0", T + "SaveTest.test_a_pack_is_costed_in_its_own_unit"),
    ("no cost, no margin", R, "    return round((price - cost) / price * 100, 2) if price > 0 and cost > 0 else None",
     "    return round((price - cost) / price * 100, 2) if price > 0 else None", RU + "test_the_figures_of_a_check"),
    ("the chain's rows never mix currencies", R, "        c = chain.setdefault((comp, cur), {k: 0.0 for k in SUMS})",
     "        c = chain.setdefault((comp, \"\"), {k: 0.0 for k in SUMS})", RU + "test_the_index_rows_of_a_week"),
    ("an index row is written only when it changed", S, "            elif cpc.changed(kept[key], row):", "            else:",
     T + "PassTest.test_a_second_pass_writes_nothing_and_a_new_check_rewrites_only_its_rows"),
    ("a week with no change is left alone", S, "        rows = door.rows(cpc.CHECK, [\"week\"], [[\"modified\", \">=\", since]], limit=500, group_by=\"week\")",
     "        rows = door.rows(cpc.CHECK, [\"week\"], [], limit=500, group_by=\"week\")",
     T + "PassTest.test_a_week_with_no_check_changed_for_a_day_is_left_alone"),
    ("a partner's row is worked out", S, "                    n = self.work_out_others(door, site)", "                    n = 0",
     T + "PassTest.test_a_partners_online_price_is_worked_out_by_the_pass"),
    ("a row whose checks are gone is set to nothing", S, "            if key not in new and any(cpc.num(row.get(k)) for k in cpc.FIGURES):",
     "            if False:", T + "PassTest.test_a_row_whose_checks_are_gone_is_set_to_nothing"),
    ("the tax in the price is taken out", R, "    price = price / (1 + tax / 100)\n", "", T + "MarginTest.test_a_tax_in_the_price_is_taken_out_of_both"),
    ("a tax not known gives no margin", R, "    if tax is None:\n        return None\n", "    tax = tax or 0\n",
     T + "MarginTest.test_a_site_not_updated_yet_gets_no_margin_and_everything_else"),
    ("a tax added on top is not in the price", R, "    heads = [r for r in place[\"rows\"] if int(r.get(\"included_in_print_rate\") or 0)]",
     "    heads = list(place[\"rows\"])", T + "MarginTest.test_each_store_by_its_own_template_and_a_tax_added_on_top_is_not_in_the_price"),
    ("the item group's tax counts", S, "            ladder.append(g[\"taxes\"])", "            ladder.append([])",
     T + "MarginTest.test_the_items_own_tax_then_its_groups_then_the_stores_warehouse"),
    ("the store warehouse's default counts", R, " or place.get(\"fallback\")", "", T + "MarginTest.test_the_items_own_tax_then_its_groups_then_the_stores_warehouse"),
    ("the newest Valid From wins", R, "num(r.get(\"maximum_net_rate\")) > 0), reverse=True)", "num(r.get(\"maximum_net_rate\")) > 0))",
     T + "MarginTest.test_the_row_iVendNext_picks"),
    ("a tax by the customer's category is never guessed", R, "    if len(found) > 1:", "    if False:",
     T + "MarginTest.test_a_tax_not_known_for_sure_gives_no_margin_and_says_why"),
    ("a tax the price moves is never guessed", R, "for c in categories} != {tax}:", "for c in categories} != {tax} and False:",
     T + "MarginTest.test_a_tax_not_known_for_sure_gives_no_margin_and_says_why"),
    ("an earlier version's margins are worked out again", S, "                    n = self.work_out_margins(door, site)", "                    n = 0",
     T + "MarginTest.test_the_pass_works_an_earlier_versions_margins_out_again_once"),
    ("page: a check on its way is not called not sent", PJ, "    sending[c.key] = 1; unsentBar(); drawDone();", "    unsentBar(); drawDone();",
     PT + "test_the_next_scan_is_ready_while_a_save_still_waits_for_its_answer"),
    ("tax rows left out of an answer are never no tax", S, "        if every and not {*fields,", "        if False and not {*fields,",
     T + "MarginTest.test_tax_rows_left_out_without_a_word_are_not_read_as_no_tax"),
    ("only the fields used are asked for", S, "\"item_group\", \"valuation_rate\"),", "\"item_group\", \"valuation_rate\", \"last_purchase_rate\"),",
     T + "MarginTest.test_only_the_fields_used_are_asked_for"),
    ("a service mode's tax category counts", S, "{own} | (modes.get(r[\"name\"], set()) - {\"\"})", "{own}",
     T + "MarginTest.test_a_tax_not_known_for_sure_gives_no_margin_and_says_why"),
    ("no template on the till is no tax only when none is in a price", S, "        if kept:\n            raise cpc.Unread(\"the store's till", "        if False:\n            raise cpc.Unread(\"the store's till",
     T + "MarginTest.test_a_tax_not_known_for_sure_gives_no_margin_and_says_why"),
    ("an earlier check takes the tax of its day", S, "str(r.get(\"creation\") or \"\")[:10])", "\"\")",
     T + "MarginTest.test_an_earlier_check_takes_the_tax_of_its_day_and_keeps_its_note"),
    ("a check changed meanwhile is not written over", S, "\"margin_known\": f[\"margin_known\"], \"modified\": r[\"modified\"],", "\"margin_known\": f[\"margin_known\"],",
     T + "MarginTest.test_an_earlier_check_changed_meanwhile_waits_for_the_next_pass"),
    ("page: Send again sends the waiting ones once", PJ, "    $(\"resend\").disabled = true;", "    ",
     PT + "test_send_again_leaves_a_check_already_on_its_way_and_takes_one_tap"),
    ("page: a check is on the device before it is sent", PJ, "    keepUnsent(c);\n", "",
     PT + "test_a_check_is_on_the_device_before_it_is_sent_and_off_it_once_kept"),
    ("page: a lost answer keeps the check", PJ,
     "        if (a.state === \"refused\") { dropUnsent(c.key);", "        if (true) { dropUnsent(c.key);",
     PT + "test_with_no_signal_the_check_stays_on_the_device"),
    ("page: a price that looks mistyped is asked once", PJ, "    if (ask && !state.warned) {", "    if (false) {",
     PT + "test_a_price_that_looks_mistyped_is_asked_once_in_cpcs_words"),
    ("a session whose body was edited is refused", S,
     "        if not any(session_holds(token, s.decode()) for s in secrets):", "        if False:",
     T + "OpenTest.test_a_session_whose_body_was_edited_is_refused"),
    ("a resend settles the index too", S, "                    again[0][\"in_index\"] = int(self.settle(door, again[0]))   # the first save may have stopped before it",
     "                    pass", T + "SaveTest.test_a_resend_after_a_lost_answer_still_keeps_only_the_newest_in_the_index"),
    ("the page's UTC stamp is read on the site's clock", R,
     "                t = t.astimezone(now.tzinfo or datetime.timezone.utc).replace(tzinfo=None)", "                t = t.replace(tzinfo=None)",
     T + "SaveTest.test_the_page_sends_utc_and_the_check_counts_on_the_sites_clock"),
    ("a partner's catalogue is worked out in rounds", S, "                    if n < WORK_MAX:\n                        break",
     "                    break", T + "PassTest.test_a_partners_whole_catalogue_is_worked_out_in_one_pass"),
    ("page: another person's unsent checks are never sent", PJ,
     "    Object.keys(u).forEach(function (k) { if (u[k].user === state.user) out[k] = u[k]; });",
     "    Object.keys(u).forEach(function (k) { out[k] = u[k]; });",
     PT + "test_send_again_sends_only_this_persons_checks_oldest_first_and_stops_at_no_signal"),
    ("page: the next scan is ready before the answer", PJ,
     "    $(\"scan\").focus();      /* ready for the next scan at once: the check is on the device, the answer comes when it comes */\n",
     "", PT + "test_the_next_scan_is_ready_while_a_save_still_waits_for_its_answer"),
    ("page: a page that ran out says so on Send again", PJ, "        trouble(a);             /* ran out, or not set up: the page says what to do; no signal says nothing more here */",
     "", PT + "test_a_page_that_ran_out_says_to_open_it_again_not_send_again"),
    ("page: the price box comes back after Not stocked there", PJ,
     "    $(\"price\").value = \"\"; $(\"price\").disabled = false; press(", "    $(\"price\").value = \"\"; press(",
     PT + "test_not_stocked_then_the_next_item_gives_the_price_box_back"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s80-canary-")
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

#!/usr/bin/env python3
"""S89's canaries: each check that guards the one agreed figure, who may start and approve a take-in, the one winner, what is finished
after a stop, the undo and what the page sends must go RED when that check is removed. For each mutation this copies the sample
(and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN),
applies ONE change (the anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED
(the test caught it) or GREEN (a dead test). The runner is S86's: a defect here is a defect there.

    python3 samples/s89_trade_in/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, J, PJ = "service/app.py", "trd.py", "manifest.json", "service/page.js"
T, F, G, W, B, U, L, C, D = ("test_service." + c for c in ("TakeIn.", "Refusals.", "Manager.", "OneWinner.", "Stopped.", "Undo.", "Flag.", "RetailersSteps.", "Door."))
M, P = "test_manifest.ManifestTest.", "test_page.PageTest."

CANARIES = [
    # the one figure
    ("the receipt is at the agreed value", S, '"basic_rate": agreed', '"basic_rate": float(trd.number(t["list_value"]))', T + "test_a_lower_value_typed_is_the_one_figure"),
    ("the card is made with nothing on it", S, '"total": agreed, "balance": 0,', '"total": agreed, "balance": agreed,', W + "test_the_pass_leaves_a_claim_alone_for_five_minutes"),
    ("one opening balance", S, 'if fresh or not door.rows("Gift Card Balance"', 'if True or not door.rows("Gift Card Balance"', B + "test_an_answer_lost_or_a_call_that_failed_at_each_point"),
    ("the pass looks for the receipt", S, "booked = None if setup else self.receipt(door, t)", "booked = None", W + "test_the_pass_leaves_a_claim_alone_for_five_minutes"),
    ("a card made already is not made again", S, 'if fresh or not self.one(door, "Gift Card", card, ["name"]):', "if True:", B + "test_an_answer_lost_or_a_call_that_failed_at_each_point"),
    ("the number is kept once written", S, 'fresh = not t.get("card_number")', "fresh = True", B + "test_an_answer_lost_or_a_call_that_failed_at_each_point"),
    ("the credit goes to the gift card account", S, '"expense_account": setup["account"]', '"expense_account": "Stock adjustment - A"', T + "test_an_unknown_device_within_the_limit"),
    ("no value of 0 or less", R, "or v <= 0 or", "or", T + "test_a_value_that_is_no_amount_is_refused"),
    ("the currency's own decimals", R, "or v != v.quantize(Decimal(1).scaleb(-decimals(currency)))", "", T + "test_a_currency_with_no_decimals"),
    ("a standard cost item is refused", R, '    if item.get("valuation_method") == STANDARD:', "    if False:", F + "test_a_known_model_that_cannot_be_received"),
    ("a switched off item is refused", R, '    if int(number(item.get("disabled"))):\n        return "is switched off', '    if False:\n        return "is switched off', F + "test_a_known_model_that_cannot_be_received"),
    ("one account for every gift card method", R, "    if len(got) > 1:", "    if False:", F + "test_every_gift_card_method_shares_one_account"),
    ("never the place a till sells from", R, "if name in sells_from else", "if False else", F + "test_what_is_not_set_up_is_one_line_at_the_till_and_named_by_the_button"),
    ("the till can spend the credit", S, 'if not why and not offered & {m["name"] for m in methods}:', "if False:", F + "test_a_payment_template_is_read_in_place_of_the_tills_own_rows"),
    ("a device in stock is refused at the scan", S, '        if known and known.get("warehouse"):', "        if False:", F + "test_a_device_in_stock"),
    ("a known device keeps its own item", S, 'stock_item=known or r.get("stock_item")', 'stock_item=r.get("stock_item")', T + "test_a_device_the_chain_sold_comes_back_under_its_own_item"),
    # the manager
    ("above the limit", R, "min(number(limit), number(on_list))", "number(on_list)", G + "test_above_the_limit_waits_and_books_nothing"),
    ("above the price list", R, "min(number(limit), number(on_list))", "number(limit)", G + "test_above_the_price_list_within_the_limit_needs_one_too"),
    ("no limit set", R, "min(number(limit), number(on_list))", "min(number(limit) or number(on_list), number(on_list))", G + "test_no_limit_means_every_one"),
    ("worked out again before the claim", S, 'or trd.needs_manager(t["agreed_value"], t["list_value"], setup["limit"])):', "):", G + "test_only_approved_is_past_a_manager_whatever_the_tick_says"),
    ("a cancelled one is never taken in", S, 'state not in ("Valued", "Approved") or int(trd.number(t.get("cancelled"))):', 'state not in ("Valued", "Approved"):', C + "test_cancelled_while_it_waits_at_their_step"),
    ("a look never takes a cancelled one in", S, ' and not int(trd.number(t.get("cancelled"))):\n            return self.go_on', ":\n            return self.go_on(door, sale, dict(t, cancelled=0), now_on, self.setup(door, sale['store'], sale['pos_profile'], sale['company']))\n            return self.go_on", C + "test_cancelled_while_it_waits_at_their_step"),
    ("the pass starts none", S, '            elif state == "Taking in" and old(t):', '            elif state == "Approved":\n                self.finish(door, self.move(door, t, "Take in"))\n            elif state == "Taking in" and old(t):', G + "test_the_pass_never_starts_a_take_in"),
    ("the day before's is dropped", S, 'or t["name"] not in today):', "):", G + "test_the_pass_never_starts_a_take_in"),
    ("another store's is not shown", S, 'if not t or t.get("store") != sale["store"]:', "if not t:", G + "test_another_store"),
    ("another store's open one stops here", S, '                if t.get("store") != store:', "                if False:", G + "test_another_store"),
    ("a dropped one frees its serial at the scan", S, '            if t.get("finished_as") and t.get("open_serial"):', "            if False:", G + "test_dropped_then_started_again_at_once"),
    # one winner, and a stop anywhere
    ("the claim carries what was read", S, '"checked_move": action, "touched": int(self.now()), "modified": t["modified"]}', '"checked_move": action, "touched": int(self.now())}', W + "test_a_second_writer_of_the_claim_is_refused"),
    ("a second trade-in for an open serial", J, '"unique": 1,\n     "no_copy": 1,\n     "read_only": 1', '"no_copy": 1,\n     "read_only": 1', M + "test_one_open_trade_in_a_serial"),
    ("a claim is left alone for five minutes", R, "STALE_S = 300", "STALE_S = 100", W + "test_the_pass_leaves_a_claim_alone_for_five_minutes"),
    ("the pass makes no receipt", S, "        if setup:                                         # ⛔ without", "        if True:                                         # ⛔ without", B + "test_a_claim_with_no_receipt_ends_and_the_device_may_be_scanned_again"),
    ("the pass finds what has not finished", S, '[["finished_as", "is", "not set"]]),\n', '[["open_serial", "is", "set"]]),\n', B + "test_a_step_that_fails_after_its_mark_is_taken_up_again"),
    ("a state is ours by its whole name", R, 'if str(state or "").startswith(PREFIX + " ") else ""\n    return s if s in STATES else ""', 'if str(state or "").startswith(PREFIX + " ") else str(state or "")\n    return s if s in STATES else ""', C + "test_a_state_of_theirs_with_one_of_our_words"),
    ("who approved is written once", S, ' and not t.get("approved_by") else {}', " else {}", G + "test_who_approved_is_the_manager_after_a_try_that_failed"),
    ("the steps are the service's by who saved last", J, " and (doc.modified_by or \\\"\\\").lower().endswith((\\\"@integration.example\\\", \\\"@integration.invalid\\\"))\",\n     \"condition_words\": \"Only the app's own service takes this step: it is offered to no person\",\n     \"workflow_builder_id\": \"action-7\"", "\",\n     \"condition_words\": \"Only the app's own service takes this step: it is offered to no person\",\n     \"workflow_builder_id\": \"action-7\"", U + "test_no_person_is_given_the_services_steps_whatever_roles_they_hold"),
    ("one company", S, "if len(accounts) > 1 else", "if False else", F + "test_two_companies"),
    ("a refused receipt ends it", S, "                if not e.said_no:\n                    raise\n                return self.move(door, t, \"Refuse\"", "                raise\n                return self.move(door, t, \"Refuse\"", T + "test_a_receipt_the_site_refuses_ends_it_in_the_sites_words"),
    ("one that fails never stops the next", S, '                out["failed"] += 1\n', '                raise\n', B + "test_one_that_fails_never_stops_the_next"),
    # undo
    ("undo: a used credit is kept", S, "        if booked:\n            if used():", "        if booked:\n            if False:", U + "test_spent_or_on_a_parked_sale_is_kept"),
    ("undo: a part-spent credit is kept", S, "            if balance() != agreed:", "            if False:", U + "test_spent_or_on_a_parked_sale_is_kept"),
    ("undo: the device must be there", S, '            if place.get("warehouse") != t["location"]:', "            if False:", U + "test_the_device_has_left_the_location"),
    ("undo: the credit comes back when the cancel is refused", S, '                    door.insert("Gift Card Balance", {"gift_card": card, "balance": float(agreed), "docstatus": 1})\n', "", U + "test_a_cancel_the_site_refuses_gives_the_credit_back"),
    ("undo: its own receipt alone", S, 'door.rows("Stock Entry", ["name", "docstatus"], [[trd.LINK, "=", t["name"]], ["docstatus", "=", 1]])', 'door.rows("Stock Entry", ["name", "docstatus"], [["docstatus", "=", 1]])', U + "test_the_only_entry_it_cancels_is_its_own"),
    ("undo: the card to 0", S, '                door.insert("Gift Card Balance", {"gift_card": card, "balance": 0, "docstatus": 1})\n', "", U + "test_unspent"),
    ("undo: a sale in between is seen", S, '"docstatus": 1})\n                if used():', '"docstatus": 1})\n                if False:', U + "test_a_sale_that_uses_the_credit_while_it_is_undone"),
    # the flag
    ("the flag: a sale made before the trade-in", R, "first and first < made < str(r.get(\"at\"))", "first and made < str(r.get(\"at\"))", L + "test_a_first_sale_returned_after_the_trade_in"),
    ("the flag: a return made after it", R, "first and first < made < str(r.get(\"at\"))", "first and first < made", L + "test_a_first_sale_returned_after_the_trade_in"),
    # the door
    ("a context signed with another secret", R, "    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):", "    if False:", D + "test_an_altered_an_old_and_a_foreign_context"),
    ("a context that ran out", R, 'or now > payload["exp"] or', "or", D + "test_an_altered_an_old_and_a_foreign_context"),
    ("an unset secret signs nothing", S, "if self.secrets[sub] else []", "", D + "test_an_unset_secret_signs_nothing"),
    ("the button's own secret", S, "if not secrets or all(trd.verify(ts, sig, raw, s.decode(), self.now()) for s in secrets):\n            return 401, {\"error\": \"the signature does not match\"}   # the same", "if False:\n            return 401, {\"error\": \"the signature does not match\"}   # the same", D + "test_the_button_needs_its_own_secret_and_its_own_record"),
    ("the sale keeps the first device's number", S, "trd.on_the_sale(all_)", "trd.on_the_sale([t])", T + "test_two_devices_on_one_sale_both_numbers_on_it"),
    ("a number not on the sale is said", S, "flush=True)\n            return False", "flush=True)\n            return True", T + "test_the_number_that_could_not_be_put_on_the_sale_is_said"),
    # the manifest and the page
    ("a renamed model keeps its price", J, '"property": "autoname"', '"property": "naming_rule"', M + "test_a_model_renamed_in_desk_keeps_its_price"),
    ("the price is headed by its model", J, '"title_field": "item"', '"title_field": "stock_item"', M + "test_a_model_renamed_in_desk_keeps_its_price"),
    ("people do not make a trade-in", J, '"role": "Retail Manager",\n     "read": 1,\n     "write": 1,\n     "create": 0', '"role": "Retail Manager",\n     "read": 1,\n     "write": 1,\n     "create": 1', M + "test_only_the_app_makes_a_trade_in"),
    ("the agreed value is locked", J, '"locked_fields": [\n    "agreed_value",', '"locked_fields": [', M + "test_what_was_agreed_is_locked_in_every_state"),
    ("page: one press, one call", PJ, "    if (!state.grade || state.busy) return;", "    if (!state.grade) return;\n    state.busy = false;", P + "test_a_second_press_sends_nothing"),
    ("page: a new scan takes the place of the one refused", PJ, "$(\"serial\").select(); $(\"serial\").focus(); }        /*", "}        /*", P + "test_the_next_scan_takes_the_place_of_the_one_refused"),
    ("page: a comma is asked about", PJ, 'if (!/^\\d+([.]\\d+)?$/.test(v))', "if (false)", P + "test_a_value_that_reads_two_ways_is_not_sent"),
    ("page: the barcode's check symbol", PJ, "codes.push(sum % 103, 106);", "codes.push(0, 106);", P + "test_the_barcode_is_code_128_set_c"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s89-canary-")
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

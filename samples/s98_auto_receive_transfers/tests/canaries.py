#!/usr/bin/env python3
"""S98's canaries: each rule that keeps the stock right has a test that must go RED when the rule is taken out. For each mutation this copies the sample (and the kit
folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly
once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S95's: a defect here is a defect there.

    python3 samples/s98_auto_receive_transfers/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import concurrent.futures
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A, S, MF = "atr.py", "service/app.py", "manifest.json"
F, W, O, U, T, H = "test_figure.FigureTest.", "test_left_alone.WhichTest.", "test_once.OnceTest.", "test_once.UndoTest.", "test_once.StepsTest.", "test_once.HandedTest."
D, R, M = "test_door.DoorTest.", "test_many_retailers.ManyRetailersTest.", "test_manifest.ManifestTest."

CANARIES = [
    # the figure
    ("a batch the line does not say", A, "return not numbers and set(held[1]) == {batch}", "return True", F + "test_goods_whose_batch_the_lines_do_not_say_are_left"),
    ("every serial number", A, "len(numbers) == len(set(numbers)) and set(numbers) == held[0]", "set(numbers) <= held[0]", F + "test_a_line_is_carried_only_when_it_says_the_very_units"),
    ("a number named twice", A, "len(numbers) == len(set(numbers)) and ", "", F + "test_a_line_is_carried_only_when_it_says_the_very_units"),
    ("the batch beside its numbers", A, " and (not batch or set(held[1]) == {batch})", "", F + "test_a_line_is_carried_only_when_it_says_the_very_units"),
    ("a bundle of its own is compared", A, "return same_units(held, bundles.get(own))", "return True", F + "test_a_line_is_carried_only_when_it_says_the_very_units"),
    ("how many of a batch", A, " and all(abs(q - b[1][k]) <= SAME for k, q in a[1].items())", "", F + "test_a_line_is_carried_only_when_it_says_the_very_units"),
    ("a sent bundle that cannot be read", A, "if not held or not (held[0] or held[1]):\n        return False", "if not held:\n        return True", F + "test_a_line_is_carried_only_when_it_says_the_very_units"),
    ("the quantity offered", A, 'abs(num(g[0].get("transfer_qty")) - num(s["transfer_qty"])) <= SAME', "True", F + "test_an_offered_receipt_that_is_not_the_shipment_is_not_posted"),
    ("the store", A, ' and g[0].get("t_warehouse") == store', "", F + "test_an_offered_receipt_that_is_not_the_shipment_is_not_posted"),
    ("the transit warehouse", A, ' and g[0].get("s_warehouse") == s["t_warehouse"]', "", F + "test_an_offered_receipt_that_is_not_the_shipment_is_not_posted"),
    ("the item", A, 'g[0].get("item_code") == s["item_code"] and ', "", F + "test_an_offered_receipt_that_is_not_the_shipment_is_not_posted"),
    ("a line more", A, 'return wrong + [g.get("item_code") or "?" for rows in by.values() for g in rows]', "return wrong", F + "test_an_offered_receipt_that_is_not_the_shipment_is_not_posted"),
    ("a line once", A, "if len(g) != 1 or not (", "if not g or not (", F + "test_an_offered_receipt_that_is_not_the_shipment_is_not_posted"),
    ("the freight once", A, '"additional_costs": [],\n', "\n", F + "test_the_receipt_is_the_sites_own_with_four_things_set"),
    ("freight that was booked all the same", A, 'return wrong or (["freight"] if num(receipt.get("total_additional_costs")) else [])', "return wrong", F + "test_a_receipt_that_was_booked_otherwise_is_canceled"),
    ("the batches that were booked", A, "    wrong = [s[\"item_code\"] for s in sent if not same_units(", "    wrong = [s[\"item_code\"] for s in sent if False and not same_units(", F + "test_a_receipt_that_was_booked_otherwise_is_canceled"),
    ("the site dates it", A, '"posting_date", "posting_time",\n', "\n", F + "test_the_receipt_is_the_sites_own_with_four_things_set"),
    ("the header names the store", A, '"to_warehouse": store, ', "", F + "test_the_receipt_is_the_sites_own_with_four_things_set"),
    # which shipments
    ("begun by a person", S, 'return [x for x in out if x[0]["name"] not in begun]', "return out", W + "test_shipments_that_somebody_began_take_nobodys_turn"),
    ("one store", A, "return next(iter(to)) if len(to) == 1 else None", "return sorted(x for x in to if x)[0] if any(to) else None", W + "test_no_request_two_stores_and_one_line_with_none"),
    ("the hours", A, 'and sent + datetime.timedelta(hours=store["hours"]) <= now', "", W + "test_the_hours_are_counted_from_the_sending"),
    ("the posting date and the start date", A, 'min(sent.date().isoformat(), str(shipment.get("posting_date") or "")[:10])', "sent.date().isoformat()", W + "test_nothing_from_before_the_start_date_by_either_of_its_dates"),
    ("nobody to tell", A, 'if hours > 0 and start and r.get("person"):', "if hours > 0 and start:", W + "test_a_store_with_one_of_its_three_settings_blank"),
    ("a site that does not answer the offer", S, "                    raise                                   # nothing was begun", "                    e.code = 417                            # nothing was begun", W + "test_a_site_that_does_not_offer_the_entry_for_a_moment_is_asked_again"),
    ("an earlier release", S, "if THE_RECEIPT in e.words:", "if False:", W + "test_on_an_earlier_release_nothing_is_received_and_no_record_is_made"),
    ("fifty a pass", S, "return found[:MOST]", "return found", W + "test_fifty_a_pass_the_oldest_first"),
    ("the pages", S, "            start += PAGE\n", "            break\n", W + "test_more_than_a_page_of_shipments_that_are_nobodys_hide_none"),
    ("time to finish one", S, "if self.site.left() < NEEDS_S:", "if False:", W + "test_a_pass_begins_no_shipment_it_has_no_time_to_finish"),
    # once
    ("the record is the lock", S, "            if e.code == 409:                               # another pass has it\n                return\n            raise", "            rec = {\"name\": name, \"owner\": shipment.get(\"owner\")}", O + "test_two_passes_at_the_same_time"),
    ("a post with no answer is not a refusal", S, "            if e.said_no:\n                other", "            if True:\n                other", O + "test_a_post_that_booked_and_gave_no_answer"),
    ("too soon to tell", S, "(self.now - datetime.timedelta(seconds=STILL_S))", "(self.now)", O + "test_a_post_that_booked_and_gave_no_answer"),
    ("a shipment that has its record", S, 'page = [s for s in page if s["name"] not in had]', "pass", O + "test_a_post_that_did_not_book"),
    ("the reason is kept", S, 'rec.get("why") or atr.SILENT', "atr.SILENT", O + "test_a_record_whose_reason_was_written_and_whose_step_broke_off"),
    ("begun meanwhile", S, "        if self.receipts([name]):                           # somebody began while this pass was at another one\n            return\n", "", O + "test_a_receipt_somebody_saved_meanwhile"),
    ("received meanwhile", S, "            if wrong and self.receipts([name]):", "            if False:", O + "test_a_person_who_began_before_this_shipments_turn"),
    # the undo
    # the retailer's own steps
    ("a step the site refuses", S, "            self.site.update(atr.RECORD, rec[\"name\"], {**ended, **put})", "            pass", T + "test_a_receipt_canceled_there_is_written_down_once_and_the_record_stays"),
    # the door
    ("a long question", S, "if len(address) < ADDRESS else", "if True else", D + "test_a_short_question_goes_in_the_address_and_a_long_one_in_the_body"),
    ("a refusal is a 4xx alone", S, "400 <= self.code < 500", "400 <= self.code", D + "test_a_refusal_is_a_no_with_the_sites_words"),
    ("a redirect is no answer", S, "if r.status != 200:", "if r.status >= 400:", D + "test_a_refusal_is_a_no_with_the_sites_words"),
    ("the time that is left", S, "if wait < 0.2:", "if False:", D + "test_no_call_begins_after_its_time"),
    # many retailers
    ("side by side", S, "max_workers=AT_ONCE", "max_workers=1", R + "test_a_site_that_is_down_holds_up_no_other"),
    ("each site claimed", S, "claimed.sites() if claimed else [self.site]", "self.store.sites() if claimed else [self.site]", R + "test_two_copies_never_work_one_site_at_once"),
    ("the site's own clock", S, "zone = zoneinfo.ZoneInfo(door.time_zone())", "zone = zoneinfo.ZoneInfo(\"America/New_York\")", R + "test_each_on_its_own_clock"),
    # the package
    ("an earlier release refuses it", MF, '"options": "Retail System Check"', '"options": "Warehouse"', M + "test_an_earlier_release_refuses_it_whole"),
    ("missing says what", MF, '"field": "note"', '"field": "why"', M + "test_missing_says_what"),
    ("a count since", S, "[line, \"warehouse\", \"in\", [store, *roads]]", "[line, \"warehouse\", \"in\", roads]", W + "test_a_store_that_counted_since"),
    ("a count of the road", S, "[line, \"warehouse\", \"in\", [store, *roads]]", "[line, \"warehouse\", \"in\", [store]]", W + "test_a_count_of_the_transit_warehouse"),
    ("a count before", S, '["modified", ">=", since], ["posting_date"', '["posting_date"', W + "test_a_count_that_is_not_in_the_way"),
    ("an old count worked on again", S, ', ["posting_date", ">=", since[:10]]]', "]", W + "test_a_count_that_is_not_in_the_way"),
    ("goods that left the road by themselves", S, " if gone else \"\"", " if False else \"\"", W + "test_goods_that_left_transit_by_an_entry_of_their_own"),
    ("back to the sender", A, ' or r["to"] in senders]', "]", W + "test_goods_that_left_transit_by_an_entry_of_their_own"),
    ("another store's goods, by hand", A, 'ours = [r for r in rows if not r.get("to") or r["to"] == store or r["to"] in senders]', "ours = rows", W + "test_goods_that_left_transit_by_an_entry_of_their_own"),
    ("receipts are not moves", S, '*after, ["outgoing_stock_entry", "is", "not set"], ', "*after, ", O + "test_other_receipts_are_not_in_the_way"),
    ("what was booked is read back", S, "        if wrong:\n            named", "        if False:\n            named", F + "test_a_receipt_that_was_booked_otherwise_is_canceled"),
    ("found later, read back", S, '                self.settle(rec, live[0]["name"])', "                self.move(rec, atr.TO_CHECK)", O + "test_a_receipt_found_later_is_read_back_as_any_other"),
    ("whose post it was", S, 'if r["owner"] == rec["owner"]]\n            live', "]\n            live", U + "test_a_post_that_never_booked_and_a_persons_part_receipt"),
    ("who was first", S, "self.leave(rec, atr.FIRST_BY_HAND.format(receipt=other) if other else", "self.leave(rec,", O + "test_a_person_between_the_offer_and_the_post"),
    ("a person's receipt stands", S, '        if named["other"]:\n', "        if False:\n", O + "test_both_booked_in_the_same_moment"),
    ("the second look", S, "(self.handed, self.unanswered, self.owed, self.second_look, self.canceled)", "(self.handed, self.unanswered, self.owed, self.canceled)", O + "test_a_second_receipt_that_shows_after_the_manager_answered"),
    ("a count entered late", S, "        if late:\n", "        if False:\n", O + "test_a_count_entered_after_it_was_received_and_dated_before"),
    ("and dated before", A, " and sent <= at <= received)", ")", O + "test_a_count_that_leaves_the_receipt_alone"),
    ("in the same second", A, "saved >= received", "saved > received", O + "test_a_count_entered_in_the_same_second"),
    ("nine in the morning", A, ".split('.')[0]", "", O + "test_a_count_entered_at_nine"),
    ("a refused cancel is said", S, "        if words is None:\n            self.move(rec, atr.LEFT", "        if True:\n            self.move(rec, atr.LEFT", U + "test_a_cancel_the_site_refuses_is_said_and_tried_again"),
    ("and tried again", S, "(self.unanswered, self.owed,", "(self.unanswered,", U + "test_a_cancel_the_site_refuses_is_said_and_tried_again"),
    ("is it still owed", S, "            if not said_[0]:\n                self.site", "            if False:\n                self.site", U + "test_a_cancel_no_longer_owed_is_not_made"),
    ("whose receipt it cancels", S, 'if r["name"] == receipt and r["owner"] == rec["owner"]), None)', 'if r["name"] == receipt), None)', U + "test_only_a_receipt_of_its_own_and_of_that_shipment_is_ever_canceled"),
    ("nothing is sent before it looked", S, "        if not found:\n            return \"it is not a receipt of the app's.\"\n", "        found = found or {\"docstatus\": 1}\n", U + "test_only_a_receipt_of_its_own_and_of_that_shipment_is_ever_canceled"),
    ("the site says whether it is canceled", S, 'return None if found and found["docstatus"] == 2 else words', "return None if words == \"it did not say why.\" else words", U + "test_a_cancel_that_gave_no_answer_and_did_nothing"),
    ("canceled by a person", S, "self.second_look, self.canceled)", "self.second_look)", U + "test_a_person_cancels_it_in_desk"),
    ("written once", S, 'if r["finished_as"] not in atr.OVER and ', "if ", U + "test_a_person_cancels_it_in_desk"),
    ("received by hand since", S, "(self.handed, self.unanswered,", "(self.unanswered,", H + "test_received_whole_by_hand_since"),
    ("in part still waits", S, ', ["per_transferred", ">=", 100]]', "]", H + "test_in_part_or_not_yet_it_still_waits"),
    ("its reason kept", S, '{} if receipt in (rec["why"] or "") else ', "", H + "test_a_reason_that_names_the_receipt_is_kept"),
    ("the mark with it", S, 'ended = {"finished_as": to} if to in atr.OVER else {}', "ended = {}", T + "test_a_receipt_canceled_there_is_written_down_once_and_the_record_stays"),
    ("a step kept for the app", MF, '     "action": "PP ATR Leave to the store",\n     "next_state": "PP ATR Left to the store",\n     "allowed": "PP ATR Integration",\n     "allow_self_approval": 1,\n     "condition": "by_the_app",',
     '     "action": "PP ATR Leave to the store",\n     "next_state": "PP ATR Left to the store",\n     "allowed": "PP ATR Integration",\n     "allow_self_approval": 1,', M + "test_the_steps"),
    ("told while the stock is wrong", MF, '   "name": "PP ATR Transfer whose stock is wrong (bell)",\n   "document_type": "PP ATR Transfer",\n   "event": "Value Change",\n   "value_changed": "undo_owed"', '   "name": "PP ATR Transfer whose stock is wrong (bell)",\n   "document_type": "PP ATR Transfer",\n   "event": "Value Change",\n   "value_changed": "note"', M + "test_who_is_told_of_what_by_mail_and_by_the_bell_apart"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s98-canary-")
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
    with concurrent.futures.ThreadPoolExecutor(3) as pool:       # three at a time, printed in order
        got = list(pool.map(lambda c: run(*c), CANARIES))
    for c, (verdict, last) in zip(CANARIES, got):
        bad += verdict != "RED"
        print(f"{verdict:6} {c[0]} — {c[4]} — {last}")
    print(f"{len(CANARIES) - bad} of {len(CANARIES)} canaries RED")
    sys.exit(1 if bad else 0)

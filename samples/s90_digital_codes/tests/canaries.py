#!/usr/bin/env python3
"""S90's canaries: each rule that keeps one code for one line has a test that must go RED when the rule is taken out. For each
mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated
copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must compile),
runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S84's: a defect here is a
defect there.

    python3 samples/s90_digital_codes/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, MF = "service/app.py", "digital_codes.py", "manifest.json"
O, P, C, N, D = "test_one_code.OneCodeTest.test_", "test_service.PassTest.", "test_service.CallTest.", "test_service.ManyTest.", "test_service.DoorTest."
B, L, K, G, M, W = "test_rules.BatchTest.", "test_rules.LoadTest.", "test_rules.CountTest.", "test_rules.NightTest.", "test_manifest.ManifestTest.", "test_rules.CallTest."

CANARIES = [
    # one code for one line
    ("a write carries the modified last read", S, '{**body, "modified": rec["modified"]}', "{**body}", O + "two_lines_reach_for_one_code"),
    ("a write counts only when its reply shows it", S, 'if not shows(reply, body) or not reply.get("modified"):', "if False:", C + "test_a_reply_that_does_not_show_what_was_sent_is_read_again"),
    ("a refused write is read again, never believed", S, "        log(write=doctype, unsure=e.kind or str(e))\n        return None\n    if not shows", "        return {**rec, **body}\n    if not shows", O + "two_lines_reach_for_one_code"),
    ("the code sale names the code before it is claimed", S, '            body = {"state": dc.CLAIMING, "digital_code": code}\n        return save(self.door, dc.SALE, sale, body) or self.must()',
     '            return {**sale, "digital_code": code}\n        return save(self.door, dc.SALE, sale, body) or self.must()', O + "cut_after_each_step"),
    ("a code another line holds is left alone", S, "            if code.get(\"status\") != dc.AVAILABLE:\n                return None\n", "", O + "two_lines_reach_for_one_code"),
    ("the line is marked issued before the answer", S, "                    sale = self.mark(sale, code)\n", "                    return dc.answer(code, self.batch(code[\"batch\"]))\n", O + "a_cancel_at_each_step"),
    ("a cancel whose code sale was made meanwhile is no first cancel", S, "        return self.must(), False\n\n    # ── issue", "        return self.must(), True\n\n    # ── issue", O + "an_ask_at_each_step_of_a_cancel"),
    # the way back on sale
    ("a claimed code goes back only from a settled line", S, 'if sale["state"] == dc.CLAIMING or (', 'if (', C + "test_a_claimed_code_goes_back_in_one_case"),
    ("never the code its line holds", S, '(sale["state"] in (dc.ISSUED, dc.CANCEL_ASKED) and sale.get("digital_code") == name)', "False", C + "test_a_claimed_code_goes_back_in_one_case"),
    ("an ask gives back a claim its line was settled without", S, "                for name in claimed:                    # another ask of this line settled it without a code this one claimed\n                    release(self.door, sale, name)\n", "                pass\n", O + "a_batch_stopped_between_two_asks"),
    ("the night gives back what a cut-off ask left so", S, "            if sale and release(self.door, sale, c[\"name\"]):", "            if False:", P + "test_a_code_claimed_for_a_line_settled_without_it_goes_back_at_night"),
    ("the pass waits for a call still on its way", S, "LEFT_S = 15 * 60 ", "LEFT_S = -60 ", P + "test_the_pass_leaves_a_line_cancelled_a_minute_ago_to_its_own_call"),
    ("and only while it is issued", S, 'return (code.get("status") == dc.ISSUED and code.get("line_key") == sale["name"]', 'return (code.get("line_key") == sale["name"]', C + "test_a_claimed_code_goes_back_in_one_case"),
    ("and only while it holds that line's key", S, 'return (code.get("status") == dc.ISSUED and code.get("line_key") == sale["name"]', 'return (code.get("status") == dc.ISSUED', C + "test_a_claimed_code_goes_back_in_one_case"),
    ("an ask that finds its line cancelled gives its claim back", S, "            if sale[\"state\"] != dc.CLAIMING:\n", "            if sale[\"state\"] == dc.REFUSED:\n", O + "a_cancel_at_each_step"),
    ("the pass takes back what a cut-off cancel left", S, "        self.take_back()\n\n    def look", "\n    def look", O + "a_cancel_cut_at_each_step"),
    ("a code taken back once is found by its line", S, 'sale = sales.get(c["line_key"]) ', 'sale = {s["digital_code"]: s for s in sales.values()}.get(c["name"]) ', O + "a_cancel_cut_at_each_step"),
    ("only an available code is set aside", S, "            if code.get(\"status\") != dc.AVAILABLE:\n                return None\n            batch = self.batch(code[\"batch\"])\n            if not dc.right_length(code, batch):",
     "            batch = self.batch(code[\"batch\"])\n            if not dc.right_length({\"code\": \"\"}, batch):", O + "two_lines_reach_for_one_code"),
    # the money
    ("a code that was answered waits for its vendor", S, "dc.ISSUED: dc.CANCEL_ASKED}.get(was)", "dc.ISSUED: dc.CANCELLED}.get(was)", O + "the_vendor_blocks_the_code"),
    ("a cancel with no reference is not trusted", S, "        return self.give_back(sale)", '        return self.give_back(sale) if self.line["ref"] else {"verdict": "voided"}', O + "a_cancel_at_each_step"),
    ("no refund without the vendor's block", S, "        if mark == dc.BLOCKED:\n", "        if True:\n", O + "the_vendor_blocks_the_code"),
    ("a blocked code is cancelled before its code sale", S, '                code = save(self.door, dc.CODE, code, {"status": dc.CANCELLED}) or self.door.doc(dc.CODE, code["name"])\n            if code.get("status") != dc.CANCELLED:\n                raise Unclear("the code is not marked cancelled")\n', "                pass\n", O + "the_vendor_blocks_the_code"),
    ("a given code leaves Issued at the first cancel", S, 'got = save(self.door, dc.CODE, code, {"status": dc.REFUND_ASKED})', "got = code", O + "a_cancel_at_each_step"),
    ("what follows goes by the state the mark replaced", S, "        if was in (dc.CLAIMING, dc.REFUSED, dc.CANCELLED):", '        if sale["state"] in (dc.CANCEL_ASKED, dc.REFUSED, dc.CANCELLED):', O + "the_vendor_blocks_the_code"),
    ("an ask after a cancel is refused", S, "            if sale[\"state\"] in (dc.CANCEL_ASKED, dc.CANCELLED):\n                return dc.refuse(dc.WAS_CANCELLED)\n", "", O + "a_cancel_at_each_step"),
    # what may sell
    ("the line's list price is the face value", S, "        elif not dc.is_face(batch, self.line):", "        elif False:", P + "test_the_price_that_is_not_the_face_value_is_refused_and_no_code_moves"),
    ("in the same money", R, 'batch.get("currency") == line["currency"] and ', "", B + "test_a_code_goes_only_to_a_line_at_its_face_value_in_its_money"),
    ("a refusal is kept", S, '                return dc.refuse(sale.get("reason") or dc.NONE_LEFT)', "                sale = self.choose(sale)\n                continue", P + "test_the_price_that_is_not_the_face_value_is_refused_and_no_code_moves"),
    ("a used-up batch is passed over before its price is read", S, "            if codes:\n                return b, self.pick(codes)[\"name\"]", '            return b, self.pick(codes)["name"] if codes else ""', P + "test_a_used_up_batch_at_another_price_refuses_nobody"),
    ("a load the pass has not looked at does not sell", S, ', ["creation", "<=", b["looked_until"]]],\n                                   "name asc", limit=CHOICE)', '],\n                                   "name asc", limit=CHOICE)', P + "test_a_load_sells_only_once_it_was_looked_at"),
    ("a stopped batch does not sell", R, 'return not num(batch.get("stop_selling")) and ', "return ", B + "test_the_earliest_use_by_date_sells_first_and_a_batch_with_none_last"),
    ("a past batch does not sell", R, ' and in_date(batch, today) and bool(batch.get("looked_until"))', ' and bool(batch.get("looked_until"))', B + "test_the_earliest_use_by_date_sells_first_and_a_batch_with_none_last"),
    ("the earliest date first", R, 'str(b.get("use_by") or "9999-12-31")', '"9999-12-31"', B + "test_the_earliest_use_by_date_sells_first_and_a_batch_with_none_last"),
    ("a code of another length is not sold", S, "            if not dc.right_length(code, batch):", "            if False:", P + "test_a_short_code_among_good_ones_is_set_aside_when_drawn_and_goes_back_when_the_length_is_right"),
    ("a line the till refuses is left out", R, '    return "" if any(', "    return text if any(", B + "test_a_line_the_till_would_not_print_is_left_out"),
    # the load
    ("a lost zero stops the load", R, "    if wrong:\n", "    if False:\n", L + "test_each_damage_says_what_to_do"),
    ("a rounded number stops the load", R, "if len(long_ones) >= 10 and", "if len(long_ones) >= 99 and", L + "test_each_damage_says_what_to_do"),
    ("an exponent stops the load", R, "    if any(_EXPONENT.fullmatch(v) for v in values):", "    if False:", L + "test_each_damage_says_what_to_do"),
    ("a vendor's own E is no exponent", R, "E[+-]\\d+", "E[+-]?\\d+", L + "test_a_good_load"),
    ("a damaged load is stopped", S, '**({"stop_selling": 1, "note": says} if says else {})', '**({"note": says} if says else {})', P + "test_a_damaged_load_is_stopped_before_a_sale_and_sells_once_it_is_right"),
    ("up to fifty codes of a load are read", S, '"creation desc", limit=dc.LOOK)', '"creation desc")', P + "test_only_the_newest_codes_of_a_load_are_read"),
    ("a set-aside code goes back once the length is right", S, "            if dc.right_length(c, b):\n", "            if False:\n", P + "test_a_short_code_among_good_ones_is_set_aside_when_drawn_and_goes_back_when_the_length_is_right"),
    # the pass
    ("a save only when something changes", S, "body = {k: v for k, v in body.items() if not _same(rec.get(k), v)}", "body = dict(body)", P + "test_the_counts_and_running_low"),
    ("codes past their date are counted apart", R, "six[PAST if g[\"status\"] == AVAILABLE and not in_date(b, today) else COUNTS[g[\"status\"]]] += n", "six[COUNTS[g[\"status\"]]] += n", P + "test_a_batch_past_its_date_does_not_sell_and_sells_again_once_the_date_is_right"),
    ("running low goes by the item's own number", S, 'dc.num(s.get("warn_below"))', "20", P + "test_running_low_goes_by_the_items_own_number_and_by_what_may_sell"),
    ("a note goes once the batch is right", S, '                body["note"] = "" ', '                body["left_now"] = body["left_now"] ', P + "test_a_note_goes_once_the_batch_is_right_so_that_the_next_trouble_tells_again"),
    ("a code named before its batch was stopped is not claimed", S, "            if not dc.sells(batch, self.now.date().isoformat()):\n                return None\n", "", P + "test_a_code_that_was_named_is_not_claimed_from_a_batch_stopped_since"),
    ("none left is believed on a second read", S, "        for _ in (1, 2): ", "        for _ in (1,): ", P + "test_none_left_is_believed_on_a_second_read_only"),
    ("a closed till is not asked for prices", S, '[["disabled", "=", 0]], "name asc") if face', '[], "name asc") if face', P + "test_head_office_hears_of_a_price_before_a_customer_does"),
    ("today waits for its own night", S, '["posting_date", "<", self.today]]', '["posting_date", "<=", self.today]]', P + "test_todays_sales_wait_for_their_own_night"),
    ("codes of a stopped batch are not left to sell", R, "        if g[\"status\"] == AVAILABLE and sells(b, today):", "        if g[\"status\"] == AVAILABLE:", K + "test_six_counts_and_what_may_sell"),
    ("the price is asked once for each list and store", S, 'tills.setdefault((p.get("selling_price_list") or "", p.get("warehouse") or ""), p["name"])', 'tills.setdefault((p["name"], p.get("warehouse") or ""), p["name"])', P + "test_head_office_hears_of_a_price_before_a_customer_does"),
    # the night
    ("a discount on the whole sale counts", R, "    return round(num(line[\"amount\"]) * net / (net + share), places(currency)) if share and net + share else num(line[\"amount\"])", '    return num(line["amount"])', G + "test_a_line_sold_below_face_and_a_discount_on_the_whole_sale"),
    ("before tax or after", R, 'num(line["amount"]) * net / (net + share)', 'num(line["amount"]) - share', G + "test_a_line_sold_below_face_and_a_discount_on_the_whole_sale"),
    ("a currency of three places", R, "return 3 if currency in THREE_PLACES else 2", "return 2", G + "test_a_currency_of_three_places"),
    ("a flagged day clears on a night with nothing", S, "            body = found.get(at) or nothing\n", "            body = found.get(at)\n", P + "test_a_day_that_was_flagged_clears_on_a_night_with_nothing_at_all"),
    ("a returned line's code must be blocked", R, 'marks.get(sale.get("digital_code")) != BLOCKED)', "False)", G + "test_a_returned_line_whose_code_may_still_be_used"),
    ("a line waits a day before it is named", R, 'if str(r["creation"])[:19] < late:', "if True:", G + "test_a_line_with_no_code_after_a_day_is_named_and_one_of_tonight_is_not"),
    ("a code nobody holds is named", S, "                strays.append(c)\n", "                pass\n", P + "test_a_code_nobody_holds_is_named"),
    ("a sale of another date is looked for", S, "unbooked = [s for s in gone if s[\"line_key\"] not in booked]", "unbooked = gone", P + "test_a_sale_of_another_date_is_no_sale_without_its_line"),
    ("a day with nothing to show has no record", S, "if not rec and dc.worth_a_record(body):", "if not rec:", P + "test_a_day_with_nothing_to_show_has_no_record_and_a_needs_look_comes_with_a_save_after_it_is_made"),
    ("a new record is made empty, so that its change tells", S, 'self.door.insert(dc.CHECK, {"item": at[0], "day": at[1]})', 'self.door.insert(dc.CHECK, {"item": at[0], "day": at[1], **body})', P + "test_a_day_with_nothing_to_show_has_no_record_and_a_needs_look_comes_with_a_save_after_it_is_made"),
    # the door
    ("an unsigned call is refused", S, "        if not self.signed(headers, raw, secrets):", "        if False:", C + "test_a_wrong_or_old_signature_is_refused_and_nothing_is_read"),
    ("an old call is refused", S, "abs(self.now() - int(stamp)) > SKEW_S", "False", C + "test_a_wrong_or_old_signature_is_refused_and_nothing_is_read"),
    ("no answer when the site is not clear", S, '            return 503, {"error": "ask again"}', "            return 200, dc.refuse(dc.NONE_LEFT)", C + "test_a_site_that_does_not_answer_gets_no_answer_never_a_refusal"),
    ("a test call gives no code", S, "        if testcall.is_test(headers): ", "        if False: ", C + "test_a_test_call_gives_no_code"),
    ("a refused key is named", S, "KeyRefused if r.status in (401, 403)", "KeyRefused if False", "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("every row is asked for", S, "limit: int = 0, **more", "limit: int = 20, **more", D + "test_every_row_is_asked_for_unless_a_number_is_and_names_are_made_safe"),
    ("one connection for one ask", S, "            if r.will_close:\n", "            if True:\n", D + "test_one_connection_serves_the_calls_of_one_ask"),
    ("a redirect is an error", S, "        if r.status != 200:", "        if r.status >= 400:", D + "test_the_key_follows_no_redirect"),
    ("a line that broke is not used again", S, "        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS\n            self.close()\n", "        except (OSError, ValueError, http.client.HTTPException) as e:     # OSError holds timeouts and TLS\n", D + "test_a_line_that_broke_is_an_unclear_answer_and_the_next_call_opens_another"),
    ("a call has its own end", S, "            door.until = time.monotonic() + CALL_S\n", "", C + "test_a_call_ends_before_the_till_stops_waiting"),
    ("the log names no line", S, 'log(fulfil=line["call"], verdict=out["verdict"])', 'log(fulfil=line["call"], verdict=out["verdict"], line=line["key"])', C + "test_the_tills_call_from_end_to_end_and_what_the_log_keeps"),
    ("a cancel's words are the till's to show", R, 'ON_ITS_WAY = "This code', 'ON_ITS_WAY = "' + "This code " * 14 + "This code", W + "test_the_words_the_till_puts_round_ours"),
    ("no button is named that the next release renames", R, "Try the cancel again later.", "Press Cancel code again later.", W + "test_the_words_the_till_puts_round_ours"),
    ("a site that is down holds up no other", S, "AT_ONCE = 16  ", "AT_ONCE = 1  ", N + "test_sites_that_do_not_answer_hold_up_no_other"),
    ("a pass stops asking before its own time is up", S, "                door.until = until\n", "                door.until = None\n", N + "test_sites_that_do_not_answer_hold_up_no_other"),
    ("one retailer's trouble stops no other", S, "            except Exception as e:      # noqa: BLE001 — one retailer's trouble never stops another's pass\n                out[site] = {\"error\": type(e).__name__}\n", "", N + "test_each_retailer_by_its_own_key_and_ones_trouble_stops_no_other"),
    ("a call is checked with its own retailer's secret", S, "            record = self.store.get(site) if self.app and site else None", "            record = self.store.get(self.store.sites()[0]) if self.app and site else None", N + "test_a_call_is_answered_with_its_own_retailers_codes_and_only_under_its_own_secret"),
    ("and answered through its own door", S, "            door = self.door(site)\n            if door is None:\n                raise Unclear", "            door = self.door(self.store.sites()[0] if self.app else site)\n            if door is None:\n                raise Unclear", N + "test_a_call_is_answered_with_its_own_retailers_codes_and_only_under_its_own_secret"),
    ("one part that fails stops no other", S, "                    except TenantError as e:\n                        p.did[f\"{part}_error\"] = str(e)\n", "                    except ZeroDivisionError:\n                        pass\n", N + "test_one_part_of_a_pass_that_fails_stops_no_other"),
    ("the service goes by the mark, never by a state's name", S, "        mark = self.request(code).get(\"finished_as\")", '        mark = {"PP DGC Blocked with the vendor": dc.BLOCKED, "PP DGC Not blocked": dc.NOT_BLOCKED}.get(self.door.doc(dc.REQUEST, self.request(code)["name"]).get("workflow_state"))', "test_retailer_steps.StepsTest.test_a_step_after_it_with_the_same_mark_or_with_none"),
    ("the night runs at two on the site's clock", S, "now.hour == NIGHT_HOUR", "now.hour != 99", N + "test_the_hour_and_the_night_run_by_the_sites_own_clock"),
    # the manifest
    ("a manager changes no code", MF, """     "role": "PP DGC Manager",
     "read": 1,
     "create": 1,
     "report": 1,
     "import": 1""", """     "role": "PP DGC Manager",
     "read": 1,
     "write": 1,
     "create": 1,
     "report": 1,
     "import": 1""", M + "test_a_person_adds_codes_and_changes_none"),
    ("the menu's heading has the app's name", MF, """    "PP DGC": "Digital codes",\n""", "", M + "test_no_code_name_is_read_by_a_person"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s90-canary-")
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

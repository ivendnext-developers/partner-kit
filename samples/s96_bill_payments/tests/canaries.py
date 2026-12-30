#!/usr/bin/env python3
"""S96's canaries: each rule that keeps one bill paid once, and no money given back twice, has a test that must go RED when the
rule is taken out. For each mutation this copies the sample (and the kit folders it uses) to a temporary folder, runs the one
test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python
mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S90's: a
defect here is a defect there.

    python3 samples/s96_bill_payments/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, V, MF = "service/app.py", "bills.py", "service/billers.py", "manifest.json"
O, T = "test_once.OnceTest.test_", "test_service."
C, B, K, P, N, U, G, X, Y = (f"{T}{n}Test.test_" for n in ("Check", "Booked", "Cancel", "Pass", "Night", "SetUp", "Page", "Call", "Many"))
L, H, D, A, M = "test_rules.BookedTest.test_", "test_rules.CheckTest.test_", "test_rules.ReadyTest.test_", "test_promises.AnswerTest.test_", "test_manifest.ManifestTest.test_"

CANARIES = [
    # one bill paid once
    ("a write carries the modified last read", S, '{**body, "modified": rec["modified"]}', "{**body}", O + "two_sales_name_one_lookup"),
    ("a write counts only when its reply shows it", S, 'if not shows(reply, body) or not reply.get("modified"):', "if False:", K + "a_mark_the_site_put_back_in_silence_asks_no_biller"),
    ("a lookup is claimed before the biller is asked", S, 'return save(self.door, bills.PAYMENT, lookup, {**put, "state": bills.POSTING})', 'return {**lookup, **put, "state": bills.POSTING}', O + "two_sales_name_one_lookup"),
    ("a used lookup is refused", R, '    if paid["state"] != LOOKED:\n        return USED_UP\n', "", L + "each_miss_has_its_own_words"),
    ("the biller is asked to pay only while the record is Posting", S, 'if rec and rec["state"] == bills.POSTING:\n                rec = self.pay(rec)', "if rec and rec[\"state\"] in (bills.POSTING, bills.CANCEL_ASKED):\n                rec = self.pay(rec)", K + "no_clear_answer_gives_no_money_back"),
    ("a cancel marks the record before it asks", S, '                rec = save(self.door, bills.PAYMENT, rec, {"state": bills.CANCEL_ASKED})\n            got = rec', "                pass\n            got = rec", K + "no_clear_answer_gives_no_money_back"),
    ("the biller gets the same reference on every try", V, 'got = self._call("pay", seconds, reference=payment["name"]', 'got = self._call("pay", seconds, reference=payment["name"] + str(time.time_ns())', O + "each_reply_lost"),
    ("no clear answer is never a refusal", S, '            raise Unclear("the biller gave no clear answer")', '            said = billers.Refused("no answer")', P + "a_bill_is_paid_when_the_biller_is_back_and_the_till_then_reads_it"),
    ("a payment closed while it was paid is asked for back", S, "            if back not in (billers.CANCELLED, billers.REVERSED):\n                self.query(rec, bills.LATE, said.reference)\n", "", P + "paid_after_it_was_closed_is_asked_about_only_when_the_biller_keeps_it"),
    ("no biller is asked without the time to write its answer", S, "self.door.until - time.monotonic() - WRITE_S)", "self.door.until - time.monotonic() + 9)", B + "no_time_left_asks_no_biller"),
    ("a cancel that comes first is kept", S, '                if self.make({"line_key": call["key"], "sale": call["sale"], "state": bills.CANCELLED}):\n                    return bills.VOIDED\n                continue', "                return bills.VOIDED", O + "a_cancel_before_any_ask"),
    # the booked line
    ("the line's account is the biller's", R, '    if line["income_account"] != biller["account"]:\n        return WRONG_ACCOUNT\n', "", L + "each_miss_has_its_own_words"),
    ("no share of a discount", R, 'if minor(line["net_amount"], call["digits"]) != amount or num(sale.get("custom_tender_discount_amount")):', 'if num(sale.get("custom_tender_discount_amount")):', L + "each_miss_has_its_own_words"),
    ("no discount by payment method", R, ' or num(sale.get("custom_tender_discount_amount")):', ":", L + "each_miss_has_its_own_words"),
    ("no tax", R, "    if tax_on(line, taxes):\n        return TAXED\n", "", L + "tax_is_the_lines_own_rate"),
    ("an account the template does not name is taxed", R, 't["account_head"] in own else t.get("rate")', 't["account_head"] in own else 0', L + "tax_is_the_lines_own_rate"),
    ("the amount is the booked line's", R, "if amount != call[\"amount_minor\"] or amount <= 0", "if amount <= 0", L + "each_miss_has_its_own_words"),
    ("the biller's own limits", R, " or limits(amount, paid):\n        return OUTSIDE", ":\n        return OUTSIDE", L + "each_miss_has_its_own_words"),
    ("one currency, one count of its digits", R, ' or paid["digits"] != call["digits"]:\n        return OTHER_MONEY', ":\n        return OTHER_MONEY", L + "each_miss_has_its_own_words"),
    ("a wrong booking stops the biller", S, "            self.stop(biller, call, why, line)\n", "            pass\n", B + "a_wrong_account_or_tax_stops_the_biller_and_a_discount_does_not"),
    ("the pass never takes it as put right", S, 'wrong = "" if afresh else b.get("booked_wrong") or ""', 'wrong = ""', B + "a_wrong_account_or_tax_stops_the_biller_and_a_discount_does_not"),
    # money back
    ("no money back while the biller keeps it", S, "        if mark == bills.MONEY_BACK:\n", "        if True:\n", K + "a_biller_that_keeps_it_waits_for_head_office"),
    ("no money back without a clear answer", S, '            return {**rec, "says": bills.NOT_CLEAR}', "            return self.close(rec, was_paid=False)", K + "no_clear_answer_gives_no_money_back"),
    ("a mark answers its own question", S, 'mark = self.query(rec, bills.REFUND).get("finished_as")', 'mark = next((q["finished_as"] for q in self.door.rows(bills.QUERY, ["finished_as"], [["payment", "=", rec["name"]]], "name asc") if q["finished_as"]), None) or self.query(rec, bills.REFUND).get("finished_as")', P + "a_day_unsettled_asks_head_office_and_its_word_counts_only_while_it_is_unsettled"),
    ("an unsettled payment is asked of the biller before a person's word acts", S, "                if rec:\n                    self.bill.give_back(rec)\n                rec = self.bill.again(name)\n            if rec", "                rec = self.bill.again(name)\n            if rec", "test_service.PassTest.test_the_biller_is_asked_before_head_offices_word_acts"),
    ("a given-back payment comes off the day it went back", S, '**({"paid_day": day or self.today, "back_day": self.today} if was_paid or day else {})', '**({"paid_day": None} if was_paid or day else {})', K + "a_biller_that_gives_back"),
    ("no money back in a pass with no time to ask the biller", S, "if rec[\"state\"] == bills.CANCEL_ASKED and self.bill.time_left() >= 1:", "if rec[\"state\"] == bills.CANCEL_ASKED:", P + "a_pass_with_no_time_left_to_ask_the_biller_gives_no_money_back"),
    ("a cancelled sale's payment closes on head office's word", S, "        self.called_off()\n", "", P + "a_sale_cancelled_in_desk_closes_on_head_offices_word_with_no_press"),
    ("a sale that stands waits for the till", S, 'if rec["sale"] in gone and self.bill.close(', "if self.bill.close(", P + "a_sale_cancelled_in_desk_closes_on_head_offices_word_with_no_press"),
    ("only head office's word that the biller does not have it", S, '["finished_as", "=", bills.MONEY_BACK], ["modified"', '["finished_as", "is", "set"], ["modified"', P + "a_sale_cancelled_in_desk_closes_on_head_offices_word_with_no_press"),
    ("the word on another question closes nothing", S, '[["why", "=", bills.WHY[bills.REFUND]], ["finished_as", "=", bills.MONEY_BACK], ["modified"', '[["finished_as", "=", bills.MONEY_BACK], ["modified"', P + "only_the_word_on_the_refund_and_a_recent_one_closes_it"),
    ("a pass reads the last weeks' answers", S, ', ["modified", ">=", self.day(DAYS_BACK)]], "name asc")}', '], "name asc")}', P + "only_the_word_on_the_refund_and_a_recent_one_closes_it"),
    ("head office reads that the sale is off", S, "                says += bills.OFF_IN_DESK\n", "                pass\n", P + "a_sale_cancelled_in_desk_closes_on_head_offices_word_with_no_press"),
    ("a payment that closes needs no more looking at", S, 'was_paid=True, needs_look=0, what_differs="")', "was_paid=True)", P + "what_the_night_marked_is_cleared_as_the_payment_closes"),
    # the check before payment
    ("a bill needs its lookup", R, "    if not named:\n        return refuse(LOOK_FIRST)\n", "", H + "each_slip_is_stopped_in_words_that_say_what_to_do"),
    ("only the newest lookup of the sale", S, 'order="creation desc", limit=1) if ref and named', 'order="creation asc", limit=1) if ref and named', C + "the_newest_lookup_of_this_sale_and_no_other"),
    ("a refund is let through", S, 'if bills.num(ln.get("qty_milli")) > 0]', "]", C + "a_refund_is_allowed_and_a_bill_beside_goods_coming_back_is_not"),
    ("a till that would book it as income is stopped first", R, '"on this till" if till.get("income_account") else "")', '"")', C + "a_till_whose_profile_names_an_income_account_is_stopped_before_its_first_bill"),
    ("a till that booked one wrongly waits for its day to close", R, "    if day_is_wrong:\n", "    if False:\n", C + "a_till_that_booked_a_bill_wrongly_waits_for_its_day_to_close"),
    ("a method not taken is taken off", R, 'off = [m for m in offered if m in b["methods"]][:20]', "off = []", H + "a_sale_as_agreed_is_allowed_without_the_methods_not_taken"),
    ("a sale with no bill reads the kept list", S, "self.clock() - kept[0] > KEEP_S:", "True:", C + "a_sale_with_no_bill_reads_nothing_once_the_list_is_kept"),
    ("a sale that names a bill reads it fresh", S, "items = self.bill_items(door, site, bool(named)) if lines else {}", "items = self.bill_items(door, site, False) if lines else {}", C + "a_biller_added_a_minute_ago_is_known_on_a_sale_that_names_a_bill"),
    # the page
    ("the page names the item as the basket does", S, '.get("item_name") or b["item"], 60)', '.get("name") or b["item"], 60)', G + "open_look_up_and_use"),
    ("an offer is the service's own", S, "        if not offer or offer.get(\"nonce\") != ctx[\"nonce\"]:", '        offer = offer or json.loads(_unb64((body.get("offer") or "").split(".")[0] or "e30"))\n        if not offer.get("nonce"):', G + "an_offer_that_was_changed_or_is_another_pages_is_not_taken"),
    ("the masked name is never kept", S, '"account": got.account, "owed": got.owed,', '"account": got.account + got.name, "owed": got.owed,', G + "open_look_up_and_use"),
    ("a page that ran out", S, 'or self.now() > ctx["exp"]:', "or False:", G + "what_the_cashier_reads_instead"),
    ("the log names no account", S, "log(lookup=type(got).__name__)", "log(lookup=str(got))", G + "nothing_of_a_person_is_logged"),
    # the biller's side
    ("an answer that breaks the contract is no answer", V, 'if got.get("state") == "paid" and bills.plain(got.get("reference"), 60):', 'if got.get("state") == "paid":', A + "only_a_whole_answer_counts"),
    ("a line the till would not print is left out", V, "[x for x in (bills.plain(m) for m in more) if x]", "more", A + "what_the_till_would_not_print_is_left_out"),
    ("no address inside our hosting", V, "        return ipaddress.ip_address(host).is_global", "        return bool(ipaddress.ip_address(host))", A + "an_address_inside_our_hosting_is_never_called"),
    # the button, the pass, the night
    ("a trial bill is not owed to anybody", S, ', ["trial", "=", 0], *filters]', ", *filters]", P + "a_trial_bill_is_nothing_to_pay_a_biller"),
    # from the reviews
    ("another company's store takes no bill of this biller", R, ' or num(b["stop_taking"]) else "at this store" if other_company(b, ctx.get("company")) else', ' or num(b["stop_taking"]) else', H + "each_slip_is_stopped_in_words_that_say_what_to_do"),
    ("a simulator has no address to reach", R, 'elif connection["kind"] == SERVICE and not reached:', "elif not reached:", Y + "a_trial_biller_gets_ready_and_stays_ready_on_the_hosted_service"),
    ("nor does its page", S, ' or bills.other_company(b, ctx["sale"].get("company")):', ":", G + "another_companys_store"),
    ("only the newest lookup is paid, the check up or down", S, 'why = "" if not newest or newest[0]["name"] == lookup["name"] else bills.NOT_NEWEST', 'why = ""', B + "an_account_looked_up_before_the_newest_is_not_paid"),
    ("a sale the till never got through for is taken up", S, "        self.missed({b[\"item\"]: str(b[\"creation\"]) for b in found.values() if b[\"item\"] in ticked})\n", "", P + "a_sale_the_till_never_got_through_for_is_taken_up"),
    ("nor one of an item not set up yet", S, ' for b in found.values() if b["item"] in ticked})', " for b in found.values()})", P + "a_sale_of_an_item_not_yet_set_up_is_no_bill"),
    ("but not one that went back", S, 'if s["line"] in back or self.bill.by_key(key):', "if self.bill.by_key(key):", P + "a_sale_the_till_never_got_through_for_is_taken_up"),
    ("nor one from before its biller", S, 'if str(s["creation"]) > since[s["item"]] and f"', 'if f"', P + "a_sale_from_before_its_biller_is_no_bill"),
    ("a few that wait long do not stand before the rest", S, "        random.shuffle(waiting)\n", "", P + "a_few_that_wait_long_do_not_hold_up_the_rest"),
    ("a silent biller is not asked for every payment of a pass", S, "if silent.get(rec[\"biller\"], 0) >= SILENT:", "if False:", P + "a_silent_biller_does_not_use_up_the_pass"),
    ("an item no biller names takes no more bills", S, "            self.let_go(item)\n", "            pass\n", P + "an_item_no_biller_names_is_an_ordinary_item_again"),
    ("an item sold as something else is left alone", S, "                    body = {}  ", "                    pass  ", U + "an_item_sold_as_something_else_is_left_as_it_is"),
    ("a late payment given back stays given back", S, ', ["back_day", "is", "not set"]):', "):", P + "a_late_payment_given_back_after_all_stays_given_back"),
    ("the night leaves a mark made just before it", S, 'str(r["modified"]) >= old:', "False:", N + "a_mark_made_just_before_the_night_stays"),
    ("a second press leaves one lookup", S, '            door.delete(bills.PAYMENT, made["name"])\n', "", G + "a_second_press_whose_first_had_reached_the_till"),
    ("the item's other defaults are kept", S, '                own = [dict(d) for d in item.get("item_defaults") or []]', "                own = []", U + "the_item_a_person_cannot_set_up_is_set_up"),
    ("a wrong account touches no item", S, 'if account and account["root_type"] == "Liability" and not', "if account and not", U + "a_wrong_account_touches_no_item"),
    ("a till may still be asking", S, "[\"modified\", \"<\", self.ago(STILL_S)]", "[\"modified\", \"<\", self.ago(-9)]", P + "a_payment_a_till_may_still_ask_for_is_left_to_it"),
    ("a cancelled sale's bill is not paid", S, 'if rec["state"] == bills.POSTING and not gone:', 'if rec["state"] == bills.POSTING:', P + "a_cancelled_sales_bill_is_never_paid_by_the_pass"),
    ("a silent biller does not use up the pass", S, 'if silent.get(rec["biller"], 0) >= SILENT:', "if False:", P + "a_silent_biller_does_not_use_up_the_pass"),
    ("a refund the store owes is told", S, 'save(self.door, bills.PAYMENT, got, {"needs_look": 1, "what_differs": bills.OWED_BACK})\n            elif', "pass\n            elif", P + "a_refusal_the_pass_met_is_a_refund_the_store_owes"),
    ("an unused lookup goes after a day, no sooner", S, '["creation", "<", self.ago(DAY_S)], limit=500)', '["creation", "<", self.ago(0)], limit=500)', P + "an_unused_lookup_goes_after_a_day_and_a_paid_one_stays"),
    ("what was given back comes off what is paid", R, 'round(d["amount_paid"] - d["amount_back"]', 'round(d["amount_paid"]', "test_rules.DayTest.test_a_day_is_what_to_pay_the_biller"),
    ("a refunded line whose payment stands is told", S, "bills.RETURNED if returned and r[\"state\"] == bills.PAID else", '"" if returned else', N + "each_kind_of_difference_once_and_put_right_clears_it"),
    # the door
    ("an unsigned call is refused", S, "        if not self.signed(headers, raw, self.signers(record, key)):", "        if False:", X + "only_its_own_secret_and_a_fresh_stamp"),
    ("an old call is refused", S, "abs(self.now() - int(stamp)) > SKEW_S", "False", X + "only_its_own_secret_and_a_fresh_stamp"),
    ("a test call runs nothing", S, "        if testcall.is_test(headers): ", "        if False: ", "test_service.TestCall.test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler"),
    ("a refused key is named", S, "KeyRefused if r.status in (401, 403)", "KeyRefused if False", "test_service.TestCall.test_a_key_the_site_refuses_is_said"),
    ("no clear answer is a 503", S, '            return 503, {"error": "ask again"}', '            return 200, bills.refuse("no answer")', X + "no_clear_answer_is_a_503"),
    ("a site that is down holds up no other", S, "AT_ONCE = 16  ", "AT_ONCE = 1  ", Y + "sites_that_do_not_answer_hold_up_no_other"),
    ("a pass stops asking before its own time is up", S, "                door.until = until\n", "                door.until = None\n", Y + "sites_that_do_not_answer_hold_up_no_other"),
    ("one retailer's trouble stops no other", S, "            except Exception as e:      # noqa: BLE001 — one retailer's trouble", "            except ZeroDivisionError as e:      # one retailer's trouble", Y + "one_retailers_trouble_stops_no_other"),
    # the manifest
    ("finance reads no account number", MF, """     "role": "PP BIL Reader",
     "read": 1,
     "report": 1
    },
    {
     "role": "PP BIL Integration",
     "read": 1,
     "write": 1,
     "create": 1,
     "delete": 1
    }""", """     "role": "PP BIL Reader",
     "read": 1,
     "report": 1
    },
    {
     "role": "PP BIL Reader",
     "permlevel": 1,
     "read": 1
    },
    {
     "role": "PP BIL Integration",
     "read": 1,
     "write": 1,
     "create": 1,
     "delete": 1
    }""", M + "nobody_writes_a_payment_and_finance_reads_no_account_number"),
    ("a mark that is Kept says so", R, 'KEEPS = "Money can go back", "Biller keeps it"', 'KEEPS = "Money can go back", "Kept"', M + "the_workflow_leaves_its_mark_and_every_step_back_clears_it"),
    ("no button is named that the next release renames", R, "Head office has been told. Try the cancel again later.", "Head office has been told. Press Cancel code again later.", "test_rules.CallTest.test_every_sentence_fits_the_till"),
    ("nor in the words head office reads", MF, "to try the cancel again, unless the sale was cancelled in Desk.{% endif %}", "to press Cancel code again.{% endif %}", M + "no_code_name_is_read_by_a_person"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s96-canary-")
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

#!/usr/bin/env python3
"""S92's canaries: each test that guards who gets a card, a link's signature, its end and its one member, what is on a card,
the undone save, the kept scan row, the sweep, the consent, the proof of the card e-mail, the words of the button and what
never reaches a log, must go RED when that check is removed. For each mutation this copies the sample (and the kit folders it
uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change
(the anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught
it) or GREEN (a dead test). The runner is S79's: a defect here is a defect there.

    python3 samples/s92_loyalty_wallet_card/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R, W, G, MF = "service/app.py", "wlc.py", "wallets.py", "signing.py", "manifest.json"
P, SW, B, PG, PR, MR = (f"test_service.{t}." for t in ("PassTest", "SweepTest", "PressTest", "PageTest", "PrivacyTest", "ManyRetailersTest"))
N, SI, C, D, WD = (f"test_rules.{t}." for t in ("NumberTest", "SignatureTest", "CardTest", "DetailsTest", "WordsTest"))
M = "test_manifest.ManifestTest."

CANARIES = [
    ("a link's signature is checked", R, '    if not any(hmac.compare_digest(sign(s, site, number, until).encode(), sig) for s in secrets_):\n        return None\n',
     '',
     PG + "test_a_guessed_changed_run_out_or_replaced_link_gets_one_answer_and_nothing"),
    ('a link runs out', R, '    return number if now <= until else None',
     '    return number',
     PG + "test_a_guessed_changed_run_out_or_replaced_link_gets_one_answer_and_nothing"),
    ('the end is part of the signature', R, 'f"wlc1|{site}|{number}|{until}"',
     'f"wlc1|{site}|{number}"',
     PG + "test_a_guessed_changed_run_out_or_replaced_link_gets_one_answer_and_nothing"),
    ('the site is part of the signature', R, 'f"wlc1|{site}|{number}|{until}"',
     'f"wlc1|{number}|{until}"',
     N + "test_a_link_is_the_retailers_own_for_30_days"),
    ('a link lasts 30 days', R, 'LENGTH, LINK_DAYS = 18, 30',
     'LENGTH, LINK_DAYS = 18, 3',
     PG + "test_a_guessed_changed_run_out_or_replaced_link_gets_one_answer_and_nothing"),
    ('only an enabled member holds a card', S, 'MEMBERS = [[wlc.MEMBER, "=", 1], ["disabled", "=", 0]]',
     'MEMBERS = [[wlc.MEMBER, "=", 1]]',
     PG + "test_a_disabled_customer_one_who_left_and_two_with_one_number_get_nothing"),
    ('only a member holds a card', S, 'MEMBERS = [[wlc.MEMBER, "=", 1], ["disabled", "=", 0]]',
     'MEMBERS = [["disabled", "=", 0]]',
     PG + "test_a_disabled_customer_one_who_left_and_two_with_one_number_get_nothing"),
    ('two customers with one number get nothing', S, '        if holders != 1:',
     '        if not holders:',
     PG + "test_a_disabled_customer_one_who_left_and_two_with_one_number_get_nothing"),
    ('nothing is read for a bad link', S, '        if not number:                  #',
     '        if False:                  #',
     PG + "test_a_guessed_changed_run_out_or_replaced_link_gets_one_answer_and_nothing"),
    ('a site that is away is not a dead link', S, '        except TenantError:\n            return 503, AWAY, None',
     '        except TenantError:\n            return 404, UNKNOWN, None',
     PG + "test_a_site_that_does_not_answer_says_later_never_that_the_link_is_dead"),
    ('the card file goes out in base64', S, '"isBase64Encoded": binary',
     '"isBase64Encoded": False',
     PG + "test_the_card_file_comes_as_the_answer_to_the_form"),
    ('a wallet with no details is not offered', S, 'if setup.google else (404, UNKNOWN)',
     'if True else (404, UNKNOWN)',
     PG + "test_only_the_wallets_the_retailer_set_up_are_offered"),
    ('an address it does not have is logged as other', S, 'route if route in ROUTES else "other"',
     'route',
     PG + "test_the_page_keeps_the_link_out_of_every_address"),
    ('the form may post to this service', S, "form-action 'self'",
     "form-action 'none'",
     PG + "test_the_page_keeps_the_link_out_of_every_address"),
    ('a press is signed', S, 'if not secrets or all(',
     'if False and all(',
     B + "test_a_press_nobody_signed_or_with_two_customers_is_refused"),
    ('one customer a press', R, 'len(records) != 1',
     'len(records) < 1',
     B + "test_a_press_nobody_signed_or_with_two_customers_is_refused"),
    ('a press keeps the scan row', S, '        if not setup.fix:                       # a card sent now',
     '        if False:                       # a card sent now',
     B + "test_a_press_replaces_the_card_and_the_earlier_one_stops_at_once"),
    ('Google hears that the earlier card stopped', S, '.stop(before) != "stopped":',
     '.google is None:',
     B + "test_a_press_replaces_the_card_and_the_earlier_one_stops_at_once"),
    ('Google not answering is said', S, '                return wlc.message(said + GOOGLE_STILL, "warning")',
     '                pass',
     B + "test_google_not_answering_is_said_and_the_card_is_replaced_all_the_same"),
    ('a member with no address is told so', S, '        if not mailed:\n            return wlc.message(NO_ADDRESS, "warning")\n',
     '',
     B + "test_each_refusal_says_what_to_do"),
    ('a refused press says whether the earlier card works', S, 'STOPPED if name in written else',
     'STOPPED if True else',
     B + "test_a_press_the_record_refuses_says_truly_whether_the_earlier_card_works"),
    ('a customer changed meanwhile is read again', S, '        if failed.get(name) in BUSY:',
     '        if False:',
     B + "test_a_customer_saved_by_somebody_else_meanwhile_is_read_again_once"),
    ('every save names modified', S, '[{"doctype": "Customer", "docname": m["name"], "modified": m["modified"], wlc.NUMBER: drawn',
     '[{"doctype": "Customer", "docname": m["name"], wlc.NUMBER: drawn',
     P + "test_a_member_changed_since_the_read_waits_and_a_managers_new_card_stays"),
    ("the control's save names modified", S, '"docname": wlc.CONTROL, "modified": control.get("modified"),',
     '"docname": wlc.CONTROL,',
     P + "test_an_administrators_change_to_the_control_made_meanwhile_is_kept"),
    ('the scan row is put back', S, '        if wlc.scan_row(control)[0]:\n            return control',
     '        if True:\n            return control',
     P + "test_an_update_took_the_scan_row_and_the_next_pass_puts_it_back"),
    ('the scan row is added once', S, '        if wlc.scan_row(control)[0]:\n            return control\n',
     '',
     P + "test_an_update_took_the_scan_row_and_the_next_pass_puts_it_back"),
    ('a row switched off is left off and said', R, '    if there and not live:',
     '    if False:',
     P + "test_what_stops_a_card_from_working_is_said_and_nothing_is_sent"),
    ('scanning off is said', R, '    if not on(retail.get("allow_customer_scanning")):',
     '    if False:',
     P + "test_what_stops_a_card_from_working_is_said_and_nothing_is_sent"),
    ('a scale label like a card is said', R, '        if s and (START.startswith(s) or s.startswith(START)):',
     '        if False:',
     P + "test_what_stops_a_card_from_working_is_said_and_nothing_is_sent"),
    ("the mail's condition is the guide's", R, '        if said != condition() or',
     '        if',
     P + "test_what_stops_a_card_from_working_is_said_and_nothing_is_sent"),
    ('the mail goes to the Email field', R, ' or EMAIL not in n["to"]:',
     ':',
     P + "test_what_stops_a_card_from_working_is_said_and_nothing_is_sent"),
    ('a logo nobody can open is said', S, '            return LOGO_AWAY if',
     '            return "" if',
     P + "test_what_stops_a_card_from_working_is_said_and_nothing_is_sent"),
    ('nothing is sent before the tick', S, '        if not fix and wlc.on(settings.get("send_cards")):',
     '        if not fix:',
     P + "test_nobody_is_sent_a_card_before_the_tick_nor_before_a_first_link_was_opened"),
    ('nothing is sent before a first link is opened', S, '            if not opened:\n',
     '            if False:\n',
     P + "test_nobody_is_sent_a_card_before_the_tick_nor_before_a_first_link_was_opened"),
    ('a changed mail is proved again', S, '            if mark.another_mail(notes, self.now()):\n                change["first_opened"] = opened = None',
     '            if False:\n                change["first_opened"] = opened = None',
     P + "test_a_changed_card_mail_is_proved_again_before_anybody_else_is_sent_one"),
    ('a card from before the change proves nothing', R, '        return made >= int(self.since or 0)',
     '        return True',
     P + "test_a_changed_card_mail_is_proved_again_before_anybody_else_is_sent_one"),
    ('a site where nobody has begun is left alone', S, '        if not wlc.started(settings):',
     '        if False:',
     P + "test_a_site_where_nobody_has_begun_is_left_alone"),
    ('a member with no address is not sent a card', S, '        waiting = [*MEMBERS, [wlc.EMAIL, "is", "set"], [wlc.NUMBER, "is", "not set"]]',
     '        waiting = [*MEMBERS, [wlc.NUMBER, "is", "not set"]]',
     P + "test_each_member_with_an_address_gets_one_card_and_one_mail"),
    ('a member with a card is not sent another', S, '        waiting = [*MEMBERS, [wlc.EMAIL, "is", "set"], [wlc.NUMBER, "is", "not set"]]',
     '        waiting = [*MEMBERS, [wlc.EMAIL, "is", "set"]]',
     P + "test_each_member_with_an_address_gets_one_card_and_one_mail"),
    ('a member just changed waits a pass', S, '        until_then = [["modified", "<=", quiet]] if quiet else []',
     '        until_then = []',
     P + "test_a_member_somebody_is_still_working_on_waits_one_pass"),
    ('the newest members come before the round', S, '            if mark.down or mark.done:',
     '            if False:',
     P + "test_a_new_member_is_served_while_a_long_list_waits"),
    ('refused records are not tried again the same day', S, ' and not mark.tried(m)]',
     ']',
     P + "test_records_that_cannot_be_saved_hold_nobody_up_and_one_is_named"),
    ('the round goes on past members without consent', S, '                mark.down = str(members[-1]["modified"])    #',
     '                break    #',
     P + "test_members_without_consent_hold_nobody_up"),
    ('a record saved since is tried again', R, '        return self.names.get(member["name"]) == str(member.get("modified"))',
     '        return member["name"] in self.names',
     P + "test_a_record_put_right_is_tried_again_at_once"),
    ('a save that broke late is undone', S, '            if left:\n                self.blank(door, left)',
     '            if left:\n                pass',
     P + "test_a_save_that_broke_after_the_write_is_undone_and_only_its_own_number"),
    ('a broken notification stops the pass', S, '                if broke >= FAULTS:',
     '                if False:',
     P + "test_a_broken_card_mail_leaves_nobody_with_a_number_and_is_said"),
    ('one member and a broken mail blames the mail', S, '        if held and not out["sent"]:',
     '        if False:',
     P + "test_one_new_member_and_a_broken_card_mail_says_the_mail_not_the_member"),
    ('a right taken away is said', S, '                if len(failed) == len(batch) and set(failed.values()) == {"PermissionError"}:',
     '                if False:',
     P + "test_a_right_taken_away_is_said"),
    ('a pass stops at its time', S, '                if self.clock() >= until or out["sent"] >= MOST_SAVED:',
     '                if out["sent"] >= MOST_SAVED:',
     P + "test_a_pass_stops_at_its_time_and_the_next_one_goes_on_with_nobody_mailed_twice"),
    ('consent is asked', S, '                members = [m for m in members if m["name"] in yes]',
     '                pass',
     P + "test_consent_is_asked_only_where_a_purpose_is_named"),
    ('the newest consent decides', S, '["customer", "in", part]], "modified desc")]',
     '["customer", "in", part]])]',
     P + "test_consent_is_asked_only_where_a_purpose_is_named"),
    ("the consent is the e-mail's", S, '["channel", "=", "Email"], ',
     '',
     P + "test_consent_is_asked_only_where_a_purpose_is_named"),
    ('an unread consent is no yes', S, '            if e.code in (403, 404):            # the app',
     '            if False:            # the app',
     P + "test_consent_is_asked_only_where_a_purpose_is_named"),
    ('a certificate that ran out stops the sending', R, '        elif run_out:\n',
     '        elif False:\n',
     P + "test_an_apple_certificate_is_warned_about_a_month_before_and_stops_the_sending_when_it_ran_out"),
    ('a certificate is warned about', R, 'WARN_DAYS = 30 ',
     'WARN_DAYS = 0 ',
     P + "test_an_apple_certificate_is_warned_about_a_month_before_and_stops_the_sending_when_it_ran_out"),
    ('the sweep finds a disabled customer', S, '([["disabled", "=", 1], has], [',
     '([',
     SW + "test_an_erased_customer_and_one_who_left_lose_the_card_google_first"),
    ('the sweep finds one who left', S, ', [["disabled", "=", 0], [wlc.MEMBER, "=", 0], has])',
     ',)',
     SW + "test_an_erased_customer_and_one_who_left_lose_the_card_google_first"),
    ('the sweep waits for Google', S, ' or wallet.stop(c[wlc.NUMBER]) != "silent"]',
     ' or wallet.stop(c[wlc.NUMBER])]',
     SW + "test_an_erased_customer_and_one_who_left_lose_the_card_google_first"),
    ("the sweep waits for Google's details", S, '        if not setup.google and any(',
     '        if False and any(',
     SW + "test_nothing_is_taken_back_while_googles_own_details_need_a_fix"),
    ("only the kind of a refusal is kept", S, 'IN_MAIL if ", in evaluate_alert" in trace else found[-1] if found else "refused"',
     'trace',
     B + "test_only_the_kind_of_a_refusal_is_kept"),
    ('no address is asked for', S, '["name", "modified"], waiting + flt',
     '["name", "modified", wlc.EMAIL], waiting + flt',
     PR + "test_every_read_of_a_customer_names_its_fields_and_every_save_holds_the_two_and_modified"),
    ('Google hears no customer', W, '_json({"state": "INACTIVE"})',
     '_json({"state": "INACTIVE", "accountName": "Ann Adams"})',
     PR + "test_google_hears_the_number_alone"),
    ('the Google card holds no more', W, '"state": "ACTIVE", "accountId": number,',
     '"state": "ACTIVE", "accountId": number, "accountName": "x",',
     C + "test_the_google_card_holds_these_keys_and_nothing_else"),
    ('a changed logo is a new design', W, 'f"{setup.name}|{logo}"',
     'f"{logo}"',
     C + "test_the_google_card_holds_these_keys_and_nothing_else"),
    ('a round longer than a day goes on', R, '        d = d if d.get("day") == day or not d.get("done") else {}',
     '        d = d if d.get("day") == day else {}',
     P + "test_a_long_list_with_few_consents_is_read_to_its_end_over_days"),
    ('a press remembers the mail it proves', S, '        if mark.mail != seen: ',
     '        if another: ',
     P + "test_a_card_mail_changed_between_the_first_card_and_the_first_pass_is_proved_too"),
    ('the mail is read again before each save', S, '                if not mark.stands(self.card_mail(door)):',
     '                if False:',
     P + "test_a_card_mail_switched_off_while_a_pass_sends_leaves_nobody_without_one"),
    ('the newest refused are remembered', R, '            del kept[min(kept, key=kept.get)]',
     '            del kept[max(kept, key=kept.get)]',
     WD + "test_a_days_round_is_kept_and_a_new_day_starts_again"),
    ('a key never follows a redirect', S, '    def redirect_request(self, *a, **k):        # a key never travels to another host\n        return None',
     '    pass',
     "test_service.RedirectTest.test_a_site_that_points_elsewhere_never_sends_the_key_there"),
    ("Google is asked whether it takes the account", W, '        return self._ask("GET", unused, None) in (401, 403)',
     '        return False',
     SW + "test_google_turning_the_account_away_is_said_and_stops_no_apple_card"),
    ("each retailer's own signature", S, '        site = shops.site_of(site)\n        record = (store or self.store).get(site) if site else None',
     '        site = shops.site_of(site)\n        record = (store or self.store).get(self.store.sites()[0]) if site else None',
     MR + "test_one_retailers_link_and_press_never_reach_anothers_and_each_card_is_signed_by_its_own"),
    ('the secret before still opens a link', S, 'wlc.number_of(site, t, secrets, self.now())',
     'wlc.number_of(site, t, secrets[:1], self.now())',
     MR + "test_a_link_signed_before_the_app_was_connected_again_still_opens"),
    ("one retailer's failure is its own", S, '            except TenantError as e:\n                out[site] = {"error": str(e)}\n            except Exception',
     '            except KeyError',
     MR + "test_one_retailers_failure_is_its_own"),
    ('the signing time is in the signature', G, '_seq(_oid(TIME_OID), _set(_tlv(0x17, stamp))),',
     '',
     SI + "test_openssl_reads_the_card_files_signature_and_a_changed_file_fails"),
    ("Apple's own certificate goes with the card", G, '*sorted(c.der for c in chain)',
     'chain[0].der',
     SI + "test_openssl_reads_the_card_files_signature_and_a_changed_file_fails"),
    ('a wrong signature never goes out', G, '    if pow(s, key.e, key.n) != m: ',
     '    if False: ',
     SI + "test_a_signature_is_never_the_same_work_twice_and_always_the_same_bytes"),
    ("a key that is another's is named", R, '    if own is None:\n',
     '    if False:\n',
     D + "test_each_mistake_in_the_wallet_details_is_named"),
    ("Apple's own certificate is asked for", R, '    if above is None:\n',
     '    if False:\n',
     D + "test_each_mistake_in_the_wallet_details_is_named"),
    ('the number is indexed', MF, '"search_index": 1',
     '"search_index": 0',
     M + "test_the_two_fields_on_the_customer"),
    ('Duplicate copies no number', MF, '   "read_only": 1,\n   "no_copy": 1,\n   "search_index": 1',
     '   "read_only": 1,\n   "search_index": 1',
     M + "test_the_two_fields_on_the_customer"),
    ('a new sentence is mailed by a save', MF, '"event": "Save"',
     '"event": "Value Change"',
     M + "test_a_new_sentence_is_mailed_by_a_save_and_never_by_a_value_change"),
    ('the Apple card holds no more', W, '"storeCard": {},',
     '"storeCard": {}, "userInfo": {"code": number},',
     C + "test_the_apple_card_holds_these_keys_and_nothing_else"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s92-canary-")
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

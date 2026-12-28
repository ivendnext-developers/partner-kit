#!/usr/bin/env python3
"""S97's canaries: each rule that keeps a stamp or a reward right has a test that must go RED when the rule is taken out. For each mutation this copies the sample
(and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated copy (it must pass, else BROKEN), applies ONE change (the
anchor must match exactly once, and a Python mutant must compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test).
The runner is S95's: a defect here is a defect there.

    python3 samples/s97_stamp_cards/tests/canaries.py      # exit 0 only when every canary is RED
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
C, S, H, MF = "stc.py", "service/app.py", "service/retailer.py", "manifest.json"
P, G, W, U = (f"test_card.{x}Test." for x in ("Spent", "Goods", "Reward", "Group"))
A, R, X, T, D, O = (f"test_check.{x}Test." for x in ("Allow", "Refuse", "ChangeAndExchange", "TwoTills", "Down", "Door"))
K, E, B, Q = (f"test_till.{x}Test." for x in ("Key", "Earn", "CardInDesk", "Page"))
M, L = "test_manifest.ManifestTest.", "test_door.DoorTest."
Y, Z = "test_look.BeforeStartTest.", "test_look.HowItGoesTest."

CANARIES = [
    # the test call (X-iVendNext-Test: 1)
    ("a test call runs nothing", S, "if testcall.is_test(headers):", "if False:", "test_testcall.TestCall.test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler"),
    ("a refused key is named", H, "KeyRefused if code in (401, 403)", "KeyRefused if False", "test_testcall.TestCall.test_a_key_the_site_refuses_is_said"),
    # what a sale gives
    ("rounded down", C, "rounding=ROUND_FLOOR", "rounding=ROUND_HALF_UP", P + "test_the_customers_own_example"),
    ("what was paid, as the store rounds it", C, 'num(doc.get("base_rounded_total")) or ', "", P + "test_a_store_that_rounds_cash_counts_what_was_paid"),
    ("the most a sale gives", C, "min(n, c.most) if c.most > 0 else n", "n", P + "test_the_most_a_sale_gives"),
    ("the last day to collect", C, "takes_part and day <= c.until and", "takes_part and", P + "test_its_days_its_tills_and_its_named_customers"),
    ("the campaign's tills", C, 'c.serves(s.get("pos_profile")) and ', "", P + "test_its_days_its_tills_and_its_named_customers"),
    ("another company's sale", H, '[["company", "=", c.company]]), ["docstatus"', '[]), ["docstatus"', P + "test_with_no_till_listed_another_companys_sale_is_not_in_it"),
    ("another customer's sale", H, 'return [["customer", "=", customer], *([]', 'return [*([]', P + "test_with_no_till_listed_another_companys_sale_is_not_in_it"),
    ("returns come off first", C, " + sum((figure(c, r, lines, groups) for r in returns), Decimal(0))", "", P + "test_a_return_takes_back_what_the_kept_goods_no_longer_earn"),
    ("a sale returned whole", C, "and not came_back(s, returns, lines):", "and True:", P + "test_a_sale_returned_whole_gives_nothing_whatever_a_fee_kept"),
    ("a payment on an account sells nothing", C, '"Quotation", "AR-SO", ', '"Quotation", ', P + "test_what_sells_nothing_new_gives_nothing"),
    # goods
    ("a group with the groups under it", C, "a <= g[\"lft\"] and g[\"rgt\"] <= b", "a == g[\"lft\"]", G + "test_only_the_goods_listed_with_the_groups_under_them"),
    ("goods left out", C, ' == c.only)]', ')]', G + "test_goods_left_out_and_one_item_by_name"),
    ("a row with an item is that item alone", C, ' and not r.get("item")}    #', '}    #', G + "test_goods_left_out_and_one_item_by_name"),
    ("a discount on the whole bill comes off each line", C, " * after_bill_discount(doc)", "", G + "test_a_discount_on_the_whole_bill_comes_off_each_line"),
    ("a share worked to the cent", C, "return _cents(sum(", "return (lambda a, _d, _b: a)(sum(", G + "test_a_share_of_a_discount_is_worked_to_the_cent_as_the_receipt_shows_it"),
    ("a discount on the net total", C, '"base_net_total" if doc.get("apply_discount_on") == "Net Total" else "base_grand_total"', '"base_grand_total"', G + "test_a_discount_on_the_net_total_with_tax_on_top"),
    ("an even exchange divides by nothing", C, "return left / (left + off) if left + off else Decimal(0)", "return left / (left + off)", G + "test_a_bill_given_away_whole"),
    ("a free unit never counts", C, 'if num(x.get("base_amount"))\n            and ', "if ", G + "test_units_and_a_free_one"),
    # rewards, and an order once
    ("a reward once a sale", C, 'took.append((step.need, step.code))', 'took.extend([(step.need, step.code)] * len(rows))', W + "test_a_reward_that_took_money_off_three_lines_is_one_reward"),
    ("a hand-over is not a sale", C, 'NOT_A_SALE = ("Delivery", ', "NOT_A_SALE = (", W + "test_a_reward_on_an_order_is_taken_once_however_it_is_changed_and_handed_over"),
    ("a changed order once", C, "            kept.pop(n, None)\n", "            pass\n", W + "test_a_reward_on_an_order_is_taken_once_however_it_is_changed_and_handed_over"),
    ("an order placed before the campaign", C, "None if trail[-1] in outside else ", "", W + "test_an_order_first_placed_before_the_campaign_is_not_in_it"),
    ("a quote is not an earlier order", H, ', ["transaction_mode", "=", "Order"]]', "]", W + "test_an_order_first_placed_before_the_campaign_is_not_in_it"),
    ("the reward's own goods come back", C, "return bool(of) and all(", "return False and all(", W + "test_the_rewards_own_goods_come_back"),
    ("and only they", C, 'if x.get("idx") in rows}', "}", W + "test_the_cream_in_two_part_returns"),
    ("every unit of them", C, "q - Decimal(\"0.0005\") for k, q in of.items()", "Decimal(1) for k, q in of.items()", W + "test_the_cream_in_two_part_returns"),
    ("a renamed coupon", C, "or (on.get(step.first) if step.first else None)", "", W + "test_a_coupon_renamed_in_the_season_keeps_the_rewards_already_taken"),
    ("a coupon swapped on the draft", C, "if s.first == s.coupon or s.first in code:", "if s.first == s.coupon:", W + "test_a_coupon_swapped_for_another_on_a_draft_is_not_the_steps"),
    ("who takes part", C, "        if takes_part and day", "        if day", U + "test_who_takes_part_is_the_customers_own_group_today"),
    # the check
    ("no coupon, nothing read", S, 'if not ctx["coupon_codes"] or ctx["stage"] == "return":', 'if ctx["stage"] == "return":', A + "test_a_sale_with_no_coupon_and_a_refund_read_nothing"),
    ("the stamps of both rewards", S, "need = sum(s.need for s in c.steps if s.coupon in asked)", "need = max(s.need for s in c.steps if s.coupon in asked)", R + "test_two_rewards_need_the_stamps_of_both"),
    ("a store's walk-in customer", S, ", lambda: door.is_store_walk_in(customer, left)))", "))", R + "test_nobody_named_on_the_sale"),
    ("a till's walk-in customer", S, "lambda: door.is_till_walk_in(customer, left), ", "", R + "test_nobody_named_on_the_sale"),
    ("the last day in every time zone", C, "start - day <= today <= last + day", "start <= today <= last", R + "test_the_last_day_holds_in_every_time_zone"),
    ("and no longer", C, "start - day <= today <= last + day", "True", R + "test_a_campaign_that_is_not_giving"),
    ("two campaigns and one coupon", C, 'return (TWO_RUNNING, here[0]) if len(here) > 1 else', 'return', R + "test_two_campaigns_and_one_coupon"),
    ("each company's own campaign", C, "if self.tills else self.company == company", "if self.tills else True", R + "test_two_companies_on_one_site"),
    ("the tills listed say whose campaign it is", C, "return till in self.tills if self.tills else", "return", R + "test_the_tills_listed_say_whose_campaign_it_is"),
    ("a reward counts at the campaign's own tills", C, ' and c.serves(s.get("pos_profile")):\n            on =', ':\n            on =', R + "test_a_campaign_for_each_store_and_one_coupon"),
    ("Start reaches the next customer", S, "rows = self.campaigns(site, door, left, FRESH_S)", "pass", R + "test_start_reaches_the_next_customer"),
    ("and so does Pause", C, 'if known[r["name"]].giving and not known[r["name"]].wrong}', '}', R + "test_start_reaches_the_next_customer"),
    ("the till takes part", C, "if known[n].runs_at(till, company)]", "]", A + "test_the_site_says_the_customers_group_and_the_till"),
    ("the customer takes part", S, "            if not takes_part:\n                return stc.refuse", "            if False:\n                return stc.refuse", A + "test_the_site_says_the_customers_group_and_the_till"),
    ("what to do next is never cut", C, "k = max(names, key=lambda x: len(names[x]))", "return plain(out, n)", R + "test_every_refusal_fits_with_the_longest_names"),
    ("a changed order's own reward", S, "            mine = [x for x in mine if x not in took]\n", "", X + "test_an_order_changed_keeps_its_reward"),
    ("and no other", S, "mine = [x for x in mine if x not in took]", "mine = []", X + "test_and_it_is_not_judged_again"),
    ("an exchange's goods are coming back", S, "        docs = docs + back\n", "", X + "test_a_faulty_reward_swapped_for_the_same_one"),
    ("which line is coming back", C, 'x["of_line"] = same[0]["line"]', "pass", X + "test_a_faulty_reward_swapped_for_the_same_one"),
    ("goods handed over later come back against their order", C, 'of.get("custom_deliver_against") or exchange["invoice"]', 'exchange["invoice"]', X + "test_and_one_handed_over_later"),
    ("a reward held for one till", S, "if held - stc.held_elsewhere(notes, sale, place, booked, self.now()) < need:", "if held < need:", T + "test_one_reward_once"),
    ("two at the same moment", S, '{"in_use": note, "modified": card["modified"]}', '{"in_use": note}', T + "test_two_at_the_same_moment"),
    ("what a reward is, before the last day", C, "if full and reached and last and today <= c.until and", "if False and", K + "test_what_a_reward_is_comes_before_the_last_day"),
    ("the last day in its last two weeks", C, " and (c.swap - today).days > 14:", ":", K + "test_in_the_last_two_weeks_the_last_day_stays"),
    ("the last day once collecting is over", C, "if full and reached and last and today <= c.until and", "if full and reached and last and", K + "test_in_the_last_two_weeks_the_last_day_stays"),
    ("a coupon of another store", C, "if w not in stores.get(n, ())", "if False", Y + "test_a_coupon_of_another_store"),
    ("a store by its record, not its name", C, "for w in at if w not in", "for w in at if at[w] not in", Y + "test_a_coupon_of_another_store"),
    ("a coupon switched off has no store to put right", C, "not_at(c, [r for r in terms if r.get(\"active\")], tills", "not_at(c, terms, tills", Y + "test_a_coupon_no_till_takes_any_more_has_no_store_to_put_right"),
    ("a campaign that is over has none", C, "said += [] if over else not_at", "said += not_at", Y + "test_a_coupon_no_till_takes_any_more_has_no_store_to_put_right"),
    ("a closed till's store", C, 'if t.get("warehouse") and not t.get("disabled")}', 'if t.get("warehouse")}', Y + "test_coupons_of_other_stores_are_said_once"),
    ("a coupon that ends early", C, "and ends < c.swap]", "and ends <= c.swap]", Y + "test_a_coupon_that_ends_before_the_last_day_for_rewards"),
    ("a coupon whose dates are switched off", C, 'if r.get("has_valid_date") and c.swap', "if c.swap", Y + "test_a_coupon_that_ends_before_the_last_day_for_rewards"),
    ("no letterhead on the sheet", MF, '<h2 style=\\"margin: 0 0 2px;\\">{{ doc.title }}', '{{ letter_head }}<h2 style=\\"margin: 0 0 2px;\\">{{ doc.title }}', M + "test_no_code_name_is_read_by_a_person"),
    ("the first look at two tills", S, '                if made.get("in_use") == note:\n', "                if True:\n", T + "test_the_first_look_of_all_at_two_tills"),
    ("the same counter begins again", C, ' not in {sale_id(sale), *booked} and r.get("place") != place)', " not in {sale_id(sale), *booked})", T + "test_the_same_counter_begins_again_and_another_waits_two_minutes"),
    ("two minutes and no more", C, "sum(r[\"stamps\"] for r in rows if 0 <= now - r[\"at\"] < HOLD_S and", "sum(r[\"stamps\"] for r in rows if", T + "test_the_same_counter_begins_again_and_another_waits_two_minutes"),
    ("a reward paid for is counted once", C,  "{sale_id(sale), *booked}", "{sale_id(sale)}", T + "test_a_reward_paid_for_is_counted_once_not_twice"),
    ("the apps user refused is nobody's coupon's fault", S, "return 503, {\"error\": \"the site cannot be read\"}", 'return 200, {"verdict": "refuse", "reason": "x"}', D + "test_a_site_that_cannot_be_read_and_one_that_refuses_the_apps_user"),
    ("one deadline for the whole answer", S, "return s if point == LOOK else min(READ_S, s)", "return READ_S", D + "test_the_whole_answer_is_inside_the_tills_time"),
    ("the signature", S, "if not secrets or all(", "if False and all(", O + "test_a_call_that_is_not_the_retailers"),
    ("a card never received whole", H, 'CARD = ["name", "card_number"', 'CARD = ["name", "mobile_no", "card_number"', O + "test_a_card_is_never_received_with_its_contact_fields"),
    # the connections to the site
    ("a connection is kept", H, "        else:\n            self._idle.append(line)\n        try:\n            got", "        else:\n            line.close()\n        try:\n            got", L + "test_reads_and_saves_of_one_call_share_a_connection"),
    ("one the site ends is not", H, "if r.will_close:", "if False:", L + "test_a_connection_the_site_ends_is_not_kept"),
    ("one it closed is opened again", H, "if not kept or isinstance", "if True or isinstance", L + "test_a_connection_the_site_closed_is_opened_again_once"),
    ("once", H, "line, kept = self._new(left), None", "line = self._new(left)", L + "test_a_connection_the_site_closed_is_opened_again_once"),
    ("a slow site is not asked again", H, "isinstance(e, TimeoutError) or ", "", L + "test_a_slow_site_is_not_asked_again_and_the_second_try_has_only_the_time_left"),
    ("in the time that is left", H, "self._new(left)", "self._new(timeout)", L + "test_a_slow_site_is_not_asked_again_and_the_second_try_has_only_the_time_left"),
    ("the others open beside the first", H, "for _ in range(AHEAD):", "for _ in ():", L + "test_the_first_read_of_a_far_site_opens_the_others_beside_it"),
    ("and are used", H, "        else:\n            self._idle.append(line)\n\n", "        else:\n            line.close()\n\n", L + "test_the_first_read_of_a_far_site_opens_the_others_beside_it"),
    ("a kept connection waits this read's time", H, "            line.sock.settimeout(timeout)\n", "", L + "test_a_slow_site_is_not_asked_again_and_the_second_try_has_only_the_time_left"),
    ("half an answer", H, "(OSError, ValueError, http.client.HTTPException) as e", "(OSError, ValueError) as e", L + "test_an_answer_that_is_not_ours_to_read_is_a_site_that_cannot_be_read"),
    ("a web server's own page", H, "            if 200 <= code < 300:\n", "            if True:\n", L + "test_an_answer_that_is_not_ours_to_read_is_a_site_that_cannot_be_read"),
    ("and once", H, "self._first.acquire(blocking=False)", "True", L + "test_the_first_read_of_a_far_site_opens_the_others_beside_it"),
    ("a redirect is a refusal", H, "        if not 200 <= code < 300:\n", "        if code >= 400:\n", L + "test_a_refusal_says_its_kind_and_a_redirect_is_one"),
    # the words and the page
    ("the highest reward reached is kept", C, "reached = reached[1:]", "reached = reached[:-1]", K + "test_seven_steps_and_long_codes_fit"),
    ("a reward already on the sale", C, "left = held - taken", "left = held", K + "test_a_reward_already_on_this_sale"),
    ("on that sale alone", C, 'if sale and sale_id(r.get("sale")) == sale_id(sale)]', "]", K + "test_a_reward_already_on_this_sale"),
    ("no sale is no sale", C, 'if sale and sale_id(', "if sale_id(", K + "test_no_sale_named"),
    ("nobody on the sale", S, "            if self.walk_in(door, customer, left):", "            if False:", K + "test_nobody_on_the_sale"),
    ("only the campaigns the customer is in", S, "giving = [c for c in giving if not c.groups or group in stc.groups_under(tree, c.groups)]", "pass", K + "test_a_customer_reads_only_the_campaigns_they_are_in"),
    ("any card the customer has says their group", S, "found = door.find_card(None, customer, left)", "found = door.find_card(c.name, customer, left)", K + "test_a_press_makes_no_card_in_a_campaign_the_customer_is_not_in"),
    ("what a reward took is on its own receipt", C, "(n, sum(m for m, _code in took))", "(n, 0)", E + "test_the_sale_that_takes_a_reward"),
    ("a card saved by another call costs no answer", H, "            if e.code != 417:\n                raise\n", "            raise\n", B + "test_a_card_another_call_is_saving_costs_no_answer"),
    ("a campaign for each store", S, "for n in sorted(names)))", "for n in sorted(names)[:10]))", K + "test_a_campaign_for_each_of_many_stores"),
    ("a reward no longer given", C, "s.coupon not in off", "True", K + "test_a_reward_no_longer_given_is_not_offered"),
    ("the list's minute is a minute of the day", S, "0 <= self.now() - hit[0] < older_than", "True", R + "test_a_service_that_rested_reads_the_list_again"),
    ("a basket sent from a phone", C, '.removeprefix("sent:")', "", T + "test_a_basket_sent_from_a_phone_is_the_same_sale_at_the_till"),
    ("empties handed in are not goods sold", C, 'sum((max(num(x.get("qty")), Decimal(0)) for x', 'sum((num(x.get("qty")) for x', P + "test_empties_handed_in_on_the_same_sale_are_not_goods_sold"),
    ("three places", C, '-num(doc.get("base_grand_total")).as_tuple().exponent', "2", G + "test_a_currency_of_three_places_keeps_them"),
    ("a line fits the receipt", C, 'fit("{title}: ", LINE_MAX - len(words), title=c.title)', 'f"{c.title}: "', E + "test_two_campaigns_fit_the_receipt"),
    ("a campaign that no longer collects says nothing to nobody", S, "any(c.start <= self.today() <= c.until for c in giving)", "giving", E + "test_nobody_named"),
    ("a customer renamed", S, "stc.card_number(site, c.name, customer, nth)", "stc.card_number(site, c.name, customer)", B + "test_a_customer_renamed_and_another_who_took_the_old_name"),
    ("the group as the site has it now", S, '            door.show_on_card(found["name"], {}, left)\n', "", B + "test_the_group_is_read_from_the_card_as_the_site_writes_it"),
    ("a link written again", S, "if not stc.link_holds(", "if False and not stc.link_holds(", B + "test_a_link_is_written_again_when_the_sites_secret_changes"),
    ("the page goes quiet", C, "if not c.swap or today > c.swap + datetime.timedelta(days=1):", "if not c.swap:", Q + "test_a_link_opens_for_as_long_as_the_till_gives_the_reward"),
    ("a link of our own", C, "return number if number and any(", "return number if True or any(", Q + "test_a_link_that_is_not_ours"),
    ("nothing written when nothing changed", S, 'if card.held != found.get("stamps_held"):', "if True:", Q + "test_the_figures_are_of_now_and_the_card_follows"),
    # one retailer never reads another, and the record itself
    ("a link names its own site", C, 'f"stc1|{site}|{number}".encode()', 'f"stc1|{number}".encode()', B + "test_the_link_is_signed_for_one_site"),
    ("a field off the list", H, '"custom_mpos_sale_ref"]\n', '"custom_mpos_sale_ref", "contact_mobile"]\n', M + "test_what_is_asked_of_a_till_sale_is_what_the_card_tells_the_retailer"),
    ("the steps are held by the form while it runs", MF, "never name a coupon you give out for something else.\",\n     \"read_only_depends_on\": \"eval:doc.giving==1\"", "never name a coupon you give out for something else.\"", M + "test_the_rule_is_locked_while_it_runs_and_its_days_tills_and_groups_are_not"),
    ("Duplicate brings no running campaign", MF, '     "description": "On while the campaign is running.",\n     "read_only": 1,\n     "no_copy": 1', '     "description": "On while the campaign is running.",\n     "read_only": 1', M + "test_each_step_of_the_campaign_writes_the_tick_the_service_reads"),
    # two tills with no terminal, the button in Desk, and what each till gave
    ("a till is its POS day", S, '("pos_profile", "pos_opening")', '("pos_profile", "operator")', T + "test_two_tills_with_no_terminal"),
    ("a campaign that is over holds no coupon", C, "(o.swap or today) < today or ", "", Y + "test_a_coupon_of_another_campaign"),
    ("a draft beside a running campaign", C, "c.giving and not o.giving or ", "", Y + "test_a_coupon_of_another_campaign"),
    ("a till's own limit", C, 'num(t.get("own_limit")) or stores for', "stores for", Y + "test_a_tills_own_limit"),
    ("the size of sale an amount passes the limit on", C, "off * 100 / low", "off * low", Y + "test_the_stores_limit"),
    ("a limit nobody told", C, 'if limit else " iVendNext ships with (your stores may have another)"', 'if limit else ""', Y + "test_before_the_first_card_the_limit_is_not_known"),
    ("whole sentences", C, "if out and len(out) + 1 + len(x) + (len(again) if said[i + 1:] else 0) > BODY_MAX:", "if False:", Y + "test_a_long_answer_is_cut_between_sentences"),
    ("a reward brought back costs nothing", C, 'here[1] + len(took), here[2] + less', 'here[1] + len(rewards.get(s["name"], {})), here[2] + less', Z + "test_a_reward_brought_back_costs_nothing"),
    ("what the coupon took off", C, 'or off.get((s["name"], step.first)) or Decimal(0)', "* 2 or Decimal(0)", Z + "test_what_each_till_gave_and_took"),
    ("cards from before the update", C, "    if earned > given:", "    if False:", Z + "test_cards_from_before_the_update_are_named"),
    ("nothing a site on the version before does not know", S, '**({"by_till": card.rows()} if c.by_till else {})', '"by_till": card.rows()', Z + "test_a_site_on_the_version_before"),
    ("two stores with no till in common", C, " or c.tills and o.tills and not c.tills & o.tills", "", Y + "test_two_stores_with_no_till_in_common_may_share_a_coupon"),
    ("two currencies", C, "for t in tills}) < 2 else None", "for t in tills}) < 9 else None", Y + "test_amounts_in_two_currencies_have_no_sum"),
    ("a reward taken back", C, "    if not c.giving:                                    #", "    if True:  #", Y + "test_a_reward_taken_back_while_it_runs"),
    ("the rest at the next press", C, 'out += again if level == "warning" else ""', "pass", Y + "test_what_had_no_room_is_said_at_the_next_press"),
    ("room for each of two campaigns", C, "if alone else (\"\", \"\")", "if True else 0", K + "test_two_campaigns_keep_what_the_customer_has_earned"),
    ("a reward taken off again", C, "if taken and not reached else []", "if False else []", K + "test_a_reward_already_on_this_sale"),
    ("a closed till's store", C, 'if not t.get("disabled")] or tills', "if True]", Q + "test_a_closed_tills_store_is_not_named"),
    ("the button's own secret", S, 'f"{self.app}:sub:{point}"', 'f"{self.app}:sub:{CHECK if point == LOOK else point}"', "test_many_retailers.ManyRetailersTest.test_the_button_has_a_secret_of_its_own"),
    ("a limit asked of the card written last", H, 'order_by="modified desc"', 'order_by="modified asc"', Y + "test_the_stores_limit_as_it_is_now"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s97-canary-")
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

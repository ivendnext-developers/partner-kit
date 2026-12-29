#!/usr/bin/env python3
"""S25's canaries: each money, idempotency, and hold test must go RED when the rule it guards is broken. For each
mutation this copies the sample (and the kit tools it uses) to a temporary folder, runs the one test named on that
unmutated copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and the mutant must
compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S22's
(`samples/s22_customer_loyalty/tests/canaries.py` @ 3546aaf; a defect there is a defect here).

    python3 samples/s25_gift_on_spend/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G, C, W, A, S = "service/gcs.py", "service/cards.py", "service/worker.py", "service/app.py", "service/sales.py"

CANARIES = [
    # the rules
    ("a gift card line on the sale earns nothing", G, 'if i.get("transaction_mode") in GIFT_CARD_LINES)', "if False)",
     "test_rules.Spend.test_a_gift_card_sold_on_the_sale_does_not_count"),
    ("only gift card lines are taken out: an exchange earns on its net", G,
     'if i.get("transaction_mode") in GIFT_CARD_LINES)', 'if (i.get("transaction_mode") or "Sale") != "Sale")',
     "test_rules.Spend.test_an_item_return_line_in_a_sale_counts_with_its_own_sign"),
    ("a till return takes its whole value off", G, "return max(-_goods(ret) + never_held, Decimal(0))",
     "return max(-(D(ret.get(\"grand_total\")) - sum((D(i.get(\"amount\")) for i in ret.get(\"items\") or [] if i.get(\"transaction_mode\") != \"Sale\"), Decimal(0))) + never_held, Decimal(0))",
     "test_rules.Spend.test_a_returns_spend_is_its_value_whatever_it_was_refunded_to"),
    ("a gift card or store credit spent earns nothing", G, 'if p.get("type") in NO_EARN_TENDERS)', "if False)",
     "test_rules.Spend.test_what_a_gift_card_or_store_credit_paid_does_not_count"),
    ("loyalty points earn nothing", G, ' + D(sale.get("loyalty_amount"))', "",
     "test_rules.Spend.test_loyalty_points_and_what_is_owed_do_not_count"),
    ("what is still owed earns nothing", G, 'owed = max(D(sale.get("outstanding_amount")), Decimal(0))', "owed = Decimal(0)",
     "test_rules.Spend.test_loyalty_points_and_what_is_owed_do_not_count"),
    ("a sale on account earns nothing on that part", G, 'NO_EARN_TENDERS = ("Gift Certificate", "Store Credit", "On Account", "Wallet")',
     'NO_EARN_TENDERS = ("Gift Certificate", "Store Credit", "Wallet")', "test_rules.Spend.test_a_sale_on_account_earns_nothing_on_that_part"),
    ("a partner wallet earns nothing", G, 'NO_EARN_TENDERS = ("Gift Certificate", "Store Credit", "On Account", "Wallet")',
     'NO_EARN_TENDERS = ("Gift Certificate", "Store Credit", "On Account")',
     "test_rules.Spend.test_a_partner_wallet_earns_nothing_and_a_negative_tender_row_is_ignored"),
    ("a negative tender row is ignored", G, "(max(D(p.get(\"amount\")), Decimal(0)) for p in", "(D(p.get(\"amount\")) for p in",
     "test_rules.Spend.test_a_partner_wallet_earns_nothing_and_a_negative_tender_row_is_ignored"),
    ("a return's tender discount reversal counts", G, "never_held = min(D(ret.get(\"custom_tender_discount_amount\")), Decimal(0)) + ",
     "never_held = ", "test_rules.Spend.test_a_return_takes_off_what_was_refunded_after_its_tender_discount"),
    ("a used card zeroed by staff is never this app's void", C, "    if zeroed and not used and D(gc.get(\"balance\")) == 0:",
     "    if zeroed and D(gc.get(\"balance\")) == 0:", "test_cards.Folds.test_a_card_used_then_zeroed_by_staff_is_review_never_this_apps_void"),
    ("a shop making progress is not stuck", W, "time.monotonic() - max(since, PROGRESS.get(site, since)) > STUCK_S",
     "time.monotonic() - since > STUCK_S", "test_service.HealthyPass.test_a_shop_busy_past_the_limit_is_stuck_and_a_catching_up_one_is_not"),
    ("a release backlog counts as progress", W, "tick = (lambda: PROGRESS.__setitem__(site, time.monotonic())) if site is not None else (lambda: None)",
     "tick = lambda: None", "test_service.HealthyPass.test_a_release_backlog_counts_as_progress"),
    ("a tender discount is not money paid", G, 'tender_discount = (max(D(sale.get("custom_tender_discount_amount")), Decimal(0))',
     "tender_discount = (Decimal(0)", "test_rules.Spend.test_a_tender_discount_is_not_money_paid"),
    # a gift card line comes off at what it added to the sale (S22's goods value)
    ("the issue and the release judge the spend at the currency's precision", C,
     "    return gcs.rnd(sales.in_the_end(t, sale), load_settings(t).places)", "    return sales.in_the_end(t, sale)",
     "test_cards.Void.test_a_card_lines_unrounded_tax_never_voids_the_card_it_earned"),
    ("a card line comes off after the sale discount", G, 'def _gift_card_lines(doc: dict, field: str = "net_amount")',
     'def _gift_card_lines(doc: dict, field: str = "amount")',
     "test_rules.CardLineValue.test_an_untaxed_card_comes_off_at_its_discounted_value"),
    ("a card line's tax comes off with it", G, 'return D(doc.get("grand_total")) - _gift_card_lines(doc) - _gift_card_tax(doc)',
     'return D(doc.get("grand_total")) - _gift_card_lines(doc)',
     "test_rules.CardLineValue.test_the_rows_bench_sale_a_taxed_card_counts_112_and_its_return_takes_off_108"),
    ("a card's tax is read in the sale's currency", G, "    return tax / (rate if rate > 0 else 1)", "    return tax",
     "test_rules.CardLineValue.test_the_card_tax_is_read_in_the_sales_currency"),
    ("only the goods' share of a tender discount comes off", G,
     '                       - _gift_card_lines(sale, "custom_tender_discount_apportioned"))', "                       )",
     "test_rules.CardLineValue.test_the_goods_count_and_their_return_takes_off_the_same"),
    ("a void cut short finishes as its own void", C, "    if zeroed and not used and D(gc.get(\"balance\")) == 0:", "    if False:",
     "test_cards.Folds.test_a_void_cut_short_by_a_restart_finishes_as_its_own_void"),
    ("a busy shop is marked stuck only past the limit", W, '"stuck": time.monotonic() - max(since, PROGRESS.get(site, since)) > STUCK_S}', '"stuck": True}',
     "test_service.HealthyPass.test_a_shop_busy_past_the_limit_is_stuck_and_a_catching_up_one_is_not"),
    ("at most the shop's cards per sale", G, "return min(int(a // t), s.max_cards)", "return int(a // t)",
     "test_rules.Cards.test_one_per_full_threshold_up_to_the_shops_cap"),
    ("compared at the currency's precision", G, "a, t = rnd(amount, s.places), ", "a, t = D(amount), ",
     "test_rules.Cards.test_compared_at_the_currencys_precision"),
    ("a walk-in never earns", G, "if not customer or customer in s.walk_in:", "if not customer:",
     "test_rules.WhoEarns.test_these_never_earn"),
    ("an excluded group never earns", G, "if customer_group and customer_group in s.excluded_groups:", "if False:",
     "test_rules.WhoEarns.test_these_never_earn"),
    ("a layaway, order or quotation never earns", G, "if (sale.get(\"transaction_mode\") or PLAIN_SALE) != mode:",
     "if False:", "test_rules.WhoEarns.test_these_never_earn"),
    ("another currency never earns", G, 'if (sale.get("currency") or "") != s.currency:', "if False:",
     "test_rules.WhoEarns.test_these_never_earn"),
    ("a rechargeable or cashback item is refused", G, '        if int(item.get(flag) or 0):\n', "        if False:\n",
     "test_cards.Folds.test_a_gift_card_item_that_could_turn_into_money_issues_nothing"),
    ("an item expiring inside the hold is refused", G, "if days and days * 24 <= s.hold_hours:", "if False:",
     "test_rules.Ready.test_the_gift_card_item_must_not_turn_into_money"),
    # issue
    ("one card per sale and position (the shop's name)", G, 'return f"{sale}:{int(position)}"',
     'return f"{sale}:{int(position)}:" + __import__("uuid").uuid4().hex', "test_cards.Issue.test_a_replayed_sale_earns_no_second_card"),
    ("the card is issued at 0", C, '"total": str(value), "balance": "0",', '"total": str(value), "balance": str(value),',
     "test_cards.Issue.test_a_sale_over_the_threshold_earns_one_card_held_at_0"),
    ("a number in the shop is never reused", C, '        if t.row(GIFT_CARD, n, ["name"]) is None:', "        if True:",
     "test_cards.Issue.test_a_number_already_in_the_shop_is_never_reused"),
    ("a gift card that is not ours at 0 is review", C,
     'if not gc or D(gc.get("balance")) != 0 or D(gc.get("total")) != value or _balances(t, number):', "if not gc:",
     "test_cards.Issue.test_a_gift_card_that_is_not_ours_at_0_is_review_not_held"),
    ("a sale handled after its return issues on its net", C, "n = gcs.cards_for(net_spend(t, sale), s)",
     "n = gcs.cards_for(gcs.spend(sale), s)", "test_cards.Folds.test_a_sale_handled_after_its_return_earns_only_what_its_net_earns"),
    # hold and release
    ("never released before the hold", C, "release_after_utc=utc(now + _dt.timedelta(hours=hold))", "release_after_utc=utc(now)",
     "test_cards.Release.test_nothing_is_released_before_the_hold_has_passed"),
    ("the hold the card was issued with", C, 'hold = int(rec.get("hold_hours") if rec.get("hold_hours") is not None else s.hold_hours)',
     "hold = int(load_settings(t).hold_hours)", "test_cards.Release.test_the_hold_is_the_one_the_card_was_issued_with"),
    ("one balance entry per card, even after a crash", C, "    if done:                                        # a release",
     "    if False:                                        # a release", "test_cards.Release.test_a_crash_after_the_balance_entry_never_writes_a_second"),
    ("a balance changed during the hold is review", C,
     'if D(gc.get("balance")) != 0:\n        return _review(t, rec, "the gift card\'s balance was changed in the shop during the hold")',
     'if False:\n        return _review(t, rec, "the gift card\'s balance was changed in the shop during the hold")',
     "test_cards.Release.test_a_balance_changed_in_the_shop_during_the_hold_is_review"),
    ("a release reads the sale again (cancelled)", C, "    if int(sale.get(\"docstatus\") or 0) != 1:\n        return CANCELED",
     "    if False:\n        return CANCELED", "test_cards.Folds.test_a_release_reads_the_sale_again_and_voids_a_cancelled_one"),
    ("a release reads the returns again", C, 'if int(rec.get("position") or 0) > gcs.kept(net_spend(t, sale), rec.get("threshold"), issued):',
     "if False:", "test_cards.Folds.test_a_release_reads_the_returns_too"),
    # void
    ("a held card voided is never released", C, '_set(t, rec, status="Voided", note=f"{why}; never released"[:300])',
     '_set(t, rec, note=f"{why}; never released"[:300])', "test_cards.Void.test_a_cancel_during_the_hold_voids_and_the_card_is_never_released"),
    ("a released unspent card is set to 0", C, '"gift_card": number, "balance": "0", "docstatus": 1})',
     '"gift_card": number, "balance": str(value), "docstatus": 1})', "test_cards.Void.test_a_cancel_after_the_release_sets_an_unspent_card_to_0"),
    ("a spent card is review, nothing taken", C, '    if used or D(gc.get("balance")) != value:', "    if used:",
     "test_cards.Void.test_a_card_already_spent_is_review_and_keeps_its_balance"),
    ("a card used at the till is never voided", C, '    if used or D(gc.get("balance")) != value:',
     '    if D(gc.get("balance")) != value:', "test_cards.Folds.test_a_card_used_at_the_till_is_never_voided_even_at_full_balance"),
    ("a return voids the last cards first", C, 'return sorted(rows, key=lambda r: -int(', 'return sorted(rows, key=lambda r: int(',
     "test_cards.Void.test_a_return_voids_the_last_cards_first"),
    ("a return keeps what the spend still earns", G, "return min(int(max(D(net), Decimal(0)) // t), issued) if t > 0 else 0",
     "return 0", "test_cards.Void.test_a_return_below_the_threshold_voids_and_one_above_keeps"),
    ("a cancelled return changes nothing", C, '    if int(doc.get("is_return") or 0):', "    if False:",
     "test_cards.Void.test_a_cancelled_return_gives_no_card_back_and_changes_nothing"),
    # the worker and the service
    ("one shop's failure stops no other", W,
     "        except Exception as e:                   # noqa: BLE001 — one shop's failure never stops the others",
     "        except ZeroDivisionError as e:", "test_service.ManyShops.test_each_shop_is_served_with_its_own_key_and_records_and_one_failure_stops_none"),
    ("a store that does not answer is not a healthy pass", W, "        return None                              # not a pass",
     "        return {}                              # not a pass", "test_service.HealthyPass.test_a_pass_counts_only_when_the_store_answered_and_no_shop_was_stuck"),
    ("a stuck shop is not a healthy pass", W, 'return out is not None and not any((v or {}).get("stuck") for v in out.values())',
     "return out is not None", "test_service.HealthyPass.test_a_pass_counts_only_when_the_store_answered_and_no_shop_was_stuck"),
    ("/health says when the worker stalls", A, "return not (time.monotonic() - self.started > HEALTH_GRACE_S and stale)",
     "return True", "test_service.Health.test_health_is_503_once_the_worker_stalls_and_200_while_it_passes"),
    ("the prefix names the library app's record types", C, '    CARD, SETTINGS = f"{prefix} Card", f"{prefix} Settings"',
     "    CARD, SETTINGS = CARD, SETTINGS", "test_service.Health.test_the_prefix_names_the_library_apps_record_types"),
    ("the manifest names a card by its key", "manifest.json", '"autoname": "field:card_key"', '"autoname": "hash"',
     "test_manifest.Manifest.test_a_card_is_named_by_its_key_so_the_shop_refuses_a_second"),
    ("the manifest names the service its site connects", "manifest.json", '"https://gcs.partner.example"', '"https://gcs.partner.example/x"',
     "test_manifest.Manifest.test_the_shop_calls_nothing_outside_and_names_the_one_service_its_site_connects"),
    ("a cut answer from the shop is unreachable, never a crash", "service/shop.py", 'ConnectionError, http.client.HTTPException) as e:',
     'ConnectionError) as e:',
     "test_service.AnswerCutShort.test_a_shop_answer_cut_short_is_the_shop_unreachable_never_a_crash"),
    # the till's line (earn): the same rule the card is made by, and only the shop's signed call
    ("the till's line judges the card's own spend", "service/earn.py", "    spent = gcs.spend(sale)",
     "    spent = gcs.D(sale.get(\"grand_total\"))", "test_earn.Answers.test_stored_value_does_not_earn_at_the_till_either"),
    ("an earn call is signed", "service/app.py", "if not secrets or all(earn.verify(ts, sig, raw, s) for s in secrets):",
     "if False:", "test_earn.OneShopDoor.test_a_bad_or_old_signature_is_refused"),
    ("a test call never reaches the handler", "service/app.py", "if testcall.is_test(headers):", "if False:",
     "test_earn.TestCall.test_a_signed_test_call_makes_the_points_reads_and_never_runs_its_handler"),
    ("a refused key is named", "service/shop.py", "KeyRefused if e.code in (401, 403) else ShopError", "ShopError", "test_earn.TestCall.test_a_key_the_site_refuses_is_said"),
    # an order, and what leaves the shop
    ("what is owed on an order's invoice does not count", S, 'max(D(head["outstanding_amount"]), D(0))', 'D(0)',
     'test_orders.Orders.test_an_order_the_back_office_delivers_earns_the_night_after_its_bill_is_paid'),
    ('stored value paid on an order or its hand-over does not count', S, 'if p["type"] in gcs.NO_EARN_TENDERS:', 'if False:',
     'test_orders.Orders.test_what_stored_value_paid_does_not_count_wherever_it_was_paid'),
    ('money taken on an order by itself is read for stored value', S, '["transaction_mode", "in", [ORDER, PAYMENT]]', '["transaction_mode", "=", ORDER]',
     'test_orders.Orders.test_a_gift_card_that_paid_a_part_visit_or_the_balance_does_not_count'),
    ('goods brought back never earn a card', C, '    if not back and not gcs', '    if not gcs',
     'test_orders.Orders.test_goods_brought_back_never_earn_a_card'),
    ('a return that failed is raised, so the feed brings it again', C, '_alone(act) if nightly else act()', '_alone(act)',
     'test_orders.Orders.test_a_return_the_shop_could_not_take_is_tried_again'),
    ('an order keeps the threshold of its first card', C, 'gcs.cards_for(spent, s, under)', 'gcs.cards_for(spent, s)',
     'test_orders.Orders.test_a_lower_threshold_gives_an_order_that_has_its_card_no_more'),
    ('the night leaves a held card to its release', C, '("Released",) if nightly', '("Held", "Released") if nightly',
     'test_orders.Orders.test_a_bill_canceled_to_be_corrected_keeps_the_held_card'),
    ('one order the shop refuses stops no other night', C, '_alone(act) if nightly else act()', 'act()',
     'test_orders.Orders.test_one_order_the_shop_refuses_stops_no_other_night'),
    ('one invoice for two orders is shared by their lines', S, 'worth * D(ln["net"]) / net', 'worth',
     'test_orders.Orders.test_one_invoice_for_two_orders_counts_each_its_own_lines'),
    ('the part of an order canceled at the till was never billed', S, ', ["transaction_mode", "!=", ORDER]]', ']',
     'test_orders.Orders.test_the_part_of_an_order_canceled_at_the_till_takes_nothing_off_what_was_billed'),
    ('goods brought back come off an order', S, '["spend"] -= came_back(t, notes)', '["spend"] -= 0 * came_back(t, notes)',
     'test_orders.Orders.test_goods_brought_back_to_the_till_take_the_card_back'),
    ('a credit note made in Desk takes the card back', C, 'void_one(t, r, short) for r in mine\n                 if int', 'void_one(t, r, short) for r in mine\n                 if False and int',
     'test_orders.Orders.test_a_credit_note_after_the_release_takes_an_unspent_card_back_the_next_night'),
    ("a changed order's card is on the order first booked", C, 'name=o["first"]["name"])', 'name=o["last"]["name"])',
     'test_orders.Orders.test_a_changed_order_earns_once_on_the_order_first_booked'),
    ("a till's hand-over is judged at once", C, '    if order and sale', '    if False and sale',
     'test_orders.Orders.test_an_order_earns_when_the_till_hands_it_over_once'),
    ('a site not updated is as it was', C, '        got = sales.orders(t, sales_orders)\n    except ShopError as e:\n        if e.status != 403:', '        got = sales.orders(t, sales_orders)\n    except ShopError as e:\n        if e.status:',
     'test_orders.Orders.test_a_site_not_updated_is_as_it_was'),
    ('an invoice from before the set-up earns nothing', S, '["posting_date", ">=", first_day], ', '',
     'test_orders.Orders.test_an_invoice_from_before_the_app_was_set_up_and_a_desk_sale_earn_nothing'),
    ("one card the shop refuses stops no other", C, '        if not e.status:\n            raise\n        return f"refused', '        raise\n        return f"refused',
     'test_orders.OneRefused.test_a_card_the_shop_refuses_stops_no_other_release'),
    ("a shop that does not answer stops the pass", C, '        if not e.status:\n            raise\n        return f"refused', '        return f"refused',
     'test_orders.OneRefused.test_a_shop_that_does_not_answer_stops_the_pass'),
    ('the night is taken once a day', W, '    last_daily[site] = today\n', '',
     'test_orders.Orders.test_the_night_is_taken_once_a_day'),
    ('the gift card item is never read whole', C, 'gcs.why_no_card(sale, s, _group(t, sale)) or gcs.why_not_item(t.row("Item", s.card_item, sales.ITEM), s)', 'gcs.why_no_card(sale, s, _group(t, sale)) or gcs.why_not_item(t.get("Item", s.card_item), s)',
     'test_orders.WhatLeaves.test_no_record_of_the_retailers_is_read_whole'),
    ('a sale is never read whole', C, '    sale = sales.read_sale(t, rec["sale"]) or {}', '    sale = t.get(SALE, rec["sale"]) or {}',
     'test_orders.WhatLeaves.test_no_record_of_the_retailers_is_read_whole'),
    ("a store's own walk-in customer earns nothing", G, '"a walk-in" if customer in s.stores() else ""', '""',
     "test_orders.StoresOwnWalkIn.test_no_stores_own_walk_in_customer_earns_and_a_named_customer_does"),
    ("a site not updated goes by the list", S, "        if e.status != 403:\n            raise\n        return frozenset()", "        raise",
     "test_orders.StoresOwnWalkIn.test_a_site_not_updated_goes_by_the_list"),
    ("the stores are asked once a pass", W, "cards.load_settings(t, stores)", "cards.load_settings(t)",
     "test_orders.StoresOwnWalkIn.test_no_stores_own_walk_in_customer_earns_and_a_named_customer_does"),
    ("the till's line waits for no list of stores", "service/earn.py", "cards.load_settings(t, frozenset)", "cards.load_settings(t)",
     "test_orders.StoresOwnWalkIn.test_the_tills_line_waits_for_no_list_of_stores"),
    ("switched off, goods brought back still take the card back", C, 'why = "" if back else s.why_not_ready()', "why = s.why_not_ready()",
     "test_orders.Orders.test_switched_off_goods_brought_back_still_take_the_card_back"),
    ("the night runs on a schedule", A, "last_daily=function.OncePerDay(svc.store, worker.now_utc())", "last_daily=None and function",
     "test_service.Night.test_on_a_schedule"),
    ("the night runs for many shops on a server", W, "lambda: takes_the_night(last_daily, site, clock())", "lambda: False",
     "test_service.Night.test_many_shops_on_a_server"),
    ("a feed that could not be read does not spend the night", W, "one_pass(t, feed, seen, clock, site, lambda: takes_the_night(last_daily, site, clock()))",
     "one_pass(t, feed, seen, clock, site, (lambda x: lambda: x)(takes_the_night(last_daily, site, clock())))",
     "test_service.Night.test_a_feed_that_could_not_be_read_does_not_spend_the_night"),
    ("a sale that can earn nothing is read no further", S, '    if s and gcs.why_no_card(doc, s, doc["customer_group"]):', "    if False:",
     "test_orders.PlainSale.test_a_sale_that_can_earn_nothing_is_read_no_further"),
    ("the night runs for one shop on a server", A, 'nightly=lambda: worker.takes_the_night(last_daily, "", worker.now_utc())', "nightly=lambda: False",
     "test_service.Night.test_one_shop_on_a_server"),
    ("the night sees a canceled bill", S, '["docstatus", "in", [1, 2]]', '["docstatus", "=", 1]',
     "test_orders.Orders.test_a_bill_canceled_after_the_release_takes_an_unspent_card_back"),
    ("the night looks at the last days alone", S, '["modified", ">=", day],', '',
     "test_orders.Orders.test_the_night_reads_an_orders_own_invoices_of_the_last_days"),
    ("a night that failed is made good by the next", C, "NIGHTS = 3 ", "NIGHTS = 1 ",
     "test_orders.Orders.test_the_night_reads_an_orders_own_invoices_of_the_last_days"),
    ("loyalty points on an order do not count", S, 'out[of[d["name"]]]["spend"] -= D(d["loyalty_amount"])', "pass",
     "test_orders.Orders.test_points_that_paid_a_draft_and_the_tills_own_day_invoice_do_not_count"),
    ("an order is counted by its booked invoices", S, """["is_consolidated", "=", 0],
                                                         ["docstatus", "=", 1]]""", """["is_consolidated", "=", 0]]""",
     "test_orders.Orders.test_points_that_paid_a_draft_and_the_tills_own_day_invoice_do_not_count"),
    ("the order first booked is the oldest", S, 'order_by="creation asc"', 'order_by="name asc"',
     "test_orders.Orders.test_the_order_first_booked_is_the_oldest_whatever_the_names"),
    ("what is owed is read of a sale", S, '"grand_total", "outstanding_amount", "loyalty_amount"', '"grand_total", "loyalty_amount"',
     "test_orders.PlainSale.test_what_is_owed_a_tender_discount_and_a_taxed_gift_card_line_come_off"),
    ("a gift card line's tax is read of a sale", S, '    if any(i["transaction_mode"] in gcs.GIFT_CARD_LINES for i in doc["items"]):', "    if False:",
     "test_orders.PlainSale.test_what_is_owed_a_tender_discount_and_a_taxed_gift_card_line_come_off"),
    ("the log says how many a shop refused", W, "        if refused: ", "        if False: ",
     "test_service.ManyShops.test_the_log_counts_what_a_shop_refused_and_names_nobody"),
    # an exchange made from its receipt
    ("an exchange counts with its first sale", S, " - sum((in_the_end(t, new, paid) for new, paid in swaps(t, notes)), D(0))", "",
     "test_exchange.Swap.test_the_same_goods_in_another_size_keep_the_card_and_earn_no_second"),
    ("the return's store credit is no stored value on the new sale", G, " - D(credit)\n", "\n",
     "test_exchange.Swap.test_the_same_goods_in_another_size_keep_the_card_and_earn_no_second"),
    ("the new sale of an exchange has no card of its own", C, '    if first["name"] != sale["name"]:', "    if False:",
     "test_exchange.Swap.test_a_return_read_before_its_exchange_is_booked_gives_the_card_back"),
    ("a card is given back once", C, '    entry = entry or t.insert(', '    entry = t.insert(',
     "test_exchange.Swap.test_a_restart_in_the_middle_of_giving_back_gives_it_once"),
    ("a held card given back waits again", C, '    if not rec.get("void_entry"):', "    if False:",
     "test_exchange.Swap.test_a_return_read_before_its_exchange_is_booked_gives_the_card_back"),
    ("a used card leaves the manager's list", C, 'or rec.get("status") == "Review" and USED in note)', "or False)",
     "test_exchange.Swap.test_a_card_used_before_the_exchange_leaves_the_managers_list"),
    ("a card taken for a cancel is never given back", C, "return note.startswith((why, RETURNED)) and", "return",
     "test_exchange.Swap.test_a_canceled_sales_card_is_never_given_back"),
    ("a second exchange is followed to the first sale", S, "    while notes := swapped_from(t, sale):\n", "    if notes := swapped_from(t, sale):\n",
     "test_exchange.Swap.test_swapped_again_and_brought_back_for_money"),
    ("the new goods brought back are judged on the first sale", C, '    if first["name"] != orig: ', "    if False: ",
     "test_exchange.Swap.test_swapped_again_and_brought_back_for_money"),
    ("a canceled exchange is no exchange", C, '    if first and first["name"] != name:', "    if False:",
     "test_exchange.Swap.test_a_canceled_exchange_is_no_exchange"),
    ("with the app off nothing is earned by a swap", C, '    why = "nothing is issued" if own is None else s.why_not_ready() or gcs', '    why = "nothing is issued" if own is None else gcs',
     "test_exchange.Swap.test_with_the_app_switched_off_the_card_stays_and_nothing_is_earned"),
    ("points given back are not taken off", G, ' + min(D(ret.get("loyalty_amount")), Decimal(0))', "",
     "test_exchange.Swap.test_points_on_both_sales_count_on_neither"),
    ("store credit spent days later is shopping", S, " <= SWAP]", "]",
     "test_exchange.NoSwap.test_store_credit_spent_days_later_is_shopping"),
    ("another customer's store credit is a gift card", S, '["docstatus", "=", 1], ["customer", "=", sale["customer"]]],\n                                                        ["name", "creation"', '["docstatus", "=", 1]],\n                                                        ["name", "creation"',
     "test_exchange.NoSwap.test_another_customers_store_credit_is_a_gift_card"),
    ("a swap never earns what its first sale did not", C, "    if own is not None and not mine and gcs", "    if False and gcs",
     "test_exchange.NoSwap.test_a_first_sale_from_before_the_app_was_on_earns_nothing_by_a_swap"),
    ("a second void cut short is known by its own entry", C, 'void_entry=zeroed[-1]["name"]', 'void_entry=zeroed[0]["name"]',
     "test_exchange.Swap.test_a_second_void_cut_short_is_still_given_back"),
    ("a release's words on an order's card are a return's too", C, "note.startswith((why, RETURNED))", "note.startswith(why)",
     "test_exchange.Order.test_a_hold_that_ends_in_the_middle_of_the_exchange_loses_nothing"),
    ("a sale that stood alone is judged by its own money", C, '"own": judge_first(t, s, sale, now)}', '"own": None}',
     "test_exchange.NoSwap.test_a_sale_that_stood_alone_loses_its_card_when_its_goods_come_back"),
    ("an order that stood alone too", C, "    if own is not None and not mine and gcs", "    if own is not None and mode != gcs.ORDER and not mine and gcs",
     "test_exchange.Order.test_an_order_from_before_the_app_was_on_earns_nothing_by_a_swap"),
    ("with the app off an order earns nothing by a swap", C, "back=own is None or bool(s.why_not_ready())", "back=own is None",
     "test_exchange.Order.test_with_the_app_switched_off_an_orders_card_stays_and_nothing_is_earned"),
    ("an order paid with store credit is no exchange", S, ' or sale.get("transaction_mode") != gcs.PLAIN_SALE:', ":",
     "test_exchange.Order.test_an_order_paid_with_the_store_credit_is_an_order"),
    ("each part of a return kept as credit is followed", S, 'for g in t.list("Gift Card", [["pos_invoice", "in", some]], ["name"])}', 'for g in t.list("Gift Card", [["pos_invoice", "in", some]], ["name"])[:1]}',
     "test_exchange.Swap.test_what_was_kept_on_a_card_and_spent_the_same_day_counts"),
    ("goods of an order swapped count for the order", S, '["spend"] -= came_back(t, notes)', '["spend"] -= sum((gcs.return_spend(n) for n in notes), D(0))',
     "test_exchange.Order.test_goods_of_an_order_swapped_keep_the_orders_card"),
    ("the receipt says nothing of a card on an exchange", "service/earn.py", "    if sales.swapped_from(t, sale):", "    if False:",
     "test_exchange.Said.test_the_receipt_says_nothing_of_a_card_on_an_exchange"),
    ("a customer's phone is never asked for", S, '"customer_group", "grand_total"', '"customer_group", "contact_mobile", "grand_total"',
     'test_orders.WhatLeaves.test_no_record_of_the_retailers_is_read_whole'),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s25-canary-")
    try:
        kit = os.path.dirname(os.path.dirname(ROOT))
        dest = os.path.join(tmp, "r", "samples", os.path.basename(ROOT))
        shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns("state", "__pycache__"))
        for tool in ("feed_client", "manifest", "app_template", "contracts"):   # the handshake; earn's contract judge
            shutil.copytree(os.path.join(kit, "tools", tool), os.path.join(tmp, "r", "tools", tool),
                            ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(os.path.join(kit, "contracts"), os.path.join(tmp, "r", "contracts"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        base = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                              capture_output=True, text=True, timeout=120,
                              env=dict(os.environ, PP_BEFORE=os.path.join(tmp, "before0.json")))
        if base.returncode:              # the test must pass on the unmutated copy, or a RED below proves nothing
            return "BROKEN", "fails before the mutation: " + ((base.stderr.strip().splitlines() or [""])[-1])
        f = os.path.join(dest, path)
        src = open(f).read()
        if src.count(anchor) != 1:
            return "BROKEN", f"anchor found {src.count(anchor)} times"
        open(f, "w").write(src.replace(anchor, mutant))
        if f.endswith(".py"):
            py_compile.compile(f, doraise=True)
        p = subprocess.run([sys.executable, "-m", "unittest", test], cwd=os.path.join(dest, "tests"),
                           capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, PP_BEFORE=os.path.join(tmp, "before.json")))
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

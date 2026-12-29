"""S78's service against a stand-in retailer: a till sale of a repeat item makes a record, never the walk-in's; a variant
takes its template's days; the date turns it Due; one reminder a customer a day, only on a channel the customer agreed
to and has an address for, carrying no item; a newer sale moves it back; a return closes it; 30 days past it lapses;
the reads' windows.

    python3 -m unittest discover -s samples/s78_repeat_reminders/tests -p 'test_*.py'
"""

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from standin import Shop, app, rpt, service, service_moves, step_allowed  # noqa: E402


def at(day, hour=10):
    return datetime.datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00").timestamp()


class ServiceTest(unittest.TestCase):
    def setUp(self):
        rpt.use_prefix("PP RPT")
        self.shop = Shop()
        self.shop.item("PILLS", 30)
        self.shop.item("LENS", 0, has_variants=1)
        self.shop.item("LENS-2.00", 0, template="LENS")
        self.shop.item("SOAP")
        self.shop.items[1][rpt.field()] = 90           # the template carries the days; its variant leaves them blank
        self.shop.customer("C1", phone="+1 555 0101", email="c1@example.com")

    def run_pass(self, day, hour=10):
        return service(self.shop, at(day, hour)).pass_site(self.shop)

    def test_a_till_sale_of_a_repeat_item_makes_one_record_never_for_the_walk_in(self):
        self.shop.sale("S1", "C1", "2026-12-01", [("PILLS", 2), ("SOAP", 1)])
        self.shop.sale("S2", "Walk-in", "2026-12-01", [("PILLS", 1)])
        self.shop.sale("S3", "C1", "2026-12-01", [("LENS-2.00", 1)], mode="Quotation")
        self.shop.sale("S4", "C1", "2026-12-01", [("LENS-2.00", 1)], docstatus=0)       # held, never paid
        self.shop.sale("S5", "C1", "2026-12-01", [("LENS-2.00", 1)], docstatus=2)       # cancelled
        out = self.run_pass("2026-12-02")
        due = self.shop.due()
        self.assertEqual(sorted(due), [("C1", "PILLS")])
        r = due[("C1", "PILLS")]
        self.assertEqual((r["due_on"], r["units"], r["days_per_unit"], r["store"], r["last_sale"], r["workflow_state"]),
                         ("2027-01-30", 2.0, 30, "Store A", "S1", rpt.WAITING))
        self.assertEqual(out["made"], 1)
        self.assertEqual(self.run_pass("2026-12-02")["made"], 0)           # read again: nothing new written
        self.assertEqual([w for w in self.shop.writes if w[0] == "insert"], [w for w in self.shop.writes][:1])

    def test_a_stores_own_walk_in_customer_gets_no_record_and_one_already_open_closes(self):
        s = self.shop
        s.not_updated = True                                                  # as listed: the till's own customer alone is known
        s.sale("S1", "Cash B", "2026-11-17", [("PILLS", 1)], store="Store B")
        s.sale("S2", "C1", "2026-11-17", [("PILLS", 1)], store="Store B")   # a named customer beside it
        s.sale("S3", "Cash B", "2026-11-16", [("LENS-2.00", 1)], store="Store B")
        self.run_pass("2026-12-15")
        due = s.due()
        self.assertEqual({k: r["workflow_state"] for k, r in due.items()},
                         {("Cash B", "PILLS"): rpt.DUE_STATE, ("C1", "PILLS"): rpt.DUE_STATE, ("Cash B", "LENS-2.00"): rpt.WAITING})
        s.not_updated = False
        s.sale("S4", "Cash B", "2026-12-15", [("PILLS", 1)], store="Store B")
        out = self.run_pass("2026-12-15", 14)
        self.assertEqual({k: (r["workflow_state"], r.get("closed_why")) for k, r in s.due().items()},
                         {("Cash B", "PILLS"): (rpt.CLOSED, rpt.WALK_IN), ("Cash B", "LENS-2.00"): (rpt.CLOSED, rpt.WALK_IN),
                          ("C1", "PILLS"): (rpt.DUE_STATE, None)})
        self.assertEqual((out["walk_ins"], out["failed"], out["made"]), (2, 0, 0))
        s.writes.clear()
        self.run_pass("2026-12-15", 15)
        self.assertEqual(s.writes, [])                                        # closed once
        self.assertEqual({tuple(map(tuple, c[2])) for c in s.calls if c[1] == "Warehouse"}, {(("custom_cash_customer", "is", "set"),)})

    def test_a_walk_in_customers_record_already_on_a_reminder_stays_as_it_is(self):
        s = self.shop
        s.not_updated = True
        s.purposes[rpt.PURPOSE]["needs_no_consent"] = 1
        s.customer("Cash B", phone="+1 555 0199")
        s.sale("S1", "Cash B", "2026-11-17", [("PILLS", 1)], store="Store B")
        self.run_pass("2026-12-15")
        self.assertEqual(len(s.reminders()), 1)                               # the fault: a message for nobody
        was = dict(s.due()[("Cash B", "PILLS")])
        s.not_updated = False
        self.run_pass("2026-12-15", 14)
        self.assertEqual((s.due()[("Cash B", "PILLS")], len(s.reminders())), (was, 1))

    def test_a_walk_in_whose_record_the_site_would_not_close_gets_no_reminder(self):
        s = self.shop
        s.not_updated = True
        s.sale("S1", "Cash B", "2026-11-17", [("PILLS", 1)], store="Store B")
        s.customer("Cash B", phone="+1 555 0199")
        s.consent("Cash B", "SMS")
        self.run_pass("2026-12-15", 6)                                        # Due, before the reminders' hours
        s.not_updated = False
        s.refuse.add(s.due()[("Cash B", "PILLS")]["name"])
        self.assertEqual(self.run_pass("2026-12-15", 10)["failed"], 1)
        self.assertEqual(s.reminders(), [])

    def test_a_warehouse_read_that_fails_stops_the_pass_and_never_reads_as_no_walk_in(self):
        rows = self.shop.rows

        def slow(doctype, *a, **k):
            if doctype == "Warehouse":
                raise app.TenantError("GET Warehouse -> TimeoutError")
            return rows(doctype, *a, **k)
        self.shop.rows = slow
        with self.assertRaises(app.TenantError):
            self.run_pass("2026-12-15")
        self.assertEqual(self.shop.writes, [])

    def test_an_order_changed_to_another_item_closes_the_first_items_record(self):
        s = self.shop
        s.sale("O1", "C1", "2026-11-17", [("PILLS", 1), ("LENS-2.00", 1)], mode="Order")
        s.consent("C1", "SMS")
        self.run_pass("2026-12-14")                                           # PILLS is due on the 17th: on a reminder
        s.sale("O2", "C1", "2026-12-14", [("SOAP", 1), ("LENS-2.00", 2)], time="12:00:00", mode="Order", changes="O1")
        out = self.run_pass("2026-12-14", 14)
        due = s.due()
        self.assertEqual([due[("C1", "PILLS")].get(k) for k in ("workflow_state", "closed_why", "last_sale")], [rpt.CLOSED, rpt.CHANGED, "O1"])
        self.assertEqual([due[("C1", "LENS-2.00")].get(k) for k in ("workflow_state", "closed_why", "last_sale", "units")],
                         [rpt.WAITING, "", "O2", 2.0])                       # the item the new order still holds
        self.assertEqual((out["changed"], out["failed"], len(s.reminders())), (1, 0, 1))
        s.sale("S3", "C1", "2026-12-15", [("PILLS", 1)])                     # bought after all: it starts again
        self.run_pass("2026-12-16")
        self.assertEqual([due[("C1", "PILLS")].get(k) for k in ("workflow_state", "closed_why", "last_sale")], [rpt.WAITING, "", "S3"])

    def test_an_order_changed_before_the_pass_makes_no_record_for_the_item_it_lost(self):
        s = self.shop
        s.sale("O1", "C1", "2026-12-14", [("PILLS", 1)], mode="Order")
        s.sale("O2", "C1", "2026-12-14", [("LENS-2.00", 1)], time="12:00:00", mode="Order", changes="O1")
        self.run_pass("2026-12-14", 14)
        self.assertEqual({k: r["last_sale"] for k, r in s.due().items()}, {("C1", "LENS-2.00"): "O2"})

    def test_an_item_marked_today_makes_no_record_of_an_order_changed_weeks_ago_on_a_site_not_updated_too(self):
        s = self.shop
        s.not_updated = True
        s.consent("C1", "SMS")
        s.sale("S0", "C1", "2026-12-14", [("PILLS", 1)])                     # the reads of the changes start a week before this one
        self.run_pass("2026-12-15", 10)
        s.item("SALVE", 0)
        s.sale("O1", "C1", "2026-11-17", [("SALVE", 1)], mode="Order")
        s.sale("O2", "C1", "2026-11-17", [("SOAP", 1)], time="12:00:00", mode="Order", changes="O1")
        s.items[-1][rpt.field()] = 30
        self.run_pass("2026-12-15", 11)
        self.assertEqual((sorted(s.due()), s.reminders()), ([("C1", "PILLS")], []))

    def test_an_order_changed_long_ago_is_found_by_the_nights_pass_once_the_site_is_updated(self):
        s = self.shop
        s.not_updated = True
        s.sale("O1", "C1", "2026-10-01", [("LENS-2.00", 1)], mode="Order")
        self.run_pass("2026-10-01", 14)
        s.sale("O2", "C1", "2026-10-02", [("SOAP", 1)], mode="Order", changes="O1")
        s.customer("C2")
        s.sale("S2", "C2", "2026-12-14", [("PILLS", 1)])                     # the reads start a week before the newest sale
        self.assertEqual(self.run_pass("2026-12-15", 2)["failed"], 0)         # not updated: the record stays, nothing refused
        r = s.due()[("C1", "LENS-2.00")]
        self.assertEqual(r["workflow_state"], rpt.WAITING)
        s.not_updated = False
        self.run_pass("2026-12-15", 14)
        self.assertEqual(r["workflow_state"], rpt.WAITING)
        self.run_pass("2026-12-16", 2)
        self.assertEqual((r["workflow_state"], r["closed_why"]), (rpt.CLOSED, rpt.CHANGED))

    def test_a_record_whose_newer_order_was_refused_waits_for_the_next_pass_and_is_never_closed(self):
        s = self.shop
        s.sale("O1", "C1", "2026-12-14", [("PILLS", 1)], mode="Order")
        self.run_pass("2026-12-14", 11)
        r = s.due()[("C1", "PILLS")]
        s.sale("O2", "C1", "2026-12-14", [("PILLS", 3)], time="12:00:00", mode="Order", changes="O1")
        s.fail_write = (lambda b: b.get("last_sale") == "O2", app.TenantError("PUT -> TimeoutError"))
        self.run_pass("2026-12-14", 14)
        self.assertEqual((r["workflow_state"], r["last_sale"]), (rpt.WAITING, "O1"))
        self.run_pass("2026-12-14", 15)
        self.assertEqual((r["workflow_state"], r["last_sale"], r["units"]), (rpt.WAITING, "O2", 3.0))

    def test_a_record_at_a_step_the_retailer_added_closes_at_night_where_the_step_has_the_apps_close(self):
        s = self.shop
        s.added = {("Called", rpt.CLOSED): "Close"}
        s.sale("O1", "C1", "2026-12-14", [("PILLS", 1)], mode="Order")
        self.run_pass("2026-12-14", 11)
        r = s.due()[("C1", "PILLS")]
        r["workflow_state"] = "Called"
        s.sale("O2", "C1", "2026-12-14", [("SOAP", 1)], time="12:00:00", mode="Order", changes="O1")
        self.run_pass("2026-12-14", 14)
        self.assertEqual(r["workflow_state"], "Called")
        self.run_pass("2026-12-15", 2)
        self.assertEqual((r["workflow_state"], r["closed_why"]), (rpt.CLOSED, rpt.CHANGED))

    def test_a_variant_takes_its_templates_days(self):
        self.shop.sale("S1", "C1", "2026-12-01", [("LENS-2.00", 1)])
        self.run_pass("2026-12-02")
        self.assertEqual(self.shop.due()[("C1", "LENS-2.00")]["due_on"], "2027-03-01")

    def test_due_soon_turns_due_and_one_reminder_goes_on_the_channel_agreed_with_no_item(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])          # due 2026-12-17
        self.shop.consent("C1", "SMS")
        self.shop.consent("C1", "Email", "Withdrawn")
        out = self.run_pass("2026-12-15")
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual(r["workflow_state"], rpt.DUE_STATE)
        (rem,) = self.shop.reminders()
        self.assertEqual((rem["customer"], rem["channels"], rem["mobile"], rem["email"], rem["store"], rem["date"]),
                         ("C1", "SMS", "+1 555 0101", "", "Store A", "2026-12-15"))
        self.assertFalse({"item", "item_code", "item_name", "units"} & set(rem))
        self.assertEqual((r["reminder"], out["reminders"]), (rem["name"], 1))
        self.run_pass("2026-12-15", 14)                                    # later the same day: no second reminder
        self.run_pass("2026-12-16")                                       # the next day: the record is already on one
        self.assertEqual(len(self.shop.reminders()), 1)

    def test_one_reminder_a_customer_a_day_even_when_a_second_item_turns_due_later(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "SMS")
        self.run_pass("2026-12-15", 10)
        self.shop.records["RPT-9"] = {"name": "RPT-9", "_dt": rpt.DUE, "customer": "C1", "item": "LENS-2.00", "store": "Store A",
                                      "due_on": "2026-12-16", "bought_at": "2026-09-17 10:00:00", "reminder": "",
                                      "workflow_state": rpt.DUE_STATE}
        self.assertEqual(self.run_pass("2026-12-15", 14).get("already_today"), 1)
        self.assertEqual((len(self.shop.reminders()), self.shop.records["RPT-9"]["reminder"]), (1, ""))
        self.run_pass("2026-12-16", 10)                                    # the next day it goes on a reminder of its own
        self.assertEqual((len(self.shop.reminders()), bool(self.shop.records["RPT-9"]["reminder"])), (2, True))

    def test_an_email_only_consent_puts_no_mobile_on_the_reminder(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "Email")
        self.run_pass("2026-12-15")
        (rem,) = self.shop.reminders()
        self.assertEqual((rem["channels"], rem["mobile"], rem["email"]), ("Email", "", "c1@example.com"))

    def test_no_reminder_without_consent_or_an_address_but_the_store_still_has_its_list(self):
        self.shop.customer("C2", phone="+1 555 0102")
        self.shop.customer("C3", phone="")
        self.shop.customer("C4", phone="+1 555 0104")
        for c in ("C1", "C2", "C3", "C4"):
            self.shop.sale(f"S{c}", c, "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "SMS", "Given", "2026-11-01 10:00:00")
        self.shop.consent("C1", "SMS", "Withdrawn", "2026-12-01 10:00:00")    # the newest decides
        self.shop.consent("C3", "WhatsApp")                                    # agreed, but no number
        self.shop.consent("C4", "SMS")
        self.run_pass("2026-12-14", 20)                                        # after hours: the list alone
        self.shop.customers["C4"]["disabled"] = 1                              # switched off once it was on the list
        out = self.run_pass("2026-12-15")
        self.assertEqual(self.shop.reminders(), [])
        self.assertEqual({k: out[k] for k in ("no_consent", "no_address", "disabled")},
                         {"no_consent": 2, "no_address": 1, "disabled": 1})
        self.assertTrue(all(r["workflow_state"] == rpt.DUE_STATE for r in self.shop.due().values()))

    def test_a_disabled_customer_gets_no_record_and_an_erased_one_does_not_come_back(self):
        s = self.shop
        s.customer("C2", phone="+1 555 0102", disabled=1)
        s.sale("S1", "C1", "2026-12-13", [("PILLS", 1)])
        s.sale("S2", "C2", "2026-12-13", [("PILLS", 1)], store="Store B")
        out = self.run_pass("2026-12-15")
        self.assertEqual((sorted(s.due()), out["made"], out["disabled_customers"]), ([("C1", "PILLS")], 1, 1))
        s.customers["C1"].update(disabled=1, custom_phone_no="", custom_email="")      # Erase personal data, and the record deleted
        s.records.clear()
        for hour in (11, 12):
            self.run_pass("2026-12-15", hour)
        self.assertEqual(s.due(), {})
        s.customers["C1"]["disabled"] = 0
        self.run_pass("2026-12-15", 13)
        self.assertEqual(sorted(s.due()), [("C1", "PILLS")])

    def test_a_disabled_customers_record_is_not_started_again_by_a_late_sale(self):
        s = self.shop
        s.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.run_pass("2026-12-10", 20)
        s.sale("S2", "C1", "2026-12-09", [("PILLS", 1)])
        s.customers["C1"]["disabled"] = 1
        self.run_pass("2026-12-11", 20)
        r = s.due()[("C1", "PILLS")]
        self.assertEqual((r["last_sale"], r["due_on"]), ("S1", "2026-12-17"))

    def test_a_customer_disabled_after_the_sale_never_reaches_the_call_list(self):
        s = self.shop
        s.customer("C2", phone="+1 555 0102")
        s.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        s.sale("S2", "C2", "2026-11-17", [("PILLS", 1)])
        self.run_pass("2026-12-01", 20)
        s.customers["C1"]["disabled"] = 1
        self.run_pass("2026-12-15", 20)
        self.assertEqual({c: r["workflow_state"] for (c, _), r in s.due().items()}, {"C1": rpt.WAITING, "C2": rpt.DUE_STATE})

    def test_the_due_list_says_what_each_customer_said_no_to(self):
        s = self.shop
        for c in ("C2", "C3", "C4", "C5"):
            s.customer(c, phone="+1 555 0102")
        for n, c in enumerate(("C1", "C2", "C3", "C4", "C5")):
            s.sale(f"S{n}", c, "2026-11-17" if c != "C5" else "2026-12-10", [("PILLS", 1)], store="Store B" if c == "C2" else "Store A")
        s.consent("C1", "SMS")                                                        # a yes, and no word on calls
        s.consent("C2", "Phone call", "Withdrawn")
        s.consent("C2", "SMS", "Withdrawn")
        s.consent("C2", "Email", "Withdrawn", purpose="Offers and news")             # another purpose
        s.consent("C3", "Phone call", "Withdrawn", "2026-11-01 10:00:00")
        s.consent("C3", "Phone call", "Given", "2026-12-01 10:00:00")                # a newer yes, after a merge of two customers
        s.consent("C5", "Phone call", "Withdrawn")                                    # waiting: not on the staff's list yet
        out = self.run_pass("2026-12-15", 20)                                          # after the reminders' hours too
        said = lambda: {c: r.get(rpt.SAID_NO) or "" for (c, _), r in s.due().items()}  # noqa: E731
        self.assertEqual(said(), {"C1": "", "C2": "Phone call, SMS", "C3": "", "C4": "", "C5": ""})
        self.assertEqual(out["said_no"], 1)
        before = len(s.writes)
        self.run_pass("2026-12-15", 21)
        self.assertEqual(len(s.writes), before)                                       # nothing changed: nothing written
        s.consents = [c for c in s.consents if c["customer"] != "C2"]                 # agreed again; C1 says no to calls
        s.consent("C2", "Phone call")
        s.consent("C1", "Phone call", "Withdrawn")
        self.run_pass("2026-12-15", 22)
        self.assertEqual((said()["C1"], said()["C2"]), ("Phone call", ""))
        self.assertEqual({r["workflow_state"] for (c, _), r in s.due().items() if c != "C5"}, {rpt.DUE_STATE})

    def test_a_record_at_a_step_the_retailer_added_says_it_too(self):
        s = self.shop
        s.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.run_pass("2026-12-15", 20)
        s.due()[("C1", "PILLS")]["workflow_state"] = "Called once"
        s.consent("C1", "Phone call", "Withdrawn")
        self.run_pass("2026-12-15", 21)
        self.assertEqual(s.due()[("C1", "PILLS")][rpt.SAID_NO], "Phone call")

    def test_consent_not_readable_leaves_what_the_list_says_and_a_site_not_updated_goes_on(self):
        s = self.shop
        s.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        s.consent("C1", "Phone call", "Withdrawn")
        s.no_said_no = True
        out = self.run_pass("2026-12-15")
        self.assertEqual((s.due()[("C1", "PILLS")]["workflow_state"], "said_no" in out), (rpt.DUE_STATE, False))
        s.no_said_no = False
        self.run_pass("2026-12-15", 11)
        s.consent_missing = True
        out = self.run_pass("2026-12-15", 12)
        self.assertEqual((s.due()[("C1", "PILLS")][rpt.SAID_NO], out["said_no"]), ("Phone call", "unreadable (404)"))

    def test_a_purpose_needing_no_consent_reaches_every_channel_with_an_address(self):
        self.shop.purposes[rpt.PURPOSE]["needs_no_consent"] = 1
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.run_pass("2026-12-15")
        (rem,) = self.shop.reminders()
        self.assertEqual((rem["channels"], rem["email"]), ("SMS, WhatsApp, Email", "c1@example.com"))

    def test_without_consent_installed_or_its_purpose_no_reminder_is_made(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "SMS")
        self.shop.consent_missing = True
        out = self.run_pass("2026-12-15")
        self.assertEqual((self.shop.reminders(), out["consent"][:10]), ([], "unreadable"))
        self.shop.consent_missing, self.shop.purposes = False, {}
        out = self.run_pass("2026-12-15")
        self.assertEqual((self.shop.reminders(), out["consent"][:10]), ([], "no purpose"))

    def test_reminders_wait_for_the_sites_working_hours(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "SMS")
        self.assertEqual(self.run_pass("2026-12-15", 6)["reminders"], "not_the_hours")
        self.assertEqual(self.shop.reminders(), [])
        self.shop.zone = "Asia/Kolkata"                                   # 06:00 UTC is 11:30 there
        self.assertEqual(self.run_pass("2026-12-15", 6)["reminders"], 1)

    def test_a_record_past_its_date_gets_no_reminder_and_lapses_after_thirty_days(self):
        self.shop.sale("S1", "C1", "2026-11-01", [("PILLS", 1)])          # due 2026-12-01
        self.shop.consent("C1", "SMS")
        self.run_pass("2026-12-02")
        self.assertEqual((self.shop.due()[("C1", "PILLS")]["workflow_state"], self.shop.reminders()),
                         (rpt.DUE_STATE, []))
        self.run_pass("2026-12-31")
        self.assertEqual(self.shop.due()[("C1", "PILLS")]["workflow_state"], rpt.DUE_STATE)
        self.run_pass("2027-01-01")
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual((r["workflow_state"], r["closed_why"]), (rpt.CLOSED, rpt.LAPSED))

    def test_a_newer_sale_moves_it_back_to_waiting_from_done_with_its_reminder_cleared(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "SMS")
        self.run_pass("2026-12-15")
        name = self.shop.due()[("C1", "PILLS")]["name"]
        self.shop.records[name].update(workflow_state=rpt.DONE, modified_by="staff@shop.example")   # the staff's step
        self.shop.sale("S2", "C1", "2026-12-16", [("PILLS", 3)], store="Store B")
        self.run_pass("2026-12-17")
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual((r["name"], r["workflow_state"], r["reminder"], r["last_sale"], r["store"], r["due_on"]),
                         (name, rpt.WAITING, "", "S2", "Store B", "2027-03-16"))

    def test_an_older_sale_read_again_moves_nothing(self):
        self.shop.sale("S2", "C1", "2026-12-10", [("PILLS", 1)], time="15:00:00")
        self.run_pass("2026-12-11")
        self.shop.sale("S1", "C1", "2026-12-10", [("PILLS", 5)], time="09:00:00")   # an earlier sale, read late
        self.run_pass("2026-12-11")
        self.assertEqual(self.shop.due()[("C1", "PILLS")]["last_sale"], "S2")

    def test_a_return_takes_its_units_off_and_all_of_them_closes_it(self):
        self.shop.sale("S1", "C1", "2026-12-01", [("PILLS", 3)])
        self.run_pass("2026-12-02")
        self.shop.sale("R1", "C1", "2026-12-03", [("PILLS", -1)], ret="S1")
        self.run_pass("2026-12-04")
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual((r["returned"], r["due_on"], r["workflow_state"]), (1.0, "2027-01-30", rpt.WAITING))
        self.run_pass("2026-12-04")                                       # read twice, counted once
        self.assertEqual(self.shop.due()[("C1", "PILLS")]["returned"], 1.0)
        self.shop.sale("R2", "C1", "2026-12-05", [("PILLS", -2)], ret="S1")
        self.run_pass("2026-12-06")
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual((r["returned"], r["workflow_state"], r["closed_why"]), (3.0, rpt.CLOSED, rpt.RETURNED))

    def test_the_reads_windows_a_week_before_the_newest_followed_else_180_days_and_never_the_walk_in(self):
        self.shop.sale("S1", "C1", "2026-12-01", [("PILLS", 1)])
        self.run_pass("2026-12-02")
        first = [c for c in self.shop.calls if c[0] == "rows" and c[1] == "POS Invoice"]
        self.assertIn(["posting_date", ">=", "2026-06-05"], first[0][2])
        self.assertIn(["customer", "not in", ["Cash B", "Walk-in"]], first[0][2])
        self.shop.calls.clear()
        self.run_pass("2026-12-03")
        sales = [c for c in self.shop.calls if c[0] == "rows" and c[1] == "POS Invoice"]
        windows = {tuple(f) for c in sales for f in c[2] if f[0] == "posting_date"}
        items = {tuple(f[3]) for c in sales for f in c[2] if len(f) == 4}
        self.assertEqual(windows, {("posting_date", ">=", "2026-11-24"), ("posting_date", ">=", "2026-06-06")})
        self.assertEqual(items, {("PILLS",), ("LENS", "LENS-2.00")})

    def test_a_sale_already_thirty_days_past_its_date_makes_no_record(self):
        self.shop.sale("S1", "C1", "2026-09-01", [("PILLS", 1)])          # due 2026-10-01
        self.run_pass("2026-12-02")
        self.assertEqual(self.shop.due(), {})

    def test_a_refused_write_is_counted_and_the_rest_go_on(self):
        self.shop.customer("C2", phone="+1 555 0102")
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.sale("S2", "C2", "2026-11-17", [("PILLS", 1)])
        self.run_pass("2026-12-02")
        self.shop.refuse.add(self.shop.due()[("C1", "PILLS")]["name"])
        out = self.run_pass("2026-12-15", 6)
        self.assertEqual((out["failed"], out["dated"]), (1, 1))
        self.assertEqual(self.shop.due()[("C2", "PILLS")]["workflow_state"], rpt.DUE_STATE)

    # ---- *Lasts* put right -------------------------------------------------------------------------------------------

    def lasts(self, days, item="PILLS"):
        next(i for i in self.shop.items if i["name"] == item)[rpt.field()] = days

    def test_a_mistyped_lasts_put_right_dates_a_waiting_record_again_and_reminds_on_the_right_day(self):
        """30 typed as 300: put right before the date, the customer is reminded when the pack runs out."""
        self.lasts(300)
        self.shop.consent("C1", "SMS")
        self.shop.sale("S1", "C1", "2026-12-01", [("PILLS", 2)])
        self.shop.sale("R1", "C1", "2026-12-01", [("PILLS", -1)], ret="S1")
        self.run_pass("2026-12-02")
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual((r["due_on"], r["days_per_unit"]), ("2027-09-27", 300))
        self.lasts(30)
        self.assertEqual(self.run_pass("2026-12-03")["redated"], 1)
        self.assertEqual((r["due_on"], r["days_per_unit"], r["workflow_state"]), ("2026-12-31", 30, rpt.WAITING))
        self.assertEqual(self.run_pass("2026-12-04")["redated"], 0)           # written once
        self.run_pass("2026-12-28")
        self.assertEqual([x["date"] for x in self.shop.reminders()], ["2026-12-28"])

    def test_a_record_due_too_soon_and_not_reminded_goes_back_to_waiting_and_is_reminded_when_it_is_due(self):
        """30 typed as 3 and put right the next day, before anyone was told: no reminder now, one on the right day."""
        self.lasts(3)
        self.shop.consent("C1", "SMS")
        self.shop.sale("S1", "C1", "2026-12-01", [("PILLS", 1)])
        self.run_pass("2026-12-02", 6)                                       # before the reminders' hours
        r = self.shop.due()[("C1", "PILLS")]
        self.assertEqual((r["workflow_state"], r["due_on"]), (rpt.DUE_STATE, "2026-12-04"))
        self.lasts(30)
        self.run_pass("2026-12-02", 10)
        self.assertEqual((r["workflow_state"], r["due_on"], r[rpt.MARK], self.shop.reminders()),
                         (rpt.WAITING, "2026-12-31", None, []))
        self.run_pass("2026-12-28", 10)
        self.assertEqual((r["workflow_state"], len(self.shop.reminders())), (rpt.DUE_STATE, 1))

    def test_a_record_reminded_done_or_closed_never_changes_when_lasts_does(self):
        self.lasts(3)
        for c in ("C1", "C2", "C3"):
            self.shop.customer(c, phone="+1 555 0101")
            self.shop.sale(f"S{c}", c, "2026-12-01", [("PILLS", 1)])
        self.shop.consent("C1", "SMS")
        self.run_pass("2026-12-02")
        due = self.shop.due()
        due[("C2", "PILLS")].update(workflow_state=rpt.DONE)
        due[("C3", "PILLS")].update(workflow_state=rpt.CLOSED, closed_why=rpt.RETURNED)
        self.assertTrue(due[("C1", "PILLS")]["reminder"])
        before = {k: dict(v) for k, v in due.items()}
        self.lasts(30)
        self.assertEqual(self.run_pass("2026-12-03")["redated"], 0)
        self.assertEqual({k: dict(v) for k, v in self.shop.due().items()}, before)

    def test_a_change_that_touches_many_records_is_written_over_several_passes(self):
        self.lasts(3)
        for i, day in enumerate(("2026-12-02", "2026-12-01", "2026-12-02")):
            self.shop.customer(f"C{i}")
            self.shop.sale(f"S{i}", f"C{i}", day, [("PILLS", 1)])
        self.run_pass("2026-12-02", 6)
        self.lasts(30)
        old, app.REDATED = app.REDATED, 2
        try:
            self.assertEqual(self.run_pass("2026-12-02", 6)["redated"], 2)
            self.assertEqual(self.shop.due()[("C1", "PILLS")]["due_on"], "2026-12-31")
            self.assertEqual(self.run_pass("2026-12-02", 6)["redated"], 1)
        finally:
            app.REDATED = old

    def test_two_items_corrected_and_one_item_corrected_twice_each_reach_every_record(self):
        self.shop.item("DROPS", 7)
        for c in ("C2", "C3"):
            self.shop.customer(c)
        self.shop.sale("S1", "C1", "2026-12-01", [("PILLS", 1), ("DROPS", 2)])
        self.run_pass("2026-12-02")
        self.lasts(60)
        self.shop.sale("S2", "C2", "2026-12-02", [("PILLS", 1)])
        self.shop.refuse.add(self.shop.due()[("C1", "PILLS")]["name"])       # so the item's records hold 30 and 60
        self.run_pass("2026-12-03")
        self.shop.refuse.clear()
        self.lasts(90)
        self.lasts(14, "DROPS")
        self.shop.sale("S3", "C3", "2026-12-03", [("PILLS", 1)])
        self.run_pass("2026-12-04")
        self.assertEqual({k: r["due_on"] for k, r in self.shop.due().items()},
                         {("C1", "PILLS"): "2027-03-01", ("C2", "PILLS"): "2027-03-02", ("C3", "PILLS"): "2027-03-03",
                          ("C1", "DROPS"): "2026-12-29"})

    def test_a_variant_follows_its_templates_new_lasts_and_an_item_no_longer_marked_keeps_its_dates(self):
        self.shop.sale("S1", "C1", "2026-12-01", [("LENS-2.00", 1), ("PILLS", 1)])
        self.run_pass("2026-12-02")
        self.shop.items[1][rpt.field()] = 60
        self.lasts(0)
        self.run_pass("2026-12-03")
        due = self.shop.due()
        self.assertEqual((due[("C1", "LENS-2.00")]["due_on"], due[("C1", "PILLS")]["due_on"]), ("2027-01-30", "2026-12-31"))

    # ---- a step the retailer added -----------------------------------------------------------------------------------

    def at_added(self, state, **more):
        self.shop.sale("S1", "C1", "2026-11-01", [("PILLS", 1)])             # due 2026-12-01
        self.run_pass("2026-12-02", 6)
        r = self.shop.due()[("C1", "PILLS")]
        r.update(workflow_state=state, modified_by="staff@shop.example", **more)
        return r

    def test_a_record_at_a_step_the_retailer_added_lapses_and_a_new_sale_moves_it_on_as_any_other(self):
        self.shop.added = {("Called", rpt.CLOSED): "Close", ("Called", rpt.WAITING): "Bought again"}
        r = self.at_added("Called")
        self.run_pass("2026-12-31", 6)
        self.assertEqual(r["workflow_state"], "Called")
        self.run_pass("2027-01-01", 6)
        self.assertEqual((r["workflow_state"], r["closed_why"]), (rpt.CLOSED, rpt.LAPSED))
        r.update(workflow_state="Called", closed_why="")
        self.shop.sale("S2", "C1", "2027-01-02", [("PILLS", 1)])
        self.run_pass("2027-01-03", 6)
        self.assertEqual((r["workflow_state"], r["last_sale"]), (rpt.WAITING, "S2"))

    def test_a_record_the_retailer_moves_on_after_closed_stays_finished_and_a_reopened_one_lapses_again(self):
        self.shop.added = {("Filed", rpt.CLOSED): "Close"}
        r = self.at_added("Filed", closed_why=rpt.LAPSED)
        self.shop.writes.clear()
        self.run_pass("2027-01-04", 6)
        self.assertEqual((r["workflow_state"], self.shop.writes), ("Filed", []))
        r.update(workflow_state=rpt.DUE_STATE)                               # the retailer's own step back
        self.run_pass("2027-01-05", 6)
        self.assertEqual(r["workflow_state"], rpt.CLOSED)

    def test_a_step_the_site_refuses_leaves_the_record_where_it_is(self):
        r = self.at_added("Called")                                          # no Close row from the retailer's step
        self.assertEqual(self.run_pass("2027-01-05", 6)["failed"], 1)
        self.assertEqual((r["workflow_state"], r.get("closed_why")), ("Called", None))
        self.shop.writes.clear()
        self.assertEqual(self.run_pass("2027-01-10", 6)["failed"], 0)        # asked for a week, never for good
        self.assertEqual(self.shop.writes, [])
        self.shop.added = {("Called", rpt.CLOSED): "Close"}                  # the retailer adds the row a month later
        self.run_pass("2027-02-10", 6)
        self.assertEqual(r["workflow_state"], "Called")
        self.run_pass("2027-02-11", 2)                                       # the night's pass asks for every one
        self.assertEqual((r["workflow_state"], r["closed_why"]), (rpt.CLOSED, rpt.LAPSED))

    def test_an_item_whose_lasts_is_emptied_reminds_nobody(self):
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.shop.consent("C1", "SMS")
        self.run_pass("2026-12-15", 6)
        self.lasts(0)
        self.run_pass("2026-12-15", 10)
        self.assertEqual((self.shop.reminders(), self.shop.due()[("C1", "PILLS")]["workflow_state"]), ([], rpt.DUE_STATE))

    # ---- the address's length ----------------------------------------------------------------------------------------

    def test_no_request_line_is_over_what_a_site_takes(self):
        """Fifty items with codes of 63 letters, 120 customers with Arabic names and 300 tills with a walk-in each: every
        read stays under 4,094 bytes and every customer has their record."""
        s, sent = self.shop, []
        codes = [f"{i:02}-" + "X" * 60 for i in range(50)]
        for c in codes:
            s.item(c, 30)
        s.profiles += [{"name": f"T{i}", "customer": f"Walk-in customer {i:03}"} for i in range(300)]
        s.sale("W", "Walk-in customer 007", "2026-12-01", [(codes[0], 1)])
        for i in range(120):
            s.customer(f"عميل المتجر الكبير رقم {i:03}", phone="+1 555 0101")
            s.sale(f"ACC-PSINV-2026-{i:05}", f"عميل المتجر الكبير رقم {i:03}", "2026-11-17", [(codes[i % 50], 1)])
            s.sale(f"ACC-PSINV-RET-{i:05}", f"عميل المتجر الكبير رقم {i:03}", "2026-11-18", [("SOAP", 1)])
        for i in range(150):                                              # and 150 orders changed at the till in the week
            s.sale(f"ACC-PSINV-ORD-{i:05}", "C1", "2026-12-14", [("SOAP", 1)], mode="Order", changes=f"ACC-PSINV-OLD-{i:05}")
        s.consent("C1", "SMS")
        door, read = app.Tenant("https://shop.example", "k", "s"), s.rows

        def rows(doctype, fields, filters, order_by="", limit=0, group_by=""):
            mine, got = app.Tenant("https://shop.example", "k", "s"), []
            mine._data = lambda m, path, body=None, query=None, kind=dict: got.append(mine._url(path, query)) or []
            mine.rows(doctype, fields, filters, order_by, limit, group_by)
            sent.extend(got)
            return read(doctype, fields, filters, order_by, limit, group_by)
        s.rows = rows
        self.assertEqual(self.run_pass("2026-12-15")["made"], 120)
        self.assertEqual(sum(r["workflow_state"] == rpt.DUE_STATE for r in s.due().values()), 120)
        self.assertLess(max(len(u) - len(door.base) for u in sent) + len("GET  HTTP/1.1"), 4094)

    ADMIN = "administrator@shop.example"

    def due_soon(self):
        """A record the service turns Due: bought 28 days back, 1 x 30 days."""
        self.shop.sale("S1", "C1", "2026-11-17", [("PILLS", 1)])
        self.run_pass("2026-12-02")
        return self.shop.due()[("C1", "PILLS")]

    def test_the_service_takes_a_step_in_two_writes_the_mark_then_the_step(self):
        r = self.due_soon()
        self.shop.writes.clear()
        self.assertEqual(self.run_pass("2026-12-15", 6)["dated"], 1)
        self.assertEqual([w[3] for w in self.shop.writes if w[0] == "update"],
                         [{rpt.MARK: "Due soon"}, {"workflow_state": rpt.DUE_STATE, rpt.MARK: None}])
        self.assertEqual((r["workflow_state"], r[rpt.MARK], r["modified_by"]),
                         (rpt.DUE_STATE, None, "pp_rpt@integration.example"))

    def test_every_service_step_meets_its_condition_bought_again_and_close_too(self):
        r = self.due_soon()
        self.run_pass("2026-12-15", 6)                                     # Due soon
        self.shop.sale("S2", "C1", "2026-12-16", [("PILLS", 1)])
        self.run_pass("2026-12-17", 6)                                     # Bought again
        self.assertEqual((r["workflow_state"], r["last_sale"], r[rpt.MARK]), (rpt.WAITING, "S2", None))
        self.shop.sale("R2", "C1", "2026-12-18", [("PILLS", -1)], ret="S2")
        self.run_pass("2026-12-19", 6)                                     # Close, Returned
        self.assertEqual((r["workflow_state"], r["closed_why"], r[rpt.MARK]), (rpt.CLOSED, rpt.RETURNED, None))

    def test_no_person_takes_a_service_step(self):
        """The Administrator holds every role: offered no service step, with a mark of their own or without."""
        r = self.due_soon()
        self.shop.user = self.ADMIN
        for frm, to in service_moves():
            for mark in (None, rpt.STEPS[to]):
                rec = dict(r, workflow_state=frm, **{rpt.MARK: mark}, modified_by=self.ADMIN)   # a person's own save
                self.assertFalse(step_allowed(rec, to), (frm, to, mark))
        for to in (rpt.DUE_STATE, rpt.CLOSED):                             # by the record API, as Desk's Actions save
            with self.assertRaises(app.TenantError):
                self.shop.update(rpt.DUE, r["name"], {"workflow_state": to})
        self.shop.update(rpt.DUE, r["name"], {rpt.MARK: "Due soon"})
        with self.assertRaises(app.TenantError):
            self.shop.update(rpt.DUE, r["name"], {"workflow_state": rpt.DUE_STATE})
        self.assertEqual(r["workflow_state"], rpt.WAITING)

    def test_the_older_app_user_address_meets_the_condition(self):
        self.shop.user = "pp_rpt@integration.invalid"
        r = self.due_soon()
        self.run_pass("2026-12-15", 6)
        self.assertEqual(r["workflow_state"], rpt.DUE_STATE)

    def test_a_step_lost_after_its_mark_is_taken_by_the_next_pass(self):
        r = self.due_soon()
        self.shop.fail_write = (lambda b: "workflow_state" in b, app.TenantError("PUT -> HTTP 502", 502))
        self.assertEqual(self.run_pass("2026-12-15", 6)["failed"], 1)
        self.assertEqual((r["workflow_state"], r[rpt.MARK]), (rpt.WAITING, "Due soon"))
        self.assertEqual(self.run_pass("2026-12-15", 7)["dated"], 1)
        self.assertEqual((r["workflow_state"], r[rpt.MARK]), (rpt.DUE_STATE, None))

    def test_a_mark_left_whose_step_is_no_longer_due_is_cleared_by_the_next_write(self):
        r = self.due_soon()
        self.shop.fail_write = (lambda b: "workflow_state" in b, app.TenantError("PUT -> HTTP 502", 502))
        self.run_pass("2026-12-15", 6)
        self.shop.sale("S2", "C1", "2026-12-15", [("PILLS", 2)])            # bought again before the next pass
        self.run_pass("2026-12-16", 6)
        self.assertEqual((r["workflow_state"], r["last_sale"], r[rpt.MARK]), (rpt.WAITING, "S2", None))
        self.shop.user = self.ADMIN
        self.assertFalse(step_allowed(r, rpt.DUE_STATE))

    def test_a_site_still_on_the_listed_version_is_moved_in_one_write(self):
        self.shop.listed = True
        r = self.due_soon()
        self.shop.writes.clear()
        self.assertEqual(self.run_pass("2026-12-15", 6)["dated"], 1)
        self.assertEqual([w[3] for w in self.shop.writes if w[0] == "update"], [{"workflow_state": rpt.DUE_STATE}])
        self.assertNotIn(rpt.MARK, r)

    def test_the_web_door_answers_health_and_nothing_else(self):
        svc = service(self.shop, at("2026-12-15"))
        self.assertEqual(svc.handle("GET", "/health", {}, b"")[0], 200)
        self.assertEqual(svc.handle("GET", "/", {}, b"")[0], 404)
        self.assertEqual(svc.handle("POST", "/rpt/anything", {}, b"")[0], 404)

    def test_the_library_copy_reads_its_own_names(self):
        svc = app.Service({"IVN_SHOP_URL": "https://shop.example", "IVN_SHOP_KEY": "k:s", "RPT_PREFIX": "IVENDNEXT RPT"},
                          tenant=self.shop)
        self.assertEqual((rpt.DUE, rpt.field(), svc.consent), ("IVENDNEXT RPT Item Due", "ivendnext_rpt_days",
                                                               "IVENDNEXT CNS"))
        rpt.use_prefix("PP RPT")
        with self.assertRaises(SystemExit):
            app.Service({"IVN_LIBRARY_APP": "ivendnext_rpt", "IVN_SHOPS_FILE": "/nonexistent"})


if __name__ == "__main__":
    unittest.main()

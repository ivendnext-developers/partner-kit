"""S92's service against a stand-in retailer and a stand-in Google: who gets a card and who does not, the scan row, the
sweep, a refused save, consent, the button and the member's page.

    python3 -m unittest discover -s samples/s92_loyalty_wallet_card/tests -p 'test_*.py'
"""

import base64
import contextlib
import datetime
import hashlib
import hmac
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.parse
import zipfile

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from standin import (CONSENT, LINK, NOTE, NUM, PURPOSE, SECRET, Google, Shop, app, details, said_nothing_of, service,  # noqa: E402
                     wlc)

NOW = datetime.datetime(2026, 12, 24, 13, 0, tzinfo=datetime.timezone.utc).timestamp()
DAY = 86400


def signed(raw: bytes, secret: str = SECRET) -> dict:
    ts = str(int(time.time()))
    return {"X-iVendNext-Timestamp": ts,
            "X-iVendNext-Signature": base64.b64encode(hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).digest()).decode()}


def press_body(*names) -> bytes:
    return json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": "maya@shop.example", "records": [
        {"doctype": "Customer", "name": n, "fields": {"name": n}} for n in names]}}).encode()


class Base(unittest.TestCase):
    def setUp(self):
        wlc.use_prefix("PP WLC")
        self.shop, self.google = Shop(), Google()
        self.addCleanup(self.shop.close)
        self.addCleanup(self.google.close)
        self.log = io.StringIO()
        out = contextlib.redirect_stdout(self.log)
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)
        self.at(NOW)

    def at(self, now: float, **conf):
        self.svc = service(self.shop, now, self.google, **conf)
        return self.svc

    def pass_(self, seconds: float = 900) -> dict:
        return self.svc.pass_all(seconds)[self.svc.site]

    def press(self, *names) -> dict:
        raw = press_body(*names)
        code, body, _ = app.handle(self.svc, "POST", "/wlc/send", signed(raw), raw)
        self.assertEqual(code, 200, body)
        return json.loads(body)["message"]

    def call(self, path: str, link: dict, svc=None) -> tuple[int, dict]:
        code, body, _ = app.handle(svc or self.svc, "POST", path, {}, json.dumps(link).encode())
        return code, json.loads(body)

    def file(self, link: dict, svc=None) -> tuple[int, bytes, dict]:
        return app.handle(svc or self.svc, "POST", "/wlc/apple", {}, urllib.parse.urlencode(link).encode())

    @property
    def fix(self) -> str:
        return self.shop.settings.get("what_to_fix") or ""


class PassTest(Base):
    def test_each_member_with_an_address_gets_one_card_and_one_mail(self):
        s = self.shop
        s.customer("Ann")
        s.customer("Bob")
        s.customer("Quick", custom_email="", email_id="quick@mail.example")      # Desk's quick box fills another field
        s.customer("Guest", custom_loyalty_member=0)
        s.customer("Gone", disabled=1)
        self.assertEqual(self.pass_()["sent"], 2)
        self.assertEqual([bool(s.number(n)) for n in ("Ann", "Bob", "Quick", "Guest", "Gone")], [True, True, False, False, False])
        self.assertEqual(sorted(m[0] for m in s.mails), ["ann@mail.example", "bob@mail.example"])
        self.assertEqual({m[1] for m in s.mails}, {s.customers["Ann"][LINK], s.customers["Bob"][LINK]})
        self.assertEqual({k: s.settings[k] for k in ("with_card", "waiting", "no_email")}, {"with_card": 2, "waiting": 0, "no_email": 1})
        self.assertRegex(s.number("Ann"), wlc.SHAPE)
        self.assertNotEqual(s.number("Ann"), s.number("Bob"))
        self.assertEqual((s.attach(s.number("Ann")), s.attach(s.number("Bob"))), (["Ann"], ["Bob"]))
        for _ in range(3):
            self.assertEqual((self.pass_()["sent"], len(s.mails), self.fix), (0, 2, ""))

    def test_nobody_is_sent_a_card_before_the_tick_nor_before_a_first_link_was_opened(self):
        s = self.shop
        s.customer("Ann")
        s.settings.update(send_cards=0, first_opened=None)
        self.pass_()
        self.assertEqual((s.mails, self.fix, s.settings["waiting"]), ([], "", 1))
        s.settings["send_cards"] = 1
        self.pass_()
        self.assertEqual((s.mails, self.fix), ([], app.OPEN_ONE))
        self.press("Ann")                                                # the administrator's own, while nothing is sent yet
        self.assertEqual(self.call("/wlc/open", s.link("Ann"))[1]["state"], "open")
        self.assertEqual(s.settings["first_opened"], "2026-12-24")
        s.customer("Bob")
        self.pass_()
        self.assertEqual(([m[0] for m in s.mails], self.fix), (["ann@mail.example", "bob@mail.example"], ""))

    def test_a_changed_card_mail_is_proved_again_before_anybody_else_is_sent_one(self):
        s = self.shop
        s.customer("Admin"), s.customer("Ann")
        self.pass_()
        early = s.link("Ann")
        s.notes[0]["modified"], s.broken_message = s.stamp(), True       # its message now has a fault: the site mails nobody
        s.customer("Bob")
        self.at(NOW + 30)
        for _ in range(3):
            self.pass_()
        self.assertEqual((s.number("Bob"), self.fix, s.settings["first_opened"], len(s.told)), ("", app.PROVE_AGAIN, None, 1))
        self.at(NOW + 60)
        self.assertEqual(self.call("/wlc/open", early)[0], 200)          # a card e-mail from before proves nothing
        self.press("Admin")
        self.assertEqual((s.settings["first_opened"], len(s.mails)), (None, 2))
        s.notes[0]["modified"], s.broken_message = s.stamp(), False      # the administrator puts it right, and presses at once
        self.at(NOW + 120)
        self.press("Admin")
        self.assertEqual(self.call("/wlc/open", s.link("Admin"))[0], 200)
        self.pass_(), self.pass_()
        self.assertEqual((bool(s.number("Bob")), self.fix, s.mails[-1][0]), (True, "", "bob@mail.example"))
        self.pass_()
        self.assertEqual(self.fix, "")

    def test_a_card_mail_changed_between_the_first_card_and_the_first_pass_is_proved_too(self):
        s = self.shop
        s.customer("Admin"), s.customer("Ann")
        s.settings.update(send_cards=0, first_opened=None)
        self.press("Admin")
        self.assertEqual(self.call("/wlc/open", s.link("Admin"))[0], 200)
        s.notes[0]["modified"], s.broken_message, s.settings["send_cards"] = s.stamp(), True, 1
        self.at(NOW + 60)
        self.pass_(), self.pass_()
        self.assertEqual((s.number("Ann"), self.fix), ("", app.PROVE_AGAIN))

    def test_a_card_mail_switched_off_while_a_pass_sends_leaves_nobody_without_one(self):
        s = self.shop
        for i in range(40):
            s.customer(f"M{i:02d}")
        save, count = s.save, [0]

        def then_off(doc):
            out = save(doc)
            count[0] += doc["doctype"] == "Customer"
            if count[0] == 20:
                s.notes[0].update(enabled=0, modified=s.stamp())
            return out
        s.save = then_off
        self.assertEqual(self.pass_()["sent"], 20)
        self.assertEqual((len(s.mails), sum(bool(c[NUM]) for c in s.customers.values())), (20, 20))
        self.pass_()
        self.assertIn("is switched off", self.fix)

    def test_a_long_list_with_few_consents_is_read_to_its_end_over_days(self):
        s = self.shop
        s.purposes = [{"name": "P", "needs_no_consent": 0}]
        s.settings["consent_purpose"] = "P"
        s.customer("Yes")
        s.consents = [{"customer": "Yes", "status": "Given", "purpose": "P", "channel": "Email", "modified": "1"}]
        for i in range(1100):
            s.customer(f"Asked nothing {i:04d}")
        for day in range(4):                                              # one pass a day: a day is too short for this list
            self.at(NOW + day * DAY)
            self.pass_()
        self.assertEqual([m[0] for m in s.mails], ["yes@mail.example"])

    def test_a_member_somebody_is_still_working_on_waits_one_pass(self):
        s = self.shop
        s.customer("Ann")
        self.pass_()
        s.customer("Bob")                                                 # joined at the till a moment ago
        self.assertEqual((self.pass_()["sent"], s.number("Bob")), (0, ""))
        s.customers["Bob"]["modified"] = s.stamp()                        # and the cashier has saved him again
        self.assertEqual(self.pass_()["sent"], 0)
        self.assertEqual((self.pass_()["sent"], bool(s.number("Bob"))), (1, True))

    def test_a_rush_of_new_members_is_all_served_the_same_day(self):
        s = self.shop
        self.pass_()
        for i in range(app.NEWEST + 150):
            s.customer(f"R{i:03d}")
        self.assertEqual([self.pass_()["sent"] for _ in range(4)], [0, 200, 150, 0])

    def test_a_record_put_right_is_tried_again_at_once(self):
        s = self.shop
        s.customer("Ann"), s.customer("Bob")
        s.refuse["Bob"] = "MandatoryError"
        self.pass_()
        self.assertIn("Customer Bob could not be saved", self.fix)
        s.refuse.clear()
        self.pass_()
        self.assertEqual(s.number("Bob"), "")                             # nobody has touched it yet: tomorrow's round
        s.customers["Bob"]["modified"] = s.stamp()                        # Open it in Desk and press Save
        self.pass_()
        self.pass_()
        self.assertEqual((bool(s.number("Bob")), self.fix, s.settings["not_saved"]), (True, "", 0))

    def test_a_site_where_nobody_has_begun_is_left_alone(self):
        s = self.shop
        for k in details():
            s.settings[k] = ""
        s.settings["send_cards"] = 0
        s.customer("Ann")
        self.assertEqual(self.pass_(), {"state": "not_started"})
        self.assertEqual((s.saves, len(s.calls)), ([], 1))               # an open form is never saved over

    def test_an_update_took_the_scan_row_and_the_next_pass_puts_it_back(self):
        s = self.shop
        s.customer("Ann")
        self.pass_()
        rows = s.control["search_sequence"]
        self.assertEqual([r["search_field"] for r in rows], ["item_code", "tax_id", NUM])
        self.assertEqual((rows[0]["name"], rows[1], rows[2]["enable_scan"], rows[2]["enable"]),
                         ("r1", {"name": "r2", "idx": 2, "search_criteria": "Customer", "search_field": "tax_id", "enable": 0, "enable_scan": 1}, 1, 0))
        s.control["search_sequence"] = rows[:2]
        self.assertEqual(s.attach(s.number("Ann")), [])
        self.pass_()
        self.assertEqual(s.attach(s.number("Ann")), ["Ann"])
        n = len(s.saves)
        self.pass_()
        self.assertEqual([d for d in s.saves[n:] if d["doctype"] == "Input Control"], [])       # once, not at each pass

    def test_an_administrators_change_to_the_control_made_meanwhile_is_kept(self):
        s = self.shop

        def meanwhile(_name):
            s.control["search_sequence"].append({"name": "r3", "search_criteria": "Customer", "search_field": "mobile_no", "enable_scan": 1})
            s.control["modified"] = s.stamp()
        s.before_save = meanwhile
        self.pass_()
        self.assertEqual([r["search_field"] for r in s.control["search_sequence"]], ["item_code", "tax_id", "mobile_no"])
        self.pass_()
        self.assertEqual([r["search_field"] for r in s.control["search_sequence"]], ["item_code", "tax_id", "mobile_no", NUM])

    def test_what_stops_a_card_from_working_is_said_and_nothing_is_sent(self):
        s = self.shop
        s.customer("Ann")

        def note(**kw):
            return [dict(NOTE, **kw)]
        for what, change, said in (
                ("the name", lambda: s.settings.update(card_name=""), "Fill in Name on the card."),
                ("no wallet", lambda: s.settings.update({k: "" for k in details() if k.startswith(("apple", "google"))}), "Fill in the details of Apple Wallet"),
                ("half of Apple", lambda: s.settings.update(apple_key="", apple_team_id=""), "Apple Wallet: fill in Team ID and Certificate key."),
                ("a private logo", lambda: s.settings.update(logo="/private/files/a.png"), "Untick Private on the Logo's file"),
                ("a logo that is no PNG", lambda: s.settings.update(logo="/files/a.jpg"), "Attach the Logo as a PNG picture."),
                ("a logo nobody can open", lambda: s.settings.update(logo="/files/gone.png"), app.LOGO_AWAY),
                ("scanning off", lambda: s.retail.update(allow_customer_scanning=0), "In the Retail Setting, tick Allow Customer Scanning"),
                ("a scale label like a card", lambda: s.masks.append({"name": "Cheese", "start_sentinel": "wc"}), "The Barcode Mask Cheese starts with WC"),
                ("the row switched off", lambda: s.control["search_sequence"].append({"search_criteria": "Customer", "search_field": NUM, "enable_scan": 0}),
                 "tick Enable Search On Scan on the row Phone wallet card number"),
                ("no mail", lambda: s.notes.clear(), "Make the e-mail your members get"),
                ("the mail switched off", lambda: setattr(s, "notes", note(enabled=0)), "The Notification Your card is switched off"),
                ("no condition", lambda: setattr(s, "notes", note(condition="")), f'paste the Condition from the guide: doc.get("{LINK}")'),
                ("the other e-mail field", lambda: setattr(s, "notes", note(**{"recipients.receiver_by_document_field": "email_id"})), "Receiver By Document Field to custom_email"),
                ("another event", lambda: setattr(s, "notes", note(event="Save")), "Send Alert On to Value Change"),
                ("two mails", lambda: s.notes.append(dict(NOTE, name="Again")), "Two Notifications send the card e-mail")):
            with self.subTest(what):
                keep = (dict(s.settings), dict(s.retail), list(s.masks), json.loads(json.dumps(s.control)), [dict(n) for n in s.notes])
                change()
                self.pass_()
                self.assertIn(said, self.fix)
                self.assertEqual((s.number("Ann"), s.mails, s.told[-1]), ("", [], self.fix))
                told = len(s.told)
                self.pass_()
                self.assertEqual(len(s.told), told)                       # the same sentence is mailed once
                self.assertEqual((self.press("Ann")["level"], s.number("Ann")), ("warning", ""))
                s.settings.clear()
                s.settings.update(keep[0])
                s.retail, s.masks, s.control, s.notes = keep[1], keep[2], keep[3], keep[4]
        self.pass_()
        self.assertEqual((len(s.mails), self.fix), (1, ""))

    def test_an_apple_certificate_is_warned_about_a_month_before_and_stops_the_sending_when_it_ran_out(self):
        s = self.shop
        self.at(time.time())
        self.pass_()
        until = s.settings["apple_until"]
        self.assertEqual(self.fix, "")
        self.at(time.time() + 340 * DAY)
        s.customer("Ann")
        self.pass_(), self.pass_()
        self.assertIn(f"The Apple certificate runs out on {until}", self.fix)
        self.assertEqual(len(s.mails), 1)                                 # a warning stops nothing
        link = s.link("Ann")
        self.at(time.time() + 366 * DAY)
        s.customer("Bob")
        self.pass_()
        self.assertIn(f"The Apple certificate ran out on {until}", self.fix)
        self.assertEqual(len(s.mails), 1)
        self.assertEqual(self.call("/wlc/open", link), (200, {"state": "open", "name": "Club A", "apple": False, "google": True}))

    def test_a_pass_stops_at_its_time_and_the_next_one_goes_on_with_nobody_mailed_twice(self):
        s = self.shop
        for i in range(12):
            s.customer(f"M{i:02d}")
        clock = [0.0]
        self.svc.clock = lambda: clock[0]
        save = s.save

        def slow(doc):
            clock[0] += 5 if doc["doctype"] == "Customer" else 0
            return save(doc)
        s.save = slow
        self.assertEqual(self.pass_(60 + 30)["sent"], 10)                  # 30 seconds of work, 25 a call
        clock[0] = 0
        self.assertEqual(self.pass_()["sent"], 2)
        self.assertEqual((len({m[0] for m in s.mails}), len(s.mails)), (12, 12))

    def test_a_new_member_is_served_while_a_long_list_waits(self):
        s = self.shop
        for i in range(700):
            s.customer(f"Old{i:03d}")
        self.assertEqual(self.pass_()["sent"], app.MOST_SAVED)
        s.customer("New")
        self.assertEqual((self.pass_()["sent"], s.number("New")), (app.MOST_SAVED, ""))        # changed a moment ago: the next pass
        self.assertEqual((self.pass_()["sent"], bool(s.number("New")), len(s.mails)), (101, True, 701))

    def test_records_that_cannot_be_saved_hold_nobody_up_and_one_is_named(self):
        s = self.shop
        for i in range(20):
            s.customer(f"Good{i}")
        for i in range(90):                                                # newer than every good one
            s.customer(f"Bad{i:02d}")
            s.refuse[f"Bad{i:02d}"] = "MandatoryError"
        self.assertEqual(self.pass_()["sent"], 20)
        self.assertEqual((s.settings["not_saved"], s.settings["waiting"], s.settings["with_card"]), (90, 90, 20))
        self.assertRegex(self.fix, r"^90 customers could not be saved, Bad\d\d among them\. Open it in Desk, change any field and press Save: Desk says why\.$")
        self.assertEqual(len(s.told), 1)
        n = len(s.saves)
        s.customer("New")
        self.assertEqual(self.pass_()["sent"] + self.pass_()["sent"], 1)
        self.assertEqual(sum(d["docname"].startswith("Bad") for d in s.saves[n:]), 0)          # not again the same day
        self.at(NOW + DAY)
        s.refuse.clear()
        s.refuse["Bad07"] = "MandatoryError"
        self.assertEqual(self.pass_()["sent"], 89)
        self.assertEqual((self.fix, s.settings["not_saved"], len(s.told)),
                         ("Customer Bad07 could not be saved. Open it in Desk, change any field and press Save: Desk says why.", 1, 1))

    def test_a_broken_card_mail_leaves_nobody_with_a_number_and_is_said(self):
        s = self.shop
        for i in range(30):
            s.customer(f"M{i:02d}")
        s.broken_condition = True
        self.assertEqual(self.pass_()["sent"], 0)
        self.assertEqual((self.fix, [c for c in s.customers.values() if c[NUM] or c[LINK]], s.mails), (app.MAIL_BROKEN, [], []))
        self.assertEqual(sum(1 for d in s.saves if d["doctype"] == "Customer" and d[NUM]), app.FAULTS)      # it stopped
        s.broken_condition = False
        self.pass_(), self.pass_()
        self.assertEqual((len(s.mails), self.fix), (30, ""))

    def test_one_new_member_and_a_broken_card_mail_says_the_mail_not_the_member(self):
        s = self.shop
        s.customer("Ann")
        s.broken_condition = True
        self.pass_()
        self.assertEqual((self.fix, s.number("Ann")), (app.MAIL_BROKEN, ""))

    def test_a_save_that_broke_after_the_write_is_undone_and_only_its_own_number(self):
        s = self.shop
        s.customer("Ann")
        s.customer("Bob")
        s.after["Ann"] = "InvalidPhoneNumberError"
        self.pass_()
        self.assertEqual((s.number("Ann"), s.customers["Ann"][LINK], bool(s.number("Bob"))), ("", "", True))
        self.assertIn("Customer Ann could not be saved", self.fix)
        self.assertEqual(said_nothing_of(self.log.getvalue() + self.fix, s), [])

    def test_a_right_taken_away_is_said(self):
        s = self.shop
        self.pass_()
        s.customer("Ann")
        s.may_write = False
        self.pass_(), self.pass_()
        self.assertEqual((self.fix, s.number("Ann")), (app.MAY_NOT, ""))

    def test_a_member_changed_since_the_read_waits_and_a_managers_new_card_stays(self):
        s = self.shop
        s.customer("Ann")

        def pressed(_name):
            s.customers["Ann"].update({NUM: "WC" + "A" * 16, LINK: "the manager's", "modified": s.stamp()})
        s.before_save = lambda _n: None
        self.pass_()                                                       # the scan row
        s.customers["Ann"].update({NUM: "", LINK: ""})
        s.customers["Ann"]["modified"] = "2026-12-24 09:00:00.000000"
        s.before_save = pressed
        self.pass_()
        self.assertEqual((s.number("Ann"), self.fix), ("WC" + "A" * 16, ""))

    def test_consent_is_asked_only_where_a_purpose_is_named(self):
        s = self.shop
        for n in ("Yes", "No", "Changed", "Silent"):
            s.customer(n)
        s.purposes = [{"name": "Offers and news", "needs_no_consent": 0}]
        s.consents = [{"customer": c, "status": st, "purpose": "Offers and news", "channel": ch, "modified": m} for c, st, ch, m in (
            ("Yes", "Given", "Email", "1"), ("No", "Withdrawn", "Email", "1"), ("Changed", "Given", "Email", "1"),
            ("Changed", "Withdrawn", "Email", "2"), ("Silent", "Given", "SMS", "1"))]
        s.settings["consent_purpose"] = "Offers and news"
        self.assertEqual(self.pass_(), {"sent": 1, "no_consent": 3, "to_fix": False})
        self.assertEqual([m[0] for m in s.mails], ["yes@mail.example"])
        self.assertEqual(self.press("No"), {"title": "Phone wallet card", "body": app.NO_CONSENT, "level": "warning"})
        self.assertEqual(self.press("Yes")["level"], "success")
        s.no_consent_right = True
        self.pass_()
        self.assertEqual((self.fix, len(s.mails)), (app.CONSENT_UNREAD, 2))
        s.no_consent_right = False
        s.settings["consent_purpose"] = "Offers"
        self.pass_()
        self.assertEqual((self.fix, len(s.mails)), (app.NO_PURPOSE.format("Offers"), 2))
        s.settings["consent_purpose"] = "Offers and news"
        s.purposes[0]["needs_no_consent"] = 1
        self.pass_()
        self.assertEqual(len(s.mails), 5)
        self.assertEqual({c[1].split("/")[3] for c in s.calls if "CNS" in c[1]}, {PURPOSE, CONSENT})
        s.settings["consent_purpose"], n = "", len(s.calls)
        self.pass_()
        self.assertFalse([c for c in s.calls[n:] if "CNS" in c[1]])

    def test_members_without_consent_hold_nobody_up(self):
        s = self.shop
        s.purposes = [{"name": "P", "needs_no_consent": 0}]
        s.settings["consent_purpose"] = "P"
        s.customer("Yes")
        s.consents = [{"customer": "Yes", "status": "Given", "purpose": "P", "channel": "Email", "modified": "1"}]
        for i in range(1300):
            s.customer(f"Asked nothing {i:04d}")
        for _ in range(3):
            self.pass_()
        self.assertEqual([m[0] for m in s.mails], ["yes@mail.example"])


class SweepTest(Base):
    def test_an_erased_customer_and_one_who_left_lose_the_card_google_first(self):
        s, g = self.shop, self.google
        for n in ("Erased", "Left", "Stays"):
            s.customer(n)
        self.pass_()
        cards = {n: s.number(n) for n in s.customers}
        g.saved = set(cards.values())
        s.customers["Erased"].update(disabled=1, custom_email="", customer_name="")      # the till's erase: a direct write
        s.customers["Left"]["custom_loyalty_member"] = 0
        g.down = True
        self.pass_()
        self.assertEqual({n: bool(s.number(n)) for n in cards}, {"Erased": True, "Left": True, "Stays": True})   # asked again later
        g.down = False
        self.assertEqual(self.pass_()["taken_back"], 2)
        self.assertEqual({n: (bool(s.number(n)), bool(s.customers[n][LINK])) for n in cards},
                         {"Erased": (False, False), "Left": (False, False), "Stays": (True, True)})
        self.assertEqual(sorted(g.stopped), sorted([cards["Erased"], cards["Left"]]))
        self.assertEqual(len(s.mails), 3)                                                # taking a card back mails nobody
        self.assertNotIn("taken_back", self.pass_())
        s.customers["Erased"].update(disabled=0, custom_email="back@mail.example")
        self.pass_(), self.pass_()
        self.assertTrue(s.number("Erased") and s.number("Erased") != cards["Erased"])

    def test_an_erased_record_that_cannot_be_saved_keeps_a_number_that_opens_nothing_and_is_never_named(self):
        s = self.shop
        s.customer("Erased")
        self.pass_()
        link, number = s.link("Erased"), s.number("Erased")
        s.customers["Erased"]["disabled"] = 1
        s.refuse["Erased"] = "MandatoryError"
        self.assertEqual(self.pass_()["kept"], 1)
        self.assertEqual((self.fix, s.attach(number), self.call("/wlc/open", link)[0]), ("", [], 404))

    def test_google_turning_the_account_away_is_said_and_stops_no_apple_card(self):
        s, g = self.shop, self.google
        s.customer("Ann")
        for withdrawn, no_access in ((True, False), (False, True)):
            g.withdrawn, g.no_access = withdrawn, no_access
            self.pass_()
            self.assertEqual(self.fix, app.GOOGLE_REFUSES.format("cards@a.example"))
            g.withdrawn = g.no_access = False
            self.pass_()
            self.assertEqual(self.fix, "")
        self.assertEqual((len(s.mails), len(s.told), g.stopped), (1, 2, []))
        g.down = True
        self.pass_()
        self.assertEqual(self.fix, "")                                    # no answer is no refusal

    def test_nothing_is_taken_back_while_googles_own_details_need_a_fix(self):
        s = self.shop
        s.customer("Left")
        self.pass_()
        s.customers["Left"]["custom_loyalty_member"] = 0
        s.settings["google_key"] = "{"
        self.pass_()
        self.assertTrue(s.number("Left"))
        s.settings.update(google_key="", google_issuer_id="")
        self.pass_()
        self.assertFalse(s.number("Left"))


class PressTest(Base):
    def test_a_press_replaces_the_card_and_the_earlier_one_stops_at_once(self):
        s, g = self.shop, self.google
        s.customer("Ann")
        self.assertEqual(self.press("Ann"), {"title": "Phone wallet card", "body": app.SENT, "level": "success"})
        self.assertEqual(s.attach(s.number("Ann")), ["Ann"])              # it scans at once, not at the next pass
        old, link = s.number("Ann"), s.link("Ann")
        g.saved = {old}
        self.assertEqual(self.press("Ann")["body"], app.SENT + app.STOPPED)
        self.assertEqual((s.attach(old), s.attach(s.number("Ann")), g.stopped, len(s.mails)), ([], ["Ann"], [old], 2))
        self.assertEqual(self.call("/wlc/open", link), (404, {"state": "unknown"}))
        self.assertEqual(self.call("/wlc/open", s.link("Ann"))[0], 200)

    def test_two_presses_leave_one_card_that_works(self):
        s = self.shop
        s.customer("Ann")
        cards = []
        for _ in range(3):
            self.press("Ann")
            cards.append(s.number("Ann"))
        self.assertEqual([s.attach(c) for c in cards], [[], [], ["Ann"]])

    def test_google_not_answering_is_said_and_the_card_is_replaced_all_the_same(self):
        s, g = self.shop, self.google
        s.customer("Ann")
        self.press("Ann")
        old = s.number("Ann")
        for down, withdrawn in ((True, False), (False, True)):
            g.down, g.withdrawn = down, withdrawn
            self.assertEqual(self.press("Ann"), {"title": "Phone wallet card", "body": app.SENT + app.STOPPED + app.GOOGLE_STILL, "level": "warning"})
        self.assertEqual(s.attach(old), [])

    def test_each_refusal_says_what_to_do(self):
        s = self.shop
        s.customer("Quick", custom_email="")
        s.customer("Guest", custom_loyalty_member=0)
        s.customer("Off", disabled=1)
        self.assertEqual(self.press("Quick")["body"], app.NO_ADDRESS)
        self.assertEqual({self.press(n)["body"] for n in ("Guest", "Off", "Nobody")}, {app.NOT_A_MEMBER})
        self.assertEqual(s.mails, [])

    def test_a_press_the_record_refuses_says_truly_whether_the_earlier_card_works(self):
        s = self.shop
        s.customer("Ann")
        s.refuse["Ann"] = "MandatoryError"
        self.assertEqual(self.press("Ann")["body"], app.NOT_SAVED)                              # there was no earlier card
        s.refuse.clear()
        self.press("Ann")
        old = s.number("Ann")
        s.refuse["Ann"] = "InvalidEmailAddressError"
        said = self.press("Ann")
        self.assertEqual((said["body"], said["level"], s.attach(old)), (app.NOT_SAVED + " The earlier card still works at the till.", "warning", ["Ann"]))
        s.refuse.clear()
        s.after["Ann"] = "InvalidPhoneNumberError"
        self.assertEqual((self.press("Ann")["body"], s.attach(old), s.number("Ann")), (app.NOT_SAVED + app.STOPPED, [], ""))
        self.assertEqual(said_nothing_of(self.log.getvalue(), s), [])

    def test_only_the_kind_of_a_refusal_is_kept(self):
        s = self.shop
        ann = s.customer("Ann")
        s.refuse["Ann"] = "InvalidEmailAddressError"
        failed, written = self.svc.issue(self.svc.tenants(s.url, "k:s"), self.svc.site, b"k", [{"name": "Ann", "modified": ann["modified"]}])
        self.assertEqual((failed, written), ({"Ann": "InvalidEmailAddressError"}, {}))      # the site's text quotes the address

    def test_a_customer_saved_by_somebody_else_meanwhile_is_read_again_once(self):
        s = self.shop
        s.customer("Ann")
        self.press("Ann")
        s.before_save = lambda _n: s.customers["Ann"].update(custom_phone_no="+27 11 555 0102", modified=s.stamp())
        self.assertEqual(self.press("Ann")["body"], app.SENT + app.STOPPED)
        self.assertEqual(s.customers["Ann"]["custom_phone_no"], "+27 11 555 0102")

    def test_a_press_nobody_signed_or_with_two_customers_is_refused(self):
        self.shop.customer("Ann")
        raw = press_body("Ann")
        for headers in ({}, signed(raw, "another"), {**signed(raw), "X-iVendNext-Timestamp": "1"}):
            self.assertEqual(app.handle(self.svc, "POST", "/wlc/send", headers, raw)[0], 401)
        two = press_body("Ann", "Ann")
        self.assertEqual(app.handle(self.svc, "POST", "/wlc/send", signed(two), two)[0], 400)
        code, body, _ = app.handle(self.svc, "POST", "/wlc/send", {**signed(raw), "X-iVendNext-Test": "1"}, raw)
        self.assertEqual((code, json.loads(body), self.shop.saves), (200, {"test": "ok", "point": "send"}, []))


class PageTest(Base):
    def setUp(self):
        super().setUp()
        self.shop.customer("Ann")
        self.press("Ann")
        self.link = self.shop.link("Ann")

    def test_the_latest_link_opens_the_page_and_shows_nothing_of_the_member(self):
        code, said = self.call("/wlc/open", self.link)
        self.assertEqual((code, said), (200, {"state": "open", "name": "Club A", "apple": True, "google": True}))

    def test_a_guessed_changed_run_out_or_replaced_link_gets_one_answer_and_nothing(self):
        s = self.shop
        number, until, sig = self.link["t"].split(".")
        other = wlc.new_number()
        wrong = {"a changed number": f"{other}.{until}.{sig}", "a later end": f"{number}.{int(until) + 1}.{sig}",
                 "a changed signature": f"{number}.{until}.{sig[:-1]}{'A' if sig[-1] != 'A' else 'B'}", "no signature": f"{number}.{until}.",
                 "no end": f"{number}..{sig}", "a number alone": number, "not text": 7, "nothing": None,
                 "a letter that is not ASCII": f"{number}.{until}.{sig[:-1]}é", "another key": wlc.link_of("p", self.svc.site, number, b"x", NOW).partition("&t=")[2]}
        reads = len(s.calls)
        for what, t in wrong.items():
            for path in ("/wlc/open", "/wlc/google"):
                with self.subTest(what, path=path):
                    self.assertEqual(self.call(path, {**self.link, "t": t}), (404, {"state": "unknown"}))
            if isinstance(t, str):
                self.assertEqual((lambda r: (r[0], r[1], r[2]["Location"]))(self.file({**self.link, "t": t})), (303, b"", "/#e=unknown"))
        self.assertEqual(self.call("/wlc/open", {**self.link, "s": "other.example"}), (404, {"state": "unknown"}))
        self.assertEqual(len(s.calls), reads)                              # nothing was read for any of them
        self.at(NOW + 30 * DAY)
        self.assertEqual(self.call("/wlc/open", self.link)[0], 200)
        self.at(NOW + 30 * DAY + 1)
        self.assertEqual(self.call("/wlc/open", self.link), (404, {"state": "unknown"}))
        self.at(NOW)
        self.press("Ann")
        self.assertEqual(self.call("/wlc/open", self.link), (404, {"state": "unknown"}))

    def test_a_disabled_customer_one_who_left_and_two_with_one_number_get_nothing(self):
        s = self.shop
        for change, back in (({"disabled": 1}, {"disabled": 0}), ({"custom_loyalty_member": 0}, {"custom_loyalty_member": 1})):
            s.customers["Ann"].update(change)
            for path in ("/wlc/open", "/wlc/google"):
                self.assertEqual(self.call(path, self.link), (404, {"state": "unknown"}))
            self.assertEqual(self.file(self.link)[0], 303)
            s.customers["Ann"].update(back)
        s.customer("Copy", **{NUM: s.number("Ann")})
        self.assertEqual(self.call("/wlc/open", self.link), (404, {"state": "unknown"}))

    def test_the_card_file_comes_as_the_answer_to_the_form(self):
        code, body, hdrs = self.file(self.link)
        self.assertEqual((code, hdrs["Content-Type"], hdrs["Cache-Control"]), (200, "application/vnd.apple.pkpass", "no-store"))
        words = json.loads(zipfile.ZipFile(io.BytesIO(body)).read("pass.json"))
        self.assertEqual(words["serialNumber"], self.shop.number("Ann"))
        everything = b" ".join(zipfile.ZipFile(io.BytesIO(body)).read(n) for n in zipfile.ZipFile(io.BytesIO(body)).namelist()).decode("latin-1")
        self.assertEqual((said_nothing_of(everything, self.shop), "Ann" in everything, "750" in words.values()), ([], False, False))
        event = {"httpMethod": "POST", "path": "/wlc/apple", "headers": {}, "body": urllib.parse.urlencode(self.link)}
        app._KEPT["svc"] = self.svc
        self.addCleanup(app._KEPT.clear)
        out = app.lambda_handler(event)
        self.assertTrue(out["isBase64Encoded"])
        self.assertEqual(zipfile.ZipFile(io.BytesIO(base64.b64decode(out["body"]))).namelist()[0], "pass.json")
        self.assertEqual(app.lambda_handler({**event, "body": "s=a&t=b"})["statusCode"], 303)

    def test_only_the_wallets_the_retailer_set_up_are_offered(self):
        s = self.shop
        s.settings.update(google_issuer_id="", google_key="")
        self.assertEqual(self.call("/wlc/open", self.link)[1], {"state": "open", "name": "Club A", "apple": True, "google": False})
        self.assertEqual(self.call("/wlc/google", self.link)[0], 404)
        s.settings.update({k: "" for k in details() if k.startswith("apple")})
        self.assertEqual(self.call("/wlc/open", self.link), (503, {"state": "unavailable"}))
        self.assertEqual(self.file(self.link)[2]["Location"], "/#e=busy")

    def test_a_site_that_does_not_answer_says_later_never_that_the_link_is_dead(self):
        self.shop.close()
        self.assertEqual(self.call("/wlc/open", self.link), (503, {"state": "unavailable"}))
        self.assertEqual(self.file(self.link)[2]["Location"], "/#e=busy")

    def test_the_page_keeps_the_link_out_of_every_address(self):
        code, body, hdrs = app.handle(self.svc, "GET", "/", {}, b"")
        self.assertEqual((code, hdrs["Referrer-Policy"]), (200, "no-referrer"))
        self.assertIn("form-action 'self'", hdrs["Content-Security-Policy"])
        self.assertIn(b'method="post" action="/wlc/apple"', body)
        app.handle(self.svc, "GET", f"/{self.link['t']}?t={self.link['t']}", {}, b"")
        self.assertNotIn(self.shop.number("Ann"), self.log.getvalue())


class PrivacyTest(Base):
    def test_every_read_of_a_customer_names_its_fields_and_every_save_holds_the_two_and_modified(self):
        s = self.shop
        s.customer("Ann Adams")                                           # a site that names customers by their name
        s.customer("Bob Brown", custom_email="bob@@mail.example")
        s.refuse["Bob Brown"] = "InvalidEmailAddressError"
        s.settings["consent_purpose"] = ""
        self.pass_()
        self.press("Ann Adams")
        self.press("Bob Brown")
        link = s.link("Ann Adams")
        for path in ("/wlc/open", "/wlc/google"):
            self.call(path, link)
        self.file(link)
        s.customers["Ann Adams"]["disabled"] = 1
        self.pass_()
        reads = [(p, q) for m, p, q, _ in s.calls if p.startswith("/api/resource/Customer")]
        self.assertTrue(reads and all(p == "/api/resource/Customer" for p, _ in reads))            # never one opened by its name
        asked = {f for _, q in reads for f in json.loads(q["fields"])}
        self.assertEqual(asked, {"name", "modified", NUM, "count(name) as customer_count"})
        saves = [d for d in s.saves if d["doctype"] == "Customer"]
        self.assertEqual({tuple(sorted(d)) for d in saves}, {("docname", "doctype", "modified", LINK, NUM)})
        log = self.log.getvalue()
        self.assertEqual(said_nothing_of(log + " ".join(s.told), s), [])
        for text in ("Ann Adams", "Bob Brown", link["t"], "BEGIN", SECRET):
            self.assertNotIn(text, log)

    def test_google_hears_the_number_alone(self):
        s, g = self.shop, self.google
        heard, answer = [], g.answer

        def listen(method, path, query, headers, raw):
            heard.append(path + raw.decode())
            return answer(method, path, query, headers, raw)
        g.answer = listen
        s.customer("Ann Adams")
        self.press("Ann Adams")
        self.press("Ann Adams")
        self.assertEqual(len(heard), 2)
        self.assertEqual((said_nothing_of(" ".join(heard), s), "Ann" in " ".join(heard)), ([], False))


class RedirectTest(Base):
    def test_a_site_that_points_elsewhere_never_sends_the_key_there(self):
        heard, other = [], Shop()
        self.addCleanup(other.close)
        other.answer = lambda method, path, query, headers, raw: heard.append(headers.get("Authorization")) or (200, "application/json", b'{"data": {}}')
        s = self.shop
        s.moved = other.url
        self.assertIn("error", self.pass_())
        self.assertEqual(heard, [])


class ManyRetailersTest(Base):
    def setUp(self):
        super().setUp()
        self.other = Shop(**details("b"))
        self.addCleanup(self.other.close)
        fd, path = tempfile.mkstemp()
        os.close(fd)
        os.remove(path)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        self.svc = app.Service({"IVN_LIBRARY_APP": "pp_wlc", "WLC_PREFIX": "PP WLC", "IVN_SHOPS_FILE": path, "WLC_PAGE_URL": "https://cards.example",
                                "WLC_GOOGLE_API": self.google.url, "WLC_GOOGLE_TOKEN": self.google.url + "/token"}, now=lambda: NOW)
        for site, shop in (("a.example.com", self.shop), ("b.example.com", self.other)):
            self.svc.store.put(site, {"site": site, "url": shop.url, "previous": {}, "secrets": {
                "pp_wlc:sub:send": f"secret of {site}", "user:pp_wlc@integration.example": "k:s"}})

    def test_one_retailers_link_and_press_never_reach_anothers_and_each_card_is_signed_by_its_own(self):
        self.shop.customer("Ann")
        self.other.customer("Ann")
        out = self.svc.pass_all()
        self.assertEqual({k: v["sent"] for k, v in out.items()}, {"a.example.com": 1, "b.example.com": 1})
        a, b = self.shop.link("Ann"), self.other.link("Ann")
        self.assertEqual((a["s"], b["s"]), ("a.example.com", "b.example.com"))
        for link, club in ((a, "a"), (b, "b"), (a, "a")):                  # one warm copy serves both
            words = json.loads(zipfile.ZipFile(io.BytesIO(self.file(link)[1])).read("pass.json"))
            self.assertEqual((words["organizationName"], words["teamIdentifier"]), (f"Club {club.upper()}", f"TEAM{club.upper() * 6}"))
        for link in ({"s": b["s"], "t": a["t"]}, {"s": a["s"], "t": b["t"]}, {"s": "c.example.com", "t": a["t"]}):
            self.assertEqual(self.call("/wlc/open", link), (404, {"state": "unknown"}))
        raw = press_body("Ann")
        self.assertEqual(app.handle(self.svc, "POST", "/wlc/send", {**signed(raw, "secret of a.example.com"), "X-iVendNext-Site": "b.example.com"}, raw)[0], 401)
        code, body, _ = app.handle(self.svc, "POST", "/wlc/send", {**signed(raw, "secret of b.example.com"), "X-iVendNext-Site": "b.example.com"}, raw)
        self.assertEqual((code, json.loads(body)["message"]["level"]), (200, "success"))

    def test_a_link_signed_before_the_app_was_connected_again_still_opens(self):
        self.shop.customer("Ann")
        self.svc.pass_all()
        record = self.svc.store.get("a.example.com")
        self.svc.store.put("a.example.com", {**record, "previous": record["secrets"], "secrets": {**record["secrets"], "pp_wlc:sub:send": "a new one"}})
        self.assertEqual(self.call("/wlc/open", self.shop.link("Ann"))[0], 200)

    def test_one_retailers_failure_is_its_own(self):
        self.shop.close()
        self.other.customer("Ann")
        out = self.svc.pass_all()
        self.assertIn("error", out["a.example.com"])
        self.assertEqual(out["b.example.com"]["sent"], 1)
        self.assertEqual(self.svc.store.sites(), ["a.example.com", "b.example.com"])


if __name__ == "__main__":
    unittest.main()

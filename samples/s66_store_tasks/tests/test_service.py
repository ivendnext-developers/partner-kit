"""S66's service against a stand-in site: the page opened from a signed context, a pre-opening run answered (a number
out of range raises one finding and one to-do for the store's owner), a photo, certification refused while a required
item has no answer, the day's runs opened by the pass, a resolved finding's to-do closed, and the refusals in words.

    python3 -m unittest discover -s samples/s66_store_tasks/tests -p 'test_*.py'
"""

import base64
import datetime
import json
import os
import sys
import unittest
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fakeshop as fs  # noqa: E402
from fakeshop import app  # noqa: E402

ZONE = zoneinfo.ZoneInfo("Africa/Nairobi")
T0 = datetime.datetime(2026, 12, 10, 6, 30, tzinfo=ZONE).timestamp()     # 06:30 in the store: pre-opening is open
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 2000


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def service(shop, clock):
    conf = {"IVN_SHOP_URL": f"https://{fs.SITE}", "IVN_SHOP_KEY": "k:s", "IVN_RUN_SECRET": fs.RUN_SECRET,
            "IVN_CERTIFY_SECRET": fs.CERTIFY_SECRET, "IVN_HANDHELD_SECRET": fs.HANDHELD_SECRET,
            "IVN_DOOR_SECRET": "door-secret"}
    return app.Service(conf, tenant=shop, now=clock, clock=clock)


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(T0)
        self.shop = fs.Shop(self.clock)
        self.shop.template("Pre-opening", fs.PRE, stores=[fs.STORE])
        self.svc = service(self.shop, self.clock)

    def call(self, verb, **body):
        code, raw, _ = self.svc.handle("POST", f"/tsk/api/{verb}", {}, json.dumps(body).encode())
        self.assertEqual(code, 200, raw)
        return json.loads(raw)

    def open(self, user=fs.STAFF, secret=fs.RUN_SECRET, **more):
        return self.call("open", ctx=fs.context(secret, user, self.clock(), **more))

    def first_run(self):
        self.svc.pass_all()
        return sorted(self.shop.db["PP TSK Run"])[0]


class OpeningTest(Base):
    def test_a_signed_context_opens_the_page_as_its_user_with_todays_stores(self):
        self.first_run()
        a = self.open()
        self.assertEqual((a["state"], a["user"], a["mode"], a["today"]), ("open", fs.STAFF, "run", "2026-12-10"))
        self.assertEqual(a["stores"], [fs.STORE])
        self.assertTrue(a["t"])

    def test_the_certify_pages_context_opens_in_certify_mode(self):
        self.assertEqual(self.open(fs.SUPER, fs.CERTIFY_SECRET)["mode"], "certify")

    def test_a_forged_or_run_out_or_userless_context_is_refused(self):
        self.assertEqual(self.open(secret="not-the-secret")["state"], "unknown")
        self.assertEqual(self.call("open", ctx=fs.context(fs.RUN_SECRET, fs.STAFF, T0 - 1000))["state"], "late")
        self.assertEqual(self.open(user=None)["state"], "no_user")
        self.assertEqual(self.open(user="Guest")["state"], "no_user")
        self.assertEqual(self.call("open", ctx="x.y")["state"], "unknown")

    def test_a_session_runs_out_after_four_hours_and_a_forged_one_is_refused(self):
        run = self.first_run()
        t = self.open()["t"]
        self.assertEqual(self.call("run", t=t, run=run)["state"], "ok")
        body, sig = t.split(".")
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        claims["m"] = "certify"
        forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode() + "." + sig
        self.assertEqual(self.call("certify", t=forged, run=run)["state"], "late")
        self.clock.t += app.SESSION_S + 1
        self.assertEqual(self.call("run", t=t, run=run)["state"], "late")

    def test_opened_from_a_run_in_desk_the_page_opens_that_run(self):
        run = self.first_run()
        self.assertEqual(self.open(doctype="PP TSK Run", name=run)["open_run"], run)

    def test_opened_under_apps_on_the_handheld_the_page_opens_at_its_store_and_answers(self):
        """0.3.0: Checklists placed on iVendNext Handheld — its own secret, the store chosen there, no Desk login."""
        run = self.first_run()
        a = self.open(fs.STAFF, fs.HANDHELD_SECRET, store=fs.STORE)
        self.assertEqual((a["state"], a["user"], a["mode"], a["store"]), ("open", fs.STAFF, "handheld", fs.STORE))
        rows = self.call("run", t=a["t"], run=run)["run"]["rows"]
        self.assertTrue(rows)
        # a Handheld session answers as Checklists does, and certifies nothing
        self.assertEqual(self.call("certify", t=a["t"], run=run)["state"], "refused")
        # a Desk context carries no store, and names none
        self.assertNotIn("store", self.open())

    def test_with_no_handheld_secret_set_a_handheld_context_opens_nothing(self):
        conf = {"IVN_SHOP_URL": f"https://{fs.SITE}", "IVN_SHOP_KEY": "k:s", "IVN_RUN_SECRET": fs.RUN_SECRET,
                "IVN_CERTIFY_SECRET": fs.CERTIFY_SECRET}
        self.svc = app.Service(conf, tenant=self.shop, now=self.clock, clock=self.clock)
        self.assertEqual(self.open(fs.STAFF, fs.HANDHELD_SECRET, store=fs.STORE)["state"], "unknown")
        # ⛔ an unset secret is never an empty key
        self.assertEqual(self.open(fs.STAFF, "", store=fs.STORE)["state"], "unknown")


class AnswerTest(Base):
    def setUp(self):
        super().setUp()
        self.run = self.first_run()
        self.t = self.open()["t"]
        self.rows = self.call("run", t=self.t, run=self.run)["run"]["rows"]

    def row(self, q):
        return next(r for r in self.rows if r["question"] == q)["name"]

    def answer(self, q, value, t=None):
        return self.call("answer", t=t or self.t, run=self.run, row=self.row(q), answer=value)

    def test_the_runs_questions_are_copied_from_its_template_once(self):
        self.assertEqual([r["question"] for r in self.rows], [i["question"] for i in fs.PRE])
        self.assertEqual(self.rows[1]["range"], "0 to 5 °C")
        self.shop.db["PP TSK Template"]["Pre-opening"]["items"] = []        # a later change to the template
        again = self.call("run", t=self.t, run=self.run)["run"]["rows"]
        self.assertEqual(len(again), 4)

    def test_yes_is_in_order_and_the_score_counts_every_item(self):
        a = self.answer("Fire exits clear", "Yes")
        self.assertEqual(a["state"], "saved")
        row = a["run"]["rows"][0]
        self.assertEqual((row["answer"], row["result"], row["answered_by"]), ("Yes", "In order", fs.STAFF))
        self.assertEqual(a["run"]["score"], 33.3)                          # 1 of the 3 required (the optional blank)
        self.assertEqual(self.shop.db["PP TSK Run"][self.run]["score"], 33.3)
        self.assertNotIn("PP TSK Finding", self.shop.db)

    def test_a_number_out_of_range_raises_one_finding_and_one_todo_for_the_stores_owner(self):
        a = self.answer("Chiller temperature", "7.5")
        row = a["run"]["rows"][1]
        self.assertEqual((row["answer"], row["result"]), ("7.5", "Finding"))
        found = list(self.shop.db["PP TSK Finding"].values())
        self.assertEqual(len(found), 1)
        nc = found[0]
        self.assertEqual(row["finding"], nc["name"])
        self.assertEqual((nc["status"], nc["finding_owner"], nc["due"], nc["run"], nc["store"], nc["question"], nc["answer"],
                          nc["answered_by"]),
                         ("Open", fs.MANAGER, "2026-12-11", self.run, fs.STORE, "Chiller temperature",
                          "7.5 (in order: 0 to 5 °C)", fs.STAFF))
        todos = list(self.shop.db["ToDo"].values())
        self.assertEqual(len(todos), 1)
        self.assertEqual((todos[0]["allocated_to"], todos[0]["assigned_by"], todos[0]["date"], todos[0]["reference_name"]),
                         (fs.MANAGER, fs.APP_USER, "2026-12-11", nc["name"]))
        # answered again (in order, then out again): the finding stays the one, the owner resolves it
        self.answer("Chiller temperature", "4")
        self.answer("Chiller temperature", "9")
        self.assertEqual((len(self.shop.db["PP TSK Finding"]), len(self.shop.db["ToDo"])), (1, 1))

    def test_no_is_a_finding_and_with_no_owner_set_head_office_gets_it(self):
        run2 = self.shop.insert("PP TSK Run", {"template": "Pre-opening", "store": fs.STORE2, "run_date": "2026-12-10",
                                               "status": "Open"})["name"]
        rows = self.call("run", t=self.t, run=run2)["run"]["rows"]
        a = self.call("answer", t=self.t, run=run2, row=rows[0]["name"], answer="No")
        self.assertEqual(a["run"]["rows"][0]["result"], "Finding")
        self.assertEqual(a["run"]["rows"][0]["sent_to"], fs.HEAD_OFFICE)          # the page says who has it
        self.assertEqual(list(self.shop.db["PP TSK Finding"].values())[0]["finding_owner"], fs.HEAD_OFFICE)
        self.shop.db["PP TSK Template"]["Pre-opening"]["modified_by"] = "Administrator"   # nobody's: whoever answered
        self.svc._keepers.clear()
        b = self.call("answer", t=self.t, run=run2, row=rows[1]["name"], answer="9")
        self.assertEqual(b["run"]["rows"][1]["sent_to"], fs.STAFF)

    def test_a_retry_after_a_lost_answer_finds_the_finding_it_made(self):
        self.shop.fail[("update", "PP TSK Run")] = "lose"
        code, raw, _ = self.svc.handle("POST", "/tsk/api/answer", {}, json.dumps(
            {"t": self.t, "run": self.run, "row": self.row("Chiller temperature"), "answer": "9"}).encode())
        self.assertEqual((code, json.loads(raw)["state"]), (503, "unavailable"))
        self.answer("Chiller temperature", "9")
        self.assertEqual((len(self.shop.db["PP TSK Finding"]), len(self.shop.db["ToDo"])), (1, 1))

    def test_two_people_answering_at_once_both_land(self):
        other = self.open(user=fs.MANAGER)["t"]
        self.shop.hooks[("update", "PP TSK Run")] = lambda: self.answer("Fire exits clear", "Yes", t=other)
        a = self.answer("Anything to report", "Shutter stiff")
        rows = {r["question"]: r for r in a["run"]["rows"]}
        self.assertEqual((rows["Fire exits clear"]["answered_by"], rows["Anything to report"]["answer"]),
                         (fs.MANAGER, "Shutter stiff"))

    def test_a_bad_answer_is_refused_in_words(self):
        self.assertEqual(self.answer("Fire exits clear", "Maybe")["why"], "Tap Yes or No.")
        self.assertEqual(self.answer("Chiller temperature", "cold")["why"], "Type a number.")
        self.assertEqual(self.answer("Fresh counter", "x")["why"], "Take the photo first.")
        self.assertEqual(self.answer("Anything to report", "  ")["why"], "Write the answer first.")

    def test_a_photo_is_attached_to_the_run_privately_and_answers_a_photo_item(self):
        img = base64.b64encode(JPEG).decode()
        a = self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"), image=img)
        self.assertEqual(a["run"]["rows"][2]["result"], "In order")
        files = list(self.shop.db["File"].values())
        self.assertEqual(len(files), 1)
        self.assertEqual((files[0]["attached_to_doctype"], files[0]["attached_to_name"], files[0]["is_private"]),
                         ("PP TSK Run", self.run, 1))
        self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"), image=img)   # sent twice: one file
        self.assertEqual(len(self.shop.db["File"]), 1)
        self.assertEqual(self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"),
                                   image=base64.b64encode(b"not a jpeg").decode())["state"], "refused")

    def test_a_photo_taken_after_the_no_reaches_its_finding(self):
        self.answer("Fire exits clear", "No")
        self.call("photo", t=self.t, run=self.run, row=self.row("Fire exits clear"), image=base64.b64encode(JPEG).decode())
        finding = list(self.shop.db["PP TSK Finding"].values())[0]
        self.assertTrue(finding["photo"].startswith("/private/files/"))
        self.assertIn("fire-exits-clear", finding["photo"])                    # the file is named after its item

    def test_a_photo_too_big_or_on_a_certified_run_attaches_nothing(self):
        big = base64.b64encode(b"\xff\xd8" + b"0" * (app.PHOTO_MAX + 1)).decode()
        a = self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"), image=big)
        self.assertEqual((a["state"], a["why"]), ("refused", "This photo is too big to send. Take it again from a little further away."))
        self.shop.db["PP TSK Run"][self.run]["status"] = "Certified"
        b = self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"), image=base64.b64encode(JPEG).decode())
        self.assertEqual(b["why"], app.SIGNED_OFF)
        self.assertNotIn("File", self.shop.db)

    def test_a_retailer_still_on_0_1_certifies_on_the_page_as_before(self):
        sup = self.open(fs.SUPER, fs.CERTIFY_SECRET)["t"]          # its runs have no workflow, so no workflow_state
        self.answer("Fire exits clear", "Yes")
        self.answer("Chiller temperature", "3")
        self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"), image=base64.b64encode(JPEG).decode())
        a = self.call("certify", t=sup, run=self.run, note="All good")
        run = self.shop.db["PP TSK Run"][self.run]
        self.assertEqual((a["state"], run["status"], run["certified_by"], run["note"]), ("saved", "Certified", fs.SUPER, "All good"))
        self.assertIs(a["run"]["legacy"], True)

    def test_certification_is_refused_while_a_required_item_is_blank_then_given(self):
        self.shop.db["PP TSK Run"][self.run]["workflow_state"] = "PP TSK Open"     # a retailer on 0.2.0
        sup = self.open(fs.SUPER, fs.CERTIFY_SECRET)["t"]
        self.answer("Fire exits clear", "Yes")
        a = self.call("certify", t=sup, run=self.run)
        self.assertEqual(a["state"], "refused")
        self.assertEqual(a["why"], "Not yet: 2 required items have no answer: Chiller temperature, Fresh counter.")
        self.assertEqual(self.shop.db["PP TSK Run"][self.run]["status"], "Open")
        self.answer("Chiller temperature", "3")
        self.call("photo", t=self.t, run=self.run, row=self.row("Fresh counter"), image=base64.b64encode(JPEG).decode())
        a = self.call("certify", t=sup, run=self.run, note="All good")     # 0.2.0: the run's own Certify step, in Desk
        self.assertEqual((a["state"], a["why"], a["run"]["legacy"]), ("refused", app.CERTIFY_IN_DESK, False))
        run = self.shop.db["PP TSK Run"][self.run]
        self.assertEqual((run["status"], run.get("certified_by")), ("Open", None))
        # the supervisor's Certify step in Desk: the workflow moves the run and writes its Status (update_field)
        run.update(workflow_state="PP TSK Certified", status="Certified", note="All good", modified_by=fs.SUPER,
                   modified="2026-12-10 07:42:00.000001")
        self.assertEqual(self.svc.pass_all()[fs.SITE]["signed"], 1)       # the pass copies who and when from the step
        self.assertEqual((run["certified_by"], run["certified_at"], run["score"]), (fs.SUPER, "2026-12-10 07:42:00.000001", 100.0))
        self.assertEqual(self.svc.pass_all()[fs.SITE]["signed"], 0)       # once
        self.assertEqual(self.answer("Anything to report", "late")["why"], app.SIGNED_OFF)

    def test_only_the_certify_page_certifies(self):
        self.assertEqual(self.call("certify", t=self.t, run=self.run)["why"], app.CERTIFY_ONLY)

    def test_a_refused_right_says_who_to_ask(self):
        self.shop.fail[("doc", "PP TSK Run")] = "refuse"
        self.assertEqual(self.call("run", t=self.t, run=self.run)["state"], "not_set_up")
        self.assertEqual(self.call("run", t=self.t, run="TSK-R-99999")["why"], app.GONE)


class PassTest(Base):
    def test_the_pass_opens_one_run_per_store_once_its_hour_has_come(self):
        self.shop.template("Close-down", [{"question": "Alarm armed", "kind": "Yes or no"}], opens_at="20:00:00",
                           due_by="23:00:00")
        self.shop.template("Promotion", [{"question": "Signs up", "kind": "Photo"}], every_day=0)
        out = self.svc.pass_all()
        self.assertEqual(out[fs.SITE]["opened"], 1)
        run = list(self.shop.db["PP TSK Run"].values())[0]
        self.assertEqual((run["template"], run["store"], run["run_date"], run["due"], run["status"]),
                         ("Pre-opening", fs.STORE, "2026-12-10", "2026-12-10 08:00:00", "Open"))
        self.assertEqual(self.svc.pass_all()[fs.SITE]["opened"], 0)         # the next pass: nothing more
        self.clock.t += 14 * 3600                                           # 20:30: close-down opens in every store
        self.assertEqual(self.svc.pass_all()[fs.SITE]["opened"], 2)
        self.assertEqual(sorted(r["store"] for r in self.shop.db["PP TSK Run"].values() if r["template"] == "Close-down"),
                         [fs.STORE, fs.STORE2])

    def test_two_passes_at_once_make_one_run(self):
        self.shop.hooks[("insert", "PP TSK Run")] = lambda: self.shop.insert("PP TSK Run", {
            "template": "Pre-opening", "store": fs.STORE, "run_date": "2026-12-10", "run_key": "Pre-opening|Store 1 - QC|2026-12-10"})
        out = self.svc.pass_all()
        self.assertEqual(out[fs.SITE], {"opened": 0, "resolved": 0, "closed": 0, "signed": 0, "in_step": 0})
        self.assertEqual(len(self.shop.db["PP TSK Run"]), 1)

    def test_a_site_with_no_retail_store_mark_opens_only_named_stores(self):
        self.shop.retail_mark = False
        self.shop.template("Close-down", [{"question": "Alarm armed"}], opens_at="06:00:00")
        self.assertEqual(self.svc.pass_all()[fs.SITE]["opened"], 1)

    def test_a_resolved_finding_closes_its_todo_on_the_next_pass(self):
        run = self.first_run()
        t = self.open()["t"]
        rows = self.call("run", t=t, run=run)["run"]["rows"]
        self.call("answer", t=t, run=run, row=rows[1]["name"], answer="9")
        nc = list(self.shop.db["PP TSK Finding"])[0]
        self.shop.put("ToDo", "someone-elses", reference_type="Sales Order", reference_name="SO-1",
                      status="Open")                                        # not this app's: left alone
        self.assertEqual(self.svc.pass_all()[fs.SITE]["closed"], 0)
        self.shop.db["PP TSK Finding"][nc]["status"] = "Resolved"
        self.assertEqual(self.svc.pass_all()[fs.SITE]["closed"], 1)
        self.assertEqual([t["status"] for t in self.shop.db["ToDo"].values()], ["Closed", "Open"])


    def test_an_updated_retailers_old_runs_and_findings_take_the_step_their_status_says(self):
        run = self.first_run()
        self.shop.db["PP TSK Run"][run].update(status="Certified", workflow_state="PP TSK Open")    # from before 0.2.0
        f = self.shop.insert("PP TSK Finding", {"status": "Cancelled", "workflow_state": "PP TSK Open", "run": run})
        out = self.svc.pass_all()[fs.SITE]
        self.assertEqual(out["in_step"], 2)
        self.assertEqual(self.shop.db["PP TSK Run"][run]["workflow_state"], "PP TSK Certified")
        self.assertEqual(self.shop.db["PP TSK Finding"][f["name"]]["workflow_state"], "PP TSK Cancelled")
        self.assertEqual(self.svc.pass_all()[fs.SITE]["in_step"], 0)

    def test_a_retailer_not_yet_updated_passes_with_nothing_to_put_in_step(self):
        real = self.shop.rows

        def rows(doctype, fields, filters, *a, **k):        # 0.1.2's records have no workflow_state column
            if any(f[0] == "workflow_state" for f in filters):
                raise app.TenantError("GET PP TSK Run -> HTTP 417", 417, "DataError")
            return real(doctype, fields, filters, *a, **k)
        self.shop.rows = rows
        out = self.svc.pass_all()[fs.SITE]
        self.assertEqual(out["in_step"], 0)
        self.assertNotIn("error", out)

    def test_a_todo_its_owner_closed_resolves_its_finding(self):
        run = self.first_run()
        t = self.open()["t"]
        rows = self.call("run", t=t, run=run)["run"]["rows"]
        self.call("answer", t=t, run=run, row=rows[1]["name"], answer="9")
        self.call("answer", t=t, run=run, row=rows[0]["name"], answer="No")
        f1, f2 = sorted(self.shop.db["PP TSK Finding"])
        todo = next(x for x in self.shop.db["ToDo"].values() if x["reference_name"] == f1)
        todo.update(status="Closed", modified_by=fs.MANAGER)                # the manager closes it in Desk
        out = self.svc.pass_all()[fs.SITE]
        self.assertEqual((out["resolved"], out["closed"]), (1, 0))
        f = self.shop.db["PP TSK Finding"][f1]
        self.assertEqual((f["workflow_state"], f["status"], f["action"]), ("PP TSK Resolved", "Resolved", "Closed from its to-do."))
        self.shop.db["PP TSK Finding"][f2]["action"] = "Swapped the front fire extinguisher"       # typed, saved, to-do closed
        next(x for x in self.shop.db["ToDo"].values() if x["reference_name"] == f2).update(status="Closed", modified_by=fs.MANAGER)
        self.assertEqual(self.svc.pass_all()[fs.SITE]["resolved"], 1)
        self.assertEqual(self.shop.db["PP TSK Finding"][f2]["action"], "Swapped the front fire extinguisher")
        # the workflow's Resolve, taken by the app's own role: the state and the typed Status in one write
        self.assertEqual(self.svc.pass_all()[fs.SITE]["resolved"], 0)


class DoorTest(Base):
    """*Answer this checklist* on a run's form (TSKDESKDOOR, the supermarket walk of 10 Dec): the run had nothing to answer
    in Desk, and the Checklists page was reachable only by a typed address."""

    def press(self, name="TSK-R-00009", secret="door-secret", doctype="PP TSK Run", stamp=None):
        import base64 as b64
        import hashlib
        import hmac
        stamp = stamp or str(int(self.clock()))
        body = json.dumps({"point": "desk_action/1", "context": {"v": 1, "user": fs.STAFF, "records": [
            {"doctype": doctype, "name": name, "fields": {"name": name}}]}}).encode()
        sig = b64.b64encode(hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sig, "Host": "store-tasks.example"}
        code, raw, _ = self.svc.handle("POST", "/tsk/door", h, body)
        return code, json.loads(raw)

    def test_the_button_opens_the_checklists_page_at_the_run(self):
        self.assertEqual(self.press("TSK-R-00009"),
                         (200, {"open_page": {"url": "https://store-tasks.example/tsk/run/?run=TSK-R-00009"}}))

    def test_a_wrong_or_old_signature_and_another_record_are_refused(self):
        self.assertEqual(self.press(secret="run-secret")[0], 401)
        self.assertEqual(self.press(stamp=str(int(self.clock()) - 3600))[0], 401)
        self.assertEqual(self.press(doctype="PP TSK Finding")[0], 400)

    def test_a_run_made_by_the_pass_or_in_desk_is_titled_by_its_checklist_and_store(self):
        self.svc.pass_all()
        (run,) = self.shop.db["PP TSK Run"].values()
        self.assertEqual(run["title"], f"Pre-opening · {fs.STORE}")
        self.shop.insert("PP TSK Run", {"template": "Pre-opening", "store": fs.STORE2, "run_date": "2026-12-10"})
        self.svc.pass_all()
        self.assertEqual(sorted(r.get("title") for r in self.shop.db["PP TSK Run"].values()),
                         [f"Pre-opening · {fs.STORE}", f"Pre-opening · {fs.STORE2}"])


class NamesTest(Base):
    """0.4.0 (the F229 walk): the page names the person who fixes a finding, and who answered, by their full name;
    never by an e-mail address or only the finding's number."""

    def setUp(self):
        super().setUp()
        self.t = self.open(fs.STAFF, fs.HANDHELD_SECRET, store=fs.STORE)["t"]
        self.run = self.first_run()
        self.rows = self.call("run", t=self.t, run=self.run)["run"]["rows"]

    def no(self):
        return self.call("answer", t=self.t, run=self.run, row=self.rows[0]["name"], answer="No")

    def test_the_page_names_people_by_their_full_name_never_their_address(self):
        a = self.no()
        row = a["run"]["rows"][0]
        self.assertEqual((row["result"], row["sent_to"]), ("Finding", fs.MANAGER))
        self.assertEqual((row["sent_to_name"], row["answered_by_name"]), ("Mary Mwangi", "Ana Otieno"))
        self.assertEqual([r["sent_to_name"] for r in a["run"]["rows"][1:]], ["", "", ""])   # no finding, no one named

    def test_a_refused_read_names_no_one_and_the_answer_stands(self):
        self.svc._names.clear()
        self.shop.fail[("rows", "User")] = "refuse"
        a = self.no()
        self.assertEqual(a["state"], "saved")
        self.assertEqual((a["run"]["rows"][0]["sent_to_name"], a["run"]["rows"][0]["answered_by_name"]), ("", ""))
        self.assertEqual(len(self.shop.db["PP TSK Finding"]), 1)

    def test_a_lost_read_names_no_one_this_time_and_asks_again_next_time(self):
        self.svc._names.clear()
        self.shop.fail[("rows", "User")] = "lose"
        a = self.no()
        self.assertEqual((a["state"], a["run"]["rows"][0]["sent_to_name"]), ("saved", ""))
        b = self.call("run", t=self.t, run=self.run)
        self.assertEqual(b["run"]["rows"][0]["sent_to_name"], "Mary Mwangi")

    def test_a_certified_run_names_who_certified_it(self):
        self.shop.db["PP TSK Run"][self.run].update(status="Certified", certified_by=fs.SUPER)
        self.assertEqual(self.call("run", t=self.t, run=self.run)["run"]["certified_by_name"], "Sam Kariuki")

    def test_names_are_read_once_for_a_while(self):
        self.no()
        before = sum(1 for c in self.shop.calls if c[:2] == ("rows", "User"))
        self.call("run", t=self.t, run=self.run)
        self.call("run", t=self.t, run=self.run)
        self.assertEqual(sum(1 for c in self.shop.calls if c[:2] == ("rows", "User")), before)


class ListTest(Base):
    """0.4.0 (the F229 walk): the list says how far each of today's open checklists is."""

    def test_the_list_counts_todays_answers_and_a_failed_read_only_leaves_the_count_out(self):
        t = self.open(fs.STAFF, fs.HANDHELD_SECRET, store=fs.STORE)["t"]
        run = self.first_run()
        self.assertEqual({k: self.call("runs", t=t, store=fs.STORE)["runs"][0].get(k) for k in ("total", "answered")},
                         {"total": 0, "answered": 0})                    # nobody opened it: no questions copied yet
        rows = self.call("run", t=t, run=run)["run"]["rows"]
        self.call("answer", t=t, run=run, row=rows[0]["name"], answer="Yes")
        got = self.call("runs", t=t, store=fs.STORE)["runs"][0]
        self.assertEqual((got["total"], got["answered"]), (4, 1))
        self.shop.fail[("doc", "PP TSK Run")] = "lose"
        got = self.call("runs", t=t, store=fs.STORE)
        self.assertEqual(got["state"], "ok")
        self.assertNotIn("total", got["runs"][0])


class RoutesTest(Base):
    def test_the_page_says_when_the_checklist_is_done_and_what_follows_a_finding(self):
        """The cold re-walk of 14 Dec (KITAPPSOWED-LEFT): a done line, a finding's next step, and Take photo's words."""
        code, body, _ = self.svc.handle("GET", "/tsk/run/page.js", {}, b"")
        js = body if isinstance(body, str) else body.decode() if isinstance(body, (bytes, bytearray)) else json.dumps(body)
        for words in ("The checklist is done.", "required left", "your To Do list (search To Do in iVendNext)", ": fix it, then Actions, Resolve on it, or close the to-do.",
                      "Still open", ": Actions, Resolve on it once it is fixed.", "Take a photo, or pick one from your files.",
                      "if (run.store) state.store = run.store;",
                      # 0.4.0, the F229 walk: a closing Done, a person's name, a note only saved, a figure only, the next question
                      'show("finish", !supervisor() && run.status !== "Certified" && !run.step);', "This question still needs an answer.",
                      " is done. Your answers are saved, and your supervisor can see them.", "You need do nothing more.",
                      'r.answered_by_name ? " Answered by " + r.answered_by_name + "." : "";', '"the person who fixes it"',
                      'r.kind === "Text" ? "Saved."', 'r.kind === "Photo" ? "Photo kept."', "toNext(a.run);",
                      '.replace(/[^0-9.,-]/g, "")', "function say(r, words)"):
            self.assertIn(words, js)
        self.assertNotIn('" is with "', js)        # the old words, which named no next step
        for gone in ("starred", '" Answered by " + r.answered_by + "."', "is on the to-do list of \" + who + \", who fixes it.\",",
                     'note("Take a photo'):
            self.assertNotIn(gone, js)               # the walk's words, and the banner far from the question
        _, html, _ = self.svc.handle("GET", "/tsk/hh/", {}, b"")
        html = html if isinstance(html, str) else html.decode()
        self.assertIn('id="done"', html)

    def test_the_page_is_served_at_both_addresses_and_framed_by_the_site(self):
        for path in ("/tsk/run/", "/tsk/hh/", "/tsk/certify/", "/tsk/run/page.js", "/tsk/hh/page.js", "/tsk/certify/ivn-kit.css"):
            code, body, hdrs = self.svc.handle("GET", path, {}, b"")
            self.assertEqual(code, 200, path)
        self.assertIn("frame-ancestors https:", hdrs["Content-Security-Policy"])
        self.assertEqual(self.svc.handle("GET", "/tsk/run/app.py", {}, b"")[0], 404)
        self.assertEqual(self.svc.handle("GET", "/health", {}, b"")[0], 200)

    def test_a_test_call_is_checked_with_the_pages_own_secret(self):
        import base64 as b64
        import hashlib
        import hmac
        stamp, body = "1765000000", b"{}"
        sig = b64.b64encode(hmac.new(fs.CERTIFY_SECRET.encode(), f"{stamp}.".encode() + body, hashlib.sha256).digest()).decode()
        h = {"X-iVendNext-Test": "1", "X-iVendNext-Timestamp": stamp, "X-iVendNext-Signature": sig}
        self.assertEqual(json.loads(self.svc.handle("POST", "/tsk/certify/", h, body)[1]), {"test": "ok", "point": "certify"})
        self.assertEqual(self.svc.handle("POST", "/tsk/run/", h, body)[0], 401)

    def test_an_unsigned_call_is_refused_and_nothing_is_read(self):
        before = len(self.shop.calls)
        self.assertEqual(self.call("runs", store=fs.STORE)["state"], "late")
        self.assertEqual(self.call("answer", t="a.b", run="x", row="y", answer="Yes")["state"], "late")
        self.assertEqual(len(self.shop.calls), before)


if __name__ == "__main__":
    unittest.main()

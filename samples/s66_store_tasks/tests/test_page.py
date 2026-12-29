"""S66's page, run under node through ``tests/page_harness.js`` (a small stand-in for the browser): what the F229 walk's
colleague sees (0.4.0): the closing Done and the line above it, a message on its own question, the next question with no
answer, a figure's box that keeps figures, a person's name, and the supervisor's page unchanged. Skipped where node is
not installed."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")
ANA, MIA = "ana@chain.example.com", "mia@chain.example.com"


def page(**opts):
    out = subprocess.run([NODE, os.path.join(HERE, "page_harness.js"), json.dumps(opts)], capture_output=True, text=True,
                         timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


def row(name, kind="Yes or no", result="", required=1, **more):
    return dict({"name": name, "question": name, "kind": kind, "required": required, "result": result, "answer": "",
                 "answered_by": ANA if result else None, "answered_by_name": "Ana Otieno" if result else ""}, **more)


def run(rows, status="Open", **more):
    return dict({"name": "TSK-R-1", "template": "Pre-opening", "store": "Store 1", "run_date": "2026-12-16",
                 "status": status, "score": 50.0, "findings": sum(r["result"] == "Finding" for r in rows),
                 "missing": [r["name"] for r in rows if r["required"] and not r["result"]], "rows": rows}, **more)


@unittest.skipUnless(NODE, "node is not installed")
class PageTest(unittest.TestCase):
    def test_the_line_above_done_counts_the_required_questions_left(self):
        done = page(case="draw", run=run([row("a", result="In order"), row("b", result="In order")]))
        self.assertFalse(done["finish_hidden"])
        self.assertEqual(done["finish_words"], "Every required question is answered. Tap Done: your supervisor sees this "
                                               "checklist in iVendNext.")
        self.assertEqual(done["progress"], "2 of 2 done · The checklist is done.")
        one = page(case="draw", run=run([row("a", result="In order"), row("b")]))
        self.assertEqual(one["finish_words"], "1 required question still needs an answer.")
        self.assertEqual(one["progress"], "1 of 2 done · 1 required left")
        two = page(case="draw", run=run([row("a"), row("b"), row("c", required=0)]))
        self.assertEqual(two["finish_words"], "2 required questions still need an answer.")

    def test_the_supervisor_keeps_the_score_and_has_no_done(self):
        p = page(case="draw", mode="certify", run=run([row("a", result="Finding", finding="TSK-F-2", sent_to=MIA,
                                                            sent_to_name="Mia Wanjiru")]))
        self.assertTrue(p["finish_hidden"])
        self.assertIn("score 50 %", p["progress"])
        self.assertIn("(TSK-F-2)", p["rows"][0]["text"])              # the finding's number: the supervisor's only
        certified = page(case="draw", run=run([row("a", result="In order")], status="Certified", certified_by=MIA,
                                              certified_by_name="Mia Wanjiru"))
        self.assertTrue(certified["finish_hidden"])
        self.assertEqual(certified["progress"], "1 of 1 done · certified by Mia Wanjiru")

    def test_a_colleague_reads_a_person_and_plain_words_never_an_address_or_a_score(self):
        p = page(case="draw", run=run([row("Fire exits", result="Finding", finding="TSK-F-2", sent_to=MIA,
                                           sent_to_name="Mia Wanjiru"),
                                       row("Note", kind="Text", result="In order", required=0),
                                       row("Counter", kind="Photo", result="In order", photo=True)]),
                 user="hana@chain.example.com")              # a colleague reading Ana's answers
        fire, note_, photo = (r["text"] for r in p["rows"])
        self.assertIn("Not in order. It is on the to-do list of Mia Wanjiru, who fixes it. You need do nothing more.", fire)
        self.assertIn("Answered by Ana Otieno.", fire)
        for t in (fire, note_, photo, p["progress"]):
            self.assertNotIn("@", t)
            self.assertNotIn("TSK-F-", t)
            self.assertNotIn("score", t)
            self.assertNotIn("starred", t)
        self.assertTrue(note_.startswith("Note") and "Saved." in note_ and "In order" not in note_)
        self.assertIn("Photo kept.", photo)
        nameless = page(case="draw", run=run([row("Fire exits", result="Finding", finding="TSK-F-2", sent_to=MIA,
                                                  sent_to_name="", answered_by_name="")]),
                        user="hana@chain.example.com")
        self.assertIn("It is on the to-do list of the person who fixes it. You need do nothing more.",
                      nameless["rows"][0]["text"])
        self.assertIn("the to-do list of the person who fixes it", nameless["rows"][0]["text"])
        self.assertNotIn("Answered by", nameless["rows"][0]["text"])

    def test_a_closed_finding_says_who_closed_it_never_that_it_waits_on_a_to_do_list(self):
        f = dict(finding="TSK-F-2", sent_to=MIA, sent_to_name="Mia Wanjiru")
        rows = [row("a", result="Finding", closed="Resolved", closed_by=MIA, closed_by_name="Mia Wanjiru", **f),
                row("b", result="Finding", closed="Cancelled", closed_by=ANA, closed_by_name="Ana Otieno", **f),
                row("c", result="Finding", closed="Resolved", closed_by="", closed_by_name="", **f),
                row("d", result="In order", closed="Resolved", closed_by=MIA, closed_by_name="Mia Wanjiru", **f)]
        texts = [r["text"] for r in page(case="draw", run=run(rows))["rows"]]
        for text, words in zip(texts, ("Not in order. Resolved by Mia Wanjiru.Answered by you.", "Not in order. Cancelled by you.Answered by you.",
                                       "Not in order. Resolved.Answered by you.", "In order. Answered by you.It was not in order. Resolved by Mia Wanjiru.")):
            self.assertTrue(text.endswith(words), text)
        self.assertNotIn("to-do", "".join(texts))
        self.assertIn("Not in order (TSK-F-2). Resolved by Mia", page(case="draw", mode="certify", run=run(rows))["rows"][0]["text"])

    def test_a_checklist_at_the_retailers_own_step_says_so_and_takes_no_answers(self):
        p = page(case="draw", run=run([row("a", result="In order"), row("b", "Number", result="In order")], step="Area manager checked"))
        self.assertEqual((p["progress"], p["finish_hidden"]), ("2 of 2 done · at Area manager checked: no answers until it is sent back", True))
        self.assertEqual(p["shut"], [True] * 6)                       # Yes, No, Add photo; the figure, Save, Add photo
        self.assertEqual(page(case="draw", run=run([row("a", result="In order")], step=""))["shut"], [False] * 3)

    def test_a_message_is_said_on_its_own_question_once(self):
        p = page(case="draw", run=run([row("a"), row("b", kind="Number")]), say={"row": 1, "words": "Type a number."})
        self.assertEqual([r["msg"] for r in p["rows"]], ["", "Type a number."])
        self.assertEqual([r["msg"] for r in p["rows_again"]], ["", ""])

    def test_a_figure_typed_and_not_saved_stays_but_a_refused_one_shows_what_is_kept(self):
        r = run([row("Chiller", kind="Number"), row("Freezer", kind="Number", result="In order", answer="-20")])
        self.assertEqual(page(case="keep", run=r)["boxes"], ["4", "-20"])

    def test_a_checklist_with_no_required_question_is_not_done_before_an_answer(self):
        p = page(case="draw", run=run([row("a", required=0), row("b", required=0)]))
        self.assertEqual(p["progress"], "0 of 2 done")

    def test_the_list_says_how_far_each_checklist_is_never_a_score(self):
        runs = {"state": "ok", "runs": [
            {"name": "R1", "template": "Pre-opening", "run_date": "2026-12-16", "status": "Open", "score": 33.3, "findings": 1,
             "total": 7, "answered": 3},
            {"name": "R2", "template": "Close-down", "run_date": "2026-12-16", "status": "Open", "score": 0, "findings": 0,
             "total": 0, "answered": 0},
            {"name": "R3", "template": "Promotion readiness", "run_date": "2026-12-15", "status": "Open", "score": 0, "findings": 0}]}
        cards = page(case="list", answers={"runs": runs})["cards"]
        self.assertEqual(cards, ["Pre-opening16 Dec 2026 · 3 of 7 done · 1 not in order", "Close-down16 Dec 2026 · not started",
                                 "Promotion readiness15 Dec 2026 · open"])
        self.assertIn("score 33.3 %", page(case="list", mode="certify", answers={"runs": runs})["cards"][0])

    def test_the_supervisors_not_yet_line_does_not_move_the_page_on_a_redraw(self):
        p = page(case="notyet", mode="certify", run=run([row("a"), row("b", result="In order")]))
        self.assertEqual(p["note"], "Not yet: 1 required item has no answer: a.")
        self.assertEqual(p["scrolled_on_redraw"], 0)

    def test_the_page_opens_at_the_first_question_with_no_answer(self):
        p = page(case="next", run=run([row("a", result="In order"), row("b", result="In order"), row("c"), row("d")]))
        self.assertEqual(p["scrolled"], [2])
        fresh = page(case="next", run=run([row("a"), row("b")]))
        self.assertEqual((fresh["scrolled"], fresh["to_top"]), ([], 1))

    def test_a_figures_box_keeps_figures_only(self):
        r = run([row("Freezer", kind="Number", signed=True), row("Chiller", kind="Number")])
        p = page(case="type", row=0, run=r, typed=["seven", "-2a0", "−18", "4,5", "1-2"])
        self.assertEqual(p["typed"], ["", "-20", "-18", "4,5", "12"])
        self.assertEqual(p["inputMode"], "text")                      # a range below zero keeps the minus key
        self.assertEqual(page(case="type", row=1, run=r, typed=["7"])["inputMode"], "decimal")

    def test_done_goes_to_the_question_left_or_back_to_the_list_with_its_line(self):
        left = page(case="done", run=run([row("a", result="In order"), row("b")]))
        self.assertEqual(left["scrolled"], [1])
        self.assertEqual(left["rows"][1]["msg"], "This question still needs an answer.")
        self.assertFalse(left["run_hidden"])
        listed = {"state": "ok", "runs": [{"name": "TSK-R-1", "template": "Pre-opening", "run_date": "2026-12-16",
                                           "status": "Open", "score": 100, "findings": 0}]}
        done = page(case="done", run=run([row("a", result="In order")]), answers={"runs": listed})
        self.assertEqual(done["note_after"], "Pre-opening is done. Your answers are saved, and your supervisor can see them.")
        self.assertTrue(done["run_hidden"])
        self.assertIn("is-ok", done["note_class"])                       # the done line is not the pink of a refusal

    # ── 0.5.1: a photo beside an answer that waits, a figure typed, and a photo that could not be sent ──

    def phone(self, rows, *steps):
        p = page(case="phone", run=run(rows), steps=[list(s) for s in steps])
        return p["steps"], p["got"]

    def test_a_photo_saved_or_refused_leaves_the_answer_that_waits(self):
        for net, photo in (("on", []), ("refuse", [["photo", "a", "pic"]])):
            steps, got = self.phone([row("a")], ("net", "off"), ("tap", 0, "No"), ("net", net), ("photo", 0, "pic"), ("net", "on"), ("resend",))
            self.assertEqual([s["bar"] for s in steps[1:]], ["1 answer is not sent yet."] * 4 + [""])
            self.assertEqual(steps[3]["left"], ["Not sent yet"])
            self.assertEqual(got, [["photo", "a", "pic"], ["answer", "a", "No"]])
        self.assertEqual(steps[3]["said"], ["No."])                    # the photo's refusal is still said, on its question

    def test_a_figure_typed_stays_in_its_box_through_a_photo_of_the_same_item(self):
        for net in ("on", "refuse", "off"):
            steps, _ = self.phone([row("Chiller", kind="Number")], ("type", 0, "7"), ("net", net), ("photo", 0, "pic"))
            self.assertEqual([s["boxes"] for s in steps], [["7"]] * 3, net)
        steps, _ = self.phone([row("Chiller", kind="Number", result="In order", answer="4")], ("type", 0, "x"), ("net", "refuse"), ("save", 0))
        self.assertEqual(steps[-1]["boxes"], ["4"])                    # a refused figure still shows what is kept

    def test_a_photo_that_could_not_be_sent_is_counted_and_send_again_sends_it(self):
        steps, got = self.phone([row("a", result="In order", answer="Yes")], ("net", "off"), ("photo", 0, "pic"), ("done",), ("net", "on"), ("resend",))
        self.assertEqual([s["bar"] for s in steps], ["", "1 photo is not sent yet.", "1 photo is not sent yet.", "1 photo is not sent yet.", ""])
        self.assertEqual((steps[1]["left"], steps[1]["said"]), (["Photo not sent yet"], ["The photo was not sent. Tap Send again below when you have a connection."]))
        self.assertEqual((steps[2]["note"], steps[2]["run_hidden"]), ("1 photo is not sent yet. Tap Send again.", False))
        self.assertEqual((got, steps[-1]["left"]), ([["photo", "a", "pic"]], [""]))

    def test_answers_and_photos_are_counted_together_and_the_last_photo_of_an_item_is_sent(self):
        steps, got = self.phone([row("a"), row("b"), row("c", kind="Photo")], ("net", "off"), ("tap", 0, "No"), ("tap", 1, "Yes"), ("photo", 0, "one"),
                                ("photo", 0, "two"), ("photo", 2, "three"), ("net", "on"), ("resend",))
        self.assertEqual([s["bar"] for s in steps[2:6]], ["2 answers are not sent yet.", "2 answers and 1 photo are not sent yet.",
                                                          "2 answers and 1 photo are not sent yet.", "2 answers and 2 photos are not sent yet."])
        self.assertEqual(steps[5]["left"], ["Not sent yet + Photo not sent yet", "Not sent yet", "Photo not sent yet"])
        self.assertEqual(sorted(got), [["answer", "a", "No"], ["answer", "b", "Yes"], ["photo", "a", "two"], ["photo", "c", "three"]])
        self.assertEqual((steps[-1]["bar"], steps[-1]["left"]), ("", [""] * 3))

    def test_a_photo_lost_with_the_page_is_still_counted_then_asked_for_again(self):
        steps, got = self.phone([row("a"), row("b")], ("net", "off"), ("photo", 0, "pic"), ("close",), ("net", "on"), ("resend",))
        self.assertEqual((steps[2]["bar"], steps[2]["left"]), ("1 photo is not sent yet.", ["Photo not sent yet", ""]))
        self.assertEqual((steps[-1]["bar"], steps[-1]["note"], got), ("", "Take the photo again, this phone no longer has it: Pre-opening, a.", []))
        steps, got = self.phone([row("a"), row("b")], ("net", "off"), ("photo", 0, "pic"), ("close",), ("photo", 1, "two"), ("net", "on"), ("resend",))
        self.assertEqual((steps[-1]["bar"], steps[-1]["note"], got), ("", "Take the photo again, this phone no longer has it: Pre-opening, a.", [["photo", "b", "two"]]))

    def test_a_photo_on_its_way_is_not_said_to_be_unsent_and_never_holds_done(self):
        ready = row("a", result="In order", answer="Yes")
        steps, got = self.phone([ready, row("b", required=0)], ("net", "slow"), ("photo", 0, "pic"), ("net", "on"), ("tap", 1, "Yes"), ("arrive",))
        self.assertEqual([s["bar"] for s in steps], [""] * 5)
        self.assertEqual((steps[3]["left"], got), (["", ""], [["answer", "b", "Yes"], ["photo", "a", "pic"]]))        # another item answered meanwhile
        steps, _ = self.phone([ready], ("net", "slow"), ("photo", 0, "pic"), ("net", "on"), ("done",), ("arrive", "off"))        # Done, then the photo fails
        self.assertEqual((steps[3]["run_hidden"], steps[4]["run_hidden"]), (True, True))
        self.assertEqual((steps[4]["bar"], steps[4]["note"]), ("1 photo is not sent yet.", "iVendNext did not answer. Tap Send again."))
        steps, _ = self.phone([ready], ("net", "slow"), ("photo", 0, "pic"), ("arrive", "off"))
        self.assertEqual(steps[-1]["bar"], "1 photo is not sent yet.")
        steps, _ = self.phone([ready], ("net", "slow"), ("photo", 0, "pic"), ("close",))                 # closed before the send returned
        self.assertEqual(steps[-1]["bar"], "1 photo is not sent yet.")

    def test_a_photo_taken_again_while_the_first_is_on_its_way_is_the_one_kept(self):
        steps, got = self.phone([row("a")], ("net", "slow"), ("photo", 0, "one"), ("photo", 0, "two"), ("arrive", "off"), ("net", "on"), ("resend",))
        self.assertEqual((steps[3]["bar"], steps[-1]["bar"], got), ("1 photo is not sent yet.", "", [["photo", "a", "two"]]))

    def test_send_again_from_the_list_says_what_happened_and_never_opens_the_checklist(self):
        steps, _ = self.phone([row("a")], ("net", "off"), ("photo", 0, "pic"), ("back",), ("resend",), ("net", "on"), ("resend",))
        self.assertEqual((steps[3]["note"], steps[3]["bar"], steps[3]["run_hidden"]), ("iVendNext did not answer. Tap Send again.", "1 photo is not sent yet.", True))
        self.assertEqual((steps[-1]["bar"], steps[-1]["run_hidden"]), ("", True))
        steps, _ = self.phone([row("a")], ("net", "off"), ("tap", 0, "No"), ("back",), ("net", "on"), ("resend",))
        self.assertEqual((steps[-1]["bar"], steps[-1]["run_hidden"]), ("", True))                       # an answer the same

    def test_send_again_sends_each_as_it_stands_when_its_turn_comes(self):
        """A photo and a Yes wait; the colleague taps Send again, and corrects the item to No while the photo goes."""
        steps, got = self.phone([row("a"), row("b")], ("net", "off"), ("photo", 0, "pic"), ("tap", 1, "Yes"), ("net", "slow"), ("resend",), ("tap", 1, "No"), ("arrive", "on", 1), ("arrive", "on", 0), ("arrive",))
        self.assertEqual((got, steps[-1]["bar"]), ([["answer", "b", "No"], ["photo", "a", "pic"]], ""))
        steps, got = self.phone([row("a")], ("net", "off"), ("photo", 0, "pic"), ("net", "slow"), ("resend",), ("resend",), ("arrive",))     # tapped twice
        self.assertEqual((got, steps[-1]["bar"], steps[-1]["note"]), ([["photo", "a", "pic"]], "", ""))

    def test_an_older_answers_reply_leaves_the_newer_one_that_waits(self):
        steps, got = self.phone([row("a")], ("net", "slow"), ("tap", 0, "Yes"), ("tap", 0, "No"), ("arrive", "on", 0), ("arrive", "off", 0), ("net", "on"), ("resend",))
        self.assertEqual((steps[4]["bar"], steps[-1]["bar"], got), ("1 answer is not sent yet.", "", [["answer", "a", "Yes"], ["answer", "a", "No"]]))

    def test_what_send_again_could_not_save_is_said_at_the_end(self):
        steps, _ = self.phone([row("a", kind="Number"), row("b")], ("net", "off"), ("type", 0, "x"), ("save", 0), ("photo", 1, "pic"), ("net", "slow"), ("resend",), ("arrive", "refuse", 0), ("arrive", "on", 0))
        self.assertEqual((steps[-1]["note"], steps[-1]["bar"]), ("No.", ""))

    def test_a_figure_typed_and_not_saved_outlives_done(self):
        steps, _ = self.phone([row("Chiller", kind="Number")], ("type", 0, "7"), ("done",))
        self.assertEqual((steps[-1]["boxes"], steps[-1]["said"]), (["7"], ["This question still needs an answer."]))

    def test_a_night_checklist_says_the_day_it_is_due(self):
        runs = {"state": "ok", "runs": [{"name": "R1", "template": "Night", "run_date": "2026-12-16", "due": "2026-12-17 06:00:00", "status": "Open", "findings": 0},
                                        {"name": "R2", "template": "Day", "run_date": "2026-12-16", "due": "2026-12-16 08:00:00", "status": "Open", "findings": 0}]}
        self.assertEqual(page(case="list", answers={"runs": runs})["cards"], ["Night16 Dec 2026 · due 17 Dec 2026 06:00 · open", "Day16 Dec 2026 · due 08:00 · open"])


if __name__ == "__main__":
    unittest.main()

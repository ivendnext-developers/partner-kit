#!/usr/bin/env python3
"""S66's canaries: each test that guards the site's signed context, the page's own session, the certify page, a finding
made once (with its to-do), the grading of each kind of answer, the range, the score, the required items a certification
waits for, a certified run closed to answers, a write that met another's, a photo kept once, the day's runs made once,
a resolved finding's to-do closed and only the app's own, must go RED when that check is removed. For each mutation
this copies the sample (and the kit folders it uses) to a temporary folder, runs the one test named on the unmutated
copy (it must pass, else BROKEN), applies ONE change (the anchor must match exactly once, and a Python mutant must
compile), runs the test again, and reports RED (the test caught it) or GREEN (a dead test). The runner is S64's: a
defect here is a defect there.

    python3 samples/s66_store_tasks/tests/canaries.py      # exit 0 only when every canary is RED
"""

from __future__ import annotations

import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, R = "service/app.py", "tsk.py"
T = "test_service."
M = "manifest.json"
K = "tsk.py"
W = "test_workflow.WorkflowTest."
RU = "test_rules."
RS = "test_retailer_steps."

PJ = "service/page.js"
PT = "test_page.PageTest."
CANARIES = [
    # 0.5.0: the retailer's own steps, and a finding that is closed
    ("a checklist at the retailer's step takes no answers", S, "    if at_step(run):\n        raise", "    if False:\n        raise",
     RS + "RunSteps.test_b_a_run_at_the_retailers_step_takes_no_answers_and_goes_on_to_the_end"),
    ("a certified run at a later step is certified, at no step", S, ' or run.get("status") == tsk.CERTIFIED else state', " else state",
     RS + "RunSteps.test_c_a_run_moved_on_after_certified_stays_certified_and_is_asked_nothing"),
    ("no pass puts a record back from the retailer's step", S, '["workflow_state", "=", tsk.RUN_OPEN]], limit=500)\n            except',
     '["workflow_state", "!=", state]], limit=500)\n            except', RS + "FindingSteps.test_c_a_finding_moved_on_after_resolved_or_cancelled_stays_closed_and_is_asked_nothing"),
    ("a refused step never stops the pass", S, "        if e.code != REFUSED_SAVE:\n            raise\n        return 0", "        raise",
     RS + "FindingSteps.test_b_a_finding_waits_for_the_retailers_step_and_the_pass_goes_on"),
    ("only a run still at Certified is signed", S, '                ["workflow_state", "=", tsk.RUN_CERTIFIED], ["certified_by"', '                ["status", "=", tsk.CERTIFIED], ["certified_by"',
     RS + "RunSteps.test_c2_a_run_moved_on_before_the_pass_is_never_signed_by_whoever_moved_it"),
    ("a run sent back is signed afresh", S, '            door.update(tsk.RUN, r["name"], {"certified_by": None, "certified_at": None})', "            pass",
     RS + "RunSteps.test_c_a_run_moved_on_after_certified_stays_certified_and_is_asked_nothing"),
    ("a retailer not yet updated signs nothing, quietly", S, "            if e.code == 417:           # a retailer not yet updated: the page", "            if False:           # a retailer not yet updated: the page",
     T + "PassTest.test_a_retailer_not_yet_updated_passes_with_nothing_to_put_in_step"),
    ("sent back and corrected at once, it is signed afresh", S, '{"certified_by": None, "certified_at": None} if run.get("certified_by") else {}', "{}",
     RS + "RunSteps.test_c3_sent_back_and_certified_again_within_one_pass_is_signed_by_the_second"),
    ("sent back to a state of the retailer's, it is unsigned too", S, '[["status", "=", tsk.OPEN], ["certified_by", "is", "set"]]', '[["workflow_state", "=", tsk.RUN_OPEN], ["certified_by", "is", "set"]]',
     RS + "RunSteps.test_c3_sent_back_and_certified_again_within_one_pass_is_signed_by_the_second"),
    ("a finding sent back is not resolved again", S, 'if todo.get("assigned_by") and todo.get("modified_by") == todo["assigned_by"]:', "if False:",
     RS + "FindingSteps.test_a_finding_the_retailer_sent_back_stays_open_and_its_to_do_opens_again"),
    ("nor one its owner closed by its to-do", S, '                door.update(tsk.TODO, todo["name"], {"status": "Closed"}) ', "                pass ",
     RS + "FindingSteps.test_a_finding_the_retailer_sent_back_stays_open_and_its_to_do_opens_again"),
    ("a lost read of the to-dos never refuses the page", S, "        except TenantError:\n            done = []", "        except KeyError:\n            done = []",
     RS + "FindingSteps.test_a_lost_read_of_the_to_dos_never_refuses_the_page"),
    ("a finding whose to-do was ticked off is on nobody's list", S, '("Marked fixed", "") for t in done', '("", "") for t in done',
     RS + "FindingSteps.test_b_a_finding_waits_for_the_retailers_step_and_the_pass_goes_on"),
    ("out of order again, a to-do ticked off opens again", S, 'if todo and todo[0].get("status") == "Closed":', "if False:",
     RS + "FindingSteps.test_out_of_order_again_with_the_to_do_ticked_off_opens_it_again"),
    ("the page names the retailer's step a finding waits at", S, 'elif state not in ("", tsk.RUN_OPEN):', "elif False:",
     RS + "FindingSteps.test_b_a_finding_waits_for_the_retailers_step_and_the_pass_goes_on"),
    ("a finding filed later is not closed by whoever filed it", S, 'who if state in ends else ""', "who",
     RS + "FindingSteps.test_c_a_finding_moved_on_after_resolved_or_cancelled_stays_closed_and_is_asked_nothing"),
    ("a finding closed by its to-do was closed by its owner", S, 'f.get("finding_owner") if f.get("modified_by") == f.get("owner") else ', "",
     RS + "FindingSteps.test_b_a_finding_waits_for_the_retailers_step_and_the_pass_goes_on"),
    ("a lost read of the findings never refuses the page", S, "        except TenantError:\n            return {}\n        out", "        except KeyError:\n            return {}\n        out",
     RS + "FindingSteps.test_a_lost_read_of_the_findings_never_refuses_the_page"),
    ("out of order again after a closed finding is a new one", S, "            if result == tsk.FINDING:                #", '            if result == tsk.FINDING and not row.get("finding"):                #',
     RS + "FindingSteps.test_out_of_order_again_after_the_finding_was_closed_makes_a_new_one_with_its_to_do"),
    ("a closed finding is never taken for the row's open one", S, '["row", "=", row["name"]], ["status", "=", tsk.F_OPEN]], limit=1)', '["row", "=", row["name"]]], limit=1)',
     RS + "FindingSteps.test_out_of_order_again_after_the_finding_was_closed_makes_a_new_one_with_its_to_do"),
    ("what the owner wrote stays", S, '"action": open_[name] or tsk.CLOSED_FROM_TODO', '"action": tsk.CLOSED_FROM_TODO',
     T + "PassTest.test_a_todo_its_owner_closed_resolves_its_finding"),
    ("page: a closed finding says so", PJ, 'if (r.result === "Finding" && over) {', "if (false) {",
     PT + "test_a_closed_finding_says_who_closed_it_never_that_it_waits_on_a_to_do_list"),
    ("page: in order again, a closed finding is not still being fixed", PJ, "if (r.finding && over) li", "if (false) li",
     PT + "test_a_closed_finding_says_who_closed_it_never_that_it_waits_on_a_to_do_list"),
    ("page: the retailer's step takes no answers", PJ, 'var closed = run.status === "Certified" || !!run.step;', 'var closed = run.status === "Certified";',
     PT + "test_a_checklist_at_the_retailers_own_step_says_so_and_takes_no_answers"),
    ("an update takes the login column off", M, '"in_list_view": 0', '"in_standard_filter": 0',
     "test_manifest.ManifestTest.test_the_runs_answers_name_who_answered_not_their_login"),
    ("0.4.0: the page names a person, never an e-mail address", S, '        r["sent_to_name"] = names.get(r.get("sent_to") or "") or ""',
     '        r["sent_to_name"] = r.get("sent_to") or ""', T + "NamesTest.test_the_page_names_people_by_their_full_name_never_their_address"),
    ("0.4.0: who answered, by name", S, '        r["answered_by_name"] = names.get(r.get("answered_by") or "") or ""',
     '        r["answered_by_name"] = r.get("answered_by") or ""', T + "NamesTest.test_the_page_names_people_by_their_full_name_never_their_address"),
    ("0.4.0: a refused read of names never refuses the answer", S,
     "                if e.code not in (403, 417):\n                    return out                # not kept: asked again at the next tap\n                got = {}",
     "                raise", T + "NamesTest.test_a_refused_read_names_no_one_and_the_answer_stands"),
    ("0.4.0: a lost read of names never refuses the answer, and is asked again", S,
     "                    return out                # not kept: asked again at the next tap", "                    raise",
     T + "NamesTest.test_a_lost_read_names_no_one_this_time_and_asks_again_next_time"),
    ("0.4.0: names are read once, not at every tap", S, "            if kept is None:\n                want.append(u)",
     "            if True:\n                want.append(u)", T + "NamesTest.test_names_are_read_once_for_a_while"),
    ("0.4.0: who certified, by name", S, '                           + [run.get("certified_by")])', "                           )",
     T + "NamesTest.test_a_certified_run_names_who_certified_it"),
    ("0.4.0 page: who answered, by name", PJ, 'r.answered_by_name ? " Answered by " + r.answered_by_name + "." : "";',
     '" Answered by " + r.answered_by + ".";', PT + "test_a_colleague_reads_a_person_and_plain_words_never_an_address_or_a_score"),
    ("0.4.0 page: a nameless finding reads as a sentence", PJ, '(r.sent_to_name ? who + ", who fixes it" : who)',
     'who + ", who fixes it"', PT + "test_a_colleague_reads_a_person_and_plain_words_never_an_address_or_a_score"),
    ("0.4.0 page: the supervisor has no Done", PJ, '    show("finish", !supervisor() && run.status !== "Certified" && !run.step);', "",
     PT + "test_the_supervisor_keeps_the_score_and_has_no_done"),
    ("0.4.0 page: the line above Done counts what is left (the redeclared array of the reviews)", PJ,
     "    var left = run.rows.filter(function (r) { return r.required && !r.result; }).length;",
     "    var left = run.missing || [];", PT + "test_the_line_above_done_counts_the_required_questions_left"),
    ("0.4.0 page: a message on its own question", PJ, "    if (state.msg && state.msg.row === r.name) {", "    if (false) {",
     PT + "test_a_message_is_said_on_its_own_question_once"),
    ("0.4.0 page: a message is said once", PJ, "    state.msg = null;\n  }", "  }",
     PT + "test_a_message_is_said_on_its_own_question_once"),
    ("0.4.0 page: opens at the next question with no answer", PJ, "if (!r.result) { i = k; return true; }",
     "if (true) { i = k; return true; }", PT + "test_the_page_opens_at_the_first_question_with_no_answer"),
    ("0.4.0 page: a figure's box keeps figures", PJ, '.replace(/[^0-9.,-]/g, "")', '.replace(/[^0-9a-z.,-]/g, "")',
     PT + "test_a_figures_box_keeps_figures_only"),
    ("0.4.0 page: a typed figure survives a redraw", PJ, "li.typed.value = t.value;", "0;",
     PT + "test_a_figure_typed_and_not_saved_stays_but_a_refused_one_shows_what_is_kept"),
    ("0.4.0 page: a refused figure shows what is kept", PJ, " && !(state.msg && state.msg.row === r.name && !state.msg.aside)) li.typed", ") li.typed",
     PT + "test_a_figure_typed_and_not_saved_stays_but_a_refused_one_shows_what_is_kept"),
    ("0.4.0 page: no false done before an answer", PJ, '    else if (answered) words += " · The checklist is done.";',
     '    else words += " · The checklist is done.";', PT + "test_a_checklist_with_no_required_question_is_not_done_before_an_answer"),
    ("0.4.0: the list counts today's answers", S, '            r["total"], r["answered"] = len(answers), sum(1 for a in answers if a.get("result"))',
     "            pass", T + "ListTest.test_the_list_counts_todays_answers_and_a_failed_read_only_leaves_the_count_out"),
    ("0.4.0: a failed count read never fails the list", S, "            except TenantError:\n                continue", "            except KeyError:\n                continue",
     T + "ListTest.test_the_list_counts_todays_answers_and_a_failed_read_only_leaves_the_count_out"),
    ("0.4.0 page: the list's count for the colleague", PJ, 'r.total ? r.answered + " of " + r.total + " done" :', "",
     PT + "test_the_list_says_how_far_each_checklist_is_never_a_score"),
    ("0.4.0 page: Not yet does not move the supervisor's page", PJ, '".", false, true);', '".");',
     PT + "test_the_supervisors_not_yet_line_does_not_move_the_page_on_a_redraw"),
    ("0.4.0 page: Done's line stands over the list", PJ, "      if (done) note(done, true);", "",
     PT + "test_done_goes_to_the_question_left_or_back_to_the_list_with_its_line"),
    ("0.4.0 page: Done with a question left goes to it", PJ, '      say(run.rows[i], "This question still needs an answer.", true);', "",
     PT + "test_done_goes_to_the_question_left_or_back_to_the_list_with_its_line"),
    ("an unset Handheld secret is never an empty key", S, "            return ([secret.encode()] if secret else [], self.tenant)",
     "            return ([secret.encode()], self.tenant)", T + "OpeningTest.test_with_no_handheld_secret_set_a_handheld_context_opens_nothing"),
    ("the Handheld's store reaches the page", S, '        if mode == "handheld" and isinstance(payload.get("store"), str) and payload["store"]:',
     "        if False:", T + "OpeningTest.test_opened_under_apps_on_the_handheld_the_page_opens_at_its_store_and_answers"),
    ("the page never certifies by itself", S, "                return _refused(why or CERTIFY_IN_DESK, run=self.page_run(run, door, site))",
     "                return {\"state\": \"saved\", \"run\": self.page_run(run, door, site)}", T + "AnswerTest.test_certification_is_refused_while_a_required_item_is_blank_then_given"),
    ("the page names the blank required items", S, "return _refused(why or CERTIFY_IN_DESK,", "return _refused(CERTIFY_IN_DESK,",
     T + "AnswerTest.test_certification_is_refused_while_a_required_item_is_blank_then_given"),
    ("a retailer still on 0.1 still certifies", S, "            if why or not legacy(run):", "            if True:",
     T + "AnswerTest.test_a_retailer_still_on_0_1_certifies_on_the_page_as_before"),
    ("a retailer not yet updated passes quietly", S, "                if e.code == 417:       # a retailer not yet updated", "                if False:       # a retailer not yet updated",
     T + "PassTest.test_a_retailer_not_yet_updated_passes_with_nothing_to_put_in_step"),
    ("a run nobody opened is never certified empty", "tsk.py", 'CERTIFY_CONDITION = "doc.answers and not [', 'CERTIFY_CONDITION = "not [',
     W + "test_certify_is_offered_only_when_no_required_item_lacks_its_answer"),
    # 0.2.0: certification and findings as workflows
    ("an optional item never holds the Certify step", "tsk.py", 'CERTIFY_CONDITION = "doc.answers and not [a for a in doc.answers if a.required and not a.result]"',
     'CERTIFY_CONDITION = "not [a for a in doc.answers if not a.result]"', W + "test_certify_is_offered_only_when_no_required_item_lacks_its_answer"),
    ("a run with an unanswered required item is never certified", "manifest.json", '"allowed": "PP TSK Supervisor",\n     "allow_self_approval": 1,\n     "condition": "doc.answers and not [a for a in doc.answers if a.required and not a.result]",',
     '"allowed": "PP TSK Supervisor",\n     "allow_self_approval": 1,\n     "condition": "1",', W + "test_certify_is_offered_only_when_no_required_item_lacks_its_answer"),
    ("the certified state writes the typed Status", "manifest.json", '"update_value": "Certified",', '"update_value": "Open",', W + "test_each_state_writes_the_typed_status"),
    ("old records take the step their status says", S, '                done += moved(door, dt, r["name"], {"workflow_state": state})', "                pass",
     T + "PassTest.test_an_updated_retailers_old_runs_and_findings_take_the_step_their_status_says"),
    ("the pass signs a certified run", S, '"closed": self.close_todos(door), "signed": signed, "in_step": self.into_steps(door)}', '"closed": self.close_todos(door), "signed": 0, "in_step": self.into_steps(door)}',
     T + "AnswerTest.test_certification_is_refused_while_a_required_item_is_blank_then_given"),
    # who is answering
    ("the context's signature is checked", S,
     "    if not hmac.compare_digest(hmac.new(secret.encode(), raw, hashlib.sha256).digest(), got):\n        return None, \"unknown\"",
     "    if False:\n        return None, \"unknown\"", T + "OpeningTest.test_a_forged_or_run_out_or_userless_context_is_refused"),
    ("a run-out context is refused", S, 'now > payload["exp"] or', "False or",
     T + "OpeningTest.test_a_forged_or_run_out_or_userless_context_is_refused"),
    ("a context with no user is refused", S, 'if not isinstance(user, str) or not user or user == "Guest":', "if False:",
     T + "OpeningTest.test_a_forged_or_run_out_or_userless_context_is_refused"),
    ("the session's signature is checked", S, "        if not any(session_holds(token, s.decode()) for s in secrets):",
     "        if False:", T + "OpeningTest.test_a_session_runs_out_after_four_hours_and_a_forged_one_is_refused"),
    ("the session runs out", S, '        if self.now() > claims["x"]:', "        if False:",
     T + "OpeningTest.test_a_session_runs_out_after_four_hours_and_a_forged_one_is_refused"),
    ("only the certify page certifies", S, '        if mode != "certify":', "        if False:",
     T + "AnswerTest.test_only_the_certify_page_certifies"),
    ("an unsigned call reads nothing", S, "        if not claims:\n            raise", "        if False:\n            raise",
     T + "RoutesTest.test_an_unsigned_call_is_refused_and_nothing_is_read"),
    # the answers
    ("No is a finding", R, 'IN_ORDER if answer == "Yes" else FINDING', "IN_ORDER", RU + "GradeTest.test_yes_is_in_order_and_no_is_a_finding"),
    ("a figure above the range is a finding", R, "(high is not None and x > high)", "False",
     RU + "GradeTest.test_a_number_is_checked_against_its_range_ends_included"),
    ("a figure below the range is a finding", R, "(low is not None and x < low)", "False",
     RU + "GradeTest.test_a_number_is_checked_against_its_range_ends_included"),
    ("a photo item needs its photo", R, '        if not (photo or row.get("photo")):', "        if False:",
     RU + "GradeTest.test_a_photo_needs_the_photo_and_a_text_needs_words"),
    ("a blank optional item counts neither way", R, '    counted = [r for r in rows if _ticked(r.get("required"), True) or r.get("result")]',
     "    counted = rows",
     RU + "RunTest.test_the_score_counts_required_items_and_answered_optional_ones"),
    ("a certification waits for required items", R, '    if not left:\n        return ""', '    if True:\n        return ""',
     RU + "RunTest.test_a_certification_waits_for_required_items_only"),
    ("a certified run takes no more answers", S, '    if run.get("status") == tsk.CERTIFIED:\n        raise _Answer(200, _refused(SIGNED_OFF))',
     "    if False:\n        raise _Answer(200, _refused(SIGNED_OFF))",
     T + "AnswerTest.test_certification_is_refused_while_a_required_item_is_blank_then_given"),
    ("a retry finds the finding it made", S, "        made = found[0] if found else door.insert(", "        made = door.insert(",
     T + "AnswerTest.test_a_retry_after_a_lost_answer_finds_the_finding_it_made"),
    ("a retry finds the to-do it made", S, '        if not todo:',
     "        if True:", T + "AnswerTest.test_a_retry_after_a_lost_answer_finds_the_finding_it_made"),
    ("the store's owner gets the finding", R, "    return row.get(\"finding_owner\") or store_owner or keeper or answered_by",
     "    return row.get(\"finding_owner\") or keeper or answered_by",
     T + "AnswerTest.test_a_number_out_of_range_raises_one_finding_and_one_todo_for_the_stores_owner"),
    ("a write that met another's is read and written again", S, "                if e.kind == STALE:\n                    continue\n                raise\n            return saved\n        raise _Answer(200, _refused(BUSY))\n\n    def answer",
     "                raise\n            return saved\n        raise _Answer(200, _refused(BUSY))\n\n    def answer",
     T + "AnswerTest.test_two_people_answering_at_once_both_land"),
    ("the questions are copied once", S, '            if run.get("answers"):\n                return run', '            if False:\n                return run',
     T + "AnswerTest.test_the_runs_questions_are_copied_from_its_template_once"),
    ("a photo is kept once", S, '        url = kept[0]["file_url"] if kept else', "        url =",
     T + "AnswerTest.test_a_photo_is_attached_to_the_run_privately_and_answers_a_photo_item"),
    ("only a JPEG is taken", S, '        if not raw.startswith(b"\\xff\\xd8"):', "        if not raw:",
     T + "AnswerTest.test_a_photo_is_attached_to_the_run_privately_and_answers_a_photo_item"),
    ("a photo too big for the hosting is refused", S, "        if len(raw) > PHOTO_MAX:", "        if False:",
     T + "AnswerTest.test_a_photo_too_big_or_on_a_certified_run_attaches_nothing"),
    ("a photo on a certified run attaches nothing", S, "        takes_answers(run)\n        row = next(", "        row = next(", T + "AnswerTest.test_a_photo_too_big_or_on_a_certified_run_attaches_nothing"),
    ("a photo after the No reaches the finding", S, '                    door.update(tsk.FINDING_DT, kept["finding"], {"photo": url})', "                    pass",
     T + "AnswerTest.test_a_photo_taken_after_the_no_reaches_its_finding"),
    ("head office gets a finding no one else owns", S, '            row, self.store_owner(door, run.get("store") or ""), self.keeper(door, run.get("template") or ""), user)',
     '            row, self.store_owner(door, run.get("store") or ""), "", user)', T + "AnswerTest.test_no_is_a_finding_and_with_no_owner_set_head_office_gets_it"),
    ("the to-do is assigned by the app's own user", S, '"assigned_by": made.get("owner") or None, ', "",
     T + "AnswerTest.test_a_number_out_of_range_raises_one_finding_and_one_todo_for_the_stores_owner"),
    # the pass
    ("a template opens from its hour", R, "    return now.time() >= at", "    return True",
     T + "PassTest.test_the_pass_opens_one_run_per_store_once_its_hour_has_come"),
    ("two passes at once make one run", S, "                    if e.kind not in TWICE:\n                        raise", "                    raise",
     T + "PassTest.test_two_passes_at_once_make_one_run"),
    ("a site with no retail mark opens named stores", S, "            if e.code in (400, 403, 417):", "            if False:",
     T + "PassTest.test_a_site_with_no_retail_store_mark_opens_only_named_stores"),
    ("only a resolved finding's to-do closes", S, '            if t.get("reference_name") in done:', "            if True:",
     T + "PassTest.test_a_resolved_finding_closes_its_todo_on_the_next_pass"),
    ("a to-do closed in Desk resolves its finding", S, "            elif moved(door, tsk.FINDING_DT, name, {", "            elif 0 and moved(door, tsk.FINDING_DT, name, {", T + "PassTest.test_a_todo_its_owner_closed_resolves_its_finding"),
    # 0.5.1: a photo beside an answer that waits, a photo not sent, a night checklist
    ("a photo's reply leaves the answer that waits", PJ, "{ var u = stored(); delete u[k]; keep(u); delete photos[k]; }", "{ var u = stored(); delete u[k]; delete u[key(e.run, e.row)]; keep(u); delete photos[k]; }",
     PT + "test_a_photo_saved_or_refused_leaves_the_answer_that_waits"),
    ("a photo's words leave the figure typed", PJ, " && !state.msg.aside)", ")", PT + "test_a_figure_typed_stays_in_its_box_through_a_photo_of_the_same_item"),
    ("a photo not sent is counted", PJ, "      if (photos[k] === image && done) {", "      if (photos[k] === image) {", PT + "test_a_photo_that_could_not_be_sent_is_counted_and_send_again_sends_it"),
    ("a photo is written down before it is sent", PJ, 'photo: run.template + ", " + r.question }; keep(u);', 'photo: run.template + ", " + r.question };', PT + "test_a_photo_on_its_way_is_not_said_to_be_unsent_and_done_waits_for_it"),
    ("a photo on its way is not counted as unsent", PJ, "all[k].user === state.user && !going[k])", "all[k].user === state.user)", PT + "test_a_photo_on_its_way_is_not_said_to_be_unsent_and_done_waits_for_it"),
    ("Done waits for a photo on its way", PJ, "    if (Object.keys(going).length) {", "    if (false) {", PT + "test_a_photo_on_its_way_is_not_said_to_be_unsent_and_done_waits_for_it"),
    ("the newer photo of an item is the one kept", PJ, "      if (photos[k] === image && done) {", "      if (done || photos[k] !== image) {", PT + "test_a_photo_taken_again_while_the_first_is_on_its_way_is_the_one_kept"),
    ("Send again sends the photo", PJ, "          if (photos[k]) return sendPhoto", "          if (false) return sendPhoto", PT + "test_a_photo_that_could_not_be_sent_is_counted_and_send_again_sends_it"),
    ("Send again from the list never opens the checklist", PJ, 'state.run.name === run && !$("run").hidden; }', "state.run.name === run; }", PT + "test_send_again_from_the_list_says_what_happened_and_never_opens_the_checklist"),
    ("photos are counted apart from answers", PJ, "return u[k].photo; }).length;", "return false; }).length;", PT + "test_answers_and_photos_are_counted_together_and_the_last_photo_of_an_item_is_sent"),
    ("a photo lost with the page is asked for by its question", PJ, "      if (lost.length) said.push", "      if (false) said.push", PT + "test_a_photo_lost_with_the_page_is_still_counted_then_asked_for_again"),
    ("Send again reads each entry when its turn comes", PJ, "        var e = unsentAll()[k];\n", "        var e = (said.u = said.u || JSON.parse(JSON.stringify(stored())))[k];\n", PT + "test_send_again_sends_each_as_it_stands_when_its_turn_comes"),
    ("an older answer's reply leaves the newer one", PJ, "if (u[k] && u[k].answer === v) delete u[k];", "delete u[k];", PT + "test_an_older_answers_reply_leaves_the_newer_one_that_waits"),
    ("a refusal at Send again is said at the end", PJ, "      if (said.length) note(said.join", "      if (false) note(said.join", PT + "test_what_send_again_could_not_save_is_said_at_the_end"),
    ("Done leaves a figure typed and not saved", PJ, '"This question still needs an answer.", true);', '"This question still needs an answer.");', PT + "test_a_figure_typed_and_not_saved_outlives_done"),
    ("a night checklist names the day it is due", PJ, '(next ? day(r.due) + " " : "")', '""', PT + "test_a_night_checklist_says_the_day_it_is_due"),
    ("a Due by before Opens at is the next day's", "tsk.py", "        day += datetime.timedelta(days=1)", "        pass", "test_rules.OpensTest.test_a_template_opens_from_its_hour_every_day_unless_disabled"),
    # the routes
    ("a test call is checked with the page's own secret", S, "            if stamp and hmac.compare_digest(want, sig):", "            if stamp:",
     T + "RoutesTest.test_a_test_call_is_checked_with_the_pages_own_secret"),
    ("only the page's own files are served", S, "                    if rest in STATIC:", "                    if rest in STATIC or rest.endswith('.py'):",
     T + "RoutesTest.test_the_page_is_served_at_both_addresses_and_framed_by_the_site"),
]


def run(name, path, anchor, mutant, test) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="s66-canary-")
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

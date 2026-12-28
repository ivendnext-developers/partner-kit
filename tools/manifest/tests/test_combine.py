"""One app from several samples, Add a sample, and the newer-version notice (tools/manifest/combine.py):

    python3 -m unittest discover -s tools/manifest/tests -p 'test_combine.py' -v

Each refusal's words are fixed (M01-M05, M34, M35). Each app is made in a scratch folder; the samples are
the kit's own, except where a refusal needs a pair the kit does not have (two modules at one extension point, two samples
answering the same route): those are made from the kit's samples in a scratch samples folder.
"""
import base64
import copy
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import urllib.parse
import urllib.request
import tempfile
import unittest
import unittest.mock

HERE = pathlib.Path(__file__).resolve().parent
KIT = pathlib.Path(os.environ.get("PARTNER_KIT") or HERE.parents[2]).resolve()
sys.path.insert(0, str(HERE.parent))
import combine  # noqa: E402
import rename  # noqa: E402
import start  # noqa: E402

PREFIX = "ACME HK"


def tree(folder: pathlib.Path) -> dict:
    """{path: sha256} of every file: a byte compare of a whole folder."""
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def scratch_sample(samples: pathlib.Path, src: str, name: str, prefix: str, edit=None) -> None:
    """A copy of a kit sample under another name and prefix, in a scratch samples folder."""
    shutil.copytree(KIT / "samples" / src, samples / name, ignore=shutil.ignore_patterns("__pycache__", "screenshots"))
    mp = samples / name / "manifest.json"
    m, _ = rename.rename(json.loads(mp.read_text(encoding="utf-8")), prefix)
    if edit:
        edit(m)
    mp.write_text(json.dumps(m, indent=1), encoding="utf-8")


class EveryTick(unittest.TestCase):
    """MAKEEASY: a sample offered with a tick makes an app, each on its own; the ones with no tick are those with no manifest."""

    def test_every_tickable_sample_makes_a_one_sample_app_and_no_tick_means_no_manifest(self):
        refused = []
        for path in sorted((KIT / "samples").iterdir()):
            if not path.is_dir():
                continue
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    combine.combine([path.name], "ACME CENSUS", pathlib.Path(tmp))
                except combine.Refused as e:
                    refused.append((path.name, e.code))
            with self.subTest(sample=path.name):
                offered = not (combine.sample_info.config_pack(path) or combine.sample_info.by_hand(path))
                self.assertEqual((path.name, "M35") in refused, not offered)
        self.assertEqual([r for r in refused if r[1] != "M35"], [])
        self.assertEqual(sorted(r[0].split("_")[0] for r in refused),
                         sorted(["s5", "s6", "s7", "s8", "s9", "s10", "s12", "s13", "s29", "s30"]))

    def test_every_sample_can_be_listed_its_record_types_give_a_guide_address(self):  # the App library refuses one with none
        for path in sorted((KIT / "samples").iterdir()):
            m = combine.sample_info.manifest(path) if path.is_dir() else None
            if not m:
                continue
            guides = {s.get("doc_type") for s in m.get("property_setters") or [] if s.get("property") == "documentation"}
            for t in m.get("doctypes") or []:
                if not t.get("istable"):
                    with self.subTest(sample=path.name, record=t.get("name")):
                        self.assertIn(t.get("name"), guides)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.into = pathlib.Path(self.tmp.name)

    def make(self, samples, prefix=PREFIX, **kw):
        out = io.StringIO()
        folder = combine.combine(samples, prefix, self.into, out=out, **kw)
        return folder, out.getvalue()

    def manifest(self, folder):
        return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))

    def app_json(self, folder):
        return json.loads((folder / "app.json").read_text(encoding="utf-8"))

    def check(self, folder):
        r = subprocess.run([sys.executable, "-I", str(KIT / "tools" / "check" / "check.py"), str(folder)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("CHECK GREEN", r.stdout)


class Combine(Base):
    @classmethod
    def setUpClass(cls):
        cls.ctmp = tempfile.TemporaryDirectory()
        out = io.StringIO()
        cls.app = combine.combine(["s23_till_guard", "s22_customer_loyalty"], PREFIX, pathlib.Path(cls.ctmp.name), test=True,
                                  out=out)
        cls.out = out.getvalue()

    @classmethod
    def tearDownClass(cls):
        cls.ctmp.cleanup()

    def test_two_samples_make_one_app_with_the_rows_summary_lines_and_its_tests_run_green(self):
        lines = self.out.splitlines()
        self.assertRegex(lines[0], r"^Made\. 2 samples, 1 app\. CHECK GREEN · (\d+) tests run, \1 passed\.$")
        self.assertGreater(int(re.search(r"(\d+) tests run", lines[0]).group(1)), 200)   # both samples' own tests ran
        self.assertEqual(lines[1], "What is in it: Checkout limits (tgr): a check at Pay, a capture on scan; Cash-back "
                                   "loyalty (lyl): members, cash back, a till key, a wallet. One service, one feed, one app "
                                   "user.")
        self.assertEqual(self.app.name, "acme_hk")

    def test_each_samples_names_take_its_tag(self):
        m = self.manifest(self.app)
        names = {d["name"] for d in m["doctypes"]}
        self.assertIn("ACME HK TGR Settings", names)
        self.assertTrue(any(n.startswith("ACME HK LYL ") for n in names))
        self.assertTrue(all(n.startswith(("ACME HK TGR ", "ACME HK LYL ")) for n in names), names)
        keys = {s["key"] for s in m["extension_subscriptions"]}
        self.assertEqual(keys, {"tgr_guard", "tgr_on_scan"})
        self.assertEqual([k["key"] for k in m["remote_keys"]], ["acme_hk_lyl_member"])
        for f in m.get("custom_fields") or []:
            self.assertTrue(f["fieldname"].startswith(("acme_hk_tgr_", "acme_hk_lyl_")), f["fieldname"])
        self.assertEqual((m["prefix"], m["app"]), ("ACME HK", "acme_hk"))

    def test_one_integration_role_holds_every_samples_rights(self):
        m = self.manifest(self.app)
        roles = {r for s in json.dumps(m).split('"') for r in [s] if r.endswith(" Integration")}
        self.assertEqual(roles, {"ACME HK Integration"})
        rows = [p for d in m["doctypes"] for p in d.get("permissions") or [] if p.get("role", "").endswith("Integration")]
        self.assertTrue(rows and all(p["role"] == "ACME HK Integration" for p in rows))
        self.assertTrue({d["name"] for d in m["doctypes"] if any(p["role"] == "ACME HK Integration"
                                                                 for p in d.get("permissions") or [])}
                        & {"ACME HK TGR Settings"})

    def test_canary_no_tagged_integration_role_is_written(self):
        text = (self.app / "manifest.json").read_text(encoding="utf-8")
        self.assertNotIn("ACME HK TGR Integration", text)
        self.assertNotIn("ACME HK LYL Integration", text)
        for p in (self.app / "service").rglob("*.py"):
            self.assertNotRegex(p.read_text(encoding="utf-8"), r"ACME HK (TGR|LYL) Integration", p.name)

    def test_one_feed_with_the_union_of_the_events(self):
        feeds = self.manifest(self.app)["registered_applications"]
        self.assertEqual(len(feeds), 1)
        self.assertEqual(feeds[0]["name"], "ACME HK Feed")
        self.assertIn("ACME HK TGR Settings", feeds[0]["events"])
        self.assertIn("Customer", feeds[0]["events"])

    def test_one_service_mounts_each_sample_under_its_tag_and_fills_its_prefix_setting(self):
        d = json.loads((self.app / "service" / "dispatch.json").read_text(encoding="utf-8"))
        self.assertEqual(set(d["mounts"]), {"tgr", "lyl"})
        self.assertEqual(d["mounts"]["tgr"]["prefix_setting"], "TGR_PREFIX")
        self.assertEqual(d["mounts"]["tgr"]["prefix"], "ACME HK TGR")
        paths = [p for m in d["mounts"].values() for p in m["points"]]
        self.assertEqual(len(paths), len(set(paths)))
        for tag, m in d["mounts"].items():
            self.assertTrue(all(p.startswith(f"/{tag}/") for p in m["points"]), m["points"])
        aj = self.app_json(self.app)
        self.assertEqual((aj["runs"], aj["handler"], aj["package"]), ("function", "service/app.lambda_handler", ["service"]))
        names = [e["name"] for e in aj["env"]]
        self.assertNotIn("TGR_PREFIX", names)
        self.assertNotIn("LYL_PREFIX", names)
        self.assertEqual(aj["schedule"], {"feed": "rate(1 minute)"})      # the app's one reader runs S22's pass
        self.assertEqual(d["feed"], {"schedule": "feed", "parts": {"lyl": {"pass": "pass", "reads": [
            "Customer", "POS Invoice", "Purchase Receipt"]}}})

    def test_every_setting_carries_purpose_required_and_together(self):
        for e in self.app_json(self.app)["env"]:
            self.assertTrue(isinstance(e.get("purpose"), str) and e["purpose"].strip(), e)
            self.assertIsInstance(e.get("required"), bool)
            self.assertIsInstance(e.get("together"), list)

    def test_the_kits_check_is_green(self):
        self.check(self.app)

    def test_the_readme_says_what_is_in_the_folder_and_how_to_run_it(self):
        text = (self.app / "README.md").read_text(encoding="utf-8")
        for s in ("What is in this folder", "What you can change safely", "What to leave alone", "Run it on your laptop",
                  "Run it on your own server", "Change it with your AI assistant"):
            self.assertIn(f"\n## {s}\n", text)
        what = text.split("## What is in this folder", 1)[1].split("\n## ", 1)[0]
        for row in ("| `service/tgr/` | Checkout limits, the check at Pay and the capture on scan |",
                    "| `service/lyl/` | Cash-back loyalty |",
                    "| `manifest.json` | the lists, fields, keys and points the site installs |",
                    "| `app.json` | the app's name, version, settings and card |"):
            self.assertIn(row, what)
        server = text.split("## Run it on your own server", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`ivn package` writes `package.zip` for your own function host", server)
        for e in self.app_json(self.app)["env"]:
            self.assertIn(f"`{e['name']}`: {e['purpose']}", server)
        self.assertIn("Give it a public https address and put that address on Where the service runs.", server)
        self.assertIn("Nothing to install: the samples use Python's standard library.", text)
        # in the app's own folder, so the line works in the kit and in the unzipped download alike
        self.assertIn("In the app's folder (`apps/acme_hk/` in the kit, or the folder you unzipped):", text)
        self.assertIn("python3 -m unittest discover -s tests\npython3 service/app.py --local", text)
        self.assertIn("It reads test values from .env.local, which New app wrote for you; put your own outside keys there. "
                      "It answers on http://localhost:8000.", text)
        self.assertIn("Change it with your AI assistant: open your copy of the kit in it. It reads AGENTS.md, which knows "
                      "this folder.", text)
        self.assertIn("names already installed at a site; the samples record in `app.json`; `service/_kit/`".lower(),
                      text.lower())

    def test_licence_and_third_party_notices(self):
        self.assertEqual((self.app / "LICENSE").read_bytes(), (KIT / "tools" / "app_template" / "LICENSE").read_bytes())
        third = (self.app / "THIRD_PARTY.md").read_text(encoding="utf-8")
        self.assertIn("s23_till_guard", third)
        self.assertIn("s22_customer_loyalty", third)
        readme = (self.app / "README.md").read_text(encoding="utf-8")
        self.assertIn("`LICENSE`, `THIRD_PARTY.md`", readme)

    def test_the_samples_record_lives_in_app_json(self):
        rec = self.app_json(self.app)["samples"]
        self.assertEqual([r["name"] for r in rec], ["s23_till_guard", "s22_customer_loyalty"])
        for r in rec:
            self.assertTrue(set(r) >= {"name", "version", "kit_commit", "files", "entries"})
            for path, h in r["files"].items():
                self.assertEqual(hashlib.sha256((self.app / path).read_bytes()).hexdigest(), h, path)
        self.assertEqual(rec[0]["version"], json.loads((KIT / "samples/s23_till_guard/app.json").read_text())["version"])
        self.assertIn("manifest:title", rec[0]["entries"])

    def test_env_local_holds_test_values_only(self):
        text = (self.app / ".env.local").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^IVN_TEST_SECRET=[0-9a-f]{48}$")
        self.assertIn(".env.local", (self.app / ".gitignore").read_text())

    def test_the_kits_helpers_are_copied_with_a_copy_header(self):
        for p in (self.app / "service" / "_kit").rglob("*"):
            if p.is_file():
                self.assertTrue(p.read_text(encoding="utf-8").startswith("# COPY of the iVendNext partner kit's"), p)
        for p in (KIT / "tools" / "app_template" / "service").glob("*.py"):
            copy_ = self.app / "service" / "_kit" / p.name
            if p.name in ("app.py", "core.py"):               # the template's example service is not a helper
                self.assertFalse(copy_.exists())
                continue
            text = copy_.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# COPY of the iVendNext partner kit's tools/app_template/service/" + p.name))
            self.assertTrue(text.endswith(p.read_text(encoding="utf-8")))

    def test_the_folder_moved_outside_the_kit_runs_its_tests_and_its_local_service(self):
        with tempfile.TemporaryDirectory() as d:
            moved = pathlib.Path(d) / "elsewhere" / "acme_hk"
            shutil.copytree(self.app, moved)
            for p in moved.rglob("*"):
                if p.is_file() and p.suffix in (".py", ".json", ".md"):
                    self.assertNotIn(str(KIT), p.read_text(encoding="utf-8"), p)
            env = {"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=moved, env=env,
                               capture_output=True, text=True, timeout=1800)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            self.assertEqual(len(re.findall(r"SAMPLE \S+ ran=\d+ ok=True", r.stderr)), 2, r.stderr[-1000:])
            sys.path.insert(0, str(HERE))
            import local_call  # noqa: E402
            answers = local_call.call_every_point(moved)
            self.assertTrue(answers)
            for path, signed, mis in answers:
                if signed[1].get("error", "").startswith("not connected"):      # the signature held; it has no key of the site here
                    self.assertEqual(signed[0], 403, path)
                else:
                    self.assertEqual((signed[0], signed[1]["test"]), (200, "ok"), path)
                self.assertEqual(mis[0], 401, path)


class PagePlacement(unittest.TestCase):
    """A page's Logs line names where it opens (a developer's report, 23 Nov: a till key's page read *a page in Desk*)."""

    def test_a_pages_kind_follows_its_placement(self):
        sys.path.insert(0, str(KIT / "tools" / "app_template" / "service"))
        import calllog  # noqa: PLC0415
        page = {"point": "page", "endpoint_url": "https://x.example/board", "key": "k"}
        kinds = [next(iter(combine.routes({"extension_subscriptions": [dict(page, **({"page_placement": p} if p else {}))]})
                            .values()))[0] for p in ("Till key", "Desk page", "Till key and Desk page", None)]
        self.assertEqual([calllog.plain(k) for k in kinds], ["a till key's page", "a page in Desk",
                                                            "a page on a till key and in Desk", "a till key's page"])


class DeskButtons(Base):
    """A Desk button names its subscription by key (its `service`): combined or added, it names the tagged key, so the
    kit's check passes (found by EASY3a's walk, 2026-11-01: S23 with S49 was refused by the check)."""

    def test_a_desk_button_names_its_tagged_subscription_combined_and_added(self):
        folder, _ = self.make(["s23_till_guard", "s49_post_sale_feedback"])
        m = self.manifest(folder)
        keys = {s["key"] for s in m["extension_subscriptions"]}
        self.assertEqual([a["service"] for a in m["desk_actions"]], ["psf_send"])
        self.assertIn("psf_send", keys)
        self.assertEqual(combine.kit_check(folder)[0], 0, combine.kit_check(folder)[1])
        other = pathlib.Path(self.tmp.name) / "add"
        other.mkdir()
        app = combine.combine(["s23_till_guard", "s22_customer_loyalty"], "ACME AD", other, out=io.StringIO())
        combine.add("s49_post_sale_feedback", app)
        m2 = self.manifest(app)
        self.assertEqual([a["service"] for a in m2["desk_actions"]], ["psf_send"])
        self.assertEqual(combine.kit_check(app)[0], 0, combine.kit_check(app)[1])


class PlanningPages(unittest.TestCase):
    """A sample's planning screen that is a page keeps pointing at its page once the combine tags the page's key: the check
    refuses a name that is no screen of the app."""

    def test_a_planning_page_follows_its_tagged_key(self):
        import validate
        part = combine.make_part("s94_assortment_planning", PREFIX, "acme_app", True, KIT / "samples")
        m = combine.app_view(part)
        named = [x["name"] for x in m["planning_screens"] if x["kind"] == "page"]
        self.assertTrue(named)
        self.assertLessEqual(set(named), {s["key"] for s in m["extension_subscriptions"]})
        self.assertNotEqual(named, [x["name"] for x in part.manifest["planning_screens"] if x["kind"] == "page"])   # tagged
        self.assertEqual([r for r in validate.validate(m) if r["where"].startswith("planning_screens")], [])


class NewerTitle(Base):
    """The notice names a sample by its number and its own title (J6-08), as the published index gives it (`short`)."""

    def test_the_notice_says_the_samples_own_title_not_its_card_heading(self):
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"])
        mine = {s["name"]: s["version"] for s in json.loads((folder / "app.json").read_text(encoding="utf-8"))["samples"]}
        long = "S22 \u2014 Cash-back loyalty (pp_lyl): your logic outside, the records inside iVendNext"
        for entry in ({"title": long, "short": "Cash-back loyalty"}, {"title": long}):
            idx = {"samples": [{"name": "s22_customer_loyalty", "version": "99.0.0", **entry,
                                "versions": [{"version": "99.0.0", "lines": ["A fix."]}]}]}
            n = combine.newer(folder, idx)
            want = f"A newer version of S22 Cash-back loyalty{'' if 'short' in entry else ' (pp_lyl): your logic outside, the records inside iVendNext'} is available: 99.0.0 (yours is {mine['s22_customer_loyalty']})."
            self.assertEqual(n[0].text(), want)


class BaseIsNotAnEdit(Base):
    """`base` in app.json is the version My apps kept the folder as: Add a sample never names it as the developer's
    change (found by EASY3a's walk: *Take it* said "Your changes are kept: app.json:base.")."""

    def test_add_to_a_folder_carrying_base_names_no_kept_change(self):
        def keep_as(folder, version):   # what My apps does to every folder it keeps (myapps.set_base)
            aj = json.loads((folder / "app.json").read_text(encoding="utf-8"))
            aj["version"] = aj["base"] = version
            (folder / "app.json").write_text(json.dumps(aj, indent=1) + "\n", encoding="utf-8")
        folder, _ = self.make(["s23_till_guard"])
        keep_as(folder, "1.0.0")
        combine.add("s22_customer_loyalty", folder)   # its record now holds base 1.0.0
        keep_as(folder, "1.1.0")                      # kept as the next draft
        added = combine.add("s11_approvals", folder)
        lines = added.lines(self.manifest(folder))
        self.assertFalse(any("base" in line for line in lines), lines)


class BaseInAnOldRecord(Base):
    """An app made before base was left out carries app.json:base in its samples record: Add a sample still never names
    it as the developer's change (found by EASY3a's walk after the pin moved, on an app made the hour before)."""

    def test_an_old_records_base_entry_is_not_a_kept_change(self):
        folder, _ = self.make(["s23_till_guard"])
        aj = json.loads((folder / "app.json").read_text(encoding="utf-8"))
        aj["version"] = aj["base"] = "1.1.0"
        aj["samples"][0].setdefault("entries", {})["app.json:base"] = hashlib.sha256(b'"1.0.0"').hexdigest()
        (folder / "app.json").write_text(json.dumps(aj, indent=1) + "\n", encoding="utf-8")
        lines = combine.add("s22_customer_loyalty", folder).lines(self.manifest(folder))
        self.assertFalse(any("base" in line for line in lines), lines)


class Refusals(Base):
    def test_m01_two_samples_capture_at_the_scan(self):
        with self.assertRaises(combine.Refused) as e:
            self.make(["s20_capture", "s23_till_guard"])
        self.assertEqual(e.exception.code, "M01")
        self.assertEqual(e.exception.text,
                         "These samples both capture at the scan: S20 Warranty capture and a member code and S23 Checkout "
                         "limits. A till event takes one capture. Untick one of them, or take S23's scan rule into S20's code "
                         "by hand after the app is made.")
        self.assertFalse((self.into / "apps" / "acme_hk").exists())

    def test_m34_a_sample_that_answers_the_till_from_its_own_server(self):
        samples = self.into / "samples"
        samples.mkdir()
        scratch_sample(samples, "s28_merge_and_history", "s91_own_server", "PP OWN")
        (samples / "s91_own_server" / "app.json").unlink()       # every sample in the kit has a hosting order: a partner's may not
        with self.assertRaises(combine.Refused) as e:
            self.make(["s91_own_server"], samples_dir=samples)
        self.assertEqual(e.exception.code, "M34")
        self.assertEqual(e.exception.text,
                         "S91 Merge counts, and a customer's history answers the till from its own server, with no hosting "
                         "order (app.json) the app's one service can run. Untick it, or copy it by hand as its README says.")
        self.assertFalse((self.into / "apps").exists())                  # nothing is made

    def test_a_name_past_three_words_is_refused_with_words(self):  # F2: it was the wrong class of refusal, a 500 on the page
        with self.assertRaises(combine.Refused) as e:
            self.make(["s23_till_guard"], prefix="ACME BIN LOCATIONS MANISH")
        self.assertEqual(e.exception.code, "prefix")
        self.assertEqual(e.exception.page, "A name is one to three words of letters and digits, each starting with a letter: ACME BINS.")
        for bad in ("ACME 2BINS", "ACME BIN-LOCATIONS"):
            with self.subTest(bad), self.assertRaises(combine.Refused):
                self.make(["s23_till_guard"], prefix=bad)

    def test_the_summary_says_no_service_of_ours_for_an_app_with_none(self):
        kit = KIT / "samples"
        none = [combine.make_part("s11_approvals", "ACME ONE", "acme_one", False, kit)]
        self.assertIn("No service of ours, no feed.", combine.summary_lines(none, "CHECK GREEN", 4)[1])
        some = [combine.make_part("s23_till_guard", "ACME ONE", "acme_one", False, kit)]
        self.assertIn("One service,", combine.summary_lines(some, "CHECK GREEN", 4)[1])

    def test_room_for_is_the_longest_name_the_samples_leave_room_for(self):
        room = combine.room_for(["s40_expiry_recall"], "ACME")
        self.assertLess(room, 40)
        self.make(["s40_expiry_recall"], prefix="ACME " + "X" * (room - 5))         # at the limit: made
        with self.assertRaises(combine.Refused) as e:                               # one past it: said in words
            self.make(["s40_expiry_recall"], prefix="ACMEB " + "X" * (room - 5))
        self.assertEqual(e.exception.code, "M06")
        self.assertIn(f"at most {room} letters", e.exception.text)
        self.assertEqual(combine.room_for(["s23_till_guard"], "ACME"), 40)          # nothing long: the door's own limit

    def test_a_part_that_pulls_on_a_schedule_is_no_reader_of_the_feed(self):  # S1's feed stays off: it pulls; no event waits for it
        kit = KIT / "samples"
        self.assertIsNone(combine.reads(combine.make_part("s1_warranty", "ACME ONE", "acme_one", True, kit)))
        self.assertEqual(combine.reads(combine.make_part("s3_price_audit", "ACME ONE", "acme_one", True, kit)), ["POS Invoice", "Sales Invoice"])

    def test_samples_that_cannot_sit_together_say_so_before_next(self):
        with unittest.mock.patch.object(combine, "site_refusals", return_value=[{"where": "a", "reason": "planted"}]), \
                self.assertRaises(combine.Refused) as e:
            combine.check_together(["s55_front_of_house", "s22_customer_loyalty"])
        self.assertEqual((e.exception.code, e.exception.page), ("M06", "These samples cannot sit in one app: untick one."))
        combine.check_together(["s23_till_guard", "s22_customer_loyalty"])

    def test_a_pages_own_calls_reach_it_untagged_and_tagged(self):  # one-sample S17 is /board/…, under a pair /pge/board/…
        for samples, path in ((["s17_partner_page"], "/board/api/open"), (["s17_partner_page", "s23_till_guard"], "/pge/board/api/open")):
            with self.subTest(path), tempfile.TemporaryDirectory() as tmp:
                folder = combine.combine(samples, "ACME ONE", pathlib.Path(tmp))
                code = ("import importlib.util as u, json;"
                        "s = u.spec_from_file_location('a', 'service/app.py'); m = u.module_from_spec(s); s.loader.exec_module(m);"
                        f"e = dict(httpMethod='POST', path={path!r}, headers={{}}, body=json.dumps(dict(ctx='x.y')), isBase64Encoded=False);"
                        "print(m.lambda_handler(e)['statusCode'])")
                env = {"PATH": os.environ.get("PATH", ""), "IVN_LIBRARY_APP": "acme_one", "IVN_SHOPS_FILE": str(pathlib.Path(tmp) / "shops.json")}
                r = subprocess.run([sys.executable, "-c", code], cwd=folder, env=env, capture_output=True, text=True, timeout=120)
                self.assertEqual(r.stdout.strip().splitlines()[-1], "403", r.stderr)    # the board's own answer, not the dispatcher's 404

    PAGE_PROBE = ("import json, sys, importlib.util as u\n"
                  "s = u.spec_from_file_location('a', 'service/app.py'); m = u.module_from_spec(s); s.loader.exec_module(m)\n"
                  "out = {}\n"
                  "for path in sys.argv[1:]:\n"
                  "    r = m.lambda_handler(dict(httpMethod='GET', path=path, headers={}, body='', isBase64Encoded=False))\n"
                  "    out[path] = [r['statusCode'], (r.get('headers') or {}).get('Content-Type', '').split(';')[0]]\n"
                  "print(json.dumps(out))\n")

    def pages(self, samples, paths):
        """{path: [status, type]} of GETs to an app made from ``samples``, its required settings filled with test values."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = combine.combine(samples, "ACME ONE", pathlib.Path(tmp))
            mounts = json.loads((folder / "service" / "dispatch.json").read_text(encoding="utf-8"))["mounts"]
            env = {"PATH": os.environ.get("PATH", ""), "IVN_LIBRARY_APP": "acme_one", "IVN_SHOPS_FILE": str(pathlib.Path(tmp) / "s.json")}
            env.update({e["name"]: f"https://acme.example/{e['name'][:3].lower()}/" if e["name"].endswith("_URL") else "test-value"
                        for e in self.app_json(folder).get("env") or [] if e.get("required")})
            r = subprocess.run([sys.executable, "-c", self.PAGE_PROBE, *paths], cwd=folder, env=env, capture_output=True,
                               text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            return sorted(t for t, m in mounts.items() if m.get("page")), json.loads(r.stdout.strip().splitlines()[-1])

    def test_a_page_at_the_apps_address_reaches_the_one_part_that_serves_it(self):  # F-HD-31: S24's kiosk in an app of two
        flagged, out = self.pages(["s24_price_checker", "s2_bins"], ["/", "/kiosk.js", "/kiosk.css", "/prc/", "/prc/kiosk.js", "/nothing"])
        self.assertEqual(flagged, ["prc"])
        self.assertEqual(out, {"/": [200, "text/html"], "/kiosk.js": [200, "text/javascript"], "/kiosk.css": [200, "text/css"],
                               "/prc/": [200, "text/html"], "/prc/kiosk.js": [200, "text/javascript"],
                               "/nothing": [404, "application/json"]})
        flagged, out = self.pages(["s59_kitchen_screen", "s4_receipt_pack"], ["/", "/ksc/", "/ksc/page.js", "/ksc/ivn-kit.css"])
        self.assertEqual((flagged, {p: c for p, (c, _) in out.items()}), (["ksc"], {"/": 200, "/ksc/": 200, "/ksc/page.js": 200,
                                                                                  "/ksc/ivn-kit.css": 200}))
        part = combine.make_part("s17_partner_page", "ACME ONE", "acme_one", True, KIT / "samples")
        self.assertFalse(combine.serves_page(part))         # its board is under its own point's address

    def test_two_page_parts_each_serve_their_page_under_their_tag(self):  # F-HOSP-43: S56 and S59, the restaurant pair
        flagged, out = self.pages(["s56_guest_ordering", "s59_kitchen_screen"],
                                  ["/gor/", "/gor/page.js", "/gor/page.css", "/gor/guest.css", "/gor/ivn-kit.css",
                                   "/ksc/", "/ksc/page.js", "/ksc/page.css", "/ksc/wall.css", "/ksc/fit.js", "/ksc/ivn-kit.js", "/"])
        self.assertEqual(flagged, ["gor", "ksc"])
        self.assertEqual({p: c for p, (c, _) in out.items() if p != "/"}, {p: 200 for p in out if p != "/"})
        self.assertEqual((out["/gor/"][1], out["/ksc/"][1], out["/ksc/page.js"][1]), ("text/html", "text/html", "text/javascript"))
        self.assertEqual(out["/"][0], 404)              # two pages: the app's own address guesses neither
        flagged, out = self.pages(["s24_price_checker", "s56_guest_ordering"], ["/prc/", "/prc/kiosk.css", "/gor/", "/"])
        self.assertEqual({p: c for p, (c, _) in out.items()}, {"/prc/": 200, "/prc/kiosk.css": 200, "/gor/": 200, "/": 404})
        for sample in ("s24_price_checker", "s49_post_sale_feedback", "s56_guest_ordering", "s59_kitchen_screen"):
            folder = KIT / "samples" / sample / "service"
            page = next(folder.glob("*.html")).read_text(encoding="utf-8")   # its files from beside it, wherever it is served
            self.assertFalse(re.findall(r'(?:href|src)="/', page), sample)
            calls = re.findall(r'(?:fetch|call)\("([^"]+)"', "".join(p.read_text(encoding="utf-8") for p in folder.glob("*.js")))
            tag = combine.make_part(sample, "ACME ONE", "acme_one", True, KIT / "samples").tag
            self.assertTrue(calls and all(c.startswith(f"/{tag}/") for c in calls), (sample, calls))   # its calls: its own points

    def test_what_is_in_it_has_no_brackets_inside_brackets(self):  # F7
        for sample, words in (("s3_price_audit", "a service that runs on your server, and one list (deviation)"),
                              ("s1_warranty", "a till key, a warranty registered on each booked sale and one list (warranty term)"),
                              ("s2_bins", "a till key and five lists (bin movement, location, aisle and 2 more)"),
                              ("s28_merge_and_history", "a button in Desk and a page"),
                              ("s21_field_rules", "field rules for the till")):   # data only: never "its lists and settings"
            with self.subTest(sample):
                part = combine.make_part(sample, "ACME ONE", "acme_one", False, KIT / "samples")
                self.assertEqual(combine.does(part), words)
        self.assertEqual(combine.make_part("s3_price_audit", "ACME ONE", "acme_one", False, KIT / "samples").title, "Below list price")

    def test_s4s_build_writes_the_apps_own_receipt(self):  # F-HOSP-42: edit receipt.html, run build.py, and it is in the app
        for samples in (["s4_receipt_pack"], ["s4_receipt_pack", "s59_kitchen_screen"]):
            with self.subTest(samples), tempfile.TemporaryDirectory() as tmp:
                folder = combine.combine(samples, "ACME ONE", pathlib.Path(tmp))
                part = folder / "service" / "rcp"
                html = (part / "receipt.html").read_text(encoding="utf-8")
                self.assertIn("<td>Invoice No.</td>", html)                 # a word the receipt prints
                (part / "receipt.html").write_text(html.replace("<td>Invoice No.</td>", "<td>Receipt No.</td>"), encoding="utf-8")
                r = subprocess.run([sys.executable, "build.py"], cwd=part, capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertFalse((part / "manifest.json").exists())                   # no stray copy nothing reads
                logo = base64.b64encode((part / "logo.png").read_bytes()).decode()
                layout = (part / "receipt.html").read_text(encoding="utf-8").replace("@@LOGO@@", logo)
                for m in (self.manifest(folder), json.loads((folder / "tests" / "rcp" / "_manifest.json").read_text("utf-8"))):
                    receipt = next(p for p in m["print_formats"] if p["name"].endswith("UAE Tax Invoice"))
                    self.assertEqual(receipt["html"], layout)        # what S4's own test of the manifest holds it to
                self.check(folder)
                self.assertIn("After a change to S4's files in `service/rcp/`, run `python3 build.py` there",
                              (folder / "README.md").read_text(encoding="utf-8"))

    def test_s2_brings_its_feed_so_the_install_makes_the_user_its_key_needs(self):  # F-GR-27: alone, or with S27
        for samples in (["s2_bins"], ["s2_bins", "s27_stock_alerts"]):
            with self.subTest(samples), tempfile.TemporaryDirectory() as tmp:
                folder = combine.combine(samples, "ACME ONE", pathlib.Path(tmp))
                m = self.manifest(folder)
                bins = next(d["name"] for d in m["doctypes"] if d["name"].endswith("Item In Bin"))
                where = next(d["name"] for d in m["doctypes"] if d["name"].endswith(" Location"))
                self.assertEqual([r["events"] for r in m["registered_applications"]], [[where]])
                self.assertTrue(any(p["role"] == "ACME ONE Integration" and p.get("read")
                                    for p in next(d for d in m["doctypes"] if d["name"] == bins)["permissions"]))
                self.check(folder)

    def test_a_script_the_partner_runs_says_try_does_not_run_it(self):  # F-DW-34, F-GR-28: S27 has no hosted handler (S26 has
        for sample, words, script in (("s27_stock_alerts", "two lists (store, alert)", "service/stk/run.py"),):   # since 0.3.0)
            with self.subTest(sample):
                part = combine.make_part(sample, "ACME ONE", "acme_one", False, KIT / "samples")
                said = combine.by_hand(part)
                self.assertEqual(combine.does(part), f"{words} and {said}")
                self.assertTrue(combine.in_folder(part).endswith(said))
                self.assertTrue(said.endswith(f"as the top of {script} says"), said)
        for sample in ("s4_receipt_pack", "s41_regulated_register", "s2_bins", "s26_derived_prices"):   # a build tool, or hosted
            self.assertFalse(combine.runs_by_hand(combine.make_part(sample, "ACME ONE", "acme_one", False, KIT / "samples")), sample)
        folder, out = self.make(["s27_stock_alerts", "s2_bins"])
        said = combine.by_hand(combine.make_part("s27_stock_alerts", PREFIX, "acme_hk", True, KIT / "samples"))
        self.assertIn(f"two lists (store, alert) and {said}; ", out)
        self.assertIn(said, (folder / "README.md").read_text(encoding="utf-8"))
        top = (folder / "service" / "stk" / "run.py").read_text(encoding="utf-8")[:900]
        self.assertIn("run.py", top)                                       # the command is where the words send you

    def test_m35_a_sample_with_no_manifest_of_its_own(self):
        with self.assertRaises(combine.Refused) as e:
            self.make(["s5_config_pack", "s23_till_guard"])
        self.assertEqual(e.exception.code, "M35")
        self.assertEqual(e.exception.text,
                         "S5 Configuration pack has no manifest of its "
                         "own: it cannot be made into an app. Copy it by hand as its README says.")
        self.assertFalse((self.into / "apps").exists())

    def test_four_checks_at_pay_make_one_app(self):
        # the product counts no checks and adds no seconds at install (its ten seconds is what one pass makes a cashier wait)
        folder, _ = self.make(["s23_till_guard", "s32_coupon_rules", "s42_optical_prescriptions", "s46_payment_method_rules"])
        checks = [x for x in self.manifest(folder)["extension_subscriptions"] if x.get("point") == "check"]
        self.assertGreaterEqual(len(checks), 4)

    def test_m03_two_modules_at_one_extension_point(self):
        samples = self.into / "samples"
        samples.mkdir()
        for name, prefix in (("s91_mod_a", "PP MDA"), ("s92_mod_b", "PP MDB")):
            scratch_sample(samples, "s57_donation_intake", name, prefix,
                           lambda m: m.__setitem__("extension_modules", [{"key": "price_rule", "point": "pricing"}]))
        with self.assertRaises(combine.Refused) as e:
            self.make(["s91_mod_a", "s92_mod_b"], samples_dir=samples)
        self.assertEqual(e.exception.text, "S91 Donation intake and S92 Donation intake "
                                           "both add a module at the same extension point (pricing). A partner may "
                                           "add one module per extension point. Untick one.")

    def test_the_app_runs_all_the_time_when_any_sample_does(self):
        samples = self.into / "samples"
        samples.mkdir()
        shutil.copytree(KIT / "samples" / "s22_customer_loyalty", samples / "s22_customer_loyalty",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(KIT / "samples" / "s23_till_guard", samples / "s23_till_guard",
                        ignore=shutil.ignore_patterns("__pycache__"))
        aj = json.loads((samples / "s23_till_guard" / "app.json").read_text(encoding="utf-8"))
        aj["runs"] = "container"
        for k in ("handler", "package"):
            aj.pop(k)
        (samples / "s23_till_guard" / "app.json").write_text(json.dumps(aj, indent=1), encoding="utf-8")
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"], samples_dir=samples)
        app = self.app_json(folder)
        self.assertEqual(app["runs"], "container")
        self.assertNotIn("handler", app)
        self.assertNotIn("schedule", app)
        self.assertTrue((folder / "Dockerfile").is_file())
        self.assertIn("docker build -t acme_hk .", (folder / "README.md").read_text(encoding="utf-8"))
        self.check(folder)

    def test_canary_two_samples_on_the_same_route_are_mounted_apart(self):
        samples = self.into / "samples"
        samples.mkdir()
        shutil.copytree(KIT / "samples" / "s2_bins", samples / "s2_bins", ignore=shutil.ignore_patterns("__pycache__"))
        scratch_sample(samples, "s2_bins", "s93_bins_again", "PP BLY")
        folder, _ = self.make(["s2_bins", "s93_bins_again"], samples_dir=samples)
        d = json.loads((folder / "service" / "dispatch.json").read_text(encoding="utf-8"))
        self.assertEqual(set(d["mounts"]["bln"]["points"]), {"/bln/point/where_is_it"})
        self.assertEqual(set(d["mounts"]["bly"]["points"]), {"/bly/point/where_is_it"})
        m = self.manifest(folder)
        urls = [k["endpoint_url"] for k in m["remote_keys"]]
        self.assertEqual(len(urls), len(set(urls)))
        self.check(folder)

    def test_a_sample_hosted_for_many_retailers_brings_no_webhook(self):  # EASY3a walk 2026-11-02
        # S2's hosted form is its till key alone: its webhook receiver is not in the hosted service, and a webhook carries
        # no key and no site to be checked per retailer. Kept, the app's site called a dead address on every sale.
        folder, out = self.make(["s23_till_guard", "s2_bins"])
        m = self.manifest(folder)
        self.assertNotIn("webhooks", m)
        self.assertFalse([u for u in m.get("allowed_urls") or [] if urllib.parse.urlsplit(u).path.endswith("/webhook")])
        self.assertIn("where_is_it", json.dumps(m["remote_keys"]))  # the rest of S2 comes in: its till key
        self.assertNotIn("a notice of each sale", out)
        self.check(folder)


class Add(Base):
    def test_add_from_one_keeps_the_first_samples_names_and_tags_the_added_one(self):
        folder, _ = self.make(["s23_till_guard"])
        before = self.manifest(folder)
        self.assertIn("ACME HK Settings", {d["name"] for d in before["doctypes"]})
        result = combine.add("s22_customer_loyalty", folder)
        after = self.manifest(folder)
        for section in ("doctypes", "custom_fields", "extension_subscriptions"):
            for item in before.get(section) or []:
                self.assertIn(item, after[section])
        names = {d["name"] for d in after["doctypes"]} - {d["name"] for d in before["doctypes"]}
        self.assertTrue(names and all(n.startswith("ACME HK LYL ") for n in names), names)
        self.assertEqual(result.version, "1.1.0")
        self.assertEqual(self.app_json(folder)["version"], "1.1.0")
        self.assertEqual([r["name"] for r in self.app_json(folder)["samples"]], ["s23_till_guard", "s22_customer_loyalty"])
        self.assertEqual(len(after["registered_applications"]), 1)
        self.assertNotIn("reads_events", after["registered_applications"][0])  # S22 reads its feed: the one feed is read
        self.check(folder)

    def edited_app(self):
        folder, _ = self.make(["s23_till_guard", "s11_approvals"])
        mine = folder / "service" / "tgr" / "guard.py"
        mine.write_text(mine.read_text(encoding="utf-8") + "\n# our own rule, added by hand\n", encoding="utf-8")
        m = self.manifest(folder)
        m["title"] = "Acme's own till rules"
        (folder / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
        return folder, mine

    def test_add_with_edits_kept(self):
        folder, mine = self.edited_app()
        edited = mine.read_bytes()
        result = combine.add("s22_customer_loyalty", folder)
        self.assertEqual(mine.read_bytes(), edited)
        self.assertEqual(self.manifest(folder)["title"], "Acme's own till rules")
        self.assertIn("service/tgr/guard.py", result.kept_files)
        self.assertIn("manifest:title", result.kept_entries)
        lines = result.lines(self.manifest(folder))
        self.assertEqual(lines[0], "Added to a new draft 1.1.0, on no site yet.")
        self.assertEqual(lines[1], "Your changes are kept: service/tgr/guard.py and the app's title.")
        self.check(folder)

    def test_m04_refused_when_the_sample_must_change_an_entry_you_changed(self):
        folder, _ = self.make(["s23_till_guard", "s11_approvals"])
        m = self.manifest(folder)
        m["registered_applications"][0]["description"] = "our own words for the feed"
        (folder / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
        before = tree(folder)
        with self.assertRaises(combine.Refused) as e:
            combine.add("s22_customer_loyalty", folder)
        self.assertEqual(e.exception.text, "Not added: S22 Cash-back loyalty must change the entry "
                                           "manifest:registered_applications:ACME HK Feed, which you changed. Nothing in your app was changed. Put that entry back "
                                           "as it was, or add S22's part by hand.")
        self.assertEqual(e.exception.page, "Not added: S22 Cash-back loyalty must change the entry what the app "
                                           "reads from the site (new sales and customers), which you changed. Nothing in your app was changed. Ask "
                                           "your developer to put that entry back, or to add S22's part by hand.")
        self.assertEqual(tree(folder), before)

    def test_m05_refused_when_your_code_uses_a_name_the_sample_needs(self):
        folder, _ = self.make(["s23_till_guard", "s11_approvals"])
        (folder / "service" / "ours.py").write_text('MEMBERS = "ACME HK LYL Member"\n', encoding="utf-8")
        before = tree(folder)
        with self.assertRaises(combine.Refused) as e:
            combine.add("s22_customer_loyalty", folder)
        self.assertEqual(e.exception.text, "Not added: S22 Cash-back loyalty needs the name ACME HK LYL Member, which "
                                           "your own code already uses. Nothing in your app was changed. Rename yours, then add S22 again.")
        self.assertEqual(tree(folder), before)

    def test_kept_files_are_named_and_the_samples_copy_saved(self):
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"])
        mine = folder / "service" / "lyl" / "service" / "app.py"
        mine.write_text(mine.read_text(encoding="utf-8") + "\n# our change\n", encoding="utf-8")
        edited = mine.read_bytes()
        result = combine.add("s22_customer_loyalty", folder)
        self.assertEqual(mine.read_bytes(), edited)
        self.assertIn("service/lyl/service/app.py", result.kept_files)
        version = json.loads((KIT / "samples/s22_customer_loyalty/app.json").read_text())["version"]
        saved = folder / ".samples" / f"s22-{version}" / "service" / "lyl" / "service" / "app.py"
        self.assertTrue(saved.is_file())
        rec = next(r for r in self.app_json(folder)["samples"] if r["name"] == "s22_customer_loyalty")
        self.assertEqual(hashlib.sha256(saved.read_bytes()).hexdigest(), rec["files"]["service/lyl/service/app.py"])
        self.assertNotEqual(saved.read_bytes(), edited)
        self.assertIn(f".samples/s22-{version}/", " ".join(result.lines()))
        self.check(folder)

    def test_canary_add_never_overwrites_a_changed_file_or_entry(self):
        """Taking S22 again over an app that has it: S22's own file and S22's own entry, both changed, are kept."""
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"])
        mine = folder / "service" / "lyl" / "service" / "app.py"
        mine.write_text(mine.read_text(encoding="utf-8") + "\n# our change\n", encoding="utf-8")
        edited = mine.read_bytes()
        m = self.manifest(folder)
        dt = next(d for d in m["doctypes"] if d["name"].startswith("ACME HK LYL "))
        dt["track_changes"] = not dt.get("track_changes")
        (folder / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
        result = combine.add("s22_customer_loyalty", folder)
        self.assertEqual(mine.read_bytes(), edited)
        after = next(d for d in self.manifest(folder)["doctypes"] if d["name"] == dt["name"])
        self.assertEqual(after, dt)
        self.assertIn(f"manifest:doctypes:{dt['name']}", result.kept_entries)

    def test_a_refusal_by_the_kits_check_changes_nothing(self):
        folder, _ = self.make(["s23_till_guard", "s11_approvals"])
        aj = self.app_json(folder)
        aj["env"].append({"name": "OUR_OWN", "required": False, "together": []})      # no purpose: the check refuses
        (folder / "app.json").write_text(json.dumps(aj, indent=1), encoding="utf-8")
        before = tree(folder)
        with self.assertRaises(combine.Refused) as e:
            combine.add("s22_customer_loyalty", folder)
        self.assertTrue(e.exception.text.startswith("Not added: the kit's check refused the result."), e.exception.text)
        self.assertEqual(tree(folder), before)

    def test_an_app_without_a_samples_record_is_refused_in_words(self):
        folder, _ = self.make(["s23_till_guard"])
        aj = self.app_json(folder)
        aj.pop("samples")
        (folder / "app.json").write_text(json.dumps(aj), encoding="utf-8")
        with self.assertRaises(combine.Refused) as e:
            combine.add("s22_customer_loyalty", folder)
        self.assertIn("no samples record", e.exception.text)


class ReviewFolds(Base):
    """What the leaf review found, each held by a test."""

    def test_taking_the_first_sample_again_keeps_its_untagged_names(self):
        folder, _ = self.make(["s23_till_guard"])
        combine.add("s22_customer_loyalty", folder)
        before = {s["key"] for s in self.manifest(folder)["extension_subscriptions"]}
        combine.add("s23_till_guard", folder)
        m = self.manifest(folder)
        self.assertEqual({s["key"] for s in m["extension_subscriptions"]}, before)
        self.assertIn("ACME HK Settings", {d["name"] for d in m["doctypes"]})
        self.assertFalse([d for d in m["doctypes"] if d["name"].startswith("ACME HK TGR ")])
        self.check(folder)

    def test_add_gives_the_limits_words_over_the_whole_app(self):
        folder, _ = self.make(["s23_till_guard"])
        before = tree(folder)
        with self.assertRaises(combine.Refused) as e:
            combine.add("s20_capture", folder)
        self.assertEqual(e.exception.code, "M01")
        self.assertTrue(e.exception.text.startswith("These samples both capture at the scan: S20 "))
        # the product no longer counts checks or adds their seconds when an app installs: more than three checks combine
        folder2, _ = self.make(["s32_coupon_rules", "s42_optical_prescriptions", "s46_payment_method_rules"], prefix="ACME CK")
        combine.add("s23_till_guard", folder2)
        self.assertEqual(tree(folder), before)

    def test_a_sample_whose_titles_repeat_is_one_app(self):
        for sample, prefix in (("s41_regulated_register", "ACME RR"), ("s55_front_of_house", "ACME FH")):
            with self.subTest(sample):
                folder, _ = self.make([sample], prefix=prefix)
                self.check(folder)

    def test_a_setting_raised_by_an_added_sample_is_recorded(self):
        folder, _ = self.make(["s23_till_guard"])
        combine.add("s25_gift_on_spend", folder)
        rec = {i for r in self.app_json(folder)["samples"] for i in r["entries"]}
        self.assertIn("app.json:timeout", rec)
        combine.add("s32_coupon_rules", folder)
        self.check(folder)

    def test_a_newer_kit_refreshes_its_helpers_and_nothing_is_refused(self):
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"])
        real = combine.kit_commit
        self.addCleanup(setattr, combine, "kit_commit", real)
        combine.kit_commit = lambda kit=None: "f00dcafe0000"
        result = combine.add("s11_approvals", folder)
        self.assertEqual(result.kept_files, [])
        self.assertIn("at f00dcafe0000.", (folder / "service" / "_kit" / "shops.py").read_text(encoding="utf-8").split("\n")[0])
        held = {p for r in self.app_json(folder)["samples"] for p in r["files"]}
        for p in (folder / "service" / "_kit").rglob("*.py"):
            self.assertIn(p.relative_to(folder).as_posix(), held)

    def test_an_entry_and_a_file_you_removed_stay_removed_and_are_named(self):
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"])
        m = self.manifest(folder)
        gone = m["reports"].pop(0)["name"]
        (folder / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
        removed = folder / "service" / "lyl" / "service" / "receipts.py"
        removed.unlink()
        result = combine.add("s22_customer_loyalty", folder)
        self.assertNotIn(gone, {r["name"] for r in self.manifest(folder)["reports"]})
        self.assertIn(f"manifest:reports:{gone}", result.kept_entries)
        self.assertFalse(removed.exists())
        self.assertIn("service/lyl/service/receipts.py", result.kept_files)

    def test_add_never_writes_through_a_link(self):
        folder, _ = self.make(["s23_till_guard"])
        outside = self.into / "elsewhere.md"
        outside.write_text("mine\n", encoding="utf-8")
        (folder / "README.md").unlink()
        (folder / "README.md").symlink_to(outside)
        with self.assertRaises(combine.Refused) as e:
            combine.add("s22_customer_loyalty", folder)
        self.assertEqual(e.exception.code, "link")
        self.assertEqual(outside.read_text(encoding="utf-8"), "mine\n")

    def test_one_part_never_finds_anothers_modules(self):
        folder, _ = self.make(["s23_till_guard", "s22_customer_loyalty"])
        probe = (
            "import json, os, sys\n"
            f"sys.path.insert(0, {str(folder / 'service')!r})\n"
            "os.environ.update(IVN_LIBRARY_APP='acme_hk', IVN_SHOPS_FILE=os.path.join(sys.argv[1], 's.json'), PP_STATE=sys.argv[1])\n"
            "import app\n"
            "for path in ('/tgr/check', '/lyl/member'):\n"
            "    app.lambda_handler({'httpMethod': 'POST', 'path': path, 'headers': {}, 'body': '{}'})\n"
            "own = [n for n in ('guard', 'loyalty', 'worker', 'money', 'shop') if n in sys.modules]\n"
            "print(json.dumps({'left': own, 'parts': sorted(app._parts)}))\n")
        r = subprocess.run([sys.executable, "-I", "-c", probe, self.tmp.name], capture_output=True, text=True, timeout=120)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out, {"left": [], "parts": ["lyl", "tgr"]}, r.stderr[-1500:])

    @unittest.skipIf(os.name == "nt", "a platform's SIGTERM is not a Windows signal")
    def test_a_call_in_hand_at_sigterm_is_answered_and_the_exit_is_0(self):
        """As the app template does (tools/app_template/tests/test_app.py, Stop): a container is told to stop at each update."""
        folder, _ = self.make(["s23_till_guard"])
        proc = subprocess.Popen([sys.executable, str(folder / "service" / "app.py")], stdout=subprocess.PIPE, text=True,
                                env={**os.environ, "PORT": "0", "IVN_LIBRARY_APP": "acme_hk", "IVN_SHOPS_FILE": str(self.into / "s.json")})
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        port = json.loads(proc.stdout.readline())["listening"]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        self.addCleanup(conn.close)
        conn.putrequest("POST", "/tgr/check")
        conn.putheader("Content-Length", "2")
        conn.endheaders()
        conn.send(b"{")                             # the call is in hand: the service is reading it
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            r.read()                                # a later connection was answered, so the service has taken the first
        proc.send_signal(signal.SIGTERM)
        with self.assertRaises(subprocess.TimeoutExpired):
            proc.wait(1.5)                          # it waits for the call
        conn.send(b"}")
        self.assertEqual(conn.getresponse().status, 401)        # answered: the call carries no signature
        self.assertEqual(proc.wait(5), 0)

    def test_the_one_sample_command_makes_an_app_folder_add_can_extend(self):
        rc = start.main(["s23_till_guard", "--prefix", "ACME HK", "--into", str(self.into)])
        self.assertEqual(rc, 0)
        folder = self.into / "apps" / "acme_hk"
        self.assertTrue((folder / "service" / "dispatch.json").is_file())
        self.assertEqual(start.main(["--add", "s22_customer_loyalty", "--into", str(folder)]), 0)
        self.assertEqual([r["name"] for r in self.app_json(folder)["samples"]], ["s23_till_guard", "s22_customer_loyalty"])


class OneReader(Base):
    """Two samples that each read the site's feed (S22 and S25): one registration, read once by the app, each event handed
    to every part that registered its record type, and marked done only when every one of them has handled it. The run
    itself is one_reader.py, in a process of its own, with each part's real code and its own sample's fake shop."""

    @classmethod
    def setUpClass(cls):
        cls.ctmp = tempfile.TemporaryDirectory()
        cls.app = combine.combine(["s22_customer_loyalty", "s25_gift_on_spend"], PREFIX, pathlib.Path(cls.ctmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.ctmp.cleanup()

    def drive(self, scenario: str, app=None) -> dict:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("IVN_", "LIBRARY_", "PP_"))}
        with tempfile.TemporaryDirectory() as state:
            r = subprocess.run([sys.executable, str(HERE / "one_reader.py"), str(app or self.app), state, scenario],
                               capture_output=True, text=True, timeout=600, env=dict(env, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_one_feed_registration_and_one_reader_for_both_parts(self):
        feeds = self.manifest(self.app)["registered_applications"]
        self.assertEqual([(f["name"], f["events"]) for f in feeds],
                         [("ACME HK Feed", ["Customer", "POS Invoice", "Purchase Receipt"])])
        self.assertEqual(self.app_json(self.app)["schedule"], {"feed": "rate(1 minute)"})
        d = json.loads((self.app / "service" / "dispatch.json").read_text(encoding="utf-8"))
        self.assertEqual(d["feed"], {"schedule": "feed", "parts": {
            "lyl": {"pass": "pass", "reads": ["Customer", "POS Invoice", "Purchase Receipt"]},
            "gcs": {"pass": "pass", "reads": ["POS Invoice"]}}})
        self.assertEqual(d["schedules"], {})
        self.check(self.app)

    def test_one_sale_reaches_both_parts_from_one_read(self):
        out = self.drive("handed")
        self.assertEqual((out["readers"], out["handoff"]), (["gcs", "lyl"], True))
        first, second = out["runs"]
        self.assertEqual(first["reads"], 1)                               # the feed is read once a run, for both parts
        self.assertEqual(first["earned"], ["POS Invoice:S1:earn"])        # S22's part: cash back on the sale
        self.assertEqual(first["cards"], ["S1:1"])                        # S25's part: a gift card for the same sale
        self.assertIn("C2", first["members"])                             # a new customer: S22's alone (S25 reads no Customer)
        self.assertEqual(first["marked"], ["e1", "e2"])
        self.assertEqual((first["loyalty_calls"], first["gift_card_calls"]), (1, 1))
        self.assertEqual((second["loyalty_calls"], second["gift_card_calls"]), (1, 1))     # nothing handed twice
        self.assertEqual(second["notes"], {})

    def test_a_part_that_fails_leaves_the_event_and_the_other_part_is_not_run_twice(self):
        first, second = self.drive("fails-once")["runs"]
        self.assertEqual(first["marked"], ["e2"])                         # the sale is not done: S25 has not handled it
        self.assertEqual(first["notes"], {"e1": ["gcs: RuntimeError: the gift card service did not answer"]})
        self.assertEqual((first["earned"], first["cards"]), (["POS Invoice:S1:earn"], []))
        self.assertEqual(second["marked"], ["e2", "e1"])                  # done once both parts have handled it
        self.assertEqual(second["cards"], ["S1:1"])
        self.assertEqual(second["gift_card_calls"], 2)                    # S25 tried again
        self.assertEqual(second["loyalty_calls"], 1)                      # S22 not run again for the same sale
        self.assertEqual((first["waiting_record"], second["waiting_record"]), ([{"e1": ["lyl"]}], []))

    def test_a_part_that_handled_an_event_is_not_run_again_in_a_new_copy_of_the_function(self):
        first, second = self.drive("new-copy")["runs"]                  # run 2 starts with every seen-list gone
        self.assertEqual((first["marked"], first["waiting_record"]), (["e2"], [{"e1": ["lyl"]}]))
        self.assertEqual((second["loyalty_calls"], second["gift_card_calls"]), (1, 2))
        self.assertEqual((second["marked"], second["cards"], second["waiting_record"]), (["e2", "e1"], ["S1:1"], []))

    def test_each_part_opens_the_shop_with_its_own_code(self):
        log = self.drive("unreachable")["log"]
        errors = [line["error"].split()[0] for line in log if "site" in line]
        self.assertEqual(errors, ["unreachable:", "unreachable:"])        # each part reached the feed: none failed to open
        feed = log[-1]["feed"]                                            # and the shop is counted unread, with why
        self.assertEqual((feed["done"], feed["unread"], len(feed["why"])), (0, 1, 1))
        self.assertTrue(feed["why"][0].startswith("unreachable:"), feed)


class AddToAnAppMadeBefore(Base):
    """An app made before the one reader: its reading part has a schedule of its own (lyl-pass) and no feed entry."""

    def older_app(self):
        folder, _ = self.make(["s22_customer_loyalty"])
        aj, dp = self.app_json(folder), json.loads((folder / "service" / "dispatch.json").read_text(encoding="utf-8"))
        aj["schedule"] = {"lyl-pass": aj["schedule"].pop("feed")}
        dp.pop("feed")
        dp["schedules"] = {"lyl-pass": ["lyl", "pass"]}
        entries = aj["samples"][0]["entries"]
        for gone in ("app.json:schedule:feed", "dispatch:feed"):
            entries.pop(gone)
        entries["app.json:schedule:lyl-pass"] = combine.sha("rate(1 minute)")
        entries["dispatch:schedule:lyl-pass"] = combine.sha(["lyl", "pass"])
        (folder / "app.json").write_text(combine.dump(aj), encoding="utf-8")
        (folder / "service" / "dispatch.json").write_text(combine.dump(dp), encoding="utf-8")
        return folder

    def test_adding_a_second_reader_takes_the_first_into_the_one_reader(self):
        folder = self.older_app()
        combine.add("s25_gift_on_spend", folder)
        d = json.loads((folder / "service" / "dispatch.json").read_text(encoding="utf-8"))
        self.assertEqual(set(d["feed"]["parts"]), {"lyl", "gcs"})
        self.assertEqual((self.app_json(folder)["schedule"], d["schedules"]), ({"feed": "rate(1 minute)"}, {}))
        self.check(folder)

    def test_a_reader_the_kit_no_longer_has_is_refused_and_nothing_changes(self):
        folder = self.older_app()
        samples = self.into / "samples"
        samples.mkdir()
        shutil.copytree(KIT / "samples" / "s25_gift_on_spend", samples / "s25_gift_on_spend",
                        ignore=shutil.ignore_patterns("__pycache__"))
        before = tree(folder)
        with self.assertRaises(combine.Refused) as e:
            combine.add("s25_gift_on_spend", folder, samples_dir=samples)
        self.assertEqual(e.exception.code, "reader_unknown")
        self.assertEqual(e.exception.text, "Not added: S22 reads the site's feed on its own, and this kit no longer has "
                                           "it, so the app's one reader cannot take it in beside S25. Nothing in your app "
                                           "was changed. Add S25 from a kit that has S22.")
        self.assertEqual(tree(folder), before)


class ReadersUnderTheirNames(Base):
    """Each reading sample's own tests stay green under the app's names, and S3 and S52 combine with another reader."""

    def test_s22_and_s25_tests_pass_under_the_apps_names(self):
        folder, out = self.make(["s22_customer_loyalty", "s25_gift_on_spend"], test=True)
        self.assertRegex(out.splitlines()[0], r"^Made\. 2 samples, 1 app\. CHECK GREEN · (\d+) tests run, \1 passed\.$")

    def test_checks_that_read_the_site_pass_with_no_site_connected(self):
        """These answer a test call 403 while the app has no key of the site, as here."""
        for some in (["s18_rule_guard", "s32_coupon_rules", "s36_duty_free"], ["s23_till_guard", "s46_payment_method_rules"], ["s39_pharmacy_counter"]):
            folder, out = self.make(some, test=True)
            shutil.rmtree(folder)
            self.assertRegex(out.splitlines()[0], r"^Made\. (3 samples|2 samples|1 sample), 1 app\. CHECK GREEN · (\d+) tests run, \2 passed\.$")

    def test_s52_combines_with_another_reader(self):
        folder, out = self.make(["s22_customer_loyalty", "s52_phone_plans"], test=True)
        self.assertRegex(out.splitlines()[0], r"^Made\. 2 samples, 1 app\. CHECK GREEN · (\d+) tests run, \1 passed\.$")
        d = json.loads((folder / "service" / "dispatch.json").read_text(encoding="utf-8"))
        self.assertEqual(d["feed"]["parts"]["tel"], {"pass": "pass", "reads": ["POS Invoice"]})
        self.assertEqual(set(d["feed"]["parts"]), {"lyl", "tel"})
        self.assertEqual(self.app_json(folder)["schedule"], {"feed": "rate(1 minute)"})

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                     "S3's own tests include one no root user can pass (a folder root can always write)")
    def test_s3_tests_pass_under_the_apps_names(self):
        folder, out = self.make(["s3_price_audit", "s25_gift_on_spend"], test=True)
        self.assertRegex(out.splitlines()[0], r"^Made\. 2 samples, 1 app\. CHECK GREEN · (\d+) tests run, \1 passed\.$")
        self.assertEqual((folder / "tests" / "pdo" / "_manifest_path").read_text(encoding="utf-8"), "outside/manifest.json\n")

    def test_s3_combines_with_another_reader_and_its_part_runs(self):
        folder, _ = self.make(["s3_price_audit", "s25_gift_on_spend"])
        d = json.loads((folder / "service" / "dispatch.json").read_text(encoding="utf-8"))
        self.assertEqual(d["feed"]["parts"]["pdo"], {"pass": "pass", "reads": ["POS Invoice", "Sales Invoice"]})
        self.assertEqual(set(d["feed"]["parts"]), {"pdo", "gcs"})
        self.assertTrue((folder / "service" / "pdo" / "outside" / "app.py").is_file())      # its code, kept in outside/
        self.assertFalse((folder / "service" / "pdo" / "outside" / "manifest.json").exists())
        self.check(folder)
        log = OneReader.drive(self, "unreachable", folder)["log"]       # each part opens the shop and reaches its feed
        self.assertEqual(sorted(line["error"].split()[0] for line in log if "site" in line), ["unreachable:", "unreachable:"])

    LAMBDA = ("import importlib, json, os, sys\n"           # as a function host does: service.app from the app's folder
              "sys.path.insert(0, os.getcwd())\n"
              "m = importlib.import_module('service.app')\n"
              "feed = m.lambda_handler({'ivn_schedule': 'feed'})\n"
              "try:\n"                                          # the site's connect, which loads a part too
              "    c = m.lambda_handler(dict(httpMethod='POST', path='/ivendnext/connect', headers={}, body='{}',\n"
              "                              isBase64Encoded=False))['statusCode']\n"
              "except Exception as e:\n"
              "    c = type(e).__name__\n"
              "print(json.dumps({'feed': feed, 'connect': c}, default=str))\n")

    def test_s3s_part_loads_as_a_host_loads_the_app(self):  # F-TH-19: S3's own service.py, not the app's service/ folder
        for samples in (["s3_price_audit"], ["s3_price_audit", "s14_approvals_stores"]):
            with self.subTest(samples), tempfile.TemporaryDirectory() as tmp:
                folder = combine.combine(samples, "ACME ONE", pathlib.Path(tmp))
                env = {"PATH": os.environ.get("PATH", ""), "IVN_LIBRARY_APP": "acme_one", "PP_STATE": tmp,
                       "IVN_SHOPS_FILE": str(pathlib.Path(tmp) / "s.json"), "PDO_PREFIX": "ACME ONE"}
                r = subprocess.run([sys.executable, "-I", "-c", self.LAMBDA], cwd=folder, env=env, capture_output=True,
                                   text=True, timeout=120)
                out = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual(out["feed"]["pdo"], {"schedule": "pass", "shops": 0}, r.stderr[-1500:])   # was {"error": "AttributeError"}
                self.assertIsInstance(out["connect"], int, out)                 # it raised before: the part never loaded
                self.assertLess(out["connect"], 500, out)                        # an unsigned connect is refused, not a fault
                logged = [json.loads(l) for l in r.stdout.splitlines() if l.startswith('{"schedule": "feed"')]
                self.assertEqual([("failed" in l) for l in logged], [False])      # the feed's log line names no failed part

    def test_the_feeds_log_line_names_a_part_that_failed_to_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = combine.combine(["s3_price_audit"], "ACME ONE", pathlib.Path(tmp))
            (folder / "service" / "pdo" / "outside" / "service.py").write_text("raise ImportError('broken on purpose')\n")
            env = {"PATH": os.environ.get("PATH", ""), "IVN_LIBRARY_APP": "acme_one", "PP_STATE": tmp,
                   "IVN_SHOPS_FILE": str(pathlib.Path(tmp) / "s.json"), "PDO_PREFIX": "ACME ONE"}
            r = subprocess.run([sys.executable, "-I", "-c", self.LAMBDA], cwd=folder, env=env, capture_output=True,
                               text=True, timeout=120)
            logged = [json.loads(l) for l in r.stdout.splitlines() if l.startswith('{"schedule": "feed"')]
            self.assertEqual([l.get("failed") for l in logged], [{"pdo": "ImportError"}], r.stdout[-1500:])


class ThreeSamples(Base):
    def test_three_samples_with_a_manifest_only_one(self):
        folder, out = self.make(["s23_till_guard", "s22_customer_loyalty", "s57_donation_intake"])
        self.assertTrue(out.startswith("Made. 3 samples, 1 app. CHECK GREEN"))
        names = {d["name"] for d in self.manifest(folder)["doctypes"]}
        self.assertTrue(any(n.startswith("ACME HK DON ") for n in names))
        self.check(folder)
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=folder, capture_output=True,
                           text=True, timeout=1800, env={"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(len(re.findall(r"SAMPLE \S+ ran=\d+ ok=True", r.stderr)), 3, r.stderr[-1500:])


class Newer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = pathlib.Path(self.tmp.name)
        (self.app / "app.json").write_text(json.dumps({"samples": [
            {"name": "s22_customer_loyalty", "version": "1.3.0"}, {"name": "s23_till_guard", "version": "1.3.0"}]}))

    def index(self, s22="1.4.0"):
        return {"samples": [
            {"name": "s22_customer_loyalty", "title": "Cash-back loyalty", "version": s22, "versions": [
                {"version": "1.4.0", "lines": ["A wallet top-up is refused above the member's limit."]},
                {"version": "1.3.0", "lines": ["Cash back on returns."]}]},
            {"name": "s23_till_guard", "title": "Checkout limits", "version": "1.3.0",
             "versions": [{"version": "1.3.0", "lines": ["x"]}]}]}

    def test_a_raised_version_is_reported_with_its_lines(self):
        found = combine.newer(self.app, self.index())
        self.assertEqual(len(found), 1)
        n = found[0]
        self.assertEqual(n.text(), "A newer version of S22 Cash-back loyalty is available: 1.4.0 (yours is 1.3.0).")
        self.assertEqual(n.lines, [("1.4.0", ["A wallet top-up is refused above the member's limit."])])

    def test_an_app_that_is_up_to_date_reports_nothing(self):
        self.assertEqual(combine.newer(self.app, self.index(s22="1.3.0")), [])

    def test_it_reads_a_published_index_file_and_never_changes_the_app(self):
        p = self.app / "samples.json"
        p.write_text(json.dumps(self.index()))
        before = (self.app / "app.json").read_bytes()
        self.assertEqual(len(combine.newer(self.app, str(p))), 1)
        self.assertEqual((self.app / "app.json").read_bytes(), before)

class RoleRightsIdentity(unittest.TestCase):
    def test_two_reports_for_one_role_are_two_entries_and_one_report_is_one(self):
        rows = [{"report": "POS Sale Report", "role": "PP X Integration"},
                {"report": "Stock Projected Quantity", "role": "PP X Integration"},
                {"doctype": "Item", "role": "PP X Integration", "rights": ["read"]},
                {"page": "stock-balance", "role": "PP X Integration"}]
        self.assertEqual(len(set(combine.ids("role_rights", rows))), 4)
        self.assertEqual(combine.ids("role_rights", rows[:1]), combine.ids("role_rights", [dict(rows[0])]))


if __name__ == "__main__":
    unittest.main()

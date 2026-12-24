#!/usr/bin/env python3
"""S64's page and its barcode, run under node: the Code 128 encoder (``service/code128.js``) on known values, and the
station's page (``service/page.js``) through ``tests/page_harness.js``, a small stand-in for the browser: the worker's
name first and kept on the device, a category that stays chosen, one tap one tag printed with the service's price and
barcode, undo, Cart full and its places, the refusals in the worker's words, the tag's size from the settings, and the
retailer's words with dir="auto". Skipped where node is missing; CI's runners have it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(os.path.dirname(HERE), "service", "code128.js")
NODE = shutil.which("node")
TOO_OLD = "This price cannot be printed on a tag yet. Tell your lead: iVendNext needs an update."


def js(expr: str):
    code = f"const c = require({json.dumps(CODE)}); process.stdout.write(JSON.stringify({expr}));"
    return json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True, timeout=30).stdout)


def page(**opts):
    out = subprocess.run([NODE, os.path.join(HERE, "page_harness.js"), json.dumps(opts)], capture_output=True, text=True,
                         timeout=30)
    value = json.loads(out.stdout or "{}")
    assert "error" not in value, value.get("error")
    return value


BOARD = {"state": "open", "title": "Station 3", "colour": "Blue", "workers": ["Ana", "Ben"], "cart": 4,
         "categories": [{"name": "Women's tops", "prices": [4.99, 6.99, 19.99]}, {"name": "Men's shirts", "prices": [6.99]}],
         "places": [{"warehouse": "Store 12 - GW", "label": "Store 12"}, {"warehouse": "Processing room - GW", "label": "Keep here"}],
         "tag": {"width_mm": 58, "height_mm": 32}, "currency": "USD"}
TAG = {"state": "tagged", "tag": {"name": "PST-T-00000042", "price": 19.99, "category": "Women's tops", "colour": "Blue",
                                  "barcode": "2970102019990"}}
KEY = "pst.worker.thrift.example.com.PST-S-00001"


@unittest.skipIf(NODE is None, "node is not installed")
class Barcode(unittest.TestCase):
    def test_every_pattern_is_six_widths_of_eleven_modules_and_the_stop_thirteen(self):
        self.assertEqual(js("[c.PATTERNS.length, new Set(c.PATTERNS).size]"), [107, 107])
        self.assertTrue(js("c.PATTERNS.slice(0, 106).every(p => p.length === 6 && [...p].reduce((a, b) => a + +b, 0) === 11)"))
        self.assertEqual(js("[c.PATTERNS[106], [...c.PATTERNS[106]].reduce((a, b) => a + +b, 0)]"), ["2331112", 13])
        self.assertEqual(js("[c.PATTERNS[0], c.PATTERNS[103], c.PATTERNS[104], c.PATTERNS[105]]"),
                         ["212222", "211412", "211214", "211232"])

    def test_code_set_b_and_its_checksum(self):
        # start B 104; P=48 J=42 J=42 1=17 2=18 3=19 C=35: 104 + 48 + 84 + 126 + 68 + 90 + 114 + 245 = 879, 879 mod 103 = 55
        self.assertEqual(js('c.values("PJJ123C")'), [104, 48, 42, 42, 17, 18, 19, 35, 55, 106])

    def test_a_tags_digits_in_code_set_c_with_a_last_odd_digit_in_b(self):
        # start C 105; 29 70 10 10 05 99, CODE B 100, "1" = 17: 105 + 29 + 140 + 30 + 40 + 25 + 594 + 700 + 136 = 1799, mod 103 = 48
        self.assertEqual(js('c.values("2970101005991")'), [105, 29, 70, 10, 10, 5, 99, 100, 17, 48, 106])
        self.assertEqual(js('c.values("123456")'), [105, 12, 34, 56, (105 + 12 + 68 + 168) % 103, 106])
        self.assertEqual(js('c.values("123")')[0], 104)          # three digits: B is shorter

    def test_the_widths_and_the_svgs_bars(self):
        self.assertEqual(js('c.widths("2970101005991").reduce((a, b) => a + b, 0)'), 11 * 10 + 13)
        svg = js('(function(){ const el = t => ({t, a: {}, k: [], setAttribute(k, v) { this.a[k] = v }, appendChild(x) { this.k.push(x) }});'
                 ' const s = c.svg({createElementNS: (n, t) => el(t)}, "PJJ123C", 11); return [s.a.viewBox, s.a.height, s.k.length,'
                 ' s.k[0].a.x, s.k.every(r => r.a.fill === "currentColor")]; })()')
        self.assertEqual(svg, ["0 0 " + str(11 * 9 + 13 + 20) + " 10", "11mm", 3 * 9 + 4, "10", True])   # 9 symbols and the stop

    def test_the_whole_table_is_the_standards(self):
        # the 107 patterns, joined by commas, hashed: the table a real decoder (zbarimg) read back on the bench and the
        # laptop; a changed width anywhere changes it
        got = subprocess.run([NODE, "-e", f'const c = require({json.dumps(CODE)}); process.stdout.write(require("crypto")'
                              '.createHash("sha256").update(c.PATTERNS.join(",")).digest("hex"))'],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(got, "e7c485b7f79b124f215d4e34973742632bd63edace80b79bcae8c605f9f4cdab")

    def test_a_character_code_128_b_does_not_carry_is_refused(self):
        out = subprocess.run([NODE, "-e", f'require({json.dumps(CODE)}).values("caf\\u00e9")'], capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("printable ASCII", out.stderr)


@unittest.skipIf(NODE is None, "node is not installed")
class Station(unittest.TestCase):
    def test_the_worker_taps_their_name_first_and_it_is_kept_on_the_device(self):
        a = page(answers={"/pst/board": [BOARD]})
        self.assertEqual((a["title"], a["colour"], a["workersTitle"]), ("Station 3", "This week: Blue", "Tap your name"))
        self.assertEqual([t["text"] for t in a["tiles"]], ["Ana", "Ben"])
        self.assertIsNone(a["count"])
        b = page(answers={"/pst/board": [BOARD]}, steps=["tap:Ben"])
        self.assertEqual((b["who"], b["store"][KEY]), ("Ben", "Ben"))
        self.assertEqual([t["text"] for t in b["tiles"]], ["Women's tops", "Men's shirts"])
        c = page(answers={"/pst/board": [BOARD]}, storage={KEY: "Ana"})
        self.assertEqual(c["who"], "Ana")
        d = page(answers={"/pst/board": [BOARD]}, storage={KEY: "Zed"})       # a name no longer active: asked again
        self.assertEqual(d["workersTitle"], "Tap your name")
        e = page(answers={"/pst/board": [BOARD]}, storage="throws", steps=["tap:Ana"])   # a blocked device store
        self.assertEqual(e["who"], "Ana")

    def test_one_tap_on_a_price_prints_one_tag_as_the_service_answered_it(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99"])
        (call,) = [c for c in a["calls"] if c["path"] == "/pst/tag"]
        self.assertEqual({k: call[k] for k in ("worker", "category", "price", "s")},
                         {"worker": "Ana", "category": "Women's tops", "price": 19.99, "s": "thrift.example.com"})
        (p,) = a["prints"]
        self.assertEqual((p["price"], p["what"], p["digits"], p["title"]),
                         ("$19.99", "Women's tops · Blue", "2970102019990", "tag PST-T-00000042"))
        self.assertEqual((p["bars"], p["width"], p["height"]), (3 * 10 + 4, "58mm", "32mm"))
        self.assertEqual(a["docTitle"], "Production station")      # the title is the page's again after the print
        self.assertEqual((a["count"], a["note"], a["noteGood"], a["printed"]),
                         ("In this cart: 5", "Printed: $19.99 Women's tops", True, "1"))
        self.assertEqual(a["rules"], ["@page { size: 58mm 32mm; margin: 0; }"])

    def test_the_category_stays_chosen_so_the_next_piece_is_one_tap(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99", "tap:$19.99", "tap:$19.99"])
        self.assertEqual(len(a["prints"]), 3)
        self.assertEqual([t["on"] for t in a["tiles"]][:2], [True, False])
        self.assertEqual(a["count"], "In this cart: 7")

    def test_a_double_tap_before_the_answer_prints_one_tag(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "double:$19.99"])
        self.assertEqual((len([c for c in a["calls"] if c["path"] == "/pst/tag"]), len(a["prints"])), (1, 1))

    def test_a_refused_tag_prints_nothing_and_says_what_to_do(self):
        cases = [({"state": "refused", "why": "too_old"}, TOO_OLD),
                 ({"state": "refused", "why": "no_item", "colour": "Blue", "category": "Women's tops"},
                  "No Women's tops item has this week's colour (Blue). Tell your lead."),
                 ({"state": "unavailable"}, "That tag did not come back. Tap the same price again: it prints and counts once.")]
        for answer, words in cases:
            a = page(answers={"/pst/board": [BOARD], "/pst/tag": [answer]}, storage={KEY: "Ana"},
                     steps=["tap:Women's tops", "tap:$19.99"])
            self.assertEqual((a["prints"], a["note"], a["count"]), ([], words, "In this cart: 4"), answer)

    def test_undo_takes_one_back(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/undo": [{"state": "undone", "tag": {"price": 6.99, "category": "Men's shirts"}}]},
                 storage={KEY: "Ana"}, steps=["click:undo"])
        self.assertEqual((a["count"], a["note"]), ("In this cart: 3", "Taken back: $6.99 Men's shirts"))
        b = page(answers={"/pst/board": [BOARD], "/pst/undo": [{"state": "refused", "why": "no_undo"}]}, storage={KEY: "Ana"},
                 steps=["click:undo"])
        self.assertEqual((b["count"], b["note"]), ("In this cart: 4", "No tag to take back since the last cart."))

    def test_cart_full_asks_where_and_sends_it(self):
        sent = {"state": "sent", "cart": "PST-C-00007", "pieces": 4, "place": "Store 12", "kept": False}
        a = page(answers={"/pst/board": [BOARD], "/pst/cart": [sent]}, storage={KEY: "Ana"}, steps=["click:full"])
        self.assertTrue(a["dialogOpen"])
        self.assertEqual([t["text"] for t in a["tiles"]][-2:], ["Store 12", "Keep here"])
        b = page(answers={"/pst/board": [BOARD], "/pst/cart": [sent]}, storage={KEY: "Ana"}, steps=["click:full", "tap:Store 12"])
        (call,) = [c for c in b["calls"] if c["path"] == "/pst/cart"]
        self.assertEqual(call["warehouse"], "Store 12 - GW")
        self.assertEqual((b["dialogOpen"], b["count"], b["note"]),
                         (False, "In this cart: 0", "Cart PST-C-00007 sent to Store 12. Pieces: 4."))
        c = page(answers={"/pst/board": [BOARD], "/pst/cart": [{"state": "busy"}]}, storage={KEY: "Ana"},
                 steps=["click:full", "tap:Store 12"])
        self.assertEqual((c["count"], c["note"]), ("In this cart: 4", "This cart is being sent. Wait a minute, then tap Send cart again."))

    def test_a_tap_whose_answer_was_lost_is_sent_again_as_the_same_tap(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [{"state": "unavailable"}, TAG]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99", "tap:$19.99", "tap:$19.99"])
        reqs = [c["req"] for c in a["calls"] if c["path"] == "/pst/tag"]
        self.assertEqual(reqs[0], reqs[1])                       # the lost tap, sent again
        self.assertNotEqual(reqs[1], reqs[2])                    # a new tap after the answer came
        self.assertEqual(len(a["prints"]), 2)
        self.assertEqual(a["steps"][1]["note"], "That tag did not come back. Tap the same price again: it prints and counts once.")

    def test_undo_names_the_last_tag_printed(self):
        undone = {"state": "undone", "tag": {"name": "PST-T-00000042", "price": 19.99, "category": "Women's tops"}}
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG], "/pst/undo": [{"state": "unavailable"}, undone, {"state": "refused", "why": "no_undo"}]},
                 storage={KEY: "Ana"}, steps=["tap:Women's tops", "tap:$19.99", "click:undo", "click:undo", "click:undo"])
        tags = [c.get("tag") for c in a["calls"] if c["path"] == "/pst/undo"]
        self.assertEqual(tags, ["PST-T-00000042", "PST-T-00000042", None])   # the same tag after a lost answer; then none named
        self.assertEqual(a["count"], "In this cart: 4")                      # 4 + 1 printed - 1 taken back

    def test_the_workers_own_count_today_shows_beside_her_name_and_follows_her_taps(self):
        board = dict(BOARD, today=14)
        a = page(answers={"/pst/board": [board], "/pst/tag": [TAG]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99"])
        self.assertEqual(a["calls"][0].get("worker"), "Ana")                 # the board is read for her
        self.assertEqual((a["who"], a["today"]), ("Ana", "Tagged today: 15"))
        undone = {"state": "undone", "tag": {"name": "PST-T-00000042", "price": 19.99, "category": "Women's tops", "worker": "Ana"}}
        b = page(answers={"/pst/board": [board], "/pst/tag": [TAG], "/pst/undo": [undone]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99", "click:undo"])
        self.assertEqual(b["today"], "Tagged today: 14")
        c = page(answers={"/pst/board": [BOARD]})                            # no worker yet: no count
        self.assertIsNone(c["today"])
        d = page(answers={"/pst/board": [board]}, storage={KEY: "Ana"}, steps=["click:change", "tap:Ben"])
        self.assertEqual(d["calls"][-1], {"path": "/pst/board", "s": "thrift.example.com", "t": "PST-S-00001.1.sig", "worker": "Ben"})

    def test_a_printed_line_takes_no_room_from_the_tiles(self):
        src = open(os.path.join(os.path.dirname(HERE), "service", "page.html"), encoding="utf-8").read()
        self.assertIn('id="note" class="ivn-banner pst-note is-empty"', src)    # the strip is there before any note
        self.assertNotIn('id="note" class="ivn-banner pst-note is-empty" role="status" dir="auto" hidden', src)
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99"])
        self.assertEqual((a["noteHidden"], a["noteEmpty"]), (False, False))
        b = page(answers={"/pst/board": [BOARD]}, storage={KEY: "Ana"})
        self.assertEqual((b["noteHidden"], b["noteEmpty"]), (False, True))   # empty, still keeping its room

    def test_the_carts_tags_are_listed_each_with_its_own_take_back(self):
        listed = {"state": "open", "more": False, "tags": [
            {"name": "PST-T-00000044", "price": 6.99, "category": "Men's shirts", "worker": "Ana"},
            {"name": "PST-T-00000043", "price": 4.99, "category": "Women's tops", "worker": "Ben"},
            {"name": "PST-T-00000042", "price": 19.99, "category": "Women's tops", "worker": "Ana"}]}
        undone = {"state": "undone", "tag": {"name": "PST-T-00000043", "price": 4.99, "category": "Women's tops", "worker": "Ben"}}
        a = page(answers={"/pst/board": [dict(BOARD, today=5)], "/pst/tags": [listed], "/pst/undo": [undone]},
                 storage={KEY: "Ana"}, steps=["click:count", "back:PST-T-00000043"])
        (call,) = [c for c in a["calls"] if c["path"] == "/pst/undo"]
        self.assertEqual(call["tag"], "PST-T-00000043")                     # the one tapped, not the last
        self.assertTrue(a["tagsOpen"])
        self.assertEqual(a["listed"], ["$6.99 Men's shirts · Ana", "$19.99 Women's tops · Ana"])
        self.assertEqual((a["count"], a["note"], a["today"]), ("In this cart: 2", "Taken back: $4.99 Women's tops", "Tagged today: 5"))
        gone = page(answers={"/pst/board": [BOARD], "/pst/tags": [listed], "/pst/undo": [{"state": "refused", "why": "no_undo"}]},
                    storage={KEY: "Ana"}, steps=["click:count", "back:PST-T-00000043"])
        self.assertEqual((gone["count"], gone["note"]), ("In this cart: 3", "No tag to take back since the last cart."))
        many = page(answers={"/pst/board": [dict(BOARD, cart=140)], "/pst/tags": [dict(listed, more=True)]},
                    storage={KEY: "Ana"}, steps=["click:count"])
        self.assertEqual((many["count"], many["more"]), ("In this cart: 140", "Only the last 3 are listed."))

    def test_send_cart_on_an_empty_cart_says_so_and_asks_nothing(self):
        a = page(answers={"/pst/board": [dict(BOARD, cart=0)]}, storage={KEY: "Ana"}, steps=["click:full"])
        self.assertEqual((a["dialogOpen"], a["note"], a["words"]["full"]), (False, "Nothing in this cart yet.", "Send cart"))
        self.assertEqual([c for c in a["calls"] if c["path"] == "/pst/cart"], [])
        self.assertEqual(len([c for c in a["calls"] if c["path"] == "/pst/board"]), 2)      # read again before saying so
        b = page(answers={"/pst/board": [dict(BOARD, cart=0), dict(BOARD, cart=3)]}, storage={KEY: "Ana"}, steps=["click:full"])
        self.assertTrue(b["dialogOpen"])                                  # another tablet tagged since: it asks where

    def test_a_cart_received_but_not_sent_is_continued_though_its_count_is_0(self):
        sent = {"state": "sent", "cart": "PST-C-00007", "pieces": 4, "place": "Outlet", "kept": False}
        a = page(answers={"/pst/board": [dict(BOARD, cart=0, open_cart=True)], "/pst/cart": [sent]}, storage={KEY: "Ana"},
                 steps=["click:full", "tap:Store 12"])
        self.assertEqual([c["warehouse"] for c in a["calls"] if c["path"] == "/pst/cart"], ["Store 12 - GW"])
        self.assertEqual(a["note"], "Cart PST-C-00007 sent to Outlet. Pieces: 4.")

    def test_an_empty_list_opens_nothing(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/tags": [{"state": "open", "tags": [], "more": False}]},
                 storage={KEY: "Ana"}, steps=["click:count"])
        self.assertEqual((a["tagsOpen"], a["note"], a["count"]), (False, "Nothing in this cart yet.", "In this cart: 0"))

    def test_the_last_tag_taken_back_from_the_list_is_not_undone_again(self):
        listed = {"state": "open", "more": False, "tags": [{"name": "PST-T-00000042", "price": 19.99, "category": "Women's tops", "worker": "Ana"}]}
        undone = {"state": "undone", "tag": {"name": "PST-T-00000042", "price": 19.99, "category": "Women's tops", "worker": "Ana"}}
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG], "/pst/tags": [listed],
                          "/pst/undo": [undone, {"state": "refused", "why": "no_undo"}]}, storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99", "click:count", "back:PST-T-00000042", "click:undo"])
        self.assertEqual([c.get("tag") for c in a["calls"] if c["path"] == "/pst/undo"], ["PST-T-00000042", None])

    def test_a_sent_cart_prints_its_slip_and_a_kept_one_does_not(self):
        sent = {"state": "sent", "cart": "PST-C-00007", "pieces": 4, "place": "Store 12", "kept": False}
        a = page(answers={"/pst/board": [BOARD], "/pst/cart": [sent]}, storage={KEY: "Ana"}, steps=["click:full", "tap:Store 12"])
        (p,) = a["prints"]
        self.assertEqual((p["price"], p["what"], p["digits"], p["title"], p["bars"], p["slip"]),
                         ("Store 12", "Cart PST-C-00007 · Pieces: 4", "PST-C-00007", "cart PST-C-00007", 0, True))
        t = page(answers={"/pst/board": [BOARD], "/pst/cart": [sent], "/pst/tag": [TAG]}, storage={KEY: "Ana"},
                 steps=["click:full", "tap:Store 12", "tap:Women's tops", "tap:$19.99"])
        self.assertEqual([(x["slip"], x["bars"] > 0) for x in t["prints"]], [(True, False), (False, True)])   # a tag after it
        kept = dict(sent, kept=True, place="Keep here")
        b = page(answers={"/pst/board": [BOARD], "/pst/cart": [kept]}, storage={KEY: "Ana"}, steps=["click:full", "tap:Keep here"])
        self.assertEqual((b["prints"], b["note"]), ([], "Cart PST-C-00007 kept in the processing room. Pieces: 4."))

    def test_prices_read_the_same_on_every_device(self):
        a = page(answers={"/pst/board": [BOARD], "/pst/tag": [TAG]}, languages=["es-MX"], storage={KEY: "Ana"},
                 steps=["tap:Women's tops", "tap:$19.99"])
        self.assertEqual(a["prints"][0]["price"], "$19.99")

    def test_a_half_filled_settings_says_what_is_missing(self):
        a = page(answers={"/pst/board": [dict(BOARD, workers=[])]})
        self.assertEqual(a["workersTitle"], "No workers are set up for this station. Tell your lead.")
        b = page(answers={"/pst/board": [dict(BOARD, categories=[])]}, storage={KEY: "Ana"})
        self.assertEqual(b["note"], "No price points are set up. Tell your lead.")
        c = page(answers={"/pst/board": [dict(BOARD, colour="")]})
        self.assertEqual(c["colour"], "No colour this week. Tell your lead.")

    def test_a_board_read_that_fails_says_so_and_clears_when_one_succeeds(self):
        a = page(answers={"/pst/board": [{"state": "unavailable"}]})
        self.assertEqual(a["note"], "Cannot reach iVendNext. Trying again.")
        b = page(answers={"/pst/board": [{"state": "unavailable"}, BOARD]}, steps=["timer:5000"])
        self.assertEqual(b["note"], "")

    def test_the_retailers_words_keep_their_own_direction(self):
        a = page(answers={"/pst/board": [dict(BOARD, workers=["علي"])]})
        self.assertEqual([(t["text"], t["dir"]) for t in a["tiles"]], [("علي", "auto")])

    def test_the_leads_colour_for_one_day_reads_as_todays(self):
        a = page(answers={"/pst/board": [dict(BOARD, colour="Green", one_day=True)]})
        self.assertEqual(a["colour"], "Today: Green")

    def test_a_spanish_station_reads_its_own_words(self):
        a = page(answers={"/pst/board": [BOARD]}, languages=["es-MX"], storage={KEY: "Ana"})
        self.assertEqual((a["lang"], a["colour"], a["count"], a["words"]),
                         ("es", "Esta semana: Blue", "En este carro: 4",
                          {"undo": "Deshacer la última etiqueta", "full": "Enviar carro", "change": "Cambiar de persona"}))

    def test_a_link_with_nothing_after_the_hash_calls_nothing(self):
        a = page(hash="")
        self.assertEqual((a["calls"], a["note"]), ([], "This station's link does not work, or it was replaced. "
                                                        "Ask your lead for the station's new link."))

    def test_a_replaced_link_says_so_and_does_not_retry(self):
        a = page(answers={"/pst/board": [{"state": "unknown"}]})
        self.assertIn("replaced", a["note"])
        self.assertEqual(a["timers"], [])

    def test_every_word_key_has_a_spanish_word(self):
        src = open(os.path.join(os.path.dirname(HERE), "service", "page.js"), encoding="utf-8").read()
        import re
        en = re.search(r"en: \{(.*?)\},\n    es:", src, re.S).group(1)
        es = re.search(r"es: \{(.*?)\}\n  \};", src, re.S).group(1)
        keys = lambda s: sorted(set(re.findall(r"(\w+): \"", s)))  # noqa: E731
        self.assertEqual(keys(en), keys(es))


FRESH = {"state": "open", "fresh": True, "title": "Bakery", "counter": "Store 12 Bakery", "workers": ["Dee", "Eli"],
         "made": [{"item": "LOAF", "name": "Loaf", "uom": "Nos"}],
         "waste": [{"item": "LOAF", "name": "Loaf", "uom": "Nos"}, {"item": "ROLL", "name": "Roll", "uom": "Nos"}],
         "reasons": ["Damaged", "Expired"], "currency": "",
         "cuts": [{"bom": "BOM-RIB-001", "carcass": {"item": "FOREQ", "name": "Forequarter", "uom": "Kg"},
                   "outputs": [{"item": "RIBEYE", "name": "Ribeye", "uom": "Kg"}, {"item": "BONE", "name": "Bone", "uom": "Kg"}]}]}
FKEY = "pst.worker.thrift.example.com.PST-S-00001"


@unittest.skipIf(NODE is None, "node is not installed")
class FreshCounter(unittest.TestCase):
    def test_made_is_an_item_a_number_and_post(self):
        a = page(answers={"/pst/board": [FRESH], "/pst/make": [{"state": "posted", "what": "made", "entry": "MAT-STE-1",
                                                                "item": "Loaf", "qty": 10, "value": 9.0}]},
                 storage={FKEY: "Dee"}, steps=["tap:Loaf", "type:q-n=10", "submit:fform"])
        self.assertEqual(a["colour"], "Store 12 Bakery")
        (c,) = [c for c in a["calls"] if c["path"] == "/pst/make"]
        self.assertEqual((c["item"], c["qty"], c["worker"]), ("LOAF", "10", "Dee"))
        self.assertTrue(c["req"])
        self.assertEqual(a["note"], "Made: 10 Loaf.")
        self.assertEqual(a["fields"], [{"id": "q-n", "value": ""}])        # cleared for the next batch
        self.assertIsNone(a["count"])                                      # no cart at a fresh counter
        self.assertEqual(a["prints"], [])

    def test_a_number_that_leaves_a_part_of_something_counted_whole_says_what_to_type(self):
        for more, words in (({"whole": 1, "n": "20"}, "Loaf or an ingredient is counted whole. The recipe makes 20 at a time: "
                                                      "type 20, or a number that uses whole ones."),
                            ({"whole": 1}, "Something here (Loaf) is counted whole. Type whole numbers."),
                            ({}, "iVendNext did not take this entry (Loaf). Tell your lead.")):
            a = page(answers={"/pst/board": [FRESH], "/pst/make": [dict({"state": "refused", "why": "engine", "item": "Loaf"}, **more)]},
                     storage={FKEY: "Dee"}, steps=["tap:Loaf", "type:q-n=10", "submit:fform"])
            self.assertEqual(a["note"], words)

    def test_waste_needs_its_reason_and_a_lost_answer_posts_as_the_same_tap(self):
        a = page(answers={"/pst/board": [FRESH], "/pst/waste": [{"state": "unavailable"},
                                                                {"state": "posted", "what": "wasted", "item": "Roll",
                                                                 "qty": 2, "value": 1.2, "reason": "Expired"}]},
                 storage={FKEY: "Dee"}, steps=["tap:Wasted", "tap:Roll", "type:q-n=2", "submit:fform", "tap:Expired",
                                              "submit:fform", "submit:fform"])
        self.assertEqual(a["steps"][3]["note"], "Tap why it was thrown away.")
        reqs = [c["req"] for c in a["calls"] if c["path"] == "/pst/waste"]
        self.assertEqual(len(reqs), 2)
        self.assertEqual(reqs[0], reqs[1])
        self.assertEqual(a["steps"][5]["note"], "That did not come back. Tap Post again: it posts once.")
        self.assertEqual(a["note"], "Wasted: 2 Roll (Expired).")

    def test_a_carcass_asks_its_weight_and_each_cuts(self):
        a = page(answers={"/pst/board": [FRESH], "/pst/cut": [{"state": "posted", "what": "cut", "item": "Forequarter",
                                                               "qty": 100, "value": 500.0, "no_value": ["Bone"]}]},
                 storage={FKEY: "Eli"}, steps=["tap:Cut", "tap:Forequarter", "type:q-used=100", "type:q-0=40",
                                              "type:q-1=15", "submit:fform"])
        self.assertIn("Forequarter used (Kg)", a["labels"])
        self.assertIn("Ribeye (Kg)", a["labels"])
        (c,) = [c for c in a["calls"] if c["path"] == "/pst/cut"]
        self.assertEqual((c["bom"], c["used"], c["weights"]), ("BOM-RIB-001", "100", {"RIBEYE": "40", "BONE": "15"}))
        self.assertEqual(a["note"], "Cut: 100 of Forequarter posted. No value: Bone.")

    def test_a_lot_refusal_and_a_split_by_weight_say_what_to_do(self):
        a = page(answers={"/pst/board": [FRESH], "/pst/make": [{"state": "refused", "why": "lots", "item": "Loaf"}]},
                 storage={FKEY: "Dee"}, steps=["tap:Loaf", "type:q-n=10", "submit:fform"])
        self.assertEqual(a["note"], "Loaf needs its lots set up. Tell your lead (Automatically Create New Batch on the item).")
        b = page(answers={"/pst/board": [FRESH], "/pst/cut": [{"state": "posted", "what": "cut", "item": "Forequarter",
                                                               "qty": 100, "by_weight": True, "no_value": []}]},
                 storage={FKEY: "Eli"}, steps=["tap:Cut", "tap:Forequarter", "type:q-used=100", "type:q-0=40",
                                              "submit:fform"])
        self.assertEqual(b["note"], "Cut: 100 of Forequarter posted. Split by weight: no cut has a price on the selling "
                                    "price list.")

    def test_a_refusal_says_what_to_do(self):
        a = page(answers={"/pst/board": [FRESH], "/pst/make": [{"state": "refused", "why": "short", "item": "Loaf"}]},
                 storage={FKEY: "Dee"}, steps=["tap:Loaf", "type:q-n=900", "submit:fform"])
        self.assertEqual(a["note"], "The counter does not hold enough for this (Loaf). Post what was made first, or tell your lead.")

    def test_a_minutes_read_keeps_what_was_typed(self):
        a = page(answers={"/pst/board": [FRESH]}, storage={FKEY: "Dee"},
                 steps=["tap:Loaf", "type:q-n=7", "timer:60000"])
        self.assertEqual(a["fields"], [{"id": "q-n", "value": "7"}])
        changed = dict(FRESH, reasons=["Damaged", "Expired", "Burnt"])     # a changed board redraws: still kept
        b = page(answers={"/pst/board": [FRESH, changed]}, storage={FKEY: "Dee"},
                 steps=["tap:Loaf", "type:q-n=7", "timer:60000"])
        self.assertEqual(b["fields"], [{"id": "q-n", "value": "7"}])

    def test_the_counter_shows_before_a_worker_taps(self):
        a = page(answers={"/pst/board": [FRESH]})
        self.assertEqual((a["colour"], a["workersTitle"]), ("Store 12 Bakery", "Tap your name"))

    def test_a_number_typed_for_one_item_never_follows_to_another(self):
        a = page(answers={"/pst/board": [FRESH]}, storage={FKEY: "Dee"},
                 steps=["tap:Wasted", "tap:Loaf", "type:q-n=24", "tap:Roll"])
        self.assertEqual(a["fields"], [{"id": "q-n", "value": ""}])

    def test_a_counter_the_settings_do_not_name_says_so(self):
        a = page(answers={"/pst/board": [dict(FRESH, counter="", workers=[], made=[], waste=[], cuts=[], reasons=[])]},
                 storage={FKEY: "Dee"})
        self.assertEqual(a["note"], "This station's counter is not set up. Tell your lead.")
        self.assertEqual(a["tiles"], [])

    def test_a_butchery_opens_on_what_it_does_and_empty_lists_say_who_to_tell(self):
        a = page(answers={"/pst/board": [dict(FRESH, made=[], reasons=[])]}, storage={FKEY: "Eli"},
                 steps=["tap:Wasted"])
        self.assertEqual([t["text"] for t in a["tiles"]][:2], ["Wasted", "Cut"])      # no Made tile with nothing in it
        self.assertEqual(a["note"], "No waste reasons are set up. Tell your lead.")



SHOWS = {"state": "open", "fresh": True, "title": "Bakery", "counter": "Store 12 Bakery", "workers": ["Dee", "Eli"], "made": [{"item": "LOAF", "name": "Loaf", "uom": "Nos"}],
         "cuts": [], "waste": [{"item": "LOAF", "name": "Loaf", "uom": "Nos"}], "reasons": ["Expired"], "orders": True}


def card(line, day="2026-11-04", **more):
    return dict({"line": line, "order": "SO-" + line, "number": "SALE-" + line, "name": "Cake", "item": "CAKE", "uom": "Nos", "stock_uom": "Nos", "left": 1, "each": 1, "day": day,
                 "ready": False, "shown": "Happy 40th Ana", "v": "v-" + line}, **more)


def listed(*cards, **more):
    return dict({"state": "open", "today": "2026-11-04", "read": "09:42", "group": "Bakery", "store": "Bakery - GW", "cards": list(cards)}, **more)


@unittest.skipIf(NODE is None, "node is not installed")
class OrdersDue(unittest.TestCase):
    def page(self, orders, steps=(), board=SHOWS, **answers):
        return page(answers=dict({"/pst/board": [board], "/pst/orders": orders if isinstance(orders, list) else [orders]}, **{"/pst/" + k: v for k, v in answers.items()}),
                    storage={FKEY: "Dee"}, steps=list(steps))

    def test_the_screen_opens_on_todays_orders_earliest_first_with_the_count_still_to_make(self):
        a = self.page(listed(card("a", time="10:00", left=2), card("b", ready=True, ready_by="Eli", ready_on="2026-11-04 08:10"), card("c", day="2026-11-06")))
        self.assertEqual([(t["text"], t["on"]) for t in a["tiles"]][:4], [("Orders (1)", True), ("Made", False), ("Wasted", False), ("Today (1)", True)])
        self.assertEqual((a["count_"], a["read"], a["totals"]), ("Today: 2 · Ready: 1 · Still to make: 1", "Read at 09:42", "Still to make: Cake 2 Nos"))
        self.assertEqual([(c["line"], c["ready"], c["buttons"]) for c in a["cards"]], [("a", False, ["Ready", "Change words"]), ("b", True, ["Not ready", "Change words"])])
        self.assertEqual(a["cards"][0]["text"], ["10:00", "2 Nos · Cake", "\u201cHappy 40th Ana\u201d", "Order SALE-a"])
        self.assertIn("Ready: Eli, 08:10", a["cards"][1]["text"])
        self.assertTrue(a["isList"])

    def test_the_seven_days_after_are_one_tap_each(self):
        a = self.page(listed(card("a"), card("c", day="2026-11-06")), ["tap:Fri, Nov 6 (1)"])
        self.assertEqual([t["text"] for t in a["tiles"]][3:], ["Today (1)", "Thu, Nov 5", "Fri, Nov 6 (1)", "Sat, Nov 7", "Sun, Nov 8", "Mon, Nov 9", "Tue, Nov 10", "Wed, Nov 11"])
        self.assertEqual(([c["line"] for c in a["cards"]], a["count_"]), (["c"], "Fri, Nov 6: 1 · Ready: 0 · Still to make: 1"))

    def test_no_words_no_time_and_a_box_said_in_the_counters_unit(self):
        a = self.page(listed(card("a", shown=None, left=2, uom="Box", each=6)))
        self.assertEqual(a["cards"][0]["text"][:3], ["No time given", "2 Box (12 Nos) · Cake", "No words typed"])

    def test_an_empty_day_says_what_was_read(self):
        a = self.page(listed())
        self.assertEqual((a["day"], a["cards"], a["count_"]), ("No orders for Today: Bakery at Bakery - GW.", [], "Today: 0 · Ready: 0 · Still to make: 0"))

    def test_ready_sends_what_the_card_showed_and_shows_kept_only_when_it_is(self):
        kept = {"state": "marked", "card": card("a", ready=True, ready_by="Dee", ready_on="2026-11-04 09:43")}
        a = self.page(listed(card("a")), ["press:a:Ready"], ready=[kept])
        (c,) = [x for x in a["calls"] if x["path"] == "/pst/ready"]
        self.assertEqual({k: c[k] for k in ("worker", "line", "order", "v", "ready")}, {"worker": "Dee", "line": "a", "order": "SO-a", "v": "v-a", "ready": True})
        self.assertEqual((a["cards"][0]["ready"], a["tiles"][0]["text"], a["note"]), (True, "Orders (0)", ""))
        b = self.page(listed(card("a")), ["press:a:Ready"], ready=[{"state": "unavailable"}])
        self.assertEqual((b["cards"][0]["ready"], b["note"]), (False, "That did not go through. Tap again."))

    def test_a_card_that_changed_is_read_again(self):
        a = self.page([listed(card("a")), listed(card("a", left=4))], ["press:a:Ready"], ready=[{"state": "refused", "why": "order_changed"}])
        self.assertEqual((a["cards"][0]["text"][1], a["note"]), ("4 Nos · Cake", "This order has just changed. Look at the card again, then tap."))

    def test_after_a_refusal_the_list_is_asked_for_anew(self):
        a = self.page([listed(card("a")), listed(card("a", left=4))], ["press:a:Ready"], ready=[{"state": "refused", "why": "order_changed"}])
        self.assertEqual([c.get("again") for c in a["calls"] if c["path"] == "/pst/orders"], [None, True])

    def test_a_list_read_before_a_tap_never_undoes_it(self):
        kept = {"state": "marked", "card": card("a", ready=True, ready_by="Dee", ready_on="2026-11-04 09:43")}
        a = self.page([listed(card("a")), listed(card("a"))], ["slow:/pst/orders", "timer:60000", "press:a:Ready", "arrive:"], ready=[kept])
        self.assertTrue(a["cards"][0]["ready"])

    def test_words_that_did_not_go_through_say_so_where_they_are_typed(self):
        a = self.page(listed(card("a")), ["press:a:Change words", "type:words-text=Lemon", "submit:words-form"], words=[{"state": "unavailable"}])
        self.assertEqual((a["wordsOpen"], a["wordsNote"]), (True, "That did not go through. Tap again."))
        self.assertIn('id="words-text" class="ivn-input pst-owords" rows="3" maxlength="140" required', open(os.path.join(os.path.dirname(HERE), "service", "page.html"), encoding="utf-8").read())

    def test_the_printed_sheet_names_its_counter_and_its_day(self):
        self.assertEqual(self.page(listed(card("a")))["sheet"], "Store 12 Bakery \u00b7 Wednesday, November 4, 2026")

    def test_a_search_is_left_by_the_orders_button(self):
        a = self.page([listed(card("a")), listed(card("z", day="2026-11-24")), listed(card("a"))], ["type:ofind-text=0042", "submit:ofind", "tap:Orders (1)"])
        self.assertEqual([c["line"] for c in a["cards"]], ["a"])

    def test_a_new_worker_starts_on_the_orders_and_elsewhere_stays_on_the_same_button(self):
        off = {k: v for k, v in SHOWS.items() if k != "orders"}
        a = self.page(listed(), ["tap:Wasted", "click:change", "tap:Eli"], board=off)
        self.assertEqual([t["text"] for t in a["tiles"] if t["on"]], ["Wasted"])
        b = self.page(listed(card("a")), ["tap:Wasted", "click:change", "tap:Eli"])
        self.assertEqual([t["text"] for t in b["tiles"] if t["on"]][0], "Orders (1)")

    def test_what_changed_after_it_was_ready_and_two_days(self):
        a = self.page(listed(card("a", changed={"day": "2026-11-05", "qty": 1, "shown": ""}), card("b", days=["2026-11-09", "2026-11-07"])))
        self.assertIn("Changed after it was ready. It was: Thu, Nov 5, 1 Nos, No words typed.", a["cards"][0]["text"])
        self.assertIn("The till says Mon, Nov 9, head office says Sat, Nov 7. Ask your lead which is right.", a["cards"][1]["text"])

    def test_a_finished_cake_canceled_or_moved_is_explained_never_counted_and_cleared(self):
        a = self.page(listed(card("a", gone="moved", to="2026-11-07"), card("b", gone="canceled")))
        self.assertIn("Moved to Sat, Nov 7. It was marked ready.", a["cards"][0]["text"])
        self.assertIn("No longer due here: canceled, on hold or moved to another store. It was marked ready.", a["cards"][1]["text"])
        self.assertEqual((a["tiles"][0]["text"], a["count_"]), ("Orders (0)", "Today: 0 · Ready: 0 · Still to make: 0"))
        b = self.page(listed(card("b", gone="canceled")), ["press:b:Clear"], ready=[{"state": "marked"}])
        self.assertEqual((b["cards"], [c["ready"] for c in b["calls"] if c["path"] == "/pst/ready"]), ([], [False]))

    def test_yesterdays_are_apart(self):
        a = self.page(listed(card("y", day="2026-11-03"), card("a")))
        self.assertIn("Due yesterday, not collected", a["late"])
        self.assertEqual(a["count_"], "Today: 1 · Ready: 0 · Still to make: 1")

    def test_words_changed_the_first_ones_struck_through(self):
        kept = {"state": "marked", "card": card("a", shown="Happy 41st Ana", was="Happy 40th Ana", by="Dee", on="2026-11-04 09:43")}
        a = self.page(listed(card("a")), ["press:a:Change words"], words=[kept])
        self.assertEqual((a["wordsOpen"], a["typed"]), (True, "Happy 40th Ana"))
        b = self.page(listed(card("a")), ["press:a:Change words", "type:words-text=Happy 41st Ana", "submit:words-form"], words=[kept])
        self.assertEqual([c["words"] for c in b["calls"] if c["path"] == "/pst/words"], ["Happy 41st Ana"])
        self.assertEqual((b["wordsOpen"], b["cards"][0]["struck"]), (False, ["\u201cHappy 40th Ana\u201d"]))
        self.assertIn("New words typed here by Dee, 09:43. The receipt keeps the first ones.", b["cards"][0]["text"])

    def test_words_typed_for_another_state_of_the_order_say_to_check(self):
        a = self.page(listed(card("a", other="Lemon", by="Dee", on="2026-11-04 09:43")))
        self.assertIn("Dee typed other words here: \u201cLemon\u201d. The order has changed since. Check which is right.", a["cards"][0]["text"])

    def test_an_order_is_found_by_its_number_and_a_day_goes_back_to_the_list(self):
        far = card("z", day="2026-11-24")
        a = self.page([listed(card("a")), listed(far)], ["type:ofind-text=0042", "submit:ofind"])
        self.assertEqual(([c["line"] for c in a["cards"]], a["day"]), (["z"], "Orders whose number ends with 0042"))
        self.assertEqual([c.get("find") for c in a["calls"] if c["path"] == "/pst/orders"], [None, "0042"])
        b = self.page([listed(card("a")), listed()], ["type:ofind-text=0042", "submit:ofind"])
        self.assertEqual(b["day"], "No order that ends with 0042 is waiting at this counter.")
        c = self.page([listed(card("a")), listed(far)], ["type:ofind-text=0042", "submit:ofind", "tap:Today (1)"])
        self.assertEqual([x["line"] for x in c["cards"]], ["a"])

    def test_a_rush_order_is_seen_from_made_and_what_is_typed_there_stays(self):
        a = self.page([listed(card("a")), listed(card("a"), card("b"))], ["tap:Made", "tap:Loaf", "type:q-n=12", "timer:60000"])
        self.assertEqual((a["tiles"][0]["text"], a["fields"], a["isList"]), ("Orders (2)", [{"id": "q-n", "value": "12"}], False))

    def test_a_lost_connection_leaves_the_last_list_with_its_time(self):
        a = self.page([listed(card("a")), {"state": "unavailable"}], ["timer:60000"])
        self.assertEqual(([c["line"] for c in a["cards"]], a["read"], a["note"]), (["a"], "Read at 09:42", "Cannot reach iVendNext. Trying again."))

    def test_the_list_prints_without_a_tags_page_size(self):
        a = self.page(listed(card("a")), ["click:oprint"])
        self.assertEqual((len(a["prints"]), a["rules"]), (1, []))

    def test_a_counter_that_does_not_show_them_never_asks(self):
        a = self.page(listed(card("a")), ["timer:60000"], board={k: v for k, v in SHOWS.items() if k != "orders"})
        self.assertEqual(([t["text"] for t in a["tiles"]], [c["path"] for c in a["calls"]]), (["Made", "Wasted", "Loaf"], ["/pst/board", "/pst/board"]))

    def test_a_counter_that_only_makes_to_order_is_not_told_it_has_no_recipe(self):
        a = self.page(listed(card("a")), board=dict(SHOWS, made=[]))
        self.assertEqual((a["note"], a["tiles"][0]["on"]), ("", True))

    def test_in_spanish(self):
        a = page(answers={"/pst/board": [SHOWS], "/pst/orders": [listed(card("a", time="10:00"))]}, storage={FKEY: "Dee"}, languages=["es-MX"])
        self.assertEqual((a["tiles"][0]["text"], a["count_"], a["cards"][0]["buttons"]), ("Pedidos (1)", "Hoy: 1 · Listos: 0 · Por hacer: 1", ["Listo", "Cambiar indicaciones"]))

    def test_every_word_of_the_list_is_in_both_languages(self):
        src = open(os.path.join(os.path.dirname(HERE), "service", "page.js"), encoding="utf-8").read()
        en, es = (set(__import__("re").findall(r"\b(o[A-Z]\w*|orders|find_more|order_gone|order_changed|words_long): \"", part)) for part in src.split("    es: {")[:2])
        self.assertEqual(en, es)
        self.assertGreater(len(en), 25)


if __name__ == "__main__":
    unittest.main()

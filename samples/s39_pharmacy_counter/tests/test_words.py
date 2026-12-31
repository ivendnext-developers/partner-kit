"""S39's words in another language (``words.py`` and the manifest's ``translations``): every sentence the app says has its Arabic, with the
same values in it, and a call is answered in the language it names.

    python3 -m unittest discover -s samples/s39_pharmacy_counter/tests
"""

from __future__ import annotations

import ast
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.dirname(HERE)
sys.path[:0] = [HERE, SAMPLE, os.path.join(SAMPLE, "service")]
import rxrules as R  # noqa: E402
import words  # noqa: E402
from words import say  # noqa: E402
import app  # noqa: E402
import test_service as T  # noqa: E402

# the sentences that reach ``say`` by a name: every table and constant of them
BY_NAME = [R.ID_REFUSAL, *(w for _, _, w in R.IDENTITY), R.KEPT_NEWER, R.KEPT_UNDATED, R.KEPT_MOVED, R.ERASED_ROW, R.COPIES_KEPT, *R.MONTHS]
FILES = ("rxrules.py", "service/app.py")
AR = re.compile(r"[\u0600-\u06ff]")


def said() -> tuple[set, set]:
    """(each sentence ``say`` is given as it stands, every text in the code: some reach ``say`` by a name)."""
    here, texts = set(), set()
    for name in FILES:
        with open(os.path.join(SAMPLE, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                texts.add(n.value)
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "say" and n.args:
                a = n.args[0]
                here |= {x.value for x in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]) if isinstance(x, ast.Constant)}
    return here, texts


class Words(unittest.TestCase):
    def tearDown(self):
        words.speak("")

    def test_every_sentence_has_its_arabic_and_no_arabic_is_left_over(self):
        here, texts = said()
        for name in FILES:
            with open(os.path.join(SAMPLE, name), encoding="utf-8") as f:
                self.assertNotIn("].format(", f.read(), name)         # a sentence of a table that never went through ``say``
        self.assertEqual(sorted((here | set(BY_NAME)) - set(words.AR)), [])
        self.assertEqual(sorted(set(words.AR) - texts), [])

    def test_the_arabic_holds_the_same_values(self):
        held = lambda t: set(re.findall(r"\{\w+\}", t))     # noqa: E731
        for en, ar in words.AR.items():
            self.assertEqual(held(en), held(ar), en)

    def test_each_sentence_is_given_the_values_it_names(self):
        for name in FILES:
            with open(os.path.join(SAMPLE, name), encoding="utf-8") as f:
                calls = [n for n in ast.walk(ast.parse(f.read())) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "say" and n.args]
            for n in calls:
                given, a = {k.arg for k in n.keywords}, n.args[0]
                for x in [a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]:
                    if isinstance(x, ast.Constant) and None not in given:       # None: a ``**names``
                        self.assertLessEqual(set(re.findall(r"\{(\w+)\}", x.value)), given, f"{name}:{n.lineno}")

    def test_the_manifests_arabic_covers_what_its_english_block_names(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            by = {t["language"]: t["words"] for t in json.load(f)["translations"]}
        self.assertEqual(sorted(set(by["en"]) - set(by["ar"])), [])
        self.assertEqual([k for k, v in by["ar"].items() if not AR.search(v)], [])

    def test_every_text_a_form_or_a_dialog_shows_has_its_arabic(self):
        with open(os.path.join(SAMPLE, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        fields = [x for d in m["doctypes"] for x in d["fields"]] + m.get("custom_fields", [])
        dialogs = m.get("desk_actions", []) + [i for a in m.get("desk_actions", []) for i in a.get("inputs") or []]
        shown = {x.get(k) for x in fields + dialogs + m["doctypes"] for k in ("label", "description", "confirm_text")}
        shown |= {o for x in fields if x["fieldtype"] == "Select" for o in (x.get("options") or "").split("\n")}
        shown |= {w for p in m.get("print_formats", []) for w in re.findall(r'_\("([^"]+)"', p["html"])}
        ar = next(t["words"] for t in m["translations"] if t["language"] == "ar")
        plain = re.compile(r"GTIN|[DMY]+([/.-][DMY]+)*")          # a code and the date patterns read the same in every language
        self.assertEqual(sorted(t for t in shown - {None, ""} if t not in ar and not plain.fullmatch(t)), [])

    def test_a_language_with_no_words_and_no_language_at_all_are_english(self):
        for lang in ("", None, "fr", "en-GB"):
            words.speak(lang)
            self.assertEqual(say('Sell this at the dispensary.'), 'Sell this at the dispensary.')
        words.listen({"context": {"lang": "ar-EG"}})
        self.assertRegex(say('Sell this at the dispensary.'), AR)
        for body in ([], {}, {"context": "x"}, {"context": {}}):
            words.listen(body)
            self.assertEqual(say('Sell this at the dispensary.'), 'Sell this at the dispensary.')


class InArabic(T.Base):
    def ask(self, lang, *lines, route="/rxc/dispensary", **k):
        body = T.till_body(list(lines), **k)
        body["context"]["lang"] = lang
        return self.call(route, body)[1]

    def test_each_call_is_answered_in_its_own_language(self):
        for lang, arabic in (("ar", True), ("en", False), ("ar", True)):
            why = self.ask(lang, ("AMOX", "Rx", 21))["reason"]
            self.assertEqual(bool(AR.search(why)), arabic, why)
            self.assertLessEqual(len(why), 140)
        self.assertEqual(why, "السطر 1: AMOX: يتطلب وصفة طبية. أضف رقم الوصفة في «تفاصيل البيع».")

    def test_the_dose_at_the_scan_too(self):
        svc = T.app.Service(dict(T.CONF, IVN_SECRET_DOSE="secret-dose"), api=self.shop, now=lambda: T.NOW)
        self.shop.prescription("RX1", "Ann", "AMOX", 21)
        next(x for x in self.shop.rows(f"{T.P} Prescription Item"))["directions"] = "1 a day"
        for lang, arabic in (("ar", True), ("en", False)):
            raw = json.dumps({"point": "capture/1", "context": {"v": 1, "event": "scan", "lang": lang, "customer": "Ann", "operator": "ph@shop", "line": {"item_code": "AMOX"}}}).encode()
            out = svc.handle("POST", "/rxc/dose", T.sign(raw, "secret-dose"), raw)[1]
            self.assertEqual(bool(AR.search(out["message"])), arabic, out)

    def test_a_refusal_at_its_longest_is_whole(self):
        """A code of 24 characters, a prescription's own number and a date: nothing is cut at the till's 140."""
        words.speak("ar")
        values = {"item": "W" * 24, "rx": "RX-2026-00012", "ref": "RX-2026-00012", "date": "2026-12-31", "until": "2026-12-31", "qty": "1000",
                  "order": "SAL-ORD-2026-00012", "schedule": "Prescription only", "uom": "W" * 12, "rxs": "RX-2026-00012, RX-2026-00013",
                  "words": say("national or residence ID")}
        till = list(words.AR)[1:list(words.AR).index("{rx} of {day} {month} {year}")]
        head = say("Line {n}: {item}: ", n=99, item="W" * 24)
        for en in till:
            self.assertLessEqual(len(head + say(en, **values)), 140, en)

    def test_the_desk_reads_its_users_language(self):
        body = T.desk_body("Sales Invoice", "SI-1", [{"item_code": "AMOX", "item_group": "Rx", "stock_qty": 21, "qty": 21}])
        body["context"]["lang"] = "ar"
        self.assertRegex(self.call("/rxc/desk/invoice", body)[1]["reason"], AR)


if __name__ == "__main__":
    unittest.main()

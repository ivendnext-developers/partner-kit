"""S40's words in another language (``words.py`` and the manifest's ``translations``): every sentence the app says has its Arabic, with the
same values in it, and a call is answered in the language it names.

    python3 -m unittest discover -s samples/s40_expiry_recall/tests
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
import app  # noqa: E402
import recall as C  # noqa: E402
import words  # noqa: E402
from words import say  # noqa: E402
import test_checks as T  # noqa: E402
import test_recall as R  # noqa: E402

# the sentences that reach ``say`` by a name: every table and constant of them
BY_NAME = [*C.OUTCOME_WORDS.values(), *(t for two in C.TRACED for t in two), *(t for two in C.MORE.values() for t in two), *C.MONTHS, *C.DEPTHS, C.WAY_OUT, app.APP_NAME,
            app.NOT_SET_UP, app.REFUSED, app.CONNECT_AGAIN, app.NO_LOTS]
FILES = ("recall.py", "service/app.py")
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
            self.assertEqual(say('No stock found'), 'No stock found')
        words.listen({"context": {"lang": "ar-EG"}})
        self.assertRegex(say('No stock found'), AR)
        for body in ([], {}, {"context": "x"}, {"context": {}}):
            words.listen(body)
            self.assertEqual(say('No stock found'), 'No stock found')


class InArabic(unittest.TestCase):
    def setUp(self):
        self.shop = R.FakeTenant()
        self.shop.put_own("Recall Notice", "RCL-00001", {"notice_ref": "PPB/RCL/2026/17", "recall_class": "Class I", "status": "Open", "lots": []})
        self.svc = R.service(self.shop)

    def ask(self, path, body, lang):
        body = json.loads(body)
        body["context"]["lang"] = lang
        return R.call(self.svc, path, json.dumps(body, ensure_ascii=False).encode())[1]

    def test_a_receipt_is_refused_in_the_language_of_who_submits_it(self):
        for lang, arabic in (("ar", True), ("en", False), ("ar", True)):
            why = self.ask("/check/receipt", T.check_body("Purchase Receipt", T.NothingJudged.BAD["receipt"], user="clerk@shop"), lang)["reason"]
            self.assertEqual(bool(AR.search(why)), arabic, why)
            self.assertLessEqual(len(why), 140)

    def test_the_recall_button_answers_and_writes_its_words_in_arabic_and_the_statuses_as_they_are_stored(self):
        out = self.ask("/press/block", R.press_body(R.NOTICE, "RCL-00001", R.notice_fields(["AMOX-A", "NOPE-1"])), "ar")
        self.assertEqual(out["message"]["title"], "السحب")
        self.assertIn("أُوقفت تشغيلة واحدة", out["message"]["body"])
        notice = self.shop.get_own("Recall Notice", "RCL-00001")
        self.assertEqual([r["outcome"] for r in notice["lots"]], ["أُوقفت", "غير موجودة"])
        self.assertEqual((notice["status"], notice["depth"]), ("Blocked", "Consumer"))     # stored words: the code reads them


if __name__ == "__main__":
    unittest.main()

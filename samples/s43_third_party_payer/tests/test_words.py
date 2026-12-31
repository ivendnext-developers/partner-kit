"""S43's words in another language (``words.py`` and the manifest's ``translations``): every sentence the app says has its Arabic, with the
same values in it, and a call is answered in the language it names.

    python3 -m unittest discover -s samples/s43_third_party_payer/tests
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
import words  # noqa: E402
from words import say  # noqa: E402
import test_service as T  # noqa: E402
import insurers as I  # noqa: E402
import app  # noqa: E402
import claims as K  # noqa: E402
import copay as C  # noqa: E402

# the sentences that reach ``say`` by a name: every table and constant of them
BY_NAME = [*C.WORDS.values(), *K.STATUSES, app.BILLED, app.UNMATCHED, I.NO_WORDS, "the payer's share", "Received"]
FILES = ("copay.py", "claims.py", "service/app.py", "service/insurers.py")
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
        ar = next(t["words"] for t in m["translations"] if t["language"] == "ar")
        plain = re.compile(r"GTIN|[DMY]+([/.-][DMY]+)*")          # a code and the date patterns read the same in every language
        self.assertEqual(sorted(t for t in shown - {None, ""} if t not in ar and not plain.fullmatch(t)), [])

    def test_a_language_with_no_words_and_no_language_at_all_are_english(self):
        for lang in ("", None, "fr", "en-GB"):
            words.speak(lang)
            self.assertEqual(say("the payer's share"), "the payer's share")
        words.listen({"context": {"lang": "ar-EG"}})
        self.assertRegex(say("the payer's share"), AR)
        for body in ([], {}, {"context": "x"}, {"context": {}}):
            words.listen(body)
            self.assertEqual(say("the payer's share"), "the payer's share")


class AtTheTill(T.Base):
    """The till's ask names no language: the app answers in the site's own."""

    def asked(self, **kw):
        return self.coverage(**kw)[1]

    def setUp(self):
        super().setUp()
        self.shop.add("PP ICP Insurer Link", name="Trial", title="Trial", kind=I.PRACTICE)
        self.shop.find("PP ICP Plan", "Generic Silver")["link"] = "Trial"
        self.shop.language = "ar"

    def test_the_cashier_reads_the_sites_language(self):
        out = self.asked()
        self.assertEqual(out["answer"], "cover")
        self.assertRegex(out["message"], "^وافقت ")
        self.shop.find("PP ICP Member", "m1")["member_number"] = "100"
        out = self.asked(sale_ref="S2")
        self.assertEqual((out["code"], bool(AR.search(out["message"]))), ("refused", True))
        self.assertIn("انتهت تغطية هذا المستفيد", out["message"])

    def test_a_line_the_plan_does_not_pay_says_so_in_arabic(self):
        self.shop.find("PP ICP Plan", "Generic Silver")["price_list"] = None
        lines = [*T.LINES, {"line_id": "r3", "item_code": "PHD-NOBODY-HAS", "qty": 1, "uom": "Nos", "amount": 10, "discount": 0}]
        said = [x["message"] for x in self.asked(lines=lines)["lines"] if x["message"]]
        self.assertTrue(said and all(AR.search(x) for x in said), said)

    def test_the_figures_and_the_question_are_the_same_in_each_language(self):
        """The answer's money, codes and what the insurer is asked: an approval given in one language is found again in the other."""
        ar = self.asked()
        self.svc.languages.clear()
        self.shop.language = "en"
        en = self.asked()
        self.assertNotEqual(ar["message"], en["message"])
        for out in (ar, en):
            out.pop("message")
            for line in out["lines"]:
                line.pop("message")
        self.assertEqual(ar, en)
        self.assertEqual(self.shop.rows("PP ICP Approval")[0]["ask"], 1)

    def test_a_site_that_gives_no_language_is_answered_in_english_and_one_that_is_slow_keeps_its_own(self):
        self.shop.language = None                                      # not updated: it refuses the read
        self.assertIn("approved", self.asked()["message"])
        self.svc.languages.clear()
        self.shop.language = "ar"
        self.asked()
        was, self.shop.get_one = self.shop.get_one, lambda *a: (_ for _ in ()).throw(T.app.ShopUnreadable("TimeoutError"))
        self.svc.now = lambda: T.NOW + 2 * T.app.HOUR
        self.assertRegex(self.asked()["message"], AR)
        tries, self.shop.get_one = [], lambda *a: tries.append(a) or was(*a)
        self.asked()
        self.assertEqual(tries, [])                    # not asked again at the next sale, but a minute later
        self.svc.now = lambda: T.NOW + 2 * T.app.HOUR + T.app.LANGUAGE_AGAIN + 1
        self.asked()
        self.assertEqual(len(tries), 1)

    def test_the_language_is_read_once_an_hour(self):
        reads, was = [], self.shop.get_one
        self.shop.get_one = lambda *a: reads.append(a) or was(*a)
        self.asked()
        self.asked()
        self.assertEqual(len(reads), 1)


if __name__ == "__main__":
    unittest.main()

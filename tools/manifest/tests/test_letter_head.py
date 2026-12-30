"""Each sample's print that places the letter head, under the one a site made new on release 26.12.0 starts with
(recipes/manifest.md, *A print under the letter head*): it names the company, never *None* and never a record type's
code; a letter head of the retailer's own prints as they made it. Skips without jinja2, which CI installs."""
import json
import os
import pathlib
import unittest

try:
    import jinja2
except ImportError:
    if os.environ.get("S4_REQUIRE_JINJA"):
        raise
    jinja2 = None

ROOT = pathlib.Path(__file__).resolve().parents[3]
# the two places of the standard letter head that matter, as it prints them on 26.12.0
STANDARD = ('<style>.company-name { font-weight: bold; }</style><table><tr><td><div class="company-name">{{ doc.company }}</div></td>'
            '<td><div class="invoice-title">{{ doc.doctype }}</div><div class="invoice-number">{{ doc.name }}</div></td></tr></table>')
OWN = '<img src="/files/logo.png"><p>None of our goods are sold online</p>'
FIRST = "{% if letter_head and not no_letterhead %}"


class Doc(dict):
    __getattr__ = dict.get


def prints():
    """(sample, print format, its record type's fields, the line that places the letter head)"""
    for p in sorted(ROOT.glob("samples/*/manifest.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        types = {t["name"]: {f["fieldname"] for f in t["fields"]} for t in m.get("doctypes") or []}
        for pf in m.get("print_formats") or []:
            html = pf.get("html") or ""
            if "letter_head" in html:
                at = html.index(FIRST)
                yield p.parent.name, pf, types[pf["doc_type"]], html[at:html.index("</div>{% endif %}", at) + len("</div>{% endif %}")]


@unittest.skipIf(jinja2 is None, "jinja2 is not installed")
class LetterHeadTest(unittest.TestCase):
    def head(self, pf, line, letter_head=None, companies=("Wadi & Sons",), no_letterhead=0, **values):
        env = jinja2.Environment()
        doc = Doc(values, doctype=pf["doc_type"], name="R-00001")
        asked = []

        def ivn_rows(record_type, **kw):
            asked.append(record_type)
            return [Doc(name=c) for c in companies][:kw["limit"]]

        def ivn_value(record_type, name, field):
            asked.append(record_type)
            self.assertEqual((record_type, field), ("Warehouse", "company"))
            return {"Marina - WS": "Wadi Marina LLC"}.get(name)          # a store the reader may not read: nothing
        own = env.from_string(STANDARD if letter_head is None else letter_head).render(doc=Doc({"company": None, **doc}))
        return env.from_string(line).render(doc=doc, letter_head=own, no_letterhead=no_letterhead, ivn_rows=ivn_rows, ivn_value=ivn_value), asked

    def test_every_paper_under_a_new_sites_letter_head(self):
        seen = 0
        for sample, pf, fields, line in prints():
            with self.subTest(sample=sample, paper=pf["name"]):
                seen += 1
                has = "company" in fields
                html, _asked = self.head(pf, line, **({"company": "Wadi & Sons"} if has else {}))
                self.assertNotIn(">None<", html)
                self.assertNotIn(pf["doc_type"], html)
                self.assertIn(">R-00001<", html)
                self.assertIn(">Wadi & Sons<" if has else ">Wadi &amp; Sons<", html)
                if not has:                                      # two companies: the store's own, else nothing
                    html, _asked = self.head(pf, line, companies=("A", "B"), store="Marina - WS")
                    self.assertIn(">Wadi Marina LLC<" if "store" in fields else 'company-name"><', html)
                    for blank in (("A", "B"), ()):               # no store on the record, or a print that may read nothing
                        for store in ({}, {"store": "Not theirs - WS"} if "store" in fields else {}):
                            self.assertIn('company-name"><', self.head(pf, line, companies=blank, **store)[0])
        self.assertGreaterEqual(seen, 12)

    def test_the_retailers_own_letter_head_prints_as_they_made_it(self):
        for sample, pf, _fields, line in prints():
            with self.subTest(sample=sample, paper=pf["name"]):
                html, asked = self.head(pf, line, OWN)
                self.assertEqual((html, asked), (f'<div class="letter-head">{OWN}</div>', []))
                self.assertIn("/files/logo.png", self.head(pf, line, OWN + STANDARD)[0])
                self.assertEqual(self.head(pf, line, "")[0], "")
                self.assertEqual(self.head(pf, line, no_letterhead=1)[0], "")


if __name__ == "__main__":
    unittest.main()

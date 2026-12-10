"""S69's sender check (`ask.py`) on the laptop, against a stand-in for the site's record API: the answers (given,
withdrawn, no record, needs no consent, no such purpose), the newest record deciding when two exist, the exact reads
made (filters, fields, order), a failed read raising rather than answering, and a campaign's audience read a page at a
time.

    python3 -m unittest discover -s samples/s69_consent/tests -p 'test_*.py'
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ask  # noqa: E402

SITE, AUTH = "https://shop.example", "k:s"
PURPOSES = {"Offers and news": 0, "Service messages": 1}


class Site:
    """The record API as the reads see it: list reads on the two record types, newest first."""

    def __init__(self, consents, fail=None):
        self.consents, self.fail, self.calls = consents, fail, []

    def __call__(self, site, auth, record_type, filters, fields, order_by=None, start=0, length=1):
        self.calls.append((record_type, filters, fields, order_by, start, length))
        if self.fail == record_type:
            raise ask.ReadFailed(record_type)
        if record_type == "PP CNS Purpose":
            name = filters[0][2]
            return [{"name": name, "needs_no_consent": PURPOSES[name]}] if name in PURPOSES else []
        want = {f[0]: f[2] for f in filters}
        rows = [c for c in self.consents if all(c[k] == v for k, v in want.items())]
        rows.sort(key=lambda c: c.get("modified", ""), reverse=(order_by or "").endswith("modified desc"))
        if (order_by or "").startswith("customer asc"):
            rows.sort(key=lambda c: c["customer"])          # stable: within a customer, newest first stays
        return [{k: c[k] for k in fields if k in c} for c in rows[start:start + length]]


def consent(customer, status, channel="SMS", purpose="Offers and news", modified="2026-12-10 10:00"):
    return {"name": f"CNS-{customer}-{channel}", "customer": customer, "purpose": purpose, "channel": channel,
            "status": status, "modified": modified}


class AskTest(unittest.TestCase):
    def ask(self, site, customer, purpose="Offers and news", channel="SMS"):
        ask._read = site
        return ask.may_we_contact(SITE, AUTH, customer, purpose, channel)

    def setUp(self):
        self._read = ask._read

    def tearDown(self):
        ask._read = self._read

    def test_given_withdrawn_and_no_record(self):
        site = Site([consent("C1", "Given"), consent("C2", "Withdrawn"), consent("C3", "Given", channel="Email")])
        self.assertEqual(self.ask(site, "C1"), (True, "given"))
        self.assertEqual(self.ask(site, "C2"), (False, "withdrawn"))
        self.assertEqual(self.ask(site, "C3"), (False, "no record"))       # given by e-mail, not by SMS
        self.assertEqual(self.ask(site, "C9"), (False, "no record"))

    def test_a_purpose_needing_no_consent_answers_yes_without_reading_consents(self):
        site = Site([consent("C2", "Withdrawn", purpose="Service messages")])
        self.assertEqual(self.ask(site, "C2", purpose="Service messages"), (True, "needs no consent"))
        self.assertEqual([c[0] for c in site.calls], ["PP CNS Purpose"])

    def test_no_such_purpose_answers_no(self):
        self.assertEqual(self.ask(Site([consent("C1", "Given")]), "C1", purpose="Birthday wishes"), (False, "no such purpose"))

    def test_the_newest_record_decides(self):
        old, new = consent("C1", "Given", modified="2026-12-01 09:00"), consent("C1", "Withdrawn", modified="2026-12-10 09:00")
        self.assertEqual(self.ask(Site([old, new]), "C1"), (False, "withdrawn"))

    def test_the_reads_it_makes(self):
        site = Site([consent("C1", "Given")])
        self.ask(site, "C1")
        self.assertEqual(site.calls[1], ("PP CNS Consent", [["customer", "=", "C1"], ["purpose", "=", "Offers and news"],
                                                            ["channel", "=", "SMS"]], ["name", "status"], "modified desc", 0, 1))

    def test_a_failed_read_is_no_answer(self):
        ask._read = self._read
        with self.assertRaises(ask.ReadFailed):                       # a refused connection, through the real read
            ask.may_we_contact("http://127.0.0.1:9", AUTH, "C1", "Offers and news", "SMS")
        with self.assertRaises(ask.ReadFailed):                       # the consent read refused after the purpose's
            self.ask(Site([consent("C1", "Given")], fail="PP CNS Consent"), "C1")

    def test_the_audience_a_page_at_a_time(self):
        ask.PAGE, page = 2, ask.PAGE
        try:
            ask._read = Site([consent(f"C{i}", "Given") for i in range(5)] + [consent("C7", "Withdrawn")])
            self.assertEqual(ask.audience(SITE, AUTH, "Offers and news", "SMS"), (False, ["C0", "C1", "C2", "C3", "C4"]))
            ask._read = Site([])
            self.assertEqual(ask.audience(SITE, AUTH, "Service messages", "SMS"), (True, []))
        finally:
            ask.PAGE = page

    def test_the_audience_lets_each_customers_newest_consent_decide(self):
        # a merge of two customers leaves one customer two records: the newer decides, as may_we_contact does
        site = Site([consent("C1", "Given", modified="2025-01-01 09:00"), consent("C1", "Withdrawn", modified="2026-12-09 09:00"),
                     consent("C2", "Withdrawn", modified="2025-01-01 09:00"), consent("C2", "Given", modified="2026-12-09 09:00")])
        for c in site.consents:
            c["name"] += c["modified"]
        ask._read = site
        self.assertEqual(ask.audience(SITE, AUTH, "Offers and news", "SMS"), (False, ["C2"]))
        self.assertEqual(ask.may_we_contact(SITE, AUTH, "C1", "Offers and news", "SMS"), (False, "withdrawn"))

    def test_the_audience_of_a_purpose_the_site_does_not_list_raises(self):
        ask._read = Site([consent("C1", "Given")])
        with self.assertRaises(LookupError):
            ask.audience(SITE, AUTH, "Birthday wishes", "SMS")

    def test_the_command_line_exits_0_only_on_yes(self):
        import os
        import subprocess
        env = dict(os.environ, IVN_KEY="k", IVN_SECRET="s")
        p = subprocess.run([sys.executable, str(Path(ask.__file__)), "http://127.0.0.1:9", "C1", "Offers and news", "SMS"],
                           env=env, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)                          # no answer (the read failed): never 0
        src = Path(ask.__file__).read_text()
        self.assertIn("sys.exit(0 if ok else 1)", src)

    def test_answer_reads_the_tick_as_the_site_returns_it(self):
        self.assertEqual(ask.answer({"needs_no_consent": "1"}, []), (True, "needs no consent"))
        self.assertEqual(ask.answer({"needs_no_consent": 0}, [{"status": "Given"}]), (True, "given"))


if __name__ == "__main__":
    unittest.main()

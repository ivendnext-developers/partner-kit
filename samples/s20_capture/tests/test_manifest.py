"""S20's manifest passes the kit's checker: three capture services, one per event, on from the install."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "manifest"))
import validate  # noqa: E402

MANIFEST = json.loads((HERE.parent / "manifest.json").read_text())


class ManifestTest(unittest.TestCase):
    def test_the_manifest_passes_the_kits_checker_with_no_warning(self):
        self.assertEqual(validate.validate(MANIFEST), [])
        self.assertEqual(validate.warnings(MANIFEST), [])

    def test_one_service_per_event_none_switched_on(self):
        subs = MANIFEST["extension_subscriptions"]
        self.assertEqual(sorted(s["settings"]["event"] for s in subs), ["customer_add", "qty_change", "scan"])
        self.assertFalse(any(k in s for s in subs for k in ("enabled", "consent_given", "scope", "secret")))
        by = {s["settings"]["event"]: s for s in subs}
        self.assertLessEqual(by["scan"]["timeout_seconds"], 3)
        self.assertLessEqual(by["qty_change"]["timeout_seconds"], 3)
        self.assertLessEqual(set(by["qty_change"]["settings"]["item_groups"]), set(by["scan"]["settings"]["item_groups"]))

    def test_the_customer_service_alone_is_sent_the_phone_and_none_the_cashier(self):   # from 27.1.0 each is sent only when asked for
        subs = MANIFEST["extension_subscriptions"]
        self.assertEqual([s["key"] for s in subs if s.get("send_customer_contact") == 1], ["on_customer"])
        self.assertFalse([s["key"] for s in subs if "send_cashier" in s])


if __name__ == "__main__":
    unittest.main()

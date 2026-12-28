"""S97's test call (``X-iVendNext-Test: 1``, tools/app_template/service/testcall.py), with the tests every point that reads the site shares."""

import json
import os
import sys
import unittest
import warnings

import standin  # noqa: I001
import app
from standin import PAGE, SECRETS

sys.path.append(os.path.join(standin.KIT, "tools", "contracts"))
from reading_point import ReadingPoint  # noqa: E402


class TestCall(ReadingPoint, unittest.TestCase):
    ROUTES = {path: (point, SECRETS[point]) for path, point in app.ROUTES.items()}
    READS = {path: {"PP STC Campaign", "PP STC Card", "Coupon", "POS Profile"} | (set() if point == app.LOOK else {"POS Invoice", "Warehouse", "Customer Group", "Item Group"})
             for path, point in app.ROUTES.items()}

    def make(self, url):
        warnings.simplefilter("ignore", ResourceWarning)        # a Site's connections close with it, when its call is answered
        return app.Service({"IVN_SHOP_URL": url, "IVN_SHOP_KEY": "k:s", "STC_PAGE_URL": PAGE, **{f"IVN_{'KEY' if k == 'card' else k.upper()}_SECRET": v for k, v in SECRETS.items()}})

    def call(self, *a, **k):
        code, body, _headers = super().call(*a, **k)
        return code, json.loads(body)


if __name__ == "__main__":
    unittest.main()

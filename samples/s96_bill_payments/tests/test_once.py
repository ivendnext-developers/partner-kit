"""One bill paid once, whatever is cut short (``scenarios.py``), on the stand-in site.

    python3 -m unittest discover -s samples/s96_bill_payments/tests -p 'test_*.py'
"""

import contextlib
import io
import unittest

import scenarios


class OnceTest(unittest.TestCase):
    pass


def _case(scenario):
    def test(self):
        with contextlib.redirect_stdout(io.StringIO()):
            wrong = scenario(scenarios.stand_in())
        self.assertEqual(wrong, [])
    test.__doc__ = scenario.__doc__
    return test


for _s in scenarios.ALL:
    setattr(OnceTest, f"test_{_s.__name__}", _case(_s))

if __name__ == "__main__":
    unittest.main()

"""One code for one line, none lost and none given twice, whatever is cut short (``scenarios.py``), on the stand-in site.

    python3 -m unittest discover -s samples/s90_digital_codes/tests -p 'test_*.py'
"""

import contextlib
import io
import unittest

import scenarios


class OneCodeTest(unittest.TestCase):
    pass


def _case(scenario):
    def test(self):
        with contextlib.redirect_stdout(io.StringIO()):
            wrong = scenario(scenarios.stand_in())
        self.assertEqual(wrong, [])
    test.__doc__ = scenario.__doc__
    return test


for _s in scenarios.ALL:
    setattr(OneCodeTest, f"test_{_s.__name__}", _case(_s))

if __name__ == "__main__":
    unittest.main()

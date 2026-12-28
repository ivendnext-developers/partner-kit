"""Did a list read bring every field that was asked for (``service/asked.py``), with a site's own answers (release 26.12.0).

    python3 -m unittest discover -s tools/app_template/tests -p 'test_asked.py' -v
"""
import pathlib
import sys
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "service")]
import asked  # noqa: E402

FIELDS = ["name", "item_name", "stock_uom", "acme_age", "variant_of.acme_age as template_age", "uoms.uom as unit"]


class Asked(unittest.TestCase):
    def test_an_empty_field_is_there(self):
        rows = [{"name": "A", "item_name": "A", "stock_uom": "Nos", "acme_age": None, "template_age": None, "unit": None}]
        self.assertEqual(asked.left_out(rows, FIELDS), [])
        self.assertEqual(asked.left_out([], FIELDS), [])

    def test_a_right_taken_away_brings_the_names_and_no_more(self):
        self.assertEqual(asked.left_out([{"name": "A", "item_name": "A"}], FIELDS), ["stock_uom", "acme_age", "template_age", "unit"])

    def test_a_tables_rows_come_back_with_their_own_name_alone(self):
        self.assertEqual(asked.left_out([{"name": "x1"}], ["parent", "uom"]), ["parent", "uom"])

    def test_one_row_without_it_is_enough(self):
        self.assertEqual(asked.left_out([{"name": "A", "n": 1}, {"name": "B"}], ["name", "n"]), ["n"])

    def test_names_as_a_site_answers_them(self):
        self.assertEqual([asked.name_of(f) for f in ("name", "uoms.uom", "`tabX`.till", "sum(`tabX`.qty) as n", "max(day) as last")], ["name", "uom", "till", "n", "last"])
        self.assertEqual(asked.left_out([{"name": "A"}], ["*"]), [])


if __name__ == "__main__":
    unittest.main()

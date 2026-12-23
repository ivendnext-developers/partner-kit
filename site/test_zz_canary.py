import unittest


class Canary(unittest.TestCase):
    def test_planted_01(self):
        self.fail('planted fault 01')

    def test_planted_02(self):
        self.fail('planted fault 02')

    def test_planted_03(self):
        self.fail('planted fault 03')

    def test_planted_04(self):
        self.fail('planted fault 04')


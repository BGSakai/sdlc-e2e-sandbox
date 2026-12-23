import unittest

from src.discount_calc import apply_discount


class TestDiscountCalc(unittest.TestCase):
    def test_apply_discount_100_10(self):
        self.assertAlmostEqual(apply_discount(100.0, 10.0), 90.0)

    def test_apply_discount_200_25(self):
        self.assertAlmostEqual(apply_discount(200.0, 25.0), 150.0)


if __name__ == "__main__":
    unittest.main()

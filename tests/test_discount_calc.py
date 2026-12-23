import unittest

from src.discount_calc import apply_discount


class TestDiscountCalc(unittest.TestCase):
    def test_apply_discount_100_10(self):
        self.assertAlmostEqual(apply_discount(100.0, 10.0), 90.0)

    def test_apply_discount_200_25(self):
        self.assertAlmostEqual(apply_discount(200.0, 25.0), 150.0)

    def test_apply_discount_rounds_to_two_decimals(self):
        self.assertEqual(apply_discount(19.99, 12.5), 17.49)

    def test_apply_discount_zero_percent(self):
        self.assertEqual(apply_discount(50.0, 0.0), 50.0)

    def test_apply_discount_full_percent(self):
        self.assertEqual(apply_discount(50.0, 100.0), 0.0)

    def test_negative_price_raises_value_error(self):
        with self.assertRaises(ValueError):
            apply_discount(-1.0, 10.0)

    def test_percent_above_hundred_raises_value_error(self):
        with self.assertRaises(ValueError):
            apply_discount(100.0, 100.1)

    def test_negative_percent_raises_value_error(self):
        with self.assertRaises(ValueError):
            apply_discount(100.0, -5.0)


if __name__ == "__main__":
    unittest.main()

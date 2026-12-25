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

    def test_apply_discount_rounds_half_up_for_0_35_at_50_percent(self):
        # 0.35 * (1 - 0.50) = 0.175 -> yarım-yukarı yuvarlama ile 0.18
        self.assertEqual(apply_discount(0.35, 50.0), 0.18)

    def test_apply_discount_rounds_half_up_for_other_amounts(self):
        # 0.15 * 0.50 = 0.075 -> 0.08; 0.45 * 0.50 = 0.225 -> 0.23
        self.assertEqual(apply_discount(0.15, 50.0), 0.08)
        self.assertEqual(apply_discount(0.45, 50.0), 0.23)
        self.assertEqual(apply_discount(1.05, 50.0), 0.53)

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

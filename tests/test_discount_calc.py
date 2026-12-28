import unittest
from decimal import Decimal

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

    # --- WI-0045: yuvarlama bir kuruş eksik çıkmamalı --------------------
    def test_apply_discount_half_kurus_rounds_up(self):
        # 0,35 TL * %50 = 0,175 TL -> ticari yuvarlama ile 0,18 TL
        self.assertEqual(apply_discount(0.35, 50.0), 0.18)

    def test_apply_discount_half_kurus_cases_table(self):
        cases = [
            (0.35, 50.0, 0.18),
            (0.45, 50.0, 0.23),
            (0.55, 50.0, 0.28),
            (0.65, 50.0, 0.33),
            (0.75, 50.0, 0.38),
            (0.85, 50.0, 0.43),
            (0.95, 50.0, 0.48),
            (1.05, 50.0, 0.53),
            (0.15, 50.0, 0.08),
            (0.05, 50.0, 0.03),
            (0.25, 10.0, 0.23),
            (0.25, 30.0, 0.18),
            (9.99, 50.0, 5.0),
            (12.5, 50.0, 6.25),
            (3.5, 5.0, 3.33),
        ]
        for price, percent, expected in cases:
            with self.subTest(price=price, percent=percent):
                self.assertEqual(apply_discount(price, percent), expected)

    def test_apply_discount_does_not_lose_kurus_on_float_representation(self):
        # 0.07 * 50 = 0.035 (float'ta 0.034999999999999996) -> 0.04 beklenir
        self.assertEqual(apply_discount(0.07, 50.0), 0.04)
        # 1.15 * 50 = 0.575 (float'ta 0.5749999999999999) -> 0.58 beklenir
        self.assertEqual(apply_discount(1.15, 50.0), 0.58)

    def test_apply_discount_accepts_decimal_and_int_inputs(self):
        self.assertEqual(apply_discount(Decimal("0.35"), Decimal("50")), 0.18)
        self.assertEqual(apply_discount(35, 50), 17.5)
        self.assertEqual(apply_discount("0.35", "50"), 0.18)

    def test_non_numeric_price_raises_value_error(self):
        with self.assertRaises(ValueError):
            apply_discount("abc", 10.0)

    def test_bool_price_raises_value_error(self):
        with self.assertRaises(ValueError):
            apply_discount(True, 10.0)

    def test_non_finite_price_raises_value_error(self):
        with self.assertRaises(ValueError):
            apply_discount(float("nan"), 10.0)
        with self.assertRaises(ValueError):
            apply_discount(float("inf"), 10.0)


if __name__ == "__main__":
    unittest.main()

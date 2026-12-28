"""F01 / WI-0041 kargo ücreti hesaplama modülü birim testleri."""

from __future__ import annotations

import unittest
from decimal import Decimal

from src.shipping_fee import (
    BASE_FEE,
    BASE_WEIGHT_KG,
    EXTRA_KG_FEE,
    FREE_SHIPPING_THRESHOLD,
    billable_extra_kg,
    calculate_shipping_fee,
    is_free_shipping,
)

FREE = Decimal("0.00")


class ShippingFeeAcTests(unittest.TestCase):
    """Kabul kriteri AC-01 (6,4 kg) senaryoları."""

    def test_ac01_6_4_kg_and_499_99_cart_costs_65_90(self):
        fee = calculate_shipping_fee(6.4, 499.99)
        self.assertEqual(fee, Decimal("65.90"))
        self.assertIsInstance(fee, Decimal)

    def test_ac01_6_4_kg_and_500_cart_is_free(self):
        fee = calculate_shipping_fee(6.4, 500)
        self.assertEqual(fee, Decimal("0.00"))
        self.assertEqual(fee, FREE)
        self.assertIsInstance(fee, Decimal)


class ShippingFeeBaseBandTests(unittest.TestCase):
    """0-5 kg (5 kg dahil) arası taban ücret 49,90 TL."""

    def test_zero_weight_pays_base_fee(self):
        self.assertEqual(calculate_shipping_fee(0, 100), Decimal("49.90"))

    def test_light_order_pays_base_fee(self):
        self.assertEqual(calculate_shipping_fee(2.5, 120.50), Decimal("49.90"))

    def test_fractional_weight_below_five_kg_pays_base_fee(self):
        self.assertEqual(calculate_shipping_fee(4.9, 10), Decimal("49.90"))

    def test_exactly_five_kg_pays_base_fee_only(self):
        self.assertEqual(calculate_shipping_fee(5, 10), Decimal("49.90"))
        self.assertEqual(calculate_shipping_fee(5.0, 10), Decimal("49.90"))

    def test_base_fee_constant_matches_rule(self):
        self.assertEqual(BASE_FEE, Decimal("49.90"))
        self.assertEqual(BASE_WEIGHT_KG, Decimal("5"))
        self.assertEqual(EXTRA_KG_FEE, Decimal("8.00"))


class ShippingFeeExtraKgTests(unittest.TestCase):
    """5 kg üstü her kilo için 8,00 TL ek ücret (yukarı tam kiloya yuvarlanır)."""

    def test_6_kg_is_base_plus_one_extra_kg(self):
        self.assertEqual(calculate_shipping_fee(6, 100), Decimal("57.90"))

    def test_just_over_5_kg_starts_a_new_kg(self):
        self.assertEqual(calculate_shipping_fee(5.01, 100), Decimal("57.90"))

    def test_5_9_kg_rounds_up_to_six_kg(self):
        self.assertEqual(calculate_shipping_fee(5.9, 100), Decimal("57.90"))

    def test_7_kg_is_base_plus_two_extra_kg(self):
        self.assertEqual(calculate_shipping_fee(7, 100), Decimal("65.90"))

    def test_10_kg_is_base_plus_five_extra_kg(self):
        self.assertEqual(calculate_shipping_fee(10, 100), Decimal("89.90"))

    def test_float_input_has_no_binary_rounding_artifact(self):
        # float(6.4) ikili gösterimde 6.400000000000000355... olur; yukarı
        # yuvarlama 2 ek kiloda kalmalıdır.
        self.assertEqual(calculate_shipping_fee(6.4, 100), Decimal("65.90"))

    def test_string_input_is_accepted(self):
        self.assertEqual(calculate_shipping_fee("6.4", "499.99"), Decimal("65.90"))

    def test_decimal_input_is_accepted(self):
        self.assertEqual(
            calculate_shipping_fee(Decimal("6.4"), Decimal("499.99")),
            Decimal("65.90"),
        )

    def test_billable_extra_kg_boundaries(self):
        self.assertEqual(billable_extra_kg(0), 0)
        self.assertEqual(billable_extra_kg(5), 0)
        self.assertEqual(billable_extra_kg(5.001), 1)
        self.assertEqual(billable_extra_kg(6.4), 2)
        self.assertEqual(billable_extra_kg(7), 2)
        self.assertEqual(billable_extra_kg(7.01), 3)


class ShippingFeeFreeShippingTests(unittest.TestCase):
    """500,00 TL ve üzeri sepette kargo 0,00 TL (Karar A)."""

    def test_threshold_constant_matches_rule(self):
        self.assertEqual(FREE_SHIPPING_THRESHOLD, Decimal("500.00"))

    def test_cart_at_threshold_is_free(self):
        for weight in (0, 1, 5, 6.4, 25.7):
            with self.subTest(weight=weight):
                self.assertEqual(calculate_shipping_fee(weight, 500), FREE)

    def test_cart_above_threshold_is_free(self):
        self.assertEqual(calculate_shipping_fee(30, 1234.56), FREE)
        self.assertEqual(calculate_shipping_fee(3, "500.00"), FREE)

    def test_cart_just_below_threshold_is_charged(self):
        self.assertEqual(calculate_shipping_fee(6.4, 499.99), Decimal("65.90"))
        self.assertEqual(calculate_shipping_fee(1, 499.99), Decimal("49.90"))

    def test_is_free_shipping_helper(self):
        self.assertTrue(is_free_shipping(500))
        self.assertTrue(is_free_shipping(500.0))
        self.assertTrue(is_free_shipping(Decimal("999.99")))
        self.assertFalse(is_free_shipping(499.99))
        self.assertFalse(is_free_shipping(0))


class ShippingFeeMinimumChargeTests(unittest.TestCase):
    """İstisnasız her ücretli siparişten en az 49,90 TL kargo alınır."""

    def test_minimum_fee_never_below_base_for_paid_orders(self):
        weights = [0, 0.1, 1, 2.5, 4.99, 5, 5.1, 6.4, 7, 12.3, 40]
        carts = [0, 0.01, 1, 49.90, 100, 250.75, 499.99]
        for cart_total in carts:
            for weight in weights:
                with self.subTest(weight=weight, cart_total=cart_total):
                    fee = calculate_shipping_fee(weight, cart_total)
                    self.assertGreaterEqual(fee, BASE_FEE)
                    self.assertEqual(fee, fee.quantize(Decimal("0.01")))

    def test_free_shipping_is_zero_not_base_fee(self):
        self.assertLess(calculate_shipping_fee(6.4, 500), BASE_FEE)
        self.assertEqual(calculate_shipping_fee(6.4, 500), FREE)


class ShippingFeeValidationTests(unittest.TestCase):
    """Geçersiz girdiler ValueError ile reddedilir."""

    def test_negative_weight_raises(self):
        with self.assertRaises(ValueError):
            calculate_shipping_fee(-0.1, 100)

    def test_negative_cart_total_raises(self):
        with self.assertRaises(ValueError):
            calculate_shipping_fee(3, -1)

    def test_negative_inputs_raise_even_when_free_shipping_would_apply(self):
        with self.assertRaises(ValueError):
            calculate_shipping_fee(-1, 500)
        with self.assertRaises(ValueError):
            calculate_shipping_fee(6.4, -500)

    def test_non_numeric_inputs_raise(self):
        for bad in ("abc", "", "  ", None, [1], {"kg": 1}, True, False):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    calculate_shipping_fee(bad, 100)
                with self.assertRaises(ValueError):
                    calculate_shipping_fee(3, bad)

    def test_non_finite_inputs_raise(self):
        for bad in (float("nan"), float("inf"), float("-inf"), "NaN", "Infinity"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    calculate_shipping_fee(bad, 100)
                with self.assertRaises(ValueError):
                    calculate_shipping_fee(3, bad)

    def test_billable_extra_kg_validates_weight(self):
        with self.assertRaises(ValueError):
            billable_extra_kg(-1)
        with self.assertRaises(ValueError):
            billable_extra_kg("ağır")

    def test_is_free_shipping_validates_cart_total(self):
        with self.assertRaises(ValueError):
            is_free_shipping(-1)
        with self.assertRaises(ValueError):
            is_free_shipping("elli")


if __name__ == "__main__":
    unittest.main()

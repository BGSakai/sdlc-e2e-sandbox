"""Veri modeli doğrulama testleri (Product, StockMovement)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # `unittest discover -s tests` ile de çalışabilsin
    sys.path.insert(0, str(ROOT))

from src import (  # noqa: E402
    MOVEMENT_IN,
    MOVEMENT_OUT,
    Product,
    StockMovement,
    ValidationError,
)


def make_product(
    sku: str = "OLT-001",
    name: str = "Spin Olta 2.40m",
    category: str = "olta",
    quantity: int = 10,
    min_threshold: int = 3,
    unit_price: float = 750.0,
) -> Product:
    """Testler için varsayılan değerlere sahip ürün üretir."""
    return Product(
        sku=sku,
        name=name,
        category=category,
        quantity=quantity,
        min_threshold=min_threshold,
        unit_price=unit_price,
    )


class ProductModelTests(unittest.TestCase):
    """Product veri modeli doğrulamaları."""

    def test_product_fields_are_stored(self):
        product = make_product()

        self.assertEqual(product.sku, "OLT-001")
        self.assertEqual(product.name, "Spin Olta 2.40m")
        self.assertEqual(product.category, "olta")
        self.assertEqual(product.quantity, 10)
        self.assertEqual(product.min_threshold, 3)
        self.assertEqual(product.unit_price, 750.0)

    def test_sku_and_name_are_normalized(self):
        product = make_product(sku="  olt-001 ", name="  Maket Yem  ")

        self.assertEqual(product.sku, "OLT-001")
        self.assertEqual(product.name, "Maket Yem")

    def test_category_is_normalized_to_snake_case(self):
        self.assertEqual(make_product(category="Canlı Yem").category, "canli_yem")
        self.assertEqual(make_product(category="KURU YEM").category, "kuru_yem")
        self.assertEqual(make_product(category="Misina").category, "misina")

    def test_default_quantity_threshold_and_price(self):
        product = Product(sku="MIS-001", name="Misina 0.30mm", category="misina")

        self.assertEqual(product.quantity, 0)
        self.assertEqual(product.min_threshold, 0)
        self.assertEqual(product.unit_price, 0.0)

    def test_is_critical_when_quantity_below_threshold(self):
        self.assertTrue(make_product(quantity=2, min_threshold=3).is_critical)

    def test_is_critical_when_quantity_equals_threshold(self):
        self.assertTrue(make_product(quantity=3, min_threshold=3).is_critical)

    def test_is_not_critical_when_quantity_above_threshold(self):
        self.assertFalse(make_product(quantity=4, min_threshold=3).is_critical)

    def test_zero_quantity_with_zero_threshold_is_critical(self):
        self.assertTrue(make_product(quantity=0, min_threshold=0).is_critical)

    def test_empty_sku_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(sku="   ")

    def test_non_string_sku_is_rejected(self):
        with self.assertRaises(ValidationError):
            Product(sku=123, name="X", category="olta")

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(name="")

    def test_empty_category_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(category="  ")

    def test_negative_quantity_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(quantity=-1)

    def test_negative_threshold_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(min_threshold=-5)

    def test_negative_price_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(unit_price=-0.01)

    def test_boolean_quantity_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(quantity=True)

    def test_non_integer_quantity_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(quantity=2.5)

    def test_non_numeric_price_is_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(unit_price="pahali")

    def test_to_dict_and_from_dict_round_trip(self):
        product = make_product()

        restored = Product.from_dict(product.to_dict())

        self.assertEqual(restored, product)

    def test_from_dict_uses_defaults_for_missing_optional_fields(self):
        product = Product.from_dict(
            {"sku": "YEM-001", "name": "Canlı Solucan", "category": "Canlı Yem"}
        )

        self.assertEqual(product.sku, "YEM-001")
        self.assertEqual(product.category, "canli_yem")
        self.assertEqual(product.quantity, 0)
        self.assertEqual(product.min_threshold, 0)

    def test_from_dict_rejects_non_mapping(self):
        with self.assertRaises(ValidationError):
            Product.from_dict(["sku", "name"])


class StockMovementModelTests(unittest.TestCase):
    """StockMovement veri modeli doğrulamaları."""

    def test_movement_fields_are_stored(self):
        moment = datetime(2024, 5, 1, 9, 30, tzinfo=timezone.utc)
        movement = StockMovement(
            movement_id="MOV-000001",
            sku="olt-001",
            movement_type="in",
            quantity=5,
            timestamp=moment,
            note=" Tedarikçi teslimatı ",
        )

        self.assertEqual(movement.movement_id, "MOV-000001")
        self.assertEqual(movement.sku, "OLT-001")
        self.assertEqual(movement.movement_type, MOVEMENT_IN)
        self.assertEqual(movement.quantity, 5)
        self.assertEqual(movement.timestamp, moment)
        self.assertEqual(movement.note, "Tedarikçi teslimatı")

    def test_default_timestamp_is_timezone_aware(self):
        movement = StockMovement(
            movement_id="MOV-000001",
            sku="OLT-001",
            movement_type=MOVEMENT_OUT,
            quantity=1,
        )

        self.assertIsNotNone(movement.timestamp.tzinfo)

    def test_naive_timestamp_is_treated_as_utc(self):
        movement = StockMovement(
            movement_id="MOV-000001",
            sku="OLT-001",
            movement_type=MOVEMENT_IN,
            quantity=1,
            timestamp=datetime(2024, 5, 1, 9, 30),
        )

        self.assertEqual(movement.timestamp.tzinfo, timezone.utc)

    def test_signed_quantity(self):
        base = {"movement_id": "MOV-000001", "sku": "OLT-001", "quantity": 4}

        self.assertEqual(
            StockMovement(movement_type=MOVEMENT_IN, **base).signed_quantity, 4
        )
        self.assertEqual(
            StockMovement(movement_type=MOVEMENT_OUT, **base).signed_quantity, -4
        )

    def test_invalid_movement_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            StockMovement(
                movement_id="MOV-000001",
                sku="OLT-001",
                movement_type="TRANSFER",
                quantity=1,
            )

    def test_zero_or_negative_movement_quantity_is_rejected(self):
        for quantity in (0, -3):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValidationError):
                    StockMovement(
                        movement_id="MOV-000001",
                        sku="OLT-001",
                        movement_type=MOVEMENT_IN,
                        quantity=quantity,
                    )

    def test_empty_movement_id_is_rejected(self):
        with self.assertRaises(ValidationError):
            StockMovement(
                movement_id=" ",
                sku="OLT-001",
                movement_type=MOVEMENT_IN,
                quantity=1,
            )

    def test_invalid_timestamp_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            StockMovement(
                movement_id="MOV-000001",
                sku="OLT-001",
                movement_type=MOVEMENT_IN,
                quantity=1,
                timestamp="2024-05-01",
            )

    def test_to_dict_and_from_dict_round_trip(self):
        movement = StockMovement(
            movement_id="MOV-000001",
            sku="OLT-001",
            movement_type=MOVEMENT_OUT,
            quantity=2,
            timestamp=datetime(2024, 5, 1, 9, 30, tzinfo=timezone.utc),
            note="Satış",
        )

        restored = StockMovement.from_dict(movement.to_dict())

        self.assertEqual(restored, movement)

    def test_from_dict_rejects_non_mapping(self):
        with self.assertRaises(ValidationError):
            StockMovement.from_dict("MOV-000001")

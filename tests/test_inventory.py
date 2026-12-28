"""Stok servisi birim testleri: CRUD, hareketler, kritik eşik ve arama."""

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
    TOP_VALUE_LIMIT,
    DuplicateProductError,
    InsufficientStockError,
    Inventory,
    InventoryError,
    Product,
    ProductNotFoundError,
    ValidationError,
)
from src import inventory as src_inventory  # noqa: E402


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


class InventoryProductCrudTests(unittest.TestCase):
    """Ürün ekleme, getirme, güncelleme ve silme senaryoları."""

    def setUp(self) -> None:
        self.inventory = Inventory()

    def test_add_product_stores_product(self):
        product = make_product()

        returned = self.inventory.add_product(product)

        self.assertIs(returned, product)
        self.assertEqual(self.inventory.get_product("OLT-001"), product)
        self.assertEqual(self.inventory.list_products(), [product])

    def test_add_product_rejects_duplicate_sku(self):
        self.inventory.add_product(make_product())

        with self.assertRaises(DuplicateProductError) as ctx:
            self.inventory.add_product(make_product(name="Baska Olta"))

        self.assertEqual(ctx.exception.sku, "OLT-001")

    def test_add_product_rejects_non_product(self):
        with self.assertRaises(ValidationError):
            self.inventory.add_product("OLT-001")

    def test_get_product_is_case_insensitive_on_sku(self):
        self.inventory.add_product(make_product())

        self.assertEqual(self.inventory.get_product(" olt-001 ").sku, "OLT-001")

    def test_get_product_raises_when_missing(self):
        with self.assertRaises(ProductNotFoundError) as ctx:
            self.inventory.get_product("YOK-999")

        self.assertEqual(ctx.exception.sku, "YOK-999")

    def test_get_product_with_blank_sku_raises_validation_error(self):
        with self.assertRaises(ValidationError):
            self.inventory.get_product("  ")

    def test_has_product(self):
        self.inventory.add_product(make_product())

        self.assertTrue(self.inventory.has_product("olt-001"))
        self.assertFalse(self.inventory.has_product("YOK-999"))
        self.assertFalse(self.inventory.has_product(None))

    def test_list_products_is_sorted_by_sku(self):
        self.inventory.add_product(make_product(sku="YEM-002", category="kuru_yem"))
        self.inventory.add_product(make_product(sku="OLT-001"))
        self.inventory.add_product(make_product(sku="MIS-001", category="misina"))

        self.assertEqual(
            [product.sku for product in self.inventory.list_products()],
            ["MIS-001", "OLT-001", "YEM-002"],
        )

    def test_update_product_changes_allowed_fields(self):
        self.inventory.add_product(make_product())

        updated = self.inventory.update_product(
            "olt-001",
            name="Spin Olta 2.70m",
            category="Kamp",
            min_threshold=5,
            unit_price=899.9,
        )

        self.assertEqual(updated.name, "Spin Olta 2.70m")
        self.assertEqual(updated.category, "kamp")
        self.assertEqual(updated.min_threshold, 5)
        self.assertEqual(updated.unit_price, 899.9)
        self.assertEqual(updated.quantity, 10)
        self.assertEqual(self.inventory.get_product("OLT-001"), updated)

    def test_update_product_keeps_unspecified_fields(self):
        original = self.inventory.add_product(make_product())

        updated = self.inventory.update_product("OLT-001", unit_price=1000.0)

        self.assertEqual(updated.name, original.name)
        self.assertEqual(updated.category, original.category)
        self.assertEqual(updated.min_threshold, original.min_threshold)
        self.assertEqual(updated.quantity, original.quantity)
        self.assertEqual(updated.unit_price, 1000.0)

    def test_update_product_is_atomic_on_validation_error(self):
        self.inventory.add_product(make_product(name="Orijinal Isim"))

        with self.assertRaises(ValidationError):
            self.inventory.update_product("OLT-001", name="", unit_price=-5)

        current = self.inventory.get_product("OLT-001")
        self.assertEqual(current.name, "Orijinal Isim")
        self.assertEqual(current.unit_price, 750.0)

    def test_update_product_rejects_quantity_change(self):
        self.inventory.add_product(make_product())

        with self.assertRaises(ValidationError):
            self.inventory.update_product("OLT-001", quantity=50)

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 10)

    def test_update_product_raises_when_missing(self):
        with self.assertRaises(ProductNotFoundError):
            self.inventory.update_product("YOK-999", name="Yeni")

    def test_remove_product(self):
        product = self.inventory.add_product(make_product())

        removed = self.inventory.remove_product("olt-001")

        self.assertEqual(removed, product)
        self.assertFalse(self.inventory.has_product("OLT-001"))
        self.assertEqual(self.inventory.list_products(), [])

    def test_remove_product_raises_when_missing(self):
        with self.assertRaises(ProductNotFoundError):
            self.inventory.remove_product("YOK-999")

    def test_inventory_can_be_initialized_with_products(self):
        inventory = Inventory(
            [make_product(), make_product(sku="MIS-001", category="misina")]
        )

        self.assertEqual(len(inventory.list_products()), 2)

    def test_inventory_initialization_rejects_duplicates(self):
        with self.assertRaises(DuplicateProductError):
            Inventory([make_product(), make_product()])


class InventoryStockMovementTests(unittest.TestCase):
    """Stok giriş/çıkış hareketleri ve negatif stok engeli."""

    def setUp(self) -> None:
        self.inventory = Inventory()
        self.inventory.add_product(make_product(quantity=10, min_threshold=3))

    def test_stock_in_increases_quantity_and_records_movement(self):
        movement = self.inventory.stock_in("OLT-001", 5, note="Tedarikçi teslimatı")

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 15)
        self.assertEqual(movement.movement_type, MOVEMENT_IN)
        self.assertEqual(movement.quantity, 5)
        self.assertEqual(movement.sku, "OLT-001")
        self.assertEqual(movement.note, "Tedarikçi teslimatı")
        self.assertEqual(movement.movement_id, "MOV-000001")

    def test_stock_out_decreases_quantity_and_records_movement(self):
        movement = self.inventory.stock_out("olt-001", 4, note="Satış")

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 6)
        self.assertEqual(movement.movement_type, MOVEMENT_OUT)
        self.assertEqual(movement.quantity, 4)
        self.assertEqual(movement.signed_quantity, -4)

    def test_stock_out_can_empty_stock(self):
        self.inventory.stock_out("OLT-001", 10)

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 0)

    def test_stock_out_blocks_negative_stock(self):
        with self.assertRaises(InsufficientStockError) as ctx:
            self.inventory.stock_out("OLT-001", 11)

        self.assertEqual(ctx.exception.sku, "OLT-001")
        self.assertEqual(ctx.exception.requested, 11)
        self.assertEqual(ctx.exception.available, 10)
        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 10)
        self.assertEqual(self.inventory.movements(), [])

    def test_stock_out_blocks_negative_stock_after_previous_movements(self):
        self.inventory.stock_out("OLT-001", 8)

        with self.assertRaises(InsufficientStockError):
            self.inventory.stock_out("OLT-001", 3)

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 2)
        self.assertEqual(len(self.inventory.movements()), 1)

    def test_stock_movements_reject_non_positive_quantities(self):
        for quantity in (0, -1):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValidationError):
                    self.inventory.stock_in("OLT-001", quantity)
                with self.assertRaises(ValidationError):
                    self.inventory.stock_out("OLT-001", quantity)

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 10)
        self.assertEqual(self.inventory.movements(), [])

    def test_stock_movements_reject_non_integer_quantities(self):
        for quantity in (1.5, "3", None, True):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValidationError):
                    self.inventory.stock_in("OLT-001", quantity)
                with self.assertRaises(ValidationError):
                    self.inventory.stock_out("OLT-001", quantity)

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 10)

    def test_stock_movements_raise_when_product_missing(self):
        with self.assertRaises(ProductNotFoundError):
            self.inventory.stock_in("YOK-999", 1)
        with self.assertRaises(ProductNotFoundError):
            self.inventory.stock_out("YOK-999", 1)

    def test_movements_are_numbered_sequentially(self):
        first = self.inventory.stock_in("OLT-001", 1)
        second = self.inventory.stock_out("OLT-001", 1)
        third = self.inventory.stock_in("OLT-001", 2)

        self.assertEqual(
            [first.movement_id, second.movement_id, third.movement_id],
            ["MOV-000001", "MOV-000002", "MOV-000003"],
        )

    def test_movements_keep_insertion_order_and_fields(self):
        moment = datetime(2024, 5, 1, 12, 0, tzinfo=timezone.utc)
        self.inventory.stock_in("OLT-001", 5, note="Alım", timestamp=moment)
        self.inventory.stock_out("OLT-001", 2, note="Satış", timestamp=moment)

        movements = self.inventory.movements()

        self.assertEqual(len(movements), 2)
        self.assertEqual([m.movement_type for m in movements], [MOVEMENT_IN, MOVEMENT_OUT])
        self.assertEqual(movements[0].note, "Alım")
        self.assertEqual(movements[0].timestamp, moment)

    def test_movements_can_be_filtered_by_sku(self):
        self.inventory.add_product(
            make_product(sku="MIS-001", name="Misina", category="misina", quantity=5)
        )
        self.inventory.stock_in("OLT-001", 1)
        self.inventory.stock_in("MIS-001", 2)
        self.inventory.stock_out("OLT-001", 1)

        olt_movements = self.inventory.movements("olt-001")
        mis_movements = self.inventory.movements("MIS-001")

        self.assertEqual(len(olt_movements), 2)
        self.assertTrue(all(m.sku == "OLT-001" for m in olt_movements))
        self.assertEqual(len(mis_movements), 1)
        self.assertEqual(mis_movements[0].sku, "MIS-001")

    def test_in_and_out_balance_returns_initial_quantity(self):
        self.inventory.stock_in("OLT-001", 25)
        self.inventory.stock_out("OLT-001", 25)

        self.assertEqual(self.inventory.get_product("OLT-001").quantity, 10)
        net = sum(m.signed_quantity for m in self.inventory.movements("OLT-001"))
        self.assertEqual(net, 0)

    def test_stock_out_updates_critical_status(self):
        self.assertFalse(self.inventory.get_product("OLT-001").is_critical)

        self.inventory.stock_out("OLT-001", 7)

        self.assertTrue(self.inventory.get_product("OLT-001").is_critical)
        self.assertEqual(self.inventory.critical_stock_sku_list(), ["OLT-001"])

    def test_stock_in_recovers_from_critical_status(self):
        self.inventory.stock_out("OLT-001", 8)
        self.assertTrue(self.inventory.get_product("OLT-001").is_critical)

        self.inventory.stock_in("OLT-001", 10)

        self.assertFalse(self.inventory.get_product("OLT-001").is_critical)
        self.assertEqual(self.inventory.critical_stock_sku_list(), [])


class InventoryCriticalStockTests(unittest.TestCase):
    """Kritik stok eşiği uyarı listesi senaryoları."""

    def setUp(self) -> None:
        self.inventory = Inventory()
        self.inventory.add_product(
            make_product(
                sku="OLT-001", name="Spin Olta", category="olta", quantity=10, min_threshold=3
            )
        )
        self.inventory.add_product(
            make_product(
                sku="MIS-002",
                name="Misina 0.30mm",
                category="misina",
                quantity=3,
                min_threshold=3,
            )
        )
        self.inventory.add_product(
            make_product(
                sku="YEM-003",
                name="Canlı Solucan",
                category="canli_yem",
                quantity=0,
                min_threshold=5,
            )
        )
        self.inventory.add_product(
            make_product(
                sku="YEM-004",
                name="Kuru Yem 1kg",
                category="kuru_yem",
                quantity=20,
                min_threshold=0,
            )
        )

    def test_critical_stock_products_contains_only_low_products(self):
        critical = self.inventory.critical_stock_products()

        self.assertEqual([product.sku for product in critical], ["MIS-002", "YEM-003"])

    def test_critical_stock_sku_list(self):
        self.assertEqual(
            self.inventory.critical_stock_sku_list(), ["MIS-002", "YEM-003"]
        )

    def test_products_above_threshold_are_not_reported(self):
        self.assertNotIn(
            "OLT-001", [product.sku for product in self.inventory.critical_stock_products()]
        )
        self.assertNotIn(
            "YEM-004", [product.sku for product in self.inventory.critical_stock_products()]
        )

    def test_critical_list_reflects_threshold_update(self):
        self.inventory.update_product("OLT-001", min_threshold=10)

        self.assertIn("OLT-001", self.inventory.critical_stock_sku_list())

    def test_critical_list_is_empty_when_all_products_are_healthy(self):
        inventory = Inventory(
            [make_product(sku="OLT-010", quantity=10, min_threshold=2)]
        )

        self.assertEqual(inventory.critical_stock_products(), [])

    def test_removed_product_leaves_critical_list(self):
        self.inventory.remove_product("YEM-003")

        self.assertEqual(self.inventory.critical_stock_sku_list(), ["MIS-002"])


class InventorySearchTests(unittest.TestCase):
    """Kategori ve isim bazlı arama senaryoları."""

    def setUp(self) -> None:
        self.inventory = Inventory()
        self.inventory.add_product(
            make_product(sku="OLT-001", name="Spin Olta 2.40m", category="olta")
        )
        self.inventory.add_product(
            make_product(sku="OLT-002", name="Surf Olta 4.20m", category="olta")
        )
        self.inventory.add_product(
            make_product(sku="MIS-001", name="Misina 0.30mm", category="misina")
        )
        self.inventory.add_product(
            make_product(sku="YEM-001", name="Canlı Solucan", category="canli_yem")
        )
        self.inventory.add_product(
            make_product(sku="YEM-002", name="Kuru Yem 1kg", category="kuru_yem")
        )

    def test_search_by_category_returns_matching_products(self):
        results = self.inventory.search_by_category("olta")

        self.assertEqual([product.sku for product in results], ["OLT-001", "OLT-002"])

    def test_search_by_category_is_case_insensitive(self):
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("OLTA")],
            ["OLT-001", "OLT-002"],
        )

    def test_search_by_category_accepts_spaced_category(self):
        results = self.inventory.search_by_category("Canlı Yem")

        self.assertEqual([product.sku for product in results], ["YEM-001"])

    def test_search_by_category_returns_empty_for_unknown_category(self):
        self.assertEqual(self.inventory.search_by_category("zıpkın"), [])

    def test_search_by_category_rejects_blank_value(self):
        with self.assertRaises(ValidationError):
            self.inventory.search_by_category("   ")

    def test_search_by_name_matches_substring(self):
        results = self.inventory.search_by_name("olta")

        self.assertEqual([product.sku for product in results], ["OLT-001", "OLT-002"])

    def test_search_by_name_is_case_insensitive(self):
        results = self.inventory.search_by_name("MISINA")

        self.assertEqual([product.sku for product in results], ["MIS-001"])

    def test_search_by_name_handles_turkish_characters(self):
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_name("canli solucan")],
            ["YEM-001"],
        )
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_name("CANLI SOLUCAN")],
            ["YEM-001"],
        )

    def test_search_by_name_returns_empty_when_no_match(self):
        self.assertEqual(self.inventory.search_by_name("olmayan urun"), [])

    def test_search_by_name_rejects_blank_value(self):
        with self.assertRaises(ValidationError):
            self.inventory.search_by_name("  ")

    def test_search_with_no_filters_returns_all_products(self):
        self.assertEqual(len(self.inventory.search()), 5)

    def test_search_combines_category_and_name(self):
        results = self.inventory.search(category="olta", name="surf")

        self.assertEqual([product.sku for product in results], ["OLT-002"])

    def test_search_combines_category_name_and_sku(self):
        results = self.inventory.search(category="olta", name="olta", sku="OLT-001")

        self.assertEqual([product.sku for product in results], ["OLT-001"])

    def test_search_returns_empty_when_filters_conflict(self):
        self.assertEqual(self.inventory.search(category="misina", name="olta"), [])

    def test_search_rejects_invalid_filters(self):
        with self.assertRaises(ValidationError):
            self.inventory.search(name="   ")
        with self.assertRaises(ValidationError):
            self.inventory.search(category="")
        with self.assertRaises(ValidationError):
            self.inventory.search(sku=" ")


class InventorySerializationTests(unittest.TestCase):
    """Bellek içi JSON uyumlu anlık görüntü alışverişi."""

    def setUp(self) -> None:
        self.inventory = Inventory()
        self.inventory.add_product(
            make_product(sku="OLT-001", name="Spin Olta", category="olta", quantity=10)
        )
        self.inventory.stock_in("OLT-001", 5, note="Alım")
        self.inventory.stock_out("OLT-001", 2, note="Satış")

    def test_to_dict_contains_products_and_movements(self):
        snapshot = self.inventory.to_dict()

        self.assertEqual(len(snapshot["products"]), 1)
        self.assertEqual(len(snapshot["movements"]), 2)
        self.assertEqual(snapshot["movement_counter"], 2)

    def test_from_dict_restores_products_and_movements(self):
        restored = Inventory.from_dict(self.inventory.to_dict())

        self.assertEqual(restored.get_product("OLT-001").quantity, 13)
        self.assertEqual(len(restored.movements()), 2)
        self.assertEqual(restored.movements()[0].note, "Alım")

    def test_restored_inventory_continues_movement_ids(self):
        restored = Inventory.from_dict(self.inventory.to_dict())

        movement = restored.stock_in("OLT-001", 1)

        self.assertEqual(movement.movement_id, "MOV-000003")

    def test_round_trip_is_json_serializable(self):
        import json

        payload = json.dumps(self.inventory.to_dict())
        restored = Inventory.from_dict(json.loads(payload))

        self.assertEqual(
            [product.sku for product in restored.list_products()],
            [product.sku for product in self.inventory.list_products()],
        )

    def test_from_dict_rejects_non_mapping(self):
        with self.assertRaises(ValidationError):
            Inventory.from_dict(["OLT-001"])


class InventoryTopValueProductsTests(unittest.TestCase):
    """En değerli ürünler listesi senaryoları (WI-0049 / AC-01, AC-02, AC-03)."""

    def setUp(self) -> None:
        self.inventory = Inventory()

    def test_returns_at_most_three_products_sorted_by_value_desc(self):
        """[E2E-DERS-7] AC-01: En yüksek toplam değerli en fazla üç ürün döner."""
        self.inventory.add_product(
            make_product(sku="LOW-001", quantity=1, unit_price=10.0)
        )
        self.inventory.add_product(
            make_product(sku="MID-001", quantity=5, unit_price=20.0)
        )
        self.inventory.add_product(
            make_product(sku="HIGH-001", quantity=10, unit_price=50.0)
        )
        self.inventory.add_product(
            make_product(sku="TOP-001", quantity=2, unit_price=500.0)
        )
        self.inventory.add_product(
            make_product(sku="ALT-001", quantity=3, unit_price=100.0)
        )

        results = self.inventory.top_value_products()

        self.assertEqual(
            [product.sku for product in results],
            ["TOP-001", "HIGH-001", "ALT-001"],
        )

    def test_tie_on_total_value_is_broken_by_sku_ascending(self):
        """[E2E-DERS-7] AC-02: Değeri eşit ürünlerde SKU alfabetik sıra uygulanır."""
        self.inventory.add_product(
            make_product(sku="ZET-001", quantity=4, unit_price=25.0)
        )
        self.inventory.add_product(
            make_product(sku="ALP-001", quantity=10, unit_price=10.0)
        )
        self.inventory.add_product(
            make_product(sku="MIK-001", quantity=2, unit_price=50.0)
        )

        results = self.inventory.top_value_products()

        self.assertEqual(
            [product.sku for product in results],
            ["ALP-001", "MIK-001", "ZET-001"],
        )

    def test_decimal_calculation_avoids_float_tie_misclassification(self):
        """[E2E-DERS-7] Decimal hesabı kayan nokta gürültüsüyle eşitliği bozmaz."""
        # float aritmetiğinde 3 * 0.1 = 0.30000000000000004 > 1 * 0.3 olur.
        self.inventory.add_product(
            make_product(sku="B-001", quantity=3, unit_price=0.1)
        )
        self.inventory.add_product(
            make_product(sku="A-001", quantity=1, unit_price=0.3)
        )

        results = self.inventory.top_value_products()

        self.assertEqual([product.sku for product in results], ["A-001", "B-001"])

    def test_zero_quantity_products_are_excluded(self):
        """[E2E-DERS-7] AC-03: Adedi sıfır olan ürün listede yer almaz."""
        self.inventory.add_product(
            make_product(sku="ZERO-001", quantity=0, unit_price=9999.0)
        )
        self.inventory.add_product(
            make_product(sku="ZERO-002", quantity=0, unit_price=5000.0)
        )
        self.inventory.add_product(
            make_product(sku="LIVE-001", quantity=1, unit_price=10.0)
        )

        results = self.inventory.top_value_products()

        self.assertEqual([product.sku for product in results], ["LIVE-001"])

    def test_zero_quantity_product_is_excluded_even_when_more_than_three_products(self):
        """[E2E-DERS-7] AC-03: Sıfır adetli ürünler ilk üçe sızmaz."""
        self.inventory.add_product(
            make_product(sku="ZERO-001", quantity=0, unit_price=1000.0)
        )
        for index, price in enumerate((100.0, 90.0, 80.0), start=1):
            self.inventory.add_product(
                make_product(sku=f"STK-00{index}", quantity=1, unit_price=price)
            )

        results = self.inventory.top_value_products()

        self.assertEqual(
            [product.sku for product in results],
            ["STK-001", "STK-002", "STK-003"],
        )

    def test_returns_empty_list_when_inventory_is_empty(self):
        """[E2E-DERS-7] Boş envanterde hata yerine boş liste döner."""
        self.assertEqual(self.inventory.top_value_products(), [])

    def test_returns_empty_list_when_all_products_have_zero_quantity(self):
        """[E2E-DERS-7] Tüm ürünlerin adedi sıfırsa boş liste döner."""
        self.inventory.add_product(make_product(sku="ZERO-001", quantity=0))

        self.assertEqual(self.inventory.top_value_products(), [])

    def test_returns_all_eligible_products_when_fewer_than_three(self):
        """[E2E-DERS-7] Üçten az uygun ürün varsa tamamı değere göre döner."""
        self.inventory.add_product(
            make_product(sku="A-001", quantity=2, unit_price=10.0)
        )
        self.inventory.add_product(
            make_product(sku="B-001", quantity=1, unit_price=100.0)
        )

        results = self.inventory.top_value_products()

        self.assertEqual([product.sku for product in results], ["B-001", "A-001"])

    def test_zero_price_product_with_stock_is_eligible(self):
        """[E2E-DERS-7] Adedi pozitif, fiyatı sıfır ürün uygun ürün sayılır."""
        self.inventory.add_product(
            make_product(sku="FREE-001", quantity=5, unit_price=0.0)
        )
        self.inventory.add_product(
            make_product(sku="PAID-001", quantity=1, unit_price=10.0)
        )

        results = self.inventory.top_value_products()

        self.assertEqual([product.sku for product in results], ["PAID-001", "FREE-001"])

    def test_limit_is_a_module_level_constant(self):
        """[E2E-DERS-7] Liste sınırı modül sabiti TOP_VALUE_LIMIT ile tanımlıdır."""
        self.assertEqual(TOP_VALUE_LIMIT, 3)
        self.assertIs(src_inventory.TOP_VALUE_LIMIT, TOP_VALUE_LIMIT)

    def test_does_not_change_product_order_or_quantity(self):
        """[E2E-DERS-7] Yeni sorgu salt okunurdur; mevcut SKU sırası korunur."""
        self.inventory.add_product(
            make_product(sku="B-001", quantity=2, unit_price=10.0)
        )
        self.inventory.add_product(
            make_product(sku="A-001", quantity=1, unit_price=50.0)
        )

        self.inventory.top_value_products()

        self.assertEqual(
            [product.sku for product in self.inventory.list_products()],
            ["A-001", "B-001"],
        )
        self.assertEqual(self.inventory.get_product("A-001").quantity, 1)
        self.assertEqual(self.inventory.get_product("B-001").quantity, 2)


class InventoryErrorHierarchyTests(unittest.TestCase):
    """Hata sınıfları ortak tabandan türemelidir."""

    def test_all_errors_derive_from_inventory_error(self):
        for error in (
            ValidationError,
            ProductNotFoundError,
            DuplicateProductError,
            InsufficientStockError,
        ):
            with self.subTest(error=error.__name__):
                self.assertTrue(issubclass(error, InventoryError))

    def test_duplicate_product_error_message_contains_sku(self):
        inventory = Inventory()
        inventory.add_product(make_product())

        with self.assertRaises(DuplicateProductError) as ctx:
            inventory.add_product(make_product())

        self.assertIn("OLT-001", str(ctx.exception))

    def test_validation_error_is_value_error(self):
        self.assertTrue(issubclass(ValidationError, ValueError))

    def test_insufficient_stock_error_message_contains_details(self):
        error = InsufficientStockError("OLT-001", 5, 2)

        self.assertIn("OLT-001", str(error))
        self.assertEqual(error.requested, 5)
        self.assertEqual(error.available, 2)

    def test_product_not_found_error_is_lookup_error(self):
        self.assertTrue(issubclass(ProductNotFoundError, LookupError))


if __name__ == "__main__":
    unittest.main()



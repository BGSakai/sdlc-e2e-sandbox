"""E2E-T20 / WI-0054 — ``Inventory.product_count()`` testleri.

Kapsam:
* AC-01: Envanterde iki ürün kayıtlıyken ``product_count()`` çağrısı ``2``
  döndürmelidir.
* AC-02: Envanter boşken ``product_count()`` çağrısı ``0`` döndürmelidir.
* Sonuç her zaman tam sayıdır, salt okunurdur (stok verisi değişmez) ve
  yeni bağımlılık gerektirmez.
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # `unittest discover -s tests` ile de çalışabilsin
    sys.path.insert(0, str(ROOT))

from src import DuplicateProductError, Inventory, Product  # noqa: E402


def make_product(
    sku: str = "OLT-001",
    name: str = "Spin Olta 2.40m",
    category: str = "olta",
    quantity: int = 10,
    min_threshold: int = 3,
    unit_price: float = 750.0,
) -> Product:
    """Testler için ürün üretir."""
    return Product(
        sku=sku,
        name=name,
        category=category,
        quantity=quantity,
        min_threshold=min_threshold,
        unit_price=unit_price,
    )


class InventoryProductCountAcceptanceTests(unittest.TestCase):
    """Kabul kriterleri AC-01 ve AC-02."""

    def test_ac01_two_registered_products_return_two(self):
        inventory = Inventory(
            [
                make_product(sku="OLT-001", name="Spin Olta 2.40m", category="olta"),
                make_product(sku="MIS-001", name="Misina 0.30mm", category="misina"),
            ]
        )

        self.assertEqual(inventory.product_count(), 2)

    def test_ac01_two_products_added_individually_return_two(self):
        inventory = Inventory()
        inventory.add_product(make_product(sku="OLT-001"))
        inventory.add_product(make_product(sku="YEM-001", category="kuru_yem"))

        self.assertEqual(inventory.product_count(), 2)

    def test_ac02_empty_inventory_returns_zero(self):
        inventory = Inventory()

        self.assertEqual(inventory.product_count(), 0)

    def test_ac02_inventory_emptied_by_removal_returns_zero(self):
        inventory = Inventory([make_product(sku="OLT-001")])

        inventory.remove_product("OLT-001")

        self.assertEqual(inventory.product_count(), 0)


class InventoryProductCountBehaviourTests(unittest.TestCase):
    """Ek davranış ve uç durum testleri."""

    def setUp(self) -> None:
        self.inventory = Inventory()

    def test_single_product_returns_one(self):
        self.inventory.add_product(make_product())

        self.assertEqual(self.inventory.product_count(), 1)

    def test_result_is_plain_int(self):
        result = self.inventory.product_count()

        self.assertIs(type(result), int)

        self.inventory.add_product(make_product())
        result = self.inventory.product_count()
        self.assertIs(type(result), int)

    def test_count_tracks_additions_and_removals(self):
        for index, sku in enumerate(("OLT-001", "OLT-002", "MIS-001"), start=1):
            self.inventory.add_product(make_product(sku=sku))
            self.assertEqual(self.inventory.product_count(), index)

        self.inventory.remove_product("OLT-002")

        self.assertEqual(self.inventory.product_count(), 2)

    def test_count_includes_products_with_zero_stock(self):
        self.inventory.add_product(make_product(sku="YEM-003", quantity=0))
        self.inventory.add_product(make_product(sku="OLT-001", quantity=5))

        self.assertEqual(self.inventory.product_count(), 2)

    def test_stock_movements_do_not_change_product_count(self):
        self.inventory.add_product(make_product(sku="OLT-001", quantity=10))
        self.inventory.add_product(make_product(sku="MIS-001", quantity=2))

        self.inventory.stock_in("OLT-001", 5)
        self.inventory.stock_out("MIS-001", 2)  # stoğu sıfırlar

        self.assertEqual(self.inventory.product_count(), 2)

    def test_filters_and_searches_do_not_affect_product_count(self):
        self.inventory.add_product(make_product(sku="OLT-001", category="olta"))
        self.inventory.add_product(make_product(sku="MIS-001", category="misina"))

        self.inventory.search(category="olta")
        self.inventory.search_by_name("olta")
        self.inventory.critical_stock_products()

        self.assertEqual(self.inventory.product_count(), 2)

    def test_duplicate_sku_is_not_counted_twice(self):
        self.inventory.add_product(make_product(sku="OLT-001"))

        with self.assertRaises(DuplicateProductError):
            self.inventory.add_product(make_product(sku="OLT-001"))

        self.assertEqual(self.inventory.product_count(), 1)

    def test_count_is_stable_across_repeated_calls(self):
        self.inventory.add_product(make_product(sku="OLT-001"))
        self.inventory.add_product(make_product(sku="MIS-001"))

        self.assertEqual(
            [self.inventory.product_count() for _ in range(3)], [2, 2, 2]
        )

    def test_restored_inventory_keeps_product_count(self):
        self.inventory.add_product(make_product(sku="OLT-001"))
        self.inventory.add_product(make_product(sku="MIS-001"))
        self.inventory.stock_in("OLT-001", 3, note="Alım")

        restored = Inventory.from_dict(self.inventory.to_dict())

        self.assertEqual(restored.product_count(), 2)


class InventoryProductCountReadOnlyTests(unittest.TestCase):
    """``product_count()`` stok verisini değiştirmemelidir."""

    def setUp(self) -> None:
        self.inventory = Inventory(
            [
                make_product(sku="OLT-001", quantity=10),
                make_product(sku="MIS-001", name="Misina 0.30mm", category="misina", quantity=4),
                make_product(sku="YEM-001", name="Kuru Yem", category="kuru_yem", quantity=0),
            ]
        )
        self.inventory.stock_in("OLT-001", 2, note="Alım")
        self.inventory.stock_out("MIS-001", 1, note="Satış")

    def test_snapshot_is_identical_before_and_after_call(self):
        before = self.inventory.to_dict()

        self.assertEqual(self.inventory.product_count(), 3)

        self.assertEqual(self.inventory.to_dict(), before)

    def test_quantities_and_movements_are_unchanged(self):
        quantities_before = {
            product.sku: product.quantity for product in self.inventory.list_products()
        }
        movements_before = [movement.to_dict() for movement in self.inventory.movements()]

        self.inventory.product_count()

        self.assertEqual(
            {product.sku: product.quantity for product in self.inventory.list_products()},
            quantities_before,
        )
        self.assertEqual(
            [movement.to_dict() for movement in self.inventory.movements()],
            movements_before,
        )

    def test_product_listing_is_unchanged(self):
        skus_before = [product.sku for product in self.inventory.list_products()]

        self.inventory.product_count()

        self.assertEqual(
            [product.sku for product in self.inventory.list_products()], skus_before
        )


class InventoryProductCountDependencyTests(unittest.TestCase):
    """Kısıt: yeni bağımlılık eklenmez."""

    def test_inventory_module_uses_only_stdlib_and_local_imports(self):
        source = (ROOT / "src" / "inventory.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        allowed = set(sys.stdlib_module_names) | {"__future__"}

        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # göreli (paket içi) import
                    continue
                if node.module:
                    imported.add(node.module.split(".")[0])

        self.assertEqual(imported - allowed, set())


if __name__ == "__main__":
    unittest.main()

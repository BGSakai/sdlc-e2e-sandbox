"""Uçtan uca entegrasyon testleri: ürün kaydı, hareket, kritik eşik ve arama.

Bu dosya ``python -m unittest discover -p "test_*integration*.py" -v``
komutuyla keşfedilir ve servisin gerçek bir dükkan akışındaki davranışını
doğrular.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # `unittest discover` ile de çalışabilsin
    sys.path.insert(0, str(ROOT))

from src import (  # noqa: E402
    MOVEMENT_IN,
    MOVEMENT_OUT,
    InsufficientStockError,
    Inventory,
    Product,
    ValidationError,
)


def build_shop_inventory() -> Inventory:
    """Dükkanın dört temel kategorisini içeren başlangıç envanteri."""
    inventory = Inventory()
    inventory.add_product(
        Product(
            sku="OLT-001",
            name="Spin Olta 2.40m",
            category="olta",
            quantity=12,
            min_threshold=4,
            unit_price=750.0,
        )
    )
    inventory.add_product(
        Product(
            sku="MIS-001",
            name="Misina 0.30mm 100m",
            category="misina",
            quantity=8,
            min_threshold=5,
            unit_price=120.0,
        )
    )
    inventory.add_product(
        Product(
            sku="YEM-001",
            name="Canlı Solucan",
            category="Canlı Yem",
            quantity=6,
            min_threshold=10,
            unit_price=15.0,
        )
    )
    inventory.add_product(
        Product(
            sku="YEM-002",
            name="Kuru Yem 1kg",
            category="kuru_yem",
            quantity=25,
            min_threshold=5,
            unit_price=90.0,
        )
    )
    return inventory


class ShopWorkflowIntegrationTests(unittest.TestCase):
    """Günlük dükkan akışı: kayıt, hareket, kritik uyarı ve sorgulama."""

    def setUp(self) -> None:
        self.inventory = build_shop_inventory()

    def test_all_core_categories_are_registered_with_normalized_values(self):
        products = self.inventory.list_products()

        self.assertEqual(
            [product.sku for product in products],
            ["MIS-001", "OLT-001", "YEM-001", "YEM-002"],
        )
        self.assertEqual(
            [product.category for product in products],
            ["misina", "olta", "canli_yem", "kuru_yem"],
        )

    def test_stock_in_and_stock_out_flow_records_movements(self):
        moment = datetime(2024, 6, 1, 10, 0, tzinfo=timezone.utc)

        incoming = self.inventory.stock_in(
            "olt-001", 6, note="Tedarikçi teslimatı", timestamp=moment
        )
        outgoing = self.inventory.stock_out(
            "OLT-001", 9, note="Günlük satış", timestamp=moment
        )

        product = self.inventory.get_product("OLT-001")
        self.assertEqual(product.quantity, 9)
        self.assertEqual(incoming.movement_type, MOVEMENT_IN)
        self.assertEqual(outgoing.movement_type, MOVEMENT_OUT)
        self.assertEqual(
            [movement.movement_id for movement in self.inventory.movements("OLT-001")],
            ["MOV-000001", "MOV-000002"],
        )
        self.assertEqual(
            [movement.signed_quantity for movement in self.inventory.movements("OLT-001")],
            [6, -9],
        )

    def test_insufficient_stock_failure_leaves_state_untouched(self):
        before = self.inventory.to_dict()

        with self.assertRaises(InsufficientStockError) as ctx:
            self.inventory.stock_out("MIS-001", 9, note="Fazla satış")

        self.assertEqual(ctx.exception.available, 8)
        self.assertEqual(self.inventory.to_dict(), before)

    def test_critical_alert_scenario_for_live_bait(self):
        # Canlı yem başlangıçta kritik (6 <= 10).
        self.assertEqual(
            self.inventory.critical_stock_sku_list(), ["YEM-001"]
        )

        # Stok girişi kritik durumdan çıkarır.
        self.inventory.stock_in("YEM-001", 10)
        self.assertEqual(self.inventory.critical_stock_sku_list(), [])

        # Satış sonrası tekrar eşiğe düşer ve raporlanır.
        self.inventory.stock_out("YEM-001", 6)
        self.assertEqual(
            self.inventory.critical_stock_sku_list(), ["YEM-001"]
        )

    def test_multiple_products_become_critical_independently(self):
        self.inventory.stock_out("MIS-001", 3)
        self.inventory.stock_out("OLT-001", 8)

        critical = self.inventory.critical_stock_products()

        self.assertEqual(
            [product.sku for product in critical],
            ["MIS-001", "OLT-001", "YEM-001"],
        )

    def test_category_search_supports_display_and_canonical_names(self):
        expected = ["YEM-001"]

        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("canli_yem")],
            expected,
        )
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("Canlı Yem")],
            expected,
        )
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("CANLI YEM")],
            expected,
        )

    def test_category_search_returns_only_requested_category(self):
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("olta")],
            ["OLT-001"],
        )
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("kuru_yem")],
            ["YEM-002"],
        )
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_category("misina")],
            ["MIS-001"],
        )
        self.assertEqual(self.inventory.search_by_category("zıpkın"), [])

    def test_name_search_is_turkish_aware_and_combined_with_filters(self):
        self.assertEqual(
            [product.sku for product in self.inventory.search_by_name("CANLI SOLUCAN")],
            ["YEM-001"],
        )
        self.assertEqual(
            [
                product.sku
                for product in self.inventory.search(
                    category="Kuru Yem", name="yem 1kg"
                )
            ],
            ["YEM-002"],
        )
        self.assertEqual(
            self.inventory.search(category="olta", name="solucan"), []
        )

    def test_threshold_update_changes_critical_report(self):
        self.assertNotIn("OLT-001", self.inventory.critical_stock_sku_list())

        self.inventory.update_product("OLT-001", min_threshold=12)

        self.assertIn("OLT-001", self.inventory.critical_stock_sku_list())

    def test_validation_errors_keep_inventory_consistent(self):
        before = self.inventory.to_dict()

        with self.assertRaises(ValidationError):
            self.inventory.update_product("OLT-001", name="   ")
        with self.assertRaises(ValidationError):
            self.inventory.stock_in("OLT-001", 0)
        with self.assertRaises(ValidationError):
            self.inventory.search_by_category("  ")

        self.assertEqual(self.inventory.to_dict(), before)

    def test_json_snapshot_round_trip_preserves_full_state(self):
        self.inventory.stock_in("OLT-001", 4, note="Alım")
        self.inventory.stock_out("YEM-002", 3, note="Satış")
        snapshot = self.inventory.to_dict()

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "inventory.json"
            path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
            restored = Inventory.from_dict(
                json.loads(path.read_text(encoding="utf-8"))
            )

        self.assertEqual(restored.to_dict(), snapshot)
        self.assertEqual(restored.get_product("OLT-001").quantity, 16)
        self.assertEqual(restored.get_product("YEM-002").quantity, 22)
        self.assertEqual(restored.critical_stock_sku_list(), ["YEM-001"])
        next_movement = restored.stock_in("MIS-001", 1)
        self.assertEqual(next_movement.movement_id, "MOV-000003")

    def test_removed_product_keeps_movement_history_but_leaves_search(self):
        self.inventory.stock_in("YEM-002", 5, note="Alım")
        self.inventory.remove_product("yem-002")

        self.assertFalse(self.inventory.has_product("YEM-002"))
        self.assertEqual(self.inventory.search_by_category("kuru_yem"), [])
        self.assertEqual(
            [movement.sku for movement in self.inventory.movements("YEM-002")],
            ["YEM-002"],
        )


class TotalQuantityIntegrationTests(unittest.TestCase):
    """WI-0056 / F01 — ``Inventory.total_quantity()`` uçtan uca akış doğrulaması."""

    def setUp(self) -> None:
        self.inventory = build_shop_inventory()

    def test_total_quantity_sums_seeded_shop_inventory(self):
        # 12 + 8 + 6 + 25 = 51
        self.assertEqual(self.inventory.total_quantity(), 51)

    def test_total_quantity_matches_manual_sum_and_snapshot(self):
        snapshot = self.inventory.to_dict()

        expected = sum(product["quantity"] for product in snapshot["products"])

        self.assertEqual(self.inventory.total_quantity(), expected)
        self.assertEqual(self.inventory.total_quantity(), 51)
        # Çağrı sonrası anlık görüntü ve hareket geçmişi değişmemeli.
        self.assertEqual(self.inventory.to_dict(), snapshot)
        self.assertEqual(self.inventory.movements(), [])

    def test_total_quantity_follows_stock_movements(self):
        self.inventory.stock_in("OLT-001", 6, note="Tedarikçi teslimatı")
        self.assertEqual(self.inventory.total_quantity(), 57)

        self.inventory.stock_out("YEM-002", 25, note="Satış")
        self.assertEqual(self.inventory.total_quantity(), 32)

    def test_total_quantity_survives_json_round_trip(self):
        self.inventory.stock_in("MIS-001", 4)
        restored = Inventory.from_dict(
            json.loads(json.dumps(self.inventory.to_dict()))
        )

        self.assertEqual(restored.total_quantity(), self.inventory.total_quantity())
        self.assertEqual(restored.total_quantity(), 55)

    def test_total_quantity_on_empty_inventory_is_zero(self):
        self.assertEqual(Inventory().total_quantity(), 0)

    def test_web_summary_total_stock_matches_total_quantity(self):
        from src.web_app import build_summary

        summary = build_summary(self.inventory)

        self.assertEqual(summary["total_stock"], self.inventory.total_quantity())
        self.assertEqual(summary["total_stock"], 51)


if __name__ == "__main__":
    unittest.main()

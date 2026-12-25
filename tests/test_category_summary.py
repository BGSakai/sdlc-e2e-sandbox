"""Kategori bazında stok özeti ucu testleri (WI-0047 / F01).

Kapsam:
* AC-01: ``GET /api/categories/summary`` yanıtındaki tüm kategorilerin
  ``product_count`` toplamı ``/api/items`` ürün sayısına eşittir; ``total_quantity``
  toplamı da ``/api/items`` toplam stoğuna eşittir.
* AC-02: ``critical_stock_count`` yalnız kritik stoktaki ürünleri sayar ve
  depodaki mevcut kritik stok kuralı (``Product.is_critical``) kullanılır.
* AC-03: Hiç ürün yokken uç 200 ve boş liste döndürür.
* Sonuç kategori adına göre sıralı döner; her kayıtta ``category``,
  ``product_count``, ``total_quantity`` ve ``critical_stock_count`` alanları bulunur.
"""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # `unittest discover` ile de çalışabilsin
    sys.path.insert(0, str(ROOT))

from src.inventory import Inventory  # noqa: E402
from src.models import Product  # noqa: E402
from src.web_app import (  # noqa: E402
    DEFAULT_HOST,
    ShopState,
    build_category_summary,
    create_server,
    seed_inventory,
)

SUMMARY_PATH = "/api/categories/summary"
CATEGORY_FIELDS = (
    "category",
    "product_count",
    "total_quantity",
    "critical_stock_count",
)
# Örnek veride kategori adına göre alfabetik sıra.
SEEDED_CATEGORIES = ["canli_yem", "kuru_yem", "misina", "olta"]


class CategorySummaryIntegrationTests(unittest.TestCase):
    """Canlı sunucu üzerinde kategori özeti ucu."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(DEFAULT_HOST, 0)
        cls.host, cls.port = cls.server.server_address[0], cls.server.server_address[1]
        cls.thread = threading.Thread(
            target=cls.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        cls.thread.start()
        # Ortam değişkenlerindeki proxy ayarları yerel testleri bozmasın.
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self) -> None:
        self.server.state = ShopState()

    # -- yardımcılar ---------------------------------------------------
    def request(self, method: str, path: str, payload=None):
        url = f"http://{self.host}:{self.port}{path}"
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def get_categories(self):
        status, payload = self.request("GET", SUMMARY_PATH)
        return status, payload

    # -- temel yanıt şekli --------------------------------------------
    def test_summary_returns_expected_shape_and_fields(self):
        status, payload = self.get_categories()

        self.assertEqual(status, 200)
        self.assertIn("categories", payload)
        categories = payload["categories"]
        self.assertEqual([row["category"] for row in categories], SEEDED_CATEGORIES)
        for row in categories:
            self.assertEqual(set(row.keys()), set(CATEGORY_FIELDS))
            for field in ("product_count", "total_quantity", "critical_stock_count"):
                self.assertIsInstance(row[field], int)

    def test_summary_seed_values_are_correct(self):
        _status, payload = self.get_categories()

        by_category = {row["category"]: row for row in payload["categories"]}
        self.assertEqual(
            by_category["olta"],
            {
                "category": "olta",
                "product_count": 1,
                "total_quantity": 12,
                "critical_stock_count": 0,
            },
        )
        self.assertEqual(
            by_category["misina"],
            {
                "category": "misina",
                "product_count": 1,
                "total_quantity": 8,
                "critical_stock_count": 0,
            },
        )
        self.assertEqual(
            by_category["canli_yem"],
            {
                "category": "canli_yem",
                "product_count": 1,
                "total_quantity": 3,
                "critical_stock_count": 1,
            },
        )
        self.assertEqual(
            by_category["kuru_yem"],
            {
                "category": "kuru_yem",
                "product_count": 1,
                "total_quantity": 25,
                "critical_stock_count": 0,
            },
        )

    def test_summary_is_sorted_by_category_name(self):
        self.request(
            "POST",
            "/api/items",
            payload={
                "sku": "OLT-002",
                "name": "Jig Olta 1.80m",
                "category": "olta",
                "quantity": 4,
                "min_threshold": 2,
                "unit_price": 310.5,
            },
        )

        _status, payload = self.get_categories()

        names = [row["category"] for row in payload["categories"]]
        self.assertEqual(names, sorted(names))

    # -- AC-01 ---------------------------------------------------------
    def test_ac01_product_count_totals_match_items_endpoint(self):
        _status, items_payload = self.request("GET", "/api/items")
        status, summary_payload = self.get_categories()

        self.assertEqual(status, 200)
        self.assertEqual(
            sum(row["product_count"] for row in summary_payload["categories"]),
            len(items_payload["items"]),
        )
        self.assertEqual(
            sum(row["total_quantity"] for row in summary_payload["categories"]),
            items_payload["summary"]["total_stock"],
        )

    def test_ac01_totals_match_items_after_adding_products(self):
        for payload in (
            {
                "sku": "OLT-003",
                "name": "Karbon Olta 3.00m",
                "category": "olta",
                "quantity": 6,
                "min_threshold": 2,
                "unit_price": 1200.0,
            },
            {
                "sku": "YEM-003",
                "name": "Kuru Yem 5kg",
                "category": "kuru_yem",
                "quantity": 1,
                "min_threshold": 3,
                "unit_price": 300.0,
            },
            {
                "sku": "IGNE-001",
                "name": "Çelik İğne No: 6",
                "category": "İğne",
                "quantity": 40,
                "min_threshold": 10,
                "unit_price": 2.5,
            },
        ):
            status, _created = self.request("POST", "/api/items", payload=payload)
            self.assertEqual(status, 201)

        _status, items_payload = self.request("GET", "/api/items")
        status, summary_payload = self.get_categories()
        by_category = {row["category"]: row for row in summary_payload["categories"]}

        self.assertEqual(status, 200)
        self.assertEqual(
            sum(row["product_count"] for row in summary_payload["categories"]),
            len(items_payload["items"]),
        )
        self.assertEqual(
            sum(row["total_quantity"] for row in summary_payload["categories"]),
            items_payload["summary"]["total_stock"],
        )
        self.assertEqual(by_category["olta"]["product_count"], 2)
        self.assertEqual(by_category["olta"]["total_quantity"], 18)
        self.assertEqual(by_category["kuru_yem"]["product_count"], 2)
        self.assertEqual(by_category["kuru_yem"]["total_quantity"], 26)
        # "İğne" kanonik kategori adına indirgenir ("igne").
        self.assertEqual(by_category["igne"]["product_count"], 1)
        self.assertEqual(by_category["igne"]["total_quantity"], 40)

    def test_ac01_counts_reflect_stock_adjustments(self):
        self.request("POST", "/api/items/YEM-001/adjust", payload={"delta": 5})

        _status, items_payload = self.request("GET", "/api/items")
        _status, summary_payload = self.get_categories()
        by_category = {row["category"]: row for row in summary_payload["categories"]}

        self.assertEqual(
            sum(row["product_count"] for row in summary_payload["categories"]),
            len(items_payload["items"]),
        )
        self.assertEqual(by_category["canli_yem"]["total_quantity"], 8)
        self.assertEqual(
            sum(row["total_quantity"] for row in summary_payload["categories"]),
            items_payload["summary"]["total_stock"],
        )

    # -- AC-02 ---------------------------------------------------------
    def test_ac02_critical_stock_count_matches_is_critical_flags_from_items(self):
        _status, items_payload = self.request("GET", "/api/items")
        status, summary_payload = self.get_categories()

        expected: dict[str, int] = {}
        for item in items_payload["items"]:
            expected.setdefault(item["category"], 0)
            if item["is_critical"]:
                expected[item["category"]] += 1

        actual = {
            row["category"]: row["critical_stock_count"]
            for row in summary_payload["categories"]
        }
        self.assertEqual(status, 200)
        self.assertEqual(actual, expected)
        self.assertEqual(sum(actual.values()), items_payload["summary"]["critical_stock"])

    def test_ac02_critical_stock_count_uses_existing_threshold_rule(self):
        # quantity == min_threshold mevcut kurala göre kritiktir (<=).
        self.request(
            "POST",
            "/api/items",
            payload={
                "sku": "MIS-002",
                "name": "Misina 0.20mm 100m",
                "category": "misina",
                "quantity": 5,
                "min_threshold": 5,
                "unit_price": 100.0,
            },
        )
        # quantity > min_threshold kritik değildir.
        self.request(
            "POST",
            "/api/items",
            payload={
                "sku": "MIS-003",
                "name": "Misina 0.40mm 100m",
                "category": "misina",
                "quantity": 6,
                "min_threshold": 5,
                "unit_price": 130.0,
            },
        )

        _status, summary_payload = self.get_categories()
        by_category = {row["category"]: row for row in summary_payload["categories"]}

        self.assertEqual(by_category["misina"]["product_count"], 3)
        self.assertEqual(by_category["misina"]["total_quantity"], 19)
        self.assertEqual(by_category["misina"]["critical_stock_count"], 1)
        self.assertEqual(by_category["canli_yem"]["critical_stock_count"], 1)
        self.assertEqual(by_category["olta"]["critical_stock_count"], 0)

    def test_ac02_critical_stock_count_drops_when_stock_goes_above_threshold(self):
        # YEM-001 başlangıçta kritik (3 <= 10); +8 stoğu eşiğin üstüne çıkarır.
        status, _adjusted = self.request(
            "POST", "/api/items/YEM-001/adjust", payload={"delta": 8}
        )
        self.assertEqual(status, 200)

        _status, summary_payload = self.get_categories()
        by_category = {row["category"]: row for row in summary_payload["categories"]}

        self.assertEqual(by_category["canli_yem"]["critical_stock_count"], 0)
        self.assertEqual(
            sum(
                row["critical_stock_count"]
                for row in summary_payload["categories"]
            ),
            0,
        )

    # -- AC-03 ---------------------------------------------------------
    def test_ac03_empty_inventory_returns_200_and_empty_list(self):
        self.server.state = ShopState(inventory=Inventory())

        status, payload = self.get_categories()

        self.assertEqual(status, 200)
        self.assertEqual(payload["categories"], [])

    def test_ac03_empty_inventory_matches_empty_items_endpoint(self):
        self.server.state = ShopState(inventory=Inventory())

        _items_status, items_payload = self.request("GET", "/api/items")
        status, summary_payload = self.get_categories()

        self.assertEqual(status, 200)
        self.assertEqual(items_payload["items"], [])
        self.assertEqual(summary_payload["categories"], [])

    # -- yöntem ve yönlendirme davranışı --------------------------------
    def test_summary_is_not_mutated_by_post(self):
        # Uç salt-okunurdur; POST diğer GET-only uçlarla aynı şekilde 404 döner.
        status, payload = self.request("POST", SUMMARY_PATH, payload={})

        self.assertEqual(status, 404)
        self.assertEqual(payload["code"], "not_found")
        status, _payload = self.get_categories()
        self.assertEqual(status, 200)

    def test_trailing_slash_is_accepted(self):
        status, payload = self.request("GET", SUMMARY_PATH + "/")

        self.assertEqual(status, 200)
        self.assertEqual(
            [row["category"] for row in payload["categories"]], SEEDED_CATEGORIES
        )


class CategorySummaryHelperTests(unittest.TestCase):
    """``build_category_summary`` yardımcısının doğrudan birim testleri."""

    def test_helper_on_seeded_inventory(self):
        summary = build_category_summary(seed_inventory())

        self.assertEqual([row["category"] for row in summary], SEEDED_CATEGORIES)
        self.assertEqual(sum(row["product_count"] for row in summary), 4)
        self.assertEqual(sum(row["total_quantity"] for row in summary), 48)
        self.assertEqual(sum(row["critical_stock_count"] for row in summary), 1)

    def test_helper_on_empty_inventory(self):
        self.assertEqual(build_category_summary(Inventory()), [])

    def test_helper_groups_multiple_products_per_category(self):
        inventory = Inventory(
            [
                Product(sku="A-1", name="Bir", category="olta", quantity=2, min_threshold=2),
                Product(sku="A-2", name="İki", category="olta", quantity=9, min_threshold=3),
                Product(sku="B-1", name="Üç", category="yem", quantity=0, min_threshold=0),
            ]
        )

        summary = build_category_summary(inventory)

        self.assertEqual(
            summary,
            [
                {
                    "category": "olta",
                    "product_count": 2,
                    "total_quantity": 11,
                    "critical_stock_count": 1,
                },
                {
                    "category": "yem",
                    "product_count": 1,
                    "total_quantity": 0,
                    "critical_stock_count": 1,
                },
            ],
        )


if __name__ == "__main__":
    unittest.main()

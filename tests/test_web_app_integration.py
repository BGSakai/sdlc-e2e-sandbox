"""Uçtan uca entegrasyon testleri: canlı web paneli (HTTP + REST API).

Sunucu geçici (ephemeral) port 0 üzerinde daemon bir iş parçacığında ayağa
kaldırılır ve gerçek HTTP istekleriyle doğrulanır.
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
    DEFAULT_PORT,
    ShopState,
    build_parser,
    build_reorder_suggestions,
    build_summary,
    create_server,
    main,
    seed_inventory,
)

SEEDED_SKUS = ["MIS-001", "OLT-001", "YEM-001", "YEM-002"]


class WebAppIntegrationTests(unittest.TestCase):
    """Panelin HTTP yüzeyi: HTML, sağlık, listeleme, ekleme ve stok ayarı."""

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
        # Her test taze örnek veriyle başlar (testler sıradan bağımsız kalır).
        self.server.state = ShopState()

    # -- yardımcılar ---------------------------------------------------
    def request(self, method: str, path: str, payload=None, raw_body=None):
        url = f"http://{self.host}:{self.port}{path}"
        headers = {"Accept": "application/json"}
        data = None
        if raw_body is not None:
            data = raw_body if isinstance(raw_body, bytes) else raw_body.encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=5) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8")

    def get_json(self, path: str):
        status, body = self.request("GET", path)
        return status, json.loads(body)

    def post_json(self, path: str, payload):
        status, body = self.request("POST", path, payload=payload)
        return status, json.loads(body)

    # -- yapılandırma --------------------------------------------------
    def test_default_binding_is_loopback_only(self):
        self.assertEqual(DEFAULT_HOST, "127.0.0.1")
        self.assertEqual(DEFAULT_PORT, 8765)
        self.assertEqual(self.host, "127.0.0.1")

    def test_cli_parser_defaults_and_overrides(self):
        parser = build_parser()
        defaults = parser.parse_args([])
        self.assertEqual((defaults.host, defaults.port), ("127.0.0.1", 8765))

        custom = parser.parse_args(["--host", "127.0.0.1", "--port", "8765"])
        self.assertEqual((custom.host, custom.port), ("127.0.0.1", 8765))
        self.assertTrue(callable(main))

    # -- GET / ---------------------------------------------------------
    def test_dashboard_html_contains_theme_kpis_table_and_controls(self):
        status, body = self.request("GET", "/")

        self.assertEqual(status, 200)
        for needle in (
            "#2e2d2d",  # koyu antrasit arka plan
            "#3a3939",  # panel yüzeyi
            "#c03456",  # magenta vurgu
            "Toplam Ürün",
            "Toplam Stok",
            "Kritik Stok",
            "badge-critical",
            "Yeni Ürün Ekle",
            'name="sku"',
            'name="name"',
            'name="category"',
            'name="quantity"',
            'name="min_threshold"',
            'name="unit_price"',
            'data-delta="-1"',
            'data-delta="1"',
            'id="error-banner"',
            'id="items-body"',
            "/api/items",
            "Yeniden Sipariş Listesi",
            "Önerilen Adet",
            'id="reorder-body"',
            "/api/reorder",
            "Öneri yok",
            "viewport",
            "@media",
        ):
            self.assertIn(needle, body, f"HTML içinde eksik: {needle}")

    def test_reorder_panel_uses_approved_titles_only(self):
        """Panel başlığı ve son sütun başlığı onaylanan metinlerdir."""
        status, body = self.request("GET", "/")

        self.assertEqual(status, 200)
        self.assertIn("<h2>Yeniden Sipariş Listesi</h2>", body)
        self.assertIn('<th class="num">Önerilen Adet</th>', body)
        # Eski/reddedilen başlıklar panelde kalmamalı.
        self.assertNotIn("Sipariş Önerisi", body)
        self.assertNotIn("Önerilen Sipariş", body)
        # Panel hâlâ aynı uçtan beslenir ve boş durum metni korunur.
        self.assertIn('requestJson("/api/reorder")', body)
        self.assertIn("Öneri yok", body)

    # -- GET /api/health ----------------------------------------------
    def test_health_endpoint_reports_ok(self):
        status, payload = self.get_json("/api/health")

        self.assertEqual(status, 200)
        self.assertEqual(payload, {"status": "ok"})

    # -- GET /api/items ------------------------------------------------
    def test_list_items_returns_seeded_products_and_summary(self):
        status, payload = self.get_json("/api/items")

        self.assertEqual(status, 200)
        self.assertEqual([item["sku"] for item in payload["items"]], SEEDED_SKUS)

        by_sku = {item["sku"]: item for item in payload["items"]}
        self.assertEqual(by_sku["OLT-001"]["name"], "Spin Olta 2.40m")
        self.assertEqual(by_sku["OLT-001"]["category"], "olta")
        self.assertEqual(by_sku["OLT-001"]["quantity"], 12)
        self.assertEqual(by_sku["OLT-001"]["min_threshold"], 4)
        self.assertEqual(by_sku["OLT-001"]["unit_price"], 750.0)
        self.assertFalse(by_sku["OLT-001"]["is_critical"])
        self.assertTrue(by_sku["YEM-001"]["is_critical"])

        summary = payload["summary"]
        self.assertEqual(summary["total_products"], 4)
        self.assertEqual(summary["total_stock"], 48)
        self.assertEqual(summary["critical_stock"], 1)
        self.assertEqual(summary["critical_skus"], ["YEM-001"])

    def test_list_items_supports_category_filter(self):
        status, payload = self.get_json("/api/items?category=Canl%C4%B1%20Yem")

        self.assertEqual(status, 200)
        self.assertEqual([item["sku"] for item in payload["items"]], ["YEM-001"])

    # -- GET /api/reorder ----------------------------------------------
    def test_reorder_returns_only_critical_products_with_expected_fields(self):
        status, payload = self.get_json("/api/reorder")

        self.assertEqual(status, 200)
        self.assertIsInstance(payload, list)
        self.assertEqual([row["sku"] for row in payload], ["YEM-001"])
        self.assertEqual(
            set(payload[0].keys()),
            {"sku", "name", "quantity", "min_threshold", "suggested_quantity"},
        )
        self.assertEqual(payload[0]["name"], "Canlı Solucan")
        self.assertEqual(payload[0]["quantity"], 3)
        self.assertEqual(payload[0]["min_threshold"], 10)
        # 2 * 10 - 3 = 17
        self.assertEqual(payload[0]["suggested_quantity"], 17)

    def test_reorder_sorts_by_suggested_desc_then_sku_and_minimum_one(self):
        inventory = Inventory(
            [
                Product("C-001", "C", "kategori", quantity=4, min_threshold=5),
                Product("A-001", "A", "kategori", quantity=4, min_threshold=5),
                Product("B-001", "B", "kategori", quantity=0, min_threshold=6),
                Product("ZERO-1", "Sıfır", "kategori", quantity=0, min_threshold=0),
                Product("OK-001", "Yeterli", "kategori", quantity=10, min_threshold=5),
            ]
        )
        self.server.state = ShopState(inventory)

        status, payload = self.get_json("/api/reorder")

        self.assertEqual(status, 200)
        # B-001: 12, A-001/C-001: 6 (SKU sırası), ZERO-1: en az 1
        self.assertEqual(
            [row["sku"] for row in payload],
            ["B-001", "A-001", "C-001", "ZERO-1"],
        )
        self.assertEqual(
            [row["suggested_quantity"] for row in payload], [12, 6, 6, 1]
        )

    def test_reorder_returns_empty_list_when_no_critical_product(self):
        status, _payload = self.post_json("/api/items/YEM-001/adjust", {"delta": 8})
        self.assertEqual(status, 200)

        status, payload = self.get_json("/api/reorder")

        self.assertEqual(status, 200)
        self.assertEqual(payload, [])

    # -- POST /api/items -----------------------------------------------
    def test_create_item_returns_201_and_persists_product(self):
        status, payload = self.post_json(
            "/api/items",
            {
                "sku": "jig-001",
                "name": "Jig Olta 1.80m",
                "category": "olta",
                "quantity": 7,
                "min_threshold": 2,
                "unit_price": 310.5,
            },
        )

        self.assertEqual(status, 201)
        self.assertEqual(payload["item"]["sku"], "JIG-001")
        self.assertEqual(payload["item"]["quantity"], 7)
        self.assertFalse(payload["item"]["is_critical"])
        self.assertEqual(payload["summary"]["total_products"], 5)
        self.assertEqual(payload["summary"]["total_stock"], 55)

        status, listing = self.get_json("/api/items")
        self.assertEqual(status, 200)
        self.assertIn("JIG-001", [item["sku"] for item in listing["items"]])

    def test_create_item_with_missing_fields_returns_400(self):
        status, payload = self.post_json("/api/items", {"sku": "X-1", "name": "  "})

        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "validation_error")
        self.assertIn("error", payload)

    def test_create_duplicate_sku_returns_400(self):
        status, payload = self.post_json(
            "/api/items",
            {"sku": "OLT-001", "name": "Kopya", "category": "olta"},
        )

        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "duplicate_product")

    # -- POST /api/items/<sku>/adjust ----------------------------------
    def test_adjust_increases_and_decreases_stock(self):
        # YEM-001 başlangıçta kritik (3 <= 10); +8 stoğu eşiğin üstüne çıkarır.
        status, payload = self.post_json("/api/items/YEM-001/adjust", {"delta": 8})
        self.assertEqual(status, 200)
        self.assertEqual(payload["item"]["quantity"], 11)
        self.assertFalse(payload["item"]["is_critical"])
        self.assertEqual(payload["movement"]["movement_type"], "IN")
        self.assertEqual(payload["movement"]["quantity"], 8)
        self.assertEqual(payload["summary"]["critical_stock"], 0)

        # -1 tekrar eşiğe (10) indirir ve kritik uyarı geri gelir.
        status, payload = self.post_json("/api/items/yem-001/adjust", {"delta": -1})
        self.assertEqual(status, 200)
        self.assertEqual(payload["item"]["quantity"], 10)
        self.assertTrue(payload["item"]["is_critical"])
        self.assertEqual(payload["movement"]["movement_type"], "OUT")
        self.assertEqual(payload["summary"]["critical_stock"], 1)

        status, listing = self.get_json("/api/items")
        self.assertEqual(status, 200)
        yem = next(item for item in listing["items"] if item["sku"] == "YEM-001")
        self.assertEqual(yem["quantity"], 10)

    def test_adjust_unknown_sku_returns_404(self):
        status, payload = self.post_json("/api/items/YOK-999/adjust", {"delta": 1})

        self.assertEqual(status, 404)
        self.assertEqual(payload["code"], "product_not_found")

    def test_adjust_insufficient_stock_returns_400_and_keeps_state(self):
        before = self.get_json("/api/items")[1]

        status, payload = self.post_json("/api/items/MIS-001/adjust", {"delta": -9})

        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "insufficient_stock")
        self.assertEqual(self.get_json("/api/items")[1], before)

    def test_adjust_rejects_bad_delta_values(self):
        for bad_delta in (0, "1", 2.5, None, True):
            with self.subTest(delta=bad_delta):
                status, payload = self.post_json(
                    "/api/items/OLT-001/adjust", {"delta": bad_delta}
                )
                self.assertEqual(status, 400)
                self.assertEqual(payload["code"], "validation_error")

        self.assertEqual(self.get_json("/api/items")[1]["summary"]["total_stock"], 48)

    def test_invalid_json_body_returns_400(self):
        status, body = self.request("POST", "/api/items", raw_body="{bozuk json")

        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["code"], "validation_error")

    def test_empty_body_returns_400(self):
        status, body = self.request("POST", "/api/items/OLT-001/adjust", raw_body="")

        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["code"], "validation_error")

    def test_unknown_route_returns_404(self):
        status, payload = self.get_json("/api/bilinmeyen")

        self.assertEqual(status, 404)
        self.assertEqual(payload["code"], "not_found")


class WebAppHelperTests(unittest.TestCase):
    """Sunucu dışı yardımcıların doğrudan birim testleri."""

    def test_seed_inventory_contains_expected_sample_products(self):
        inventory = seed_inventory()

        self.assertEqual([p.sku for p in inventory.list_products()], SEEDED_SKUS)
        self.assertEqual(inventory.critical_stock_sku_list(), ["YEM-001"])
        yem = inventory.get_product("YEM-001")
        self.assertEqual((yem.quantity, yem.min_threshold), (3, 10))

    def test_build_reorder_suggestions_matches_seed_data(self):
        rows = build_reorder_suggestions(seed_inventory())

        self.assertEqual(
            rows,
            [
                {
                    "sku": "YEM-001",
                    "name": "Canlı Solucan",
                    "quantity": 3,
                    "min_threshold": 10,
                    "suggested_quantity": 17,
                }
            ],
        )

    def test_build_summary_counts_and_stock_value(self):
        summary = build_summary(seed_inventory())

        self.assertEqual(summary["total_products"], 4)
        self.assertEqual(summary["total_stock"], 48)
        self.assertEqual(summary["critical_stock"], 1)
        self.assertEqual(summary["critical_skus"], ["YEM-001"])
        self.assertEqual(summary["total_stock_value"], 12255.0)


if __name__ == "__main__":
    unittest.main()

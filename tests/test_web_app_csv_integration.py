"""CSV indirme uç noktası testleri (WI-0044 / F01: ``GET /api/items.csv``).

Kapsam (kabul kriterleri):
* AC-01: ayırıcı ``;`` ve dosya UTF-8 BOM (``\\xef\\xbb\\xbf``) ile başlar.
* AC-02: ``=``, ``+``, ``-`` veya ``@`` ile başlayan metin hücrelerinin başına
  tek tırnak konur.
* AC-03: ``Content-Disposition`` başlığında dosya adı ``stok-listesi.csv`` olur.
* Filtreler (``category``, ``name``) ``/api/items`` ile birebir aynı sonucu
  verir; ``only_critical=true`` yalnız kritik stoktaki ürünleri döndürür.
"""

from __future__ import annotations

import csv
import io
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

from src.models import Product  # noqa: E402
from src.web_app import (  # noqa: E402
    CSV_COLUMNS,
    CSV_DELIMITER,
    CSV_FILENAME,
    DEFAULT_HOST,
    UTF8_BOM,
    ShopState,
    build_items_csv,
    create_server,
    parse_bool_flag,
    sanitize_csv_cell,
    seed_inventory,
)

SEEDED_SKUS = ["MIS-001", "OLT-001", "YEM-001", "YEM-002"]
EXPECTED_HEADER = ["sku", "name", "category", "quantity", "min_threshold", "unit_price"]


class ItemsCsvIntegrationTests(unittest.TestCase):
    """Canlı sunucu üzerinde CSV indirme davranışı."""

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
    def raw_get(self, path: str):
        """GET atar; (durum, ham bayt gövde, başlıklar) döndürür."""
        url = f"http://{self.host}:{self.port}{path}"
        request = urllib.request.Request(url, method="GET")
        try:
            with self.opener.open(request, timeout=5) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def get_csv(self, path: str):
        """CSV uç noktasını çağırır; (durum, satırlar, başlıklar, ham bayt)."""
        status, body, headers = self.raw_get(path)
        rows = list(
            csv.reader(io.StringIO(body.decode("utf-8-sig")), delimiter=CSV_DELIMITER)
        )
        return status, rows, headers, body

    def items_skus(self, path: str) -> list[str]:
        status, raw, _headers = self.raw_get(path)
        self.assertEqual(status, 200)
        payload = json.loads(raw.decode("utf-8"))
        return [item["sku"] for item in payload["items"]]

    def csv_skus(self, path: str) -> list[str]:
        status, rows, _headers, _body = self.get_csv(path)
        self.assertEqual(status, 200)
        return [row[0] for row in rows[1:]]

    # -- AC-01: ayırıcı ve BOM -----------------------------------------
    def test_csv_is_utf8_bom_and_semicolon_delimited(self):
        status, rows, headers, body = self.get_csv("/api/items.csv")

        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(UTF8_BOM), "Dosya UTF-8 BOM ile başlamalı")
        self.assertTrue(
            headers.get("Content-Type", "").startswith("text/csv"),
            headers.get("Content-Type"),
        )
        self.assertEqual(rows[0], EXPECTED_HEADER)
        # Başlık satırı ';' ile ayrılmış olmalı (virgül ayırıcı kullanılmaz).
        header_line = body.decode("utf-8-sig").splitlines()[0]
        self.assertEqual(header_line, "sku;name;category;quantity;min_threshold;unit_price")
        self.assertEqual([row[0] for row in rows[1:]], SEEDED_SKUS)

    def test_csv_row_values_match_product_fields(self):
        _status, rows, _headers, _body = self.get_csv("/api/items.csv")

        by_sku = {row[0]: row for row in rows[1:]}
        self.assertEqual(
            by_sku["OLT-001"],
            ["OLT-001", "Spin Olta 2.40m", "olta", "12", "4", "750.0"],
        )
        self.assertEqual(
            by_sku["YEM-001"],
            ["YEM-001", "Canlı Solucan", "canli_yem", "3", "10", "15.0"],
        )

    # -- AC-02: formül enjeksiyonu koruması ----------------------------
    def test_formula_like_text_cells_are_prefixed_with_single_quote(self):
        inventory = self.server.state.inventory
        for product in (
            Product(
                sku="FRM-001",
                name="=SUM(A1:A9)",
                category="olta",
                quantity=5,
                min_threshold=1,
                unit_price=10.0,
            ),
            Product(
                sku="FRM-002",
                name="+TOPLAM(A1)",
                category="olta",
                quantity=5,
                min_threshold=1,
                unit_price=10.0,
            ),
            Product(
                sku="FRM-003",
                name="@cmd|' /C calc'!A0",
                category="olta",
                quantity=5,
                min_threshold=1,
                unit_price=10.0,
            ),
            Product(
                sku="FRM-004",
                name="Normal Ürün",
                category="-kampanya",
                quantity=5,
                min_threshold=1,
                unit_price=10.0,
            ),
        ):
            inventory.add_product(product)

        status, rows, _headers, _body = self.get_csv("/api/items.csv")

        self.assertEqual(status, 200)
        by_sku = {row[0]: row for row in rows[1:]}
        self.assertEqual(by_sku["FRM-001"][1], "'=SUM(A1:A9)")
        self.assertEqual(by_sku["FRM-002"][1], "'+TOPLAM(A1)")
        self.assertEqual(by_sku["FRM-003"][1], "'@cmd|' /C calc'!A0")
        self.assertEqual(by_sku["FRM-004"][2], "'-kampanya")
        # Sayısal hücreler ve normal metinler değişmeden kalır.
        self.assertEqual(by_sku["FRM-004"][1], "Normal Ürün")
        self.assertEqual(by_sku["FRM-001"][3], "5")
        self.assertEqual(by_sku["FRM-001"][5], "10.0")
        self.assertEqual(by_sku["OLT-001"][1], "Spin Olta 2.40m")

    # -- AC-03: dosya adı ----------------------------------------------
    def test_content_disposition_uses_stok_listesi_csv(self):
        _status, _rows, headers, _body = self.get_csv("/api/items.csv")

        disposition = headers.get("Content-Disposition", "")
        self.assertIn("attachment", disposition)
        self.assertIn(f'filename="{CSV_FILENAME}"', disposition)
        self.assertIn("stok-listesi.csv", disposition)

    # -- filtre paritesi: /api/items ile aynı sonuç ----------------------
    def test_default_csv_contains_all_products_like_items_endpoint(self):
        self.assertEqual(self.csv_skus("/api/items.csv"), self.items_skus("/api/items"))
        self.assertEqual(self.csv_skus("/api/items.csv"), SEEDED_SKUS)

    def test_category_and_name_filters_match_items_endpoint(self):
        cases = [
            "/api/items.csv?category=Canl%C4%B1%20Yem",
            "/api/items.csv?category=olta",
            "/api/items.csv?name=olta",
            "/api/items.csv?name=YEM",
            "/api/items.csv?category=kuru_yem&name=1kg",
            "/api/items.csv?category=olta&name=bulunmayan",
        ]
        for csv_path in cases:
            items_path = csv_path.replace("/api/items.csv", "/api/items")
            with self.subTest(path=csv_path):
                self.assertEqual(
                    self.csv_skus(csv_path),
                    self.items_skus(items_path),
                )

    def test_invalid_search_term_returns_400_validation_error_like_items(self):
        status, raw, _headers = self.raw_get("/api/items.csv?name=%20")

        self.assertEqual(status, 400)
        payload = json.loads(raw.decode("utf-8"))
        self.assertEqual(payload["code"], "validation_error")
        self.assertEqual(
            payload,
            json.loads(self.raw_get("/api/items?name=%20")[1].decode("utf-8")),
        )

    # -- only_critical --------------------------------------------------
    def test_only_critical_true_returns_critical_products_only(self):
        status, rows, _headers, _body = self.get_csv("/api/items.csv?only_critical=true")

        self.assertEqual(status, 200)
        self.assertEqual(rows[0], EXPECTED_HEADER)
        self.assertEqual([row[0] for row in rows[1:]], ["YEM-001"])
        self.assertEqual(
            rows[1], ["YEM-001", "Canlı Solucan", "canli_yem", "3", "10", "15.0"]
        )

    def test_only_critical_true_with_filters_combines_conditions(self):
        self.assertEqual(
            self.csv_skus("/api/items.csv?category=canli_yem&only_critical=true"),
            ["YEM-001"],
        )
        self.assertEqual(
            self.csv_skus("/api/items.csv?category=olta&only_critical=true"),
            [],
        )

    def test_only_critical_false_or_absent_returns_all_products(self):
        for query in ("", "?only_critical=false", "?only_critical=0", "?only_critical="):
            with self.subTest(query=query):
                self.assertEqual(self.csv_skus(f"/api/items.csv{query}"), SEEDED_SKUS)

    def test_only_critical_reflects_live_stock_changes(self):
        # YEM-001 kritik; +8 ile eşiğin üstüne çıkarılır ve CSV'den düşer.
        request = urllib.request.Request(
            f"http://{self.host}:{self.port}/api/items/YEM-001/adjust",
            data=json.dumps({"delta": 8}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.opener.open(request, timeout=5) as response:
            self.assertEqual(response.status, 200)

        self.assertEqual(self.csv_skus("/api/items.csv?only_critical=true"), [])

    # -- rota davranışı -------------------------------------------------
    def test_unknown_csv_subpath_returns_404_json(self):
        status, raw, headers = self.raw_get("/api/items.csv/yok")

        self.assertEqual(status, 404)
        self.assertEqual(json.loads(raw.decode("utf-8"))["code"], "not_found")
        self.assertIsNone(headers.get("Content-Disposition"))


class ItemsCsvHelperTests(unittest.TestCase):
    """CSV yardımcılarının birim testleri."""

    def test_build_items_csv_bytes_structure(self):
        products = seed_inventory().list_products()

        payload = build_items_csv(products)

        self.assertTrue(payload.startswith(UTF8_BOM))
        text = payload.decode("utf-8-sig")
        self.assertEqual(text.splitlines()[0], ";".join(CSV_COLUMNS))
        self.assertEqual(text.count("\r\n"), len(products) + 1)

    def test_build_items_csv_handles_empty_list(self):
        payload = build_items_csv([])

        expected = ";".join(CSV_COLUMNS) + "\r\n"
        self.assertEqual(payload, UTF8_BOM + expected.encode("utf-8"))

    def test_build_items_csv_quotes_cells_containing_delimiter(self):
        product = Product(
            sku="QUO-001",
            name='Olta; "süper" set',
            category="olta",
            quantity=1,
            min_threshold=0,
            unit_price=1.5,
        )

        rows = list(
            csv.reader(
                io.StringIO(build_items_csv([product]).decode("utf-8-sig")),
                delimiter=CSV_DELIMITER,
            )
        )

        self.assertEqual(rows[1][1], 'Olta; "süper" set')

    def test_sanitize_csv_cell_prefixes_only_dangerous_starts(self):
        self.assertEqual(sanitize_csv_cell("=1+1"), "'=1+1")
        self.assertEqual(sanitize_csv_cell("+TOPLAM"), "'+TOPLAM")
        self.assertEqual(sanitize_csv_cell("-5"), "'-5")
        self.assertEqual(sanitize_csv_cell("@user"), "'@user")
        self.assertEqual(sanitize_csv_cell("normal"), "normal")
        self.assertEqual(sanitize_csv_cell("a-b"), "a-b")
        self.assertEqual(sanitize_csv_cell(" =1+1"), " =1+1")
        self.assertEqual(sanitize_csv_cell(12), "12")
        self.assertEqual(sanitize_csv_cell(750.0), "750.0")
        self.assertEqual(sanitize_csv_cell(None), "")

    def test_parse_bool_flag(self):
        for value in ("true", "TRUE", " True ", "1", "yes", "on"):
            with self.subTest(value=value):
                self.assertTrue(parse_bool_flag(value))
        for value in (None, "", "false", "0", "hayir", "belki"):
            with self.subTest(value=value):
                self.assertFalse(parse_bool_flag(value))

    def test_csv_filename_constant(self):
        self.assertEqual(CSV_FILENAME, "stok-listesi.csv")
        self.assertEqual(CSV_DELIMITER, ";")


if __name__ == "__main__":
    unittest.main()

"""HTTP yöntemi ve istek doğrulama testleri (WI-0038 / F01).

Kapsam:
* Desteklenmeyen PUT/PATCH/DELETE istekleri 405 + ``Allow`` başlığı ve
  ``method_not_allowed`` kodlu JSON gövdesi döndürür.
* ``POST /api/items`` yalnızca boşluklardan oluşan SKU ve negatif
  ``unit_price`` için 400 ``validation_error`` döndürür.
* Baştaki/sondaki boşluklar geçerli SKU'da temizlenir (``'  YEM-900  '``).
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

from src.web_app import DEFAULT_HOST, ShopState, create_server  # noqa: E402

METHOD_NOT_ALLOWED_MESSAGE = "Bu HTTP metodu desteklenmiyor"
ALLOWED_METHODS = "GET, POST"


class WebAppValidationTests(unittest.TestCase):
    """Canlı sunucu üzerinde metot ve alan doğrulaması."""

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
        """İstek atar; (durum, JSON gövdesi, başlıklar) döndürür."""
        url = f"http://{self.host}:{self.port}{path}"
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=5) as response:
                body = response.read().decode("utf-8")
                return response.status, json.loads(body), response.headers
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            return exc.code, json.loads(body), exc.headers

    def item_skus(self) -> list[str]:
        _status, payload, _headers = self.request("GET", "/api/items")
        return [item["sku"] for item in payload["items"]]

    # -- 405: desteklenmeyen metotlar ----------------------------------
    def test_unsupported_methods_return_405_json_with_allow_header(self):
        for method in ("PUT", "PATCH", "DELETE"):
            for path in ("/api/items", "/api/items/OLT-001", "/api/health"):
                with self.subTest(method=method, path=path):
                    status, payload, headers = self.request(
                        method, path, payload={"sku": "X-1"}
                    )

                    self.assertEqual(status, 405)
                    self.assertEqual(
                        payload,
                        {
                            "error": METHOD_NOT_ALLOWED_MESSAGE,
                            "code": "method_not_allowed",
                        },
                    )
                    self.assertEqual(headers.get("Allow"), ALLOWED_METHODS)

    def test_unsupported_methods_do_not_mutate_inventory(self):
        before = self.item_skus()

        for method in ("PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                status, _payload, _headers = self.request(
                    method,
                    "/api/items",
                    payload={
                        "sku": "YENI-001",
                        "name": "Silinmemeli",
                        "category": "olta",
                    },
                )
                self.assertEqual(status, 405)

        self.assertEqual(self.item_skus(), before)

    # -- 400: alan doğrulaması -----------------------------------------
    def test_whitespace_only_sku_returns_400_validation_error(self):
        before = self.item_skus()

        status, payload, _headers = self.request(
            "POST",
            "/api/items",
            payload={
                "sku": "   \t  ",
                "name": "Boş SKU Ürünü",
                "category": "olta",
                "quantity": 1,
                "unit_price": 10.0,
            },
        )

        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "validation_error")
        self.assertIn("error", payload)
        self.assertEqual(self.item_skus(), before)

    def test_negative_unit_price_returns_400_validation_error(self):
        before = self.item_skus()

        status, payload, _headers = self.request(
            "POST",
            "/api/items",
            payload={
                "sku": "NEG-001",
                "name": "Negatif Fiyatlı Ürün",
                "category": "olta",
                "quantity": 2,
                "unit_price": -0.01,
            },
        )

        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "validation_error")
        self.assertIn("error", payload)
        self.assertEqual(self.item_skus(), before)

    # -- normalizasyon -------------------------------------------------
    def test_padded_valid_sku_is_normalized(self):
        status, payload, _headers = self.request(
            "POST",
            "/api/items",
            payload={
                "sku": "  YEM-900  ",
                "name": "Kedi Yemi 500g",
                "category": "kuru_yem",
                "quantity": 5,
                "min_threshold": 1,
                "unit_price": 45.0,
            },
        )

        self.assertEqual(status, 201)
        self.assertEqual(payload["item"]["sku"], "YEM-900")
        self.assertEqual(payload["item"]["name"], "Kedi Yemi 500g")
        self.assertEqual(payload["item"]["category"], "kuru_yem")
        self.assertEqual(payload["item"]["quantity"], 5)
        self.assertEqual(payload["item"]["unit_price"], 45.0)
        self.assertIn("YEM-900", self.item_skus())


if __name__ == "__main__":
    unittest.main()

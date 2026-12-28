"""Balık & Yem Dükkanı canlı web paneli (HTTP sunucu + UI + REST API).

Yalnızca Python standart kütüphanesi kullanılır ve mevcut ``src.inventory``
servisi HTTP üzerinden yayınlanır. Varsayılan bağlantı adresi bilinçli olarak
``127.0.0.1``'dir (tüm arayüzlere açılmaz).

Çalıştırma::

    python -m src.web_app --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Mapping, Optional, Sequence

from .errors import (
    DuplicateProductError,
    InsufficientStockError,
    ProductNotFoundError,
    ValidationError,
)
from .inventory import Inventory
from .models import Product

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 65536
ALLOWED_METHODS = "GET, POST"
METHOD_NOT_ALLOWED_MESSAGE = "Bu HTTP metodu desteklenmiyor"

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Balık &amp; Yem Dükkanı Paneli</title>
<style>
  :root {
    --bg: #2e2d2d; --panel: #3a3939; --soft: #454343; --line: #4f4c4c;
    --text: #f4f2f2; --muted: #b6b1b1; --magenta: #c03456; --magenta-soft: #d9557a;
  }
  * { box-sizing: border-box; }
  body { margin: 0; padding: 24px 16px 48px; background: var(--bg); color: var(--text);
    font-family: "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; line-height: 1.5; }
  .wrap { max-width: 1100px; margin: 0 auto; }
  header { display: flex; flex-wrap: wrap; gap: 12px; align-items: baseline;
    justify-content: space-between; margin-bottom: 20px; }
  h1 { font-size: 1.6rem; margin: 0; }
  h1 span { color: var(--magenta); }
  .subtitle { color: var(--muted); font-size: 0.9rem; }
  .kpis { display: grid; gap: 14px; margin-bottom: 20px;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); }
  .card { background: var(--panel); border: 1px solid var(--line);
    border-radius: 12px; padding: 16px 18px; }
  .kpi-label { color: var(--muted); font-size: 0.78rem; text-transform: uppercase;
    letter-spacing: 0.09em; }
  .kpi-value { font-size: 2rem; font-weight: 700; margin-top: 6px; }
  .kpi-critical .kpi-value { color: var(--magenta-soft); }
  .banner { border-radius: 10px; padding: 12px 16px; margin-bottom: 18px;
    border: 1px solid var(--magenta); background: rgba(192, 52, 86, 0.16);
    color: #ffd9e2; font-size: 0.92rem; }
  .banner[hidden] { display: none; }
  .panel { background: var(--panel); border: 1px solid var(--line);
    border-radius: 12px; padding: 18px; margin-bottom: 20px; }
  .panel h2 { margin: 0 0 14px; font-size: 1.05rem; }
  .table-scroll { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
  th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--line);
    white-space: nowrap; }
  th { color: var(--muted); font-size: 0.74rem; text-transform: uppercase;
    letter-spacing: 0.08em; }
  tbody tr:hover { background: var(--soft); }
  td.num, th.num { text-align: right; }
  .badge { display: inline-block; padding: 3px 10px; border-radius: 999px;
    font-size: 0.74rem; font-weight: 600; }
  .badge-ok { background: rgba(120, 200, 140, 0.16); color: #a9e0b6;
    border: 1px solid #4d8a5f; }
  .badge-critical { background: rgba(192, 52, 86, 0.22); color: #ffc2d2;
    border: 1px solid var(--magenta); }
  button { font: inherit; cursor: pointer; border-radius: 8px; border: 1px solid var(--line);
    background: var(--soft); color: var(--text); padding: 6px 12px; }
  button:hover { background: #545151; }
  button.primary { background: var(--magenta); border-color: var(--magenta);
    font-weight: 600; padding: 10px 18px; }
  button.primary:hover { background: var(--magenta-soft); }
  .adjust { display: flex; gap: 6px; }
  .adjust button { min-width: 40px; font-weight: 700; }
  form { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    align-items: end; }
  label { display: block; font-size: 0.76rem; color: var(--muted); margin-bottom: 4px;
    text-transform: uppercase; letter-spacing: 0.07em; }
  input { width: 100%; padding: 9px 11px; border-radius: 8px; border: 1px solid var(--line);
    background: var(--bg); color: var(--text); font: inherit; }
  input:focus { outline: 2px solid var(--magenta); outline-offset: -1px; }
  .empty { color: var(--muted); padding: 14px 4px; }
  footer { color: var(--muted); font-size: 0.78rem; text-align: center; }
  @media (max-width: 600px) {
    body { padding: 16px 12px 32px; }
    h1 { font-size: 1.3rem; }
    th, td { padding: 8px 9px; }
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Balık &amp; Yem <span>Dükkanı</span> Paneli</h1>
    <div class="subtitle" id="status">Canlı stok durumu yükleniyor…</div>
  </header>

  <div class="kpis">
    <div class="card">
      <div class="kpi-label">Toplam Ürün</div>
      <div class="kpi-value" id="kpi-total-products">-</div>
    </div>
    <div class="card">
      <div class="kpi-label">Toplam Stok</div>
      <div class="kpi-value" id="kpi-total-stock">-</div>
    </div>
    <div class="card kpi-critical">
      <div class="kpi-label">Kritik Stok</div>
      <div class="kpi-value" id="kpi-critical-stock">-</div>
    </div>
  </div>

  <div class="banner" id="error-banner" role="alert" hidden></div>

  <section class="panel">
    <h2>Ürün Listesi</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>SKU</th>
            <th>Ad</th>
            <th>Kategori</th>
            <th class="num">Adet</th>
            <th class="num">Min Eşik</th>
            <th class="num">Birim Fiyat</th>
            <th>Durum</th>
            <th>Stok Ayarı</th>
          </tr>
        </thead>
        <tbody id="items-body">
          <tr><td colspan="8" class="empty">Yükleniyor…</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <section class="panel">
    <h2>Yeniden Sipariş Listesi</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>SKU</th>
            <th>Ad</th>
            <th class="num">Adet</th>
            <th class="num">Min Eşik</th>
            <th class="num">Önerilen Adet</th>
          </tr>
        </thead>
        <tbody id="reorder-body">
          <tr><td colspan="5" class="empty">Yükleniyor…</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <section class="panel">
    <h2>Yeni Ürün Ekle</h2>
    <form id="product-form">
      <div>
        <label for="f-sku">SKU</label>
        <input id="f-sku" name="sku" placeholder="OLT-002" required />
      </div>
      <div>
        <label for="f-name">Ad</label>
        <input id="f-name" name="name" placeholder="Jig Olta 1.80m" required />
      </div>
      <div>
        <label for="f-category">Kategori</label>
        <input id="f-category" name="category" placeholder="olta" required />
      </div>
      <div>
        <label for="f-quantity">Adet</label>
        <input id="f-quantity" name="quantity" type="number" min="0" step="1" value="0" />
      </div>
      <div>
        <label for="f-threshold">Min Eşik</label>
        <input id="f-threshold" name="min_threshold" type="number" min="0" step="1" value="0" />
      </div>
      <div>
        <label for="f-price">Birim Fiyat</label>
        <input id="f-price" name="unit_price" type="number" min="0" step="0.01" value="0" />
      </div>
      <div>
        <button class="primary" type="submit">Ürünü Kaydet</button>
      </div>
    </form>
  </section>

  <footer>Balık &amp; Yem Dükkanı · yerel stok paneli</footer>
</div>

<script>
(function () {
  "use strict";

  var banner = document.getElementById("error-banner");
  var statusLine = document.getElementById("status");
  var itemsBody = document.getElementById("items-body");
  var reorderBody = document.getElementById("reorder-body");
  var form = document.getElementById("product-form");

  function showError(message) {
    banner.textContent = message;
    banner.hidden = false;
  }

  function clearError() {
    banner.textContent = "";
    banner.hidden = true;
  }

  function escapeHtml(value) {
    return String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function formatPrice(value) {
    return Number(value).toFixed(2) + " TL";
  }

  function requestJson(url, options) {
    return fetch(url, options).then(function (response) {
      return response.json().then(function (payload) {
        if (!response.ok) {
          throw new Error(payload.error || "İstek başarısız oldu");
        }
        return payload;
      });
    });
  }

  function renderSummary(summary) {
    document.getElementById("kpi-total-products").textContent = summary.total_products;
    document.getElementById("kpi-total-stock").textContent = summary.total_stock;
    document.getElementById("kpi-critical-stock").textContent = summary.critical_stock;
  }

  function renderRows(items) {
    if (!items.length) {
      itemsBody.innerHTML =
        '<tr><td colspan="8" class="empty">Henüz ürün yok.</td></tr>';
      return;
    }
    itemsBody.innerHTML = items.map(function (item) {
      var badge = item.is_critical
        ? '<span class="badge badge-critical">Kritik Stok</span>'
        : '<span class="badge badge-ok">Yeterli</span>';
      return "<tr>" +
        "<td><strong>" + escapeHtml(item.sku) + "</strong></td>" +
        "<td>" + escapeHtml(item.name) + "</td>" +
        "<td>" + escapeHtml(item.category) + "</td>" +
        '<td class="num">' + item.quantity + "</td>" +
        '<td class="num">' + item.min_threshold + "</td>" +
        '<td class="num">' + formatPrice(item.unit_price) + "</td>" +
        "<td>" + badge + "</td>" +
        '<td><div class="adjust">' +
        '<button type="button" data-sku="' + escapeHtml(item.sku) +
        '" data-delta="-1" title="Stok çıkışı">-1</button>' +
        '<button type="button" data-sku="' + escapeHtml(item.sku) +
        '" data-delta="1" title="Stok girişi">+1</button>' +
        "</div></td></tr>";
    }).join("");
  }

  function renderReorder(rows) {
    if (!rows.length) {
      reorderBody.innerHTML =
        '<tr><td colspan="5" class="empty">Öneri yok</td></tr>';
      return;
    }
    reorderBody.innerHTML = rows.map(function (row) {
      return "<tr>" +
        "<td><strong>" + escapeHtml(row.sku) + "</strong></td>" +
        "<td>" + escapeHtml(row.name) + "</td>" +
        '<td class="num">' + row.quantity + "</td>" +
        '<td class="num">' + row.min_threshold + "</td>" +
        '<td class="num">' + row.suggested_quantity + "</td>" +
        "</tr>";
    }).join("");
  }

  function refresh() {
    return Promise.all([
      requestJson("/api/items"),
      requestJson("/api/reorder")
    ]).then(function (results) {
      var payload = results[0];
      renderSummary(payload.summary);
      renderRows(payload.items);
      renderReorder(results[1]);
      statusLine.textContent = "Son güncelleme: " + new Date().toLocaleTimeString("tr-TR");
    });
  }

  function adjustStock(sku, delta) {
    clearError();
    return requestJson("/api/items/" + encodeURIComponent(sku) + "/adjust", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ delta: delta })
    }).then(refresh).catch(function (error) { showError(error.message); });
  }

  itemsBody.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-delta]");
    if (!button) { return; }
    adjustStock(button.getAttribute("data-sku"), Number(button.getAttribute("data-delta")));
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    clearError();
    var data = new FormData(form);
    var payload = {
      sku: String(data.get("sku") || "").trim(),
      name: String(data.get("name") || "").trim(),
      category: String(data.get("category") || "").trim(),
      quantity: Number(data.get("quantity") || 0),
      min_threshold: Number(data.get("min_threshold") || 0),
      unit_price: Number(data.get("unit_price") || 0)
    };
    requestJson("/api/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    }).then(function () {
      form.reset();
      return refresh();
    }).catch(function (error) { showError(error.message); });
  });

  refresh().catch(function (error) {
    showError("Panel verisi alınamadı: " + error.message);
  });
})();
</script>
</body>
</html>
"""


# ----------------------------------------------------------------------
# Örnek dükkan verisi
# ----------------------------------------------------------------------
def seed_inventory() -> Inventory:
    """Dört örnek balık malzemeleri/yem ürünü içeren başlangıç envanteri."""
    inventory = Inventory()
    for product in (
        Product(
            sku="OLT-001",
            name="Spin Olta 2.40m",
            category="olta",
            quantity=12,
            min_threshold=4,
            unit_price=750.0,
        ),
        Product(
            sku="MIS-001",
            name="Misina 0.30mm 100m",
            category="misina",
            quantity=8,
            min_threshold=5,
            unit_price=120.0,
        ),
        Product(
            sku="YEM-001",
            name="Canlı Solucan",
            category="canli_yem",
            quantity=3,
            min_threshold=10,
            unit_price=15.0,
        ),
        Product(
            sku="YEM-002",
            name="Kuru Yem 1kg",
            category="kuru_yem",
            quantity=25,
            min_threshold=5,
            unit_price=90.0,
        ),
    ):
        inventory.add_product(product)
    return inventory


def serialize_product(product: Product) -> dict[str, Any]:
    """Ürünü JSON uyumlu sözlüğe çevirir (kritik stok bilgisi dahil)."""
    data = product.to_dict()
    data["is_critical"] = product.is_critical
    return data


def build_reorder_suggestions(inventory: Inventory) -> list[dict[str, Any]]:
    """Kritik stoktaki ürünler için sipariş önerisi satırları üretir.

    Yalnızca mevcut ``critical_stock_products()`` kuralı kullanılır.
    Öneri miktarı ``max(1, 2 * min_threshold - quantity)`` olarak hesaplanır.
    Sıralama: öneri miktarı azalan, eşitlikte SKU artan.
    """
    rows = [
        {
            "sku": product.sku,
            "name": product.name,
            "quantity": product.quantity,
            "min_threshold": product.min_threshold,
            "suggested_quantity": max(
                1, 2 * product.min_threshold - product.quantity
            ),
        }
        for product in inventory.critical_stock_products()
    ]
    rows.sort(key=lambda row: (-row["suggested_quantity"], row["sku"]))
    return rows


def build_summary(inventory: Inventory) -> dict[str, Any]:
    """Panel KPI özeti: ürün sayısı, toplam stok ve kritik stok sayısı."""
    products = inventory.list_products()
    critical = [product for product in products if product.is_critical]
    return {
        "total_products": len(products),
        "total_stock": sum(product.quantity for product in products),
        "critical_stock": len(critical),
        "critical_skus": [product.sku for product in critical],
        "total_stock_value": round(
            sum(product.quantity * product.unit_price for product in products), 2
        ),
    }


def build_category_summary(inventory: Inventory) -> list[dict[str, Any]]:
    """Kategori bazında stok özeti (kategori adına göre sıralı).

    Her kategori için ``category``, ``product_count``, ``total_quantity`` ve
    ``critical_stock_count`` alanları döner. Bütün ürünler sayılır; kritik stok
    tanımı için depodaki mevcut ``Product.is_critical`` kuralı kullanılır.
    """
    buckets: dict[str, dict[str, Any]] = {}
    for product in inventory.list_products():
        bucket = buckets.setdefault(
            product.category,
            {
                "category": product.category,
                "product_count": 0,
                "total_quantity": 0,
                "critical_stock_count": 0,
            },
        )
        bucket["product_count"] += 1
        bucket["total_quantity"] += product.quantity
        if product.is_critical:
            bucket["critical_stock_count"] += 1
    return [buckets[category] for category in sorted(buckets)]


# ----------------------------------------------------------------------
# CSV dışa aktarma (Excel uyumlu: ';' ayırıcı + UTF-8 BOM)
# ----------------------------------------------------------------------
CSV_FILENAME = "stok-listesi.csv"
CSV_CONTENT_TYPE = "text/csv; charset=utf-8"
CSV_COLUMNS = ("sku", "name", "category", "quantity", "min_threshold", "unit_price")
CSV_DELIMITER = ";"
CSV_LINE_TERMINATOR = "\r\n"
UTF8_BOM = b"\xef\xbb\xbf"
# Excel'de formül olarak yorumlanabilecek hücre başlangıçları.
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")
_TRUE_FLAG_VALUES = frozenset({"true", "1", "yes", "on", "evet"})


def parse_bool_flag(value: Optional[str]) -> bool:
    """Sorgu parametresini mantıksal bayrağa çevirir (yalnızca açıkça doğruysa)."""
    if value is None:
        return False
    return value.strip().lower() in _TRUE_FLAG_VALUES


def sanitize_csv_cell(value: Any) -> str:
    """Hücre metnini CSV'ye yazılacak biçime getirir (formül enjeksiyonu koruması).

    ``=``, ``+``, ``-`` veya ``@`` ile başlayan metin hücrelerinin başına tek
    tırnak (``'``) eklenir; böylece Excel hücreyi formül olarak çalıştırmaz.
    """
    text = "" if value is None else str(value)
    if text[:1] in CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def build_items_csv(products: Sequence[Product]) -> bytes:
    """Ürün listesini Excel uyumlu CSV baytlarına (UTF-8 BOM + ';') çevirir."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(
        buffer,
        delimiter=CSV_DELIMITER,
        lineterminator=CSV_LINE_TERMINATOR,
        quoting=csv.QUOTE_MINIMAL,
    )
    writer.writerow(CSV_COLUMNS)
    for product in products:
        data = product.to_dict()
        writer.writerow([sanitize_csv_cell(data[column]) for column in CSV_COLUMNS])
    return UTF8_BOM + buffer.getvalue().encode("utf-8")


class ShopState:
    """Sunucu durumu: envanter ve eşzamanlı erişim kilidi."""

    def __init__(self, inventory: Optional[Inventory] = None) -> None:
        self.inventory = inventory if inventory is not None else seed_inventory()
        self.lock = threading.Lock()


class ShopServer(ThreadingHTTPServer):
    """Envanter durumunu taşıyan çok iş parçacıklı HTTP sunucusu."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        state: Optional[ShopState] = None,
    ) -> None:
        self.state = state if state is not None else ShopState()
        super().__init__(server_address, ShopRequestHandler)


def product_from_payload(payload: Mapping[str, Any]) -> Product:
    """İstek gövdesinden doğrulanmış Product üretir."""
    return Product(
        sku=payload.get("sku"),
        name=payload.get("name"),
        category=payload.get("category"),
        quantity=payload.get("quantity", 0),
        min_threshold=payload.get("min_threshold", 0),
        unit_price=payload.get("unit_price", 0.0),
    )


class ShopRequestHandler(BaseHTTPRequestHandler):
    """Panel HTML'i ve JSON REST uç noktalarını sunar."""

    server_version = "BalikYemPanel/1.0"
    quiet = True

    # -- yardımcılar ---------------------------------------------------
    @property
    def state(self) -> ShopState:
        state: Optional[ShopState] = getattr(self.server, "state", None)
        if state is None:
            raise RuntimeError("Sunucu durumu başlatılmamış")
        return state

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """İstek loglarını varsayılan olarak susturur."""
        if not self.quiet:
            super().log_message(format, *args)

    def _send_body(
        self,
        status: int,
        content_type: str,
        body: bytes,
        extra_headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(
        self,
        status: int,
        payload: Any,
        extra_headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_body(
            status, "application/json; charset=utf-8", body, extra_headers
        )

    def _send_error_json(self, status: int, code: str, message: str) -> None:
        self._send_json(status, {"error": message, "code": code})

    def _read_json_body(self) -> dict[str, Any]:
        """İstek gövdesini JSON nesnesi olarak okur; hatalarda ValidationError."""
        raw_length = self.headers.get("Content-Length", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError:
            raise ValidationError("Content-Length başlığı geçersiz") from None
        if length <= 0:
            raise ValidationError("İstek gövdesi boş olamaz")
        if length > MAX_BODY_BYTES:
            raise ValidationError("İstek gövdesi çok büyük")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValidationError("Gövde geçerli bir JSON değil") from None
        if not isinstance(data, dict):
            raise ValidationError("JSON gövdesi bir nesne olmalıdır")
        return data

    @staticmethod
    def _normalized_path(raw_path: str) -> tuple[str, str]:
        parsed = urllib.parse.urlsplit(raw_path)
        path = parsed.path.rstrip("/") or "/"
        return path, parsed.query

    def _drain_body(self) -> None:
        """Desteklenmeyen metotlarda gövdeyi tüketir (bağlantıyı temiz kapatmak için)."""
        raw_length = self.headers.get("Content-Length", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError:
            return
        if 0 < length <= MAX_BODY_BYTES:
            self.rfile.read(length)

    def _send_method_not_allowed(self) -> None:
        """Desteklenmeyen HTTP metotları için 405 + Allow başlığı döner."""
        self._drain_body()
        self._send_json(
            405,
            {"error": METHOD_NOT_ALLOWED_MESSAGE, "code": "method_not_allowed"},
            extra_headers={"Allow": ALLOWED_METHODS},
        )

    # -- HTTP metodları ------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        path, query = self._normalized_path(self.path)

        if path in ("/", "/index.html"):
            self._send_body(200, "text/html; charset=utf-8", DASHBOARD_HTML.encode("utf-8"))
            return

        if path == "/api/health":
            self._send_json(200, {"status": "ok"})
            return

        if path == "/api/items":
            self._handle_list_items(query)
            return

        if path == "/api/reorder":
            self._handle_reorder()
            return

        if path == "/api/categories/summary":
            self._handle_category_summary()
            return

        if path == "/api/items.csv":
            self._handle_items_csv(query)
            return

        self._send_error_json(404, "not_found", "Kaynak bulunamadı")

    def do_POST(self) -> None:  # noqa: N802
        path, _query = self._normalized_path(self.path)

        if path == "/api/items":
            self._handle_create_item()
            return

        parts = [urllib.parse.unquote(part) for part in path.split("/") if part]
        if (
            len(parts) == 4
            and parts[0] == "api"
            and parts[1] == "items"
            and parts[3] == "adjust"
        ):
            self._handle_adjust_stock(parts[2])
            return

        self._send_error_json(404, "not_found", "Kaynak bulunamadı")

    def do_PUT(self) -> None:  # noqa: N802
        self._send_method_not_allowed()

    def do_PATCH(self) -> None:  # noqa: N802
        self._send_method_not_allowed()

    def do_DELETE(self) -> None:  # noqa: N802
        self._send_method_not_allowed()

    # -- uç noktalar ---------------------------------------------------
    @staticmethod
    def _query_params(query: str) -> dict[str, Optional[str]]:
        """Sorgu dizesini ilk değerleriyle sözlüğe çevirir."""
        params = urllib.parse.parse_qs(query)
        return {
            key: (values or [None])[0]
            for key, values in params.items()
        }

    @staticmethod
    def _filtered_products(
        inventory: Inventory,
        category: Optional[str],
        name: Optional[str],
    ) -> list[Product]:
        """Panel listesi ve CSV indirmenin ortak ürün seçimi.

        Mevcut ``Inventory.search`` araması kullanılır; filtre yoksa tüm
        ürünler döner (``/api/items`` ile birebir aynı davranış).
        """
        if category or name:
            return inventory.search(category=category, name=name)
        return inventory.list_products()

    def _handle_list_items(self, query: str) -> None:
        params = self._query_params(query)
        category = params.get("category")
        name = params.get("name")
        try:
            with self.state.lock:
                products = self._filtered_products(self.state.inventory, category, name)
                summary = build_summary(self.state.inventory)
        except ValidationError as exc:
            self._send_error_json(400, "validation_error", str(exc))
            return
        self._send_json(
            200,
            {
                "items": [serialize_product(product) for product in products],
                "summary": summary,
            },
        )

    def _handle_reorder(self) -> None:
        with self.state.lock:
            suggestions = build_reorder_suggestions(self.state.inventory)
        self._send_json(200, suggestions)

    def _handle_category_summary(self) -> None:
        with self.state.lock:
            categories = build_category_summary(self.state.inventory)
        self._send_json(200, {"categories": categories})

    def _handle_items_csv(self, query: str) -> None:
        """GET /api/items.csv: filtrelenmiş ürün listesini CSV olarak indirir."""
        params = self._query_params(query)
        category = params.get("category")
        name = params.get("name")
        only_critical = parse_bool_flag(params.get("only_critical"))
        try:
            with self.state.lock:
                products = self._filtered_products(self.state.inventory, category, name)
                if only_critical:
                    products = [
                        product for product in products if product.is_critical
                    ]
                body = build_items_csv(products)
        except ValidationError as exc:
            self._send_error_json(400, "validation_error", str(exc))
            return
        self._send_body(
            200,
            CSV_CONTENT_TYPE,
            body,
            {"Content-Disposition": f'attachment; filename="{CSV_FILENAME}"'},
        )

    def _handle_create_item(self) -> None:
        try:
            payload = self._read_json_body()
            product = product_from_payload(payload)
            with self.state.lock:
                created = self.state.inventory.add_product(product)
                summary = build_summary(self.state.inventory)
        except DuplicateProductError as exc:
            self._send_error_json(400, "duplicate_product", str(exc))
            return
        except ValidationError as exc:
            self._send_error_json(400, "validation_error", str(exc))
            return
        self._send_json(
            201, {"item": serialize_product(created), "summary": summary}
        )

    def _handle_adjust_stock(self, sku: str) -> None:
        try:
            payload = self._read_json_body()
            delta = payload.get("delta")
            if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
                raise ValidationError("delta sıfır olmayan bir tam sayı olmalıdır")
            note = str(payload.get("note") or "web paneli")
            with self.state.lock:
                inventory = self.state.inventory
                if not inventory.has_product(sku):
                    raise ProductNotFoundError(sku)
                if delta > 0:
                    movement = inventory.stock_in(sku, delta, note=note)
                else:
                    movement = inventory.stock_out(sku, -delta, note=note)
                product = inventory.get_product(sku)
                summary = build_summary(inventory)
        except ProductNotFoundError as exc:
            self._send_error_json(404, "product_not_found", str(exc))
            return
        except InsufficientStockError as exc:
            self._send_error_json(400, "insufficient_stock", str(exc))
            return
        except ValidationError as exc:
            self._send_error_json(400, "validation_error", str(exc))
            return
        self._send_json(
            200,
            {
                "item": serialize_product(product),
                "movement": movement.to_dict(),
                "summary": summary,
            },
        )


# ----------------------------------------------------------------------
# Sunucu yaşam döngüsü ve CLI
# ----------------------------------------------------------------------
def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    state: Optional[ShopState] = None,
) -> ShopServer:
    """ThreadingHTTPServer örneği oluşturur (port=0 ile geçici port)."""
    return ShopServer((host, port), state)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.web_app",
        description="Balık & Yem Dükkanı canlı stok paneli (HTTP + REST API)",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help=f"Bağlanılacak adres (varsayılan: {DEFAULT_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Dinlenecek port (varsayılan: {DEFAULT_PORT})",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if not 0 <= args.port <= 65535:
        raise SystemExit(f"Geçersiz port: {args.port}")
    server = create_server(args.host, args.port)
    host, port = server.server_address[0], server.server_address[1]
    print(f"Balık & Yem paneli çalışıyor: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatılıyor...")
    finally:
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


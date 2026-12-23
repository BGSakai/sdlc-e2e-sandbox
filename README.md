# SDLC E2E Sandbox

Ithinka SDLC E2E test deposu.

## Balık Malzemeleri ve Yem Dükkanı Stok Takip Uygulaması (F01 / WI-0034)

Küçük bir balık malzemeleri ve yem dükkanı için ürün kaydı, stok giriş/çıkış
hareketi, kritik stok eşiği uyarısı ve kategori/isim bazlı arama yapan,
harici bağımlılık içermeyen saf Python 3 modüler uygulama.

### Dizin Yapısı

- `src/models.py` — `Product` ve `StockMovement` veri modelleri (doğrulama dahil)
- `src/inventory.py` — `Inventory` stok servisi (CRUD, hareketler, kritik eşik, arama)
- `src/errors.py` — alan hataları (`ValidationError`, `ProductNotFoundError`, ...)
- `src/__init__.py` — paket dışa aktarımları
- `tests/test_models.py` — model doğrulama birim testleri
- `tests/test_inventory.py` — servis, hareket, kritik eşik ve arama testleri

### Kullanım Örneği

```python
from src import Inventory, Product

inventory = Inventory()
inventory.add_product(
    Product(sku="OLT-001", name="Spin Olta 2.40m", category="olta",
            quantity=10, min_threshold=3, unit_price=750.0)
)
inventory.stock_in("OLT-001", 5, note="Tedarikçi teslimatı")
inventory.stock_out("OLT-001", 12, note="Satış")   # kritik seviyeye düşer

inventory.critical_stock_products()        # kritik ürünler
inventory.search_by_category("Canlı Yem")  # kategori araması
inventory.search_by_name("olta")           # isim araması
inventory.search(category="olta", name="spin")
inventory.movements("OLT-001")             # hareket geçmişi
```

### İş Kuralları

- SKU büyük harfe, kategori `snake_case` kanonik forma (`"Canlı Yem"` -> `canli_yem`) çevrilir.
- Miktar yalnızca stok giriş/çıkış hareketleri ile değişir; `update_product`
  miktar parametresi kabul etmez.
- Negatif stok engellenir: mevcut miktardan fazla çıkış `InsufficientStockError` verir.
- Kritik stok uyarısı: `quantity <= min_threshold` (stok sıfır ise her zaman kritik).
- Arama ve SKU karşılaştırmaları büyük/küçük harf ve Türkçe karakter duyarsızdır.
- Tüm veriler bellek içinde tutulur; `to_dict()` / `from_dict()` ile JSON uyumlu
  anlık görüntü alınabilir. PII/KVKK verisi işlenmez.

### Testler

```bash
python -m unittest discover -v
```

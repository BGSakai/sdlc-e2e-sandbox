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
inventory.products_in_price_range(100, 800) # fiyat aralığı (sınırlar dahil)
inventory.products_in_price_range(100)      # üst sınır yok (max_price=None)
inventory.products_in_price_range(5000, 6000)  # eşleşme yok -> []
inventory.movements("OLT-001")             # hareket geçmişi
```

### İş Kuralları

- SKU büyük harfe, kategori `snake_case` kanonik forma (`"Canlı Yem"` -> `canli_yem`) çevrilir.
- Miktar yalnızca stok giriş/çıkış hareketleri ile değişir; `update_product`
  miktar parametresi kabul etmez.
- Negatif stok engellenir: mevcut miktardan fazla çıkış `InsufficientStockError` verir.
- Kritik stok uyarısı: `quantity <= min_threshold` (stok sıfır ise her zaman kritik).
- Arama ve SKU karşılaştırmaları büyük/küçük harf ve Türkçe karakter duyarsızdır.
- `products_in_price_range(min_price, max_price=None)` birim fiyatı sınırlar dahil
  aralıkta kalan ürünleri önce fiyata, eşitlikte `fold_text` ile ada göre artan
  sıralar; `max_price` verilmezse üst sınır uygulanmaz. Ters aralık, negatif,
  sayısal olmayan, NaN veya sonsuz sınırlar `ValueError` verir, eşleşme yoksa
  boş liste döner.
- Tüm veriler bellek içinde tutulur; `to_dict()` / `from_dict()` ile JSON uyumlu
  anlık görüntü alınabilir. PII/KVKK verisi işlenmez.

## Kargo Ücreti Hesaplama Modülü (F01 / WI-0041)

Sipariş ağırlığı ve sepet tutarına göre kargo ücretini hesaplayan küçük,
bağımsız modül. Yalnızca standart kütüphane kullanılır, para hesapları
`Decimal` üzerinden yapılır.

- `src/shipping_fee.py` — `calculate_shipping_fee`, `billable_extra_kg`, `is_free_shipping`
- `tests/test_shipping_fee.py` — kargo ücreti birim testleri

### Kullanım Örneği

```python
from src.shipping_fee import calculate_shipping_fee, is_free_shipping

calculate_shipping_fee(6.4, 499.99)  # Decimal('65.90')
calculate_shipping_fee(6.4, 500)     # Decimal('0.00')  (ücretsiz kargo)
is_free_shipping(500)                # True
```

### İş Kuralları

- 0-5 kg (5 kg dahil) arası taban kargo ücreti **49,90 TL**.
- 5 kg üstündeki her tam kilo için **8,00 TL** ek ücret; küsuratlı kilolar
  yukarı tam kiloya yuvarlanır (6,4 kg -> 2 ek kilo -> 65,90 TL).
- Sepet tutarı **500,00 TL** ve üzerindeyse kargo **ücretsizdir (0,00 TL)**;
  49,90 TL taban yalnızca ücretli siparişlerde geçerlidir.
- Ücretsiz kargo dışındaki her siparişten en az 49,90 TL kargo alınır.
- Sonuç iki ondalık basamağa yuvarlanmış `Decimal` olarak döner; negatif veya
  sayısal olmayan girdiler `ValueError` verir.

### Testler

```bash
python -m unittest discover -v
```

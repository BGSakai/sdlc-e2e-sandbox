"""Stok servisi: ürün yönetimi, stok hareketleri, kritik eşik ve arama.

Tüm veriler bellek içinde tutulur; harici bağımlılık veya dış servis
kullanılmaz. Modül saf Python 3 standart kütüphanesi ile çalışır.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Iterable, Mapping, Optional

from .errors import (
    DuplicateProductError,
    InsufficientStockError,
    ProductNotFoundError,
    ValidationError,
)
from .models import (
    MOVEMENT_IN,
    MOVEMENT_OUT,
    Product,
    StockMovement,
    fold_text,
    normalize_category,
    normalize_sku,
    validate_positive_int,
)

# "En değerli ürünler" listesinin döndüreceği azami ürün sayısı.
TOP_VALUE_LIMIT = 3


class Inventory:
    """Balık malzemeleri ve yem dükkanı için stok takip servisi."""

    def __init__(self, products: Optional[Iterable[Product]] = None) -> None:
        self._products: dict[str, Product] = {}
        self._movements: list[StockMovement] = []
        self._movement_counter = 0
        for product in products or []:
            self.add_product(product)

    # ------------------------------------------------------------------
    # Ürün yönetimi (CRUD)
    # ------------------------------------------------------------------
    def add_product(self, product: Product) -> Product:
        """Yeni ürün kaydeder; aynı SKU varsa hata verir."""
        if not isinstance(product, Product):
            raise ValidationError("Yalnızca Product nesnesi eklenebilir")
        if product.sku in self._products:
            raise DuplicateProductError(product.sku)
        self._products[product.sku] = product
        return product

    def get_product(self, sku: str) -> Product:
        """SKU ile ürün getirir; yoksa ProductNotFoundError fırlatır."""
        key = normalize_sku(sku)
        try:
            return self._products[key]
        except KeyError:
            raise ProductNotFoundError(key) from None

    def has_product(self, sku: str) -> bool:
        """SKU kayıtlı mı?"""
        try:
            key = normalize_sku(sku)
        except ValidationError:
            return False
        return key in self._products

    def update_product(
        self,
        sku: str,
        *,
        name: Optional[str] = None,
        category: Optional[str] = None,
        min_threshold: Optional[int] = None,
        unit_price: Optional[float] = None,
        quantity: Optional[int] = None,
    ) -> Product:
        """Ürün alanlarını günceller.

        Miktar bilinçli olarak güncellenemez; stok yalnızca giriş/çıkış
        hareketleri ile değişir. Güncelleme atomiktir: doğrulama hatasında
        mevcut kayıt bozulmaz.
        """
        if quantity is not None:
            raise ValidationError(
                "quantity yalnızca stok giriş/çıkış hareketleri ile değiştirilebilir"
            )
        current = self.get_product(sku)
        updated = Product(
            sku=current.sku,
            name=current.name if name is None else name,
            category=current.category if category is None else category,
            quantity=current.quantity,
            min_threshold=(
                current.min_threshold if min_threshold is None else min_threshold
            ),
            unit_price=current.unit_price if unit_price is None else unit_price,
        )
        self._products[updated.sku] = updated
        return updated

    def remove_product(self, sku: str) -> Product:
        """Ürünü kayıtlardan siler (hareket geçmişi korunur)."""
        key = normalize_sku(sku)
        try:
            return self._products.pop(key)
        except KeyError:
            raise ProductNotFoundError(key) from None

    def list_products(self) -> list[Product]:
        """Tüm ürünleri SKU sırasına göre döndürür."""
        return sorted(self._products.values(), key=lambda product: product.sku)

    # ------------------------------------------------------------------
    # Stok hareketleri
    # ------------------------------------------------------------------
    def stock_in(
        self,
        sku: str,
        quantity: int,
        note: str = "",
        timestamp: Optional[datetime] = None,
    ) -> StockMovement:
        """Stok girişi yapar ve hareketi kaydeder."""
        product = self.get_product(sku)
        qty = validate_positive_int(quantity, "quantity")
        product.quantity += qty
        return self._record_movement(product.sku, MOVEMENT_IN, qty, note, timestamp)

    def stock_out(
        self,
        sku: str,
        quantity: int,
        note: str = "",
        timestamp: Optional[datetime] = None,
    ) -> StockMovement:
        """Stok çıkışı yapar; mevcut miktar yetersizse hata verir."""
        product = self.get_product(sku)
        qty = validate_positive_int(quantity, "quantity")
        if qty > product.quantity:
            raise InsufficientStockError(product.sku, qty, product.quantity)
        product.quantity -= qty
        return self._record_movement(product.sku, MOVEMENT_OUT, qty, note, timestamp)

    def movements(self, sku: Optional[str] = None) -> list[StockMovement]:
        """Hareket geçmişini (isteğe bağlı SKU filtresiyle) döndürür."""
        if sku is None:
            return list(self._movements)
        key = normalize_sku(sku)
        return [movement for movement in self._movements if movement.sku == key]

    # ------------------------------------------------------------------
    # Kritik stok eşiği
    # ------------------------------------------------------------------
    def critical_stock_products(self) -> list[Product]:
        """Mevcut miktarı kritik eşiğe eşit veya altında olan ürünler."""
        return [product for product in self.list_products() if product.is_critical]

    def critical_stock_sku_list(self) -> list[str]:
        """Kritik ürünlerin SKU listesi (raporlama için kısayol)."""
        return [product.sku for product in self.critical_stock_products()]

    # ------------------------------------------------------------------
    # Değer sıralaması
    # ------------------------------------------------------------------
    def top_value_products(self) -> list[Product]:
        """[E2E-DERS-7] Stoktaki en değerli ürünleri büyükten küçüğe döndürür.

        Liste en fazla ``TOP_VALUE_LIMIT`` (3) ürün içerir. Toplam değer,
        ``Decimal(str(unit_price)) * Decimal(quantity)`` ile hesaplanır
        (yuvarlama yapılmaz). Adedi sıfır olan ürünler listeye girmez.
        Değeri eşit ürünlerde SKU alfabetik artan sıra belirler. Uygun ürün
        sayısı limitten azsa mevcut uygun ürünlerin tamamı döner; hiç uygun
        ürün yoksa boş liste döner.
        """
        valued: list[tuple[Decimal, str, Product]] = []
        for product in self.list_products():
            if product.quantity <= 0:
                continue
            total_value = Decimal(str(product.unit_price)) * Decimal(product.quantity)
            valued.append((total_value, product.sku, product))
        valued.sort(key=lambda item: (-item[0], item[1]))
        return [product for _, _, product in valued[:TOP_VALUE_LIMIT]]

    # ------------------------------------------------------------------
    # Arama
    # ------------------------------------------------------------------
    def search_by_category(self, category: str) -> list[Product]:
        """Kategoriye tam eşleşen ürünleri döndürür (büyük/küçük harf duyarsız)."""
        target = normalize_category(category)
        return [
            product
            for product in self.list_products()
            if product.category == target
        ]

    def search_by_name(self, name: str) -> list[Product]:
        """Ürün adı içinde geçen ifadeye göre (duyarsız) arama yapar."""
        if not isinstance(name, str) or not name.strip():
            raise ValidationError("Arama ifadesi boş olamaz")
        needle = fold_text(name.strip())
        return [
            product
            for product in self.list_products()
            if needle in fold_text(product.name)
        ]

    def search(
        self,
        *,
        category: Optional[str] = None,
        name: Optional[str] = None,
        sku: Optional[str] = None,
    ) -> list[Product]:
        """Kategori, isim ve/veya SKU filtrelerini birlikte uygular."""
        results = self.list_products()
        if category is not None:
            target = normalize_category(category)
            results = [
                product for product in results if product.category == target
            ]
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                raise ValidationError("Arama ifadesi boş olamaz")
            needle = fold_text(name.strip())
            results = [
                product for product in results if needle in fold_text(product.name)
            ]
        if sku is not None:
            key = normalize_sku(sku)
            results = [product for product in results if product.sku == key]
        return results

    # ------------------------------------------------------------------
    # Serileştirme (JSON uyumlu bellek içi veri yapıları)
    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Envanterin JSON uyumlu anlık görüntüsü."""
        return {
            "products": [product.to_dict() for product in self.list_products()],
            "movements": [movement.to_dict() for movement in self._movements],
            "movement_counter": self._movement_counter,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Inventory":
        """Sözlükten envanter oluşturur."""
        if not isinstance(data, Mapping):
            raise ValidationError("Envanter verisi sözlük olmalıdır")
        inventory = cls()
        for raw_product in data.get("products", []):
            inventory.add_product(Product.from_dict(raw_product))
        for raw_movement in data.get("movements", []):
            inventory._movements.append(StockMovement.from_dict(raw_movement))
        inventory._movement_counter = max(
            inventory._movement_counter,
            int(data.get("movement_counter", 0) or 0),
            len(inventory._movements),
        )
        return inventory

    # ------------------------------------------------------------------
    # Dahili yardımcılar
    # ------------------------------------------------------------------
    def _record_movement(
        self,
        sku: str,
        movement_type: str,
        quantity: int,
        note: str,
        timestamp: Optional[datetime] = None,
    ) -> StockMovement:
        self._movement_counter += 1
        movement_id = f"MOV-{self._movement_counter:06d}"
        created_at = timestamp or datetime.now(timezone.utc)
        movement = StockMovement(
            movement_id=movement_id,
            sku=sku,
            movement_type=movement_type,
            quantity=quantity,
            timestamp=created_at,
            note=note,
        )
        self._movements.append(movement)
        return movement

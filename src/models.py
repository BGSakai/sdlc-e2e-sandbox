"""Veri modelleri: ürün ve stok hareketi.

Bu modül yalnızca Python standart kütüphanesini kullanır ve doğrulama
kurallarını tek bir yerde toplar. Böylece servis katmanı (``inventory``)
ve testler aynı kurallara güvenebilir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

from .errors import ValidationError

MOVEMENT_IN = "IN"
MOVEMENT_OUT = "OUT"
VALID_MOVEMENT_TYPES = (MOVEMENT_IN, MOVEMENT_OUT)

# Türkçe karakterleri ASCII karşılıklarına indirger; böylece "İĞNE" ve "igne"
# aynı arama anahtarını üretir.
_TR_FOLD = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
    }
)


def fold_text(value: str) -> str:
    """Metni karşılaştırma için sadeleştirir (Türkçe duyarsız, küçük harf)."""
    return value.translate(_TR_FOLD).lower()


def normalize_sku(value: Any) -> str:
    """SKU/kod değerini büyük harfe çevirir ve doğrular."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("SKU boş olamaz")
    return value.strip().upper()


def normalize_category(value: Any) -> str:
    """Kategori adını kanonik forma getirir (ör. "Canlı Yem" -> "canli_yem")."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Kategori boş olamaz")
    return fold_text(value.strip()).replace(" ", "_")


def validate_text(value: Any, field_name: str) -> str:
    """Boş olmayan metin alanlarını doğrular."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} boş olamaz")
    return value.strip()


def validate_positive_int(value: Any, field_name: str) -> int:
    """Pozitif tam sayı doğrular (bool değerleri reddedilir)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} tam sayı olmalıdır: {value!r}")
    if value <= 0:
        raise ValidationError(f"{field_name} sıfırdan büyük olmalıdır: {value}")
    return value


def validate_non_negative_int(value: Any, field_name: str) -> int:
    """Sıfır veya pozitif tam sayı doğrular (bool değerleri reddedilir)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} tam sayı olmalıdır: {value!r}")
    if value < 0:
        raise ValidationError(f"{field_name} negatif olamaz: {value}")
    return value


def validate_price(value: Any, field_name: str = "unit_price") -> float:
    """Negatif olmayan sonlu fiyat doğrular."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field_name} sayı olmalıdır: {value!r}")
    price = float(value)
    if price < 0 or price != price or price in (float("inf"), float("-inf")):
        raise ValidationError(f"{field_name} geçersiz: {value!r}")
    return price


@dataclass
class Product:
    """Dükkanda satılan bir ürün (olta, misina, canlı/kuru yem...)."""

    sku: str
    name: str
    category: str
    quantity: int = 0
    min_threshold: int = 0
    unit_price: float = 0.0

    def __post_init__(self) -> None:
        self.sku = normalize_sku(self.sku)
        self.name = validate_text(self.name, "name")
        self.category = normalize_category(self.category)
        self.quantity = validate_non_negative_int(self.quantity, "quantity")
        self.min_threshold = validate_non_negative_int(
            self.min_threshold, "min_threshold"
        )
        self.unit_price = validate_price(self.unit_price)

    @property
    def is_critical(self) -> bool:
        """Kritik stok eşiğine ulaşıldı mı (mevcut <= eşik)?"""
        return self.quantity <= self.min_threshold

    def to_dict(self) -> dict[str, Any]:
        """JSON uyumlu sözlük gösterimi."""
        return {
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "quantity": self.quantity,
            "min_threshold": self.min_threshold,
            "unit_price": self.unit_price,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Product":
        """Sözlükten ürün üretir (eksik alanlarda varsayılanlar kullanılır)."""
        if not isinstance(data, Mapping):
            raise ValidationError("Ürün verisi sözlük olmalıdır")
        return cls(
            sku=data.get("sku"),
            name=data.get("name"),
            category=data.get("category"),
            quantity=data.get("quantity", 0),
            min_threshold=data.get("min_threshold", 0),
            unit_price=data.get("unit_price", 0.0),
        )


@dataclass
class StockMovement:
    """Stok giriş (IN) veya çıkış (OUT) hareketi."""

    movement_id: str
    sku: str
    movement_type: str
    quantity: int
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    note: str = ""

    def __post_init__(self) -> None:
        self.movement_id = validate_text(self.movement_id, "movement_id")
        self.sku = normalize_sku(self.sku)
        if not isinstance(self.movement_type, str):
            raise ValidationError("movement_type IN veya OUT olmalıdır")
        movement_type = self.movement_type.strip().upper()
        if movement_type not in VALID_MOVEMENT_TYPES:
            raise ValidationError(
                f"movement_type IN veya OUT olmalıdır: {self.movement_type!r}"
            )
        self.movement_type = movement_type
        self.quantity = validate_positive_int(self.quantity, "quantity")
        if not isinstance(self.timestamp, datetime):
            raise ValidationError("timestamp datetime olmalıdır")
        if self.timestamp.tzinfo is None:
            self.timestamp = self.timestamp.replace(tzinfo=timezone.utc)
        self.note = "" if self.note is None else str(self.note).strip()

    @property
    def signed_quantity(self) -> int:
        """Giriş için pozitif, çıkış için negatif etki."""
        return self.quantity if self.movement_type == MOVEMENT_IN else -self.quantity

    def to_dict(self) -> dict[str, Any]:
        """JSON uyumlu sözlük gösterimi."""
        return {
            "movement_id": self.movement_id,
            "sku": self.sku,
            "movement_type": self.movement_type,
            "quantity": self.quantity,
            "timestamp": self.timestamp.isoformat(),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "StockMovement":
        """Sözlükten stok hareketi üretir."""
        if not isinstance(data, Mapping):
            raise ValidationError("Hareket verisi sözlük olmalıdır")
        raw_timestamp = data.get("timestamp")
        timestamp = (
            datetime.fromisoformat(raw_timestamp)
            if isinstance(raw_timestamp, str)
            else raw_timestamp or datetime.now(timezone.utc)
        )
        return cls(
            movement_id=data.get("movement_id"),
            sku=data.get("sku"),
            movement_type=data.get("movement_type"),
            quantity=data.get("quantity"),
            timestamp=timestamp,
            note=data.get("note", ""),
        )

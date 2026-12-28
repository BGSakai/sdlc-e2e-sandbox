"""Kargo ücreti hesaplama modülü.

F01 / WI-0041: Sipariş ağırlığı ve sepet tutarına göre kargo ücretini hesaplayan
küçük, bağımsız bir yardımcı modüldür. Yalnızca Python standart kütüphanesini
kullanır ve tüm para hesaplarını ``Decimal`` üzerinden yapar.

İş kuralları (Karar A ve Karar B):

* 0-5 kg arası (5 kg dahil) taban kargo ücreti 49,90 TL'dir.
* 5 kg üzerindeki her tam kilo için 8,00 TL ek ücret alınır. Küsuratlı kilolar
  yukarı tam kiloya yuvarlanır (6,4 kg -> 2 ek kilo -> 65,90 TL).
* Sepet tutarı 500,00 TL ve üzerindeyse kargo ücretsizdir (0,00 TL).
* Ücretsiz kargo dışındaki her siparişten en az 49,90 TL kargo alınır; 49,90 TL
  taban yalnızca ücretli siparişlerde geçerlidir.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP

__all__ = [
    "BASE_FEE",
    "BASE_WEIGHT_KG",
    "EXTRA_KG_FEE",
    "FREE_SHIPPING_THRESHOLD",
    "billable_extra_kg",
    "calculate_shipping_fee",
    "is_free_shipping",
]

#: Taban ücretin kapsadığı azami ağırlık (kg).
BASE_WEIGHT_KG = Decimal("5")
#: 0-5 kg (dahil) arası kargo ücreti.
BASE_FEE = Decimal("49.90")
#: 5 kg üstündeki her tam kilo için ek ücret.
EXTRA_KG_FEE = Decimal("8.00")
#: Bu sepet tutarı ve üzerinde kargo ücretsizdir.
FREE_SHIPPING_THRESHOLD = Decimal("500.00")

_CENT = Decimal("0.01")
_ZERO = Decimal("0.00")

_Numeric = int | float | str | Decimal


def _as_decimal(value: _Numeric, field_name: str) -> Decimal:
    """Girdiyi doğrulanmış, sonlu bir ``Decimal`` değerine çevirir.

    ``float`` girdiler ``str`` üzerinden dönüştürülür; böylece ikili kayan
    nokta artefaktları (ör. ``6.4 -> 6.4000000000000003552713...``) hesaba
    yansımaz.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError(f"{field_name} sayı olmalıdır: {value!r}")

    if isinstance(value, Decimal):
        amount = value
    else:
        text = value.strip() if isinstance(value, str) else str(value)
        try:
            amount = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"{field_name} sayı olmalıdır: {value!r}") from exc

    if not amount.is_finite():
        raise ValueError(f"{field_name} sonlu bir sayı olmalıdır: {value!r}")
    return amount


def _validate_weight(weight: Decimal, raw: object) -> Decimal:
    """Ağırlığı doğrular: negatif olamaz."""
    if weight < 0:
        raise ValueError(f"Ağırlık negatif olamaz: {raw!r}")
    return weight


def _validate_cart_total(cart_total: Decimal, raw: object) -> Decimal:
    """Sepet tutarını doğrular: negatif olamaz."""
    if cart_total < 0:
        raise ValueError(f"Sepet tutarı negatif olamaz: {raw!r}")
    return cart_total


def _extra_kg(weight: Decimal) -> int:
    """Doğrulanmış ağırlık için ücretlendirilen ek tam kilo sayısı (Karar B).

    5 kg üstündeki kısım yukarı tam kiloya yuvarlanır: 6,4 kg -> 2, 5,0 kg -> 0.
    """
    if weight <= BASE_WEIGHT_KG:
        return 0
    excess = weight - BASE_WEIGHT_KG
    return int(excess.to_integral_value(rounding=ROUND_CEILING))


def billable_extra_kg(weight_kg: _Numeric) -> int:
    """5 kg üzerindeki kısım için ücretlendirilen tam kilo sayısı.

    Küsuratlı kilolar yukarı tam kiloya yuvarlanır (Karar B): 6,4 kg -> 2,
    5,0 kg -> 0, 5,01 kg -> 1.
    """
    weight = _validate_weight(_as_decimal(weight_kg, "weight_kg"), weight_kg)
    return _extra_kg(weight)


def is_free_shipping(cart_total: _Numeric) -> bool:
    """Sepet tutarı ücretsiz kargo eşiğine (500,00 TL) ulaştı mı (Karar A)?"""
    total = _validate_cart_total(_as_decimal(cart_total, "cart_total"), cart_total)
    return total >= FREE_SHIPPING_THRESHOLD


def calculate_shipping_fee(weight_kg: _Numeric, cart_total: _Numeric) -> Decimal:
    """Sipariş için kargo ücretini hesaplar.

    Args:
        weight_kg: Siparişin toplam ağırlığı (kg). Negatif olamaz.
        cart_total: Sepet tutarı (TL). Negatif olamaz.

    Returns:
        İki ondalık basamağa yuvarlanmış kargo ücreti. Sepet tutarı 500,00 TL
        ve üzerindeyse ``Decimal("0.00")``; aksi halde en az
        ``Decimal("49.90")``.

    Raises:
        ValueError: Girdiler sayısal değilse, sonlu değilse ya da negatifse.
    """
    weight = _validate_weight(_as_decimal(weight_kg, "weight_kg"), weight_kg)
    total = _validate_cart_total(_as_decimal(cart_total, "cart_total"), cart_total)

    # Karar A: 500 TL ve üzeri sepette kargo ücretsizdir; taban ücret yalnızca
    # ücretli siparişlerde geçerlidir.
    if total >= FREE_SHIPPING_THRESHOLD:
        return _ZERO

    fee = BASE_FEE + EXTRA_KG_FEE * _extra_kg(weight)
    # İstisnasız her ücretli siparişten en az 49,90 TL kargo alınır.
    fee = max(fee, BASE_FEE)
    return fee.quantize(_CENT, rounding=ROUND_HALF_UP)

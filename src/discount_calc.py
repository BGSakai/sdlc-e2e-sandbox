"""İndirim hesaplama yardımcısı.

F01 / WI-0039: ``apply_discount`` fiyat ve yüzde indirim değerlerini doğrular
ve indirimli fiyatı iki ondalık basamağa yuvarlanmış olarak döndürür.

F01 / WI-0045: Hesaplama artık ikili kayan nokta (binary float) yerine
``decimal.Decimal`` üzerinden yapılır. Böylece "0,35 TL'ye %50 indirim" gibi
kuruş sınırına tam düşen tutarlar (0,175 TL) yarım kuruş aşağı kayıp 0,17 TL
yerine, ticari yuvarlama (ROUND_HALF_UP) ile 0,18 TL olarak döner.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

__all__ = ["apply_discount", "round_price"]

_CURRENCY_QUANTUM = Decimal("0.01")
_HUNDRED = Decimal("100")


def _to_decimal(value: object, field_name: str) -> Decimal:
    """Sayıyı ``Decimal``'e çevirir (float gürültüsü ``str`` üzerinden önlenir)."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} sayısal olmalıdır: {value!r}")
    try:
        decimal_value = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError, TypeError, ValueError):
        raise ValueError(f"{field_name} sayısal olmalıdır: {value!r}") from None
    if not decimal_value.is_finite():
        raise ValueError(f"{field_name} sonlu bir sayı olmalıdır: {value!r}")
    return decimal_value


def round_price(amount: Decimal) -> float:
    """Tutarı iki ondalık basamağa ticari yuvarlamayla (yarım yukarı) çevirir."""
    return float(amount.quantize(_CURRENCY_QUANTUM, rounding=ROUND_HALF_UP))


def apply_discount(price: float, percent: float) -> float:
    """İndirimli fiyatı hesaplar.

    Args:
        price: İndirim öncesi fiyat. Negatif olamaz.
        percent: İndirim yüzdesi. ``[0, 100]`` aralığında olmalıdır.

    Returns:
        İndirimli fiyat: ``price * (100 - percent) / 100`` tutarının iki
        ondalık basamağa ``ROUND_HALF_UP`` ile yuvarlanmış hali. Örneğin
        ``apply_discount(0.35, 50)`` -> ``0.18``.

    Raises:
        ValueError: ``price`` negatifse, ``percent`` ``[0, 100]``
            aralığının dışındaysa veya değerler sonlu sayı değilse.
    """
    price_value = _to_decimal(price, "Fiyat")
    percent_value = _to_decimal(percent, "İndirim yüzdesi")

    if price_value < 0:
        raise ValueError("Fiyat negatif olamaz.")
    if percent_value < 0 or percent_value > _HUNDRED:
        raise ValueError("İndirim yüzdesi 0 ile 100 arasında olmalıdır.")

    discounted = price_value * (_HUNDRED - percent_value) / _HUNDRED
    return round_price(discounted)

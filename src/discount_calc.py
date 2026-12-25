"""İndirim hesaplama yardımcısı.

F01 / WI-0046: ``apply_discount`` fiyat ve yüzde indirim değerlerini doğrular
ve indirimli fiyatı iki ondalık basamağa yarım-yukarı (ROUND_HALF_UP) yuvarlar.
Kayan noktalı (float) aritmetik yerine ``Decimal`` kullanılır; böylece
0,35 TL'ye %50 indirimde 0,175 -> 0,18 TL sonucu elde edilir.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

__all__ = ["apply_discount"]

_CENT = Decimal("0.01")
_HUNDRED = Decimal("100")


def apply_discount(price: float, percent: float) -> float:
    """İndirimli fiyatı hesaplar.

    Args:
        price: İndirim öncesi fiyat. Negatif olamaz.
        percent: İndirim yüzdesi. ``[0, 100]`` aralığında olmalıdır.

    Returns:
        İndirimli fiyatın iki ondalık basamağa yarım-yukarı yuvarlanmış hali.

    Raises:
        ValueError: ``price`` negatifse veya ``percent`` ``[0, 100]``
            aralığının dışındaysa.
    """
    price_value = float(price)
    percent_value = float(percent)

    if price_value < 0:
        raise ValueError("Fiyat negatif olamaz.")
    if percent_value < 0 or percent_value > 100:
        raise ValueError("İndirim yüzdesi 0 ile 100 arasında olmalıdır.")

    price_decimal = Decimal(str(price_value))
    percent_decimal = Decimal(str(percent_value))

    discounted = price_decimal * (_HUNDRED - percent_decimal) / _HUNDRED
    rounded = discounted.quantize(_CENT, rounding=ROUND_HALF_UP)
    return float(rounded)

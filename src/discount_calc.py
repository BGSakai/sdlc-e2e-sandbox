"""İndirim hesaplama yardımcısı.

F01 / WI-0039: ``apply_discount`` fiyat ve yüzde indirim değerlerini doğrular
ve indirimli fiyatı iki ondalık basamağa yuvarlanmış olarak döndürür.
"""

from __future__ import annotations

__all__ = ["apply_discount"]


def apply_discount(price: float, percent: float) -> float:
    """İndirimli fiyatı hesaplar.

    Args:
        price: İndirim öncesi fiyat. Negatif olamaz.
        percent: İndirim yüzdesi. ``[0, 100]`` aralığında olmalıdır.

    Returns:
        ``round(float(price) * (1.0 - float(percent) / 100.0), 2)`` sonucu.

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

    return round(price_value * (1.0 - percent_value / 100.0), 2)

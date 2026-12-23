"""Domain specific errors used across the inventory application."""

from __future__ import annotations


class InventoryError(Exception):
    """Base class for every error raised by the inventory domain."""


class ValidationError(InventoryError, ValueError):
    """Raised when supplied data violates a domain rule."""


class ProductNotFoundError(InventoryError, LookupError):
    """Raised when a product cannot be located for a given SKU."""

    def __init__(self, sku: str) -> None:
        super().__init__(f"Ürün bulunamadı: {sku}")
        self.sku = sku


class DuplicateProductError(InventoryError):
    """Raised when a product with the same SKU is added twice."""

    def __init__(self, sku: str) -> None:
        super().__init__(f"Ürün zaten kayıtlı: {sku}")
        self.sku = sku


class InsufficientStockError(InventoryError):
    """Raised when a stock-out request exceeds the available quantity."""

    def __init__(self, sku: str, requested: int, available: int) -> None:
        super().__init__(
            f"Yetersiz stok: {sku} için istenen {requested}, mevcut {available}"
        )
        self.sku = sku
        self.requested = requested
        self.available = available

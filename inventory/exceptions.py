"""Domain-specific exceptions for clear, user-friendly error handling."""


class InventoryError(Exception):
    """Base exception for all inventory system errors."""


class ValidationError(InventoryError):
    """Raised when user input violates business validation rules."""


class DuplicateSKUError(InventoryError):
    """Raised when attempting to create or rename a product with an existing SKU."""


class ProductNotFoundError(InventoryError):
    """Raised when a requested product ID or SKU does not exist."""


class InactiveProductError(InventoryError):
    """Raised when attempting a stock movement on a deactivated product."""


class InsufficientStockError(InventoryError):
    """Raised when a stock issue would cause available stock to go negative."""

"""Data models representing products, stock movements, and report summaries."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    """Represents a retail product and its calculated current stock."""

    id: int
    sku: str
    name: str
    category: str
    unit_price: float
    reorder_level: int
    is_active: bool
    created_at: str
    updated_at: str
    current_stock: int = 0

    @property
    def is_low_stock(self) -> bool:
        """Return True if an active product is at or below its reorder threshold."""
        return self.is_active and self.current_stock <= self.reorder_level

    @property
    def stock_value(self) -> float:
        """Return the total monetary value of units currently in stock."""
        return round(self.unit_price * self.current_stock, 2)


@dataclass(frozen=True)
class StockMovement:
    """Represents a single immutable stock receive or issue transaction."""

    id: int
    product_id: int
    sku: str
    product_name: str
    movement_type: str  # 'RECEIVE' or 'ISSUE'
    quantity: int
    reference: str
    movement_at: str


@dataclass(frozen=True)
class DailyMovementSummary:
    """Aggregated stock movement totals for a product on a specific date."""

    date: str
    sku: str
    product_name: str
    total_received: int
    total_issued: int

    @property
    def net_change(self) -> int:
        """Return net stock change for the day (received - issued)."""
        return self.total_received - self.total_issued

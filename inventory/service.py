"""Business logic layer coordinating validation, stock safety, and reporting."""

import csv
from datetime import datetime
from pathlib import Path
import sqlite3

from inventory.database import Database
from inventory.exceptions import (
    DuplicateSKUError,
    InactiveProductError,
    InsufficientStockError,
    ProductNotFoundError,
)
from inventory.models import DailyMovementSummary, Product, StockMovement
from inventory.repository import ProductRepository, StockMovementRepository
from inventory.validators import (
    validate_iso_date,
    validate_movement_type,
    validate_non_empty_text,
    validate_positive_price,
    validate_positive_quantity,
    validate_reorder_level,
    validate_sku,
)


def _now_iso() -> str:
    """Return local ISO-8601 timestamp truncated to seconds for readable logs."""
    return datetime.now().isoformat(timespec="seconds")


class InventoryService:
    """Primary application service for managing products and stock movements."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.products = ProductRepository()
        self.movements = StockMovementRepository()

    # ------------------------------------------------------------------
    # Product Management
    # ------------------------------------------------------------------

    def add_product(
        self,
        sku: str,
        name: str,
        category: str,
        unit_price: float,
        reorder_level: int = 5,
    ) -> Product:
        """Validate and create a new product with a unique SKU."""
        clean_sku = validate_sku(sku)
        clean_name = validate_non_empty_text(name, "Product name")
        clean_category = validate_non_empty_text(category, "Category")
        clean_price = validate_positive_price(unit_price)
        clean_reorder = validate_reorder_level(reorder_level)
        now = _now_iso()

        try:
            with self.db.transaction() as conn:
                product_id = self.products.insert(
                    conn=conn,
                    sku=clean_sku,
                    name=clean_name,
                    category=clean_category,
                    unit_price=clean_price,
                    reorder_level=clean_reorder,
                    timestamp=now,
                )
                product = self.products.get_by_id(conn, product_id)
                assert product is not None
                return product
        except sqlite3.IntegrityError as exc:
            raise DuplicateSKUError(
                f"A product with SKU '{clean_sku}' already exists."
            ) from exc

    def update_product(
        self,
        sku: str,
        *,
        new_sku: str | None = None,
        name: str | None = None,
        category: str | None = None,
        unit_price: float | None = None,
        reorder_level: int | None = None,
    ) -> Product:
        """Update editable fields of an existing product identified by SKU."""
        lookup_sku = validate_sku(sku)

        try:
            with self.db.transaction() as conn:
                existing = self.products.get_by_sku(conn, lookup_sku)
                if existing is None:
                    raise ProductNotFoundError(f"Product '{lookup_sku}' was not found.")

                clean_sku = validate_sku(new_sku) if new_sku is not None else existing.sku
                clean_name = (
                    validate_non_empty_text(name, "Product name")
                    if name is not None
                    else existing.name
                )
                clean_category = (
                    validate_non_empty_text(category, "Category")
                    if category is not None
                    else existing.category
                )
                clean_price = (
                    validate_positive_price(unit_price)
                    if unit_price is not None
                    else existing.unit_price
                )
                clean_reorder = (
                    validate_reorder_level(reorder_level)
                    if reorder_level is not None
                    else existing.reorder_level
                )

                self.products.update(
                    conn=conn,
                    product_id=existing.id,
                    sku=clean_sku,
                    name=clean_name,
                    category=clean_category,
                    unit_price=clean_price,
                    reorder_level=clean_reorder,
                    timestamp=_now_iso(),
                )
                updated = self.products.get_by_id(conn, existing.id)
                assert updated is not None
                return updated
        except sqlite3.IntegrityError as exc:
            raise DuplicateSKUError(
                f"Cannot rename SKU: '{new_sku}' is already used by another product."
            ) from exc

    def deactivate_product(self, sku: str) -> Product:
        """Mark a product as inactive while keeping its movement history intact."""
        return self._set_product_active(sku, is_active=False)

    def activate_product(self, sku: str) -> Product:
        """Reactivate a previously deactivated product."""
        return self._set_product_active(sku, is_active=True)

    def _set_product_active(self, sku: str, is_active: bool) -> Product:
        clean_sku = validate_sku(sku)
        with self.db.transaction() as conn:
            existing = self.products.get_by_sku(conn, clean_sku)
            if existing is None:
                raise ProductNotFoundError(f"Product '{clean_sku}' was not found.")
            self.products.set_active(conn, existing.id, is_active=is_active, timestamp=_now_iso())
            updated = self.products.get_by_id(conn, existing.id)
            assert updated is not None
            return updated

    def get_product(self, sku: str) -> Product:
        """Retrieve a product by SKU or raise ProductNotFoundError."""
        clean_sku = validate_sku(sku)
        with self.db.connection() as conn:
            product = self.products.get_by_sku(conn, clean_sku)
            if product is None:
                raise ProductNotFoundError(f"Product '{clean_sku}' was not found.")
            return product

    def list_products(self, include_inactive: bool = False) -> list[Product]:
        """Return all products along with their current calculated stock."""
        with self.db.connection() as conn:
            return self.products.list_all(conn, include_inactive=include_inactive)

    def search_products(self, query: str, include_inactive: bool = False) -> list[Product]:
        """Search products by SKU, name, or category."""
        clean_query = validate_non_empty_text(query, "Search query")
        with self.db.connection() as conn:
            return self.products.search(conn, clean_query, include_inactive=include_inactive)

    # ------------------------------------------------------------------
    # Stock Movements
    # ------------------------------------------------------------------

    def receive_stock(
        self,
        sku: str,
        quantity: int,
        reference: str,
        movement_at: str | None = None,
    ) -> StockMovement:
        """Record incoming stock for an active product."""
        return self._record_movement(
            sku=sku,
            movement_type="RECEIVE",
            quantity=quantity,
            reference=reference,
            movement_at=movement_at,
        )

    def issue_stock(
        self,
        sku: str,
        quantity: int,
        reference: str,
        movement_at: str | None = None,
    ) -> StockMovement:
        """Record outgoing stock for an active product if sufficient stock exists."""
        return self._record_movement(
            sku=sku,
            movement_type="ISSUE",
            quantity=quantity,
            reference=reference,
            movement_at=movement_at,
        )

    def _record_movement(
        self,
        sku: str,
        movement_type: str,
        quantity: int,
        reference: str,
        movement_at: str | None = None,
    ) -> StockMovement:
        """Validate and atomically record a RECEIVE or ISSUE movement."""
        clean_sku = validate_sku(sku)
        clean_type = validate_movement_type(movement_type)
        clean_qty = validate_positive_quantity(quantity)
        clean_ref = validate_non_empty_text(reference, "Reference/Reason")
        timestamp = movement_at if movement_at is not None else _now_iso()

        with self.db.transaction() as conn:
            product = self.products.get_by_sku(conn, clean_sku)
            if product is None:
                raise ProductNotFoundError(f"Product '{clean_sku}' was not found.")
            if not product.is_active:
                raise InactiveProductError(
                    f"Cannot record stock movement for deactivated product '{clean_sku}'."
                )

            if clean_type == "ISSUE" and clean_qty > product.current_stock:
                raise InsufficientStockError(
                    f"Insufficient stock for '{clean_sku}': "
                    f"requested {clean_qty}, available {product.current_stock}."
                )

            movement_id = self.movements.insert(
                conn=conn,
                product_id=product.id,
                movement_type=clean_type,
                quantity=clean_qty,
                reference=clean_ref,
                movement_at=timestamp,
            )
            movement = self.movements.get_by_id(conn, movement_id)
            assert movement is not None
            return movement

    def get_movement_history(self, sku: str) -> list[StockMovement]:
        """Return all stock movements recorded for a given product SKU."""
        clean_sku = validate_sku(sku)
        with self.db.connection() as conn:
            product = self.products.get_by_sku(conn, clean_sku)
            if product is None:
                raise ProductNotFoundError(f"Product '{clean_sku}' was not found.")
            return self.movements.list_for_product(conn, product.id)

    # ------------------------------------------------------------------
    # Reports & Exports
    # ------------------------------------------------------------------

    def get_low_stock_report(self) -> list[Product]:
        """Return active products at or below their reorder level."""
        with self.db.connection() as conn:
            return self.products.list_low_stock(conn)

    def get_daily_summary(
        self, date_str: str | None = None
    ) -> tuple[list[DailyMovementSummary], list[StockMovement]]:
        """Return per-product aggregated totals and raw movements for a YYYY-MM-DD date."""
        target_date = (
            validate_iso_date(date_str)
            if date_str is not None
            else datetime.now().strftime("%Y-%m-%d")
        )
        with self.db.connection() as conn:
            summaries = self.movements.summarize_by_date(conn, target_date)
            movements = self.movements.list_by_date(conn, target_date)
            return summaries, movements

    def export_stock_report_csv(
        self,
        output_path: str | Path,
        include_inactive: bool = False,
    ) -> Path:
        """Export current stock balances, status, and valuation to a CSV file."""
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        products = self.list_products(include_inactive=include_inactive)

        headers = [
            "SKU",
            "Name",
            "Category",
            "Unit Price",
            "Current Stock",
            "Reorder Level",
            "Low Stock",
            "Stock Value",
            "Status",
        ]

        with destination.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            for item in products:
                writer.writerow(
                    [
                        item.sku,
                        item.name,
                        item.category,
                        f"{item.unit_price:.2f}",
                        item.current_stock,
                        item.reorder_level,
                        "YES" if item.is_low_stock else "NO",
                        f"{item.stock_value:.2f}",
                        "Active" if item.is_active else "Inactive",
                    ]
                )

        return destination

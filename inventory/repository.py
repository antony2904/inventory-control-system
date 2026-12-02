"""SQLite repository layer for products and immutable stock movements."""

import sqlite3

from inventory.models import DailyMovementSummary, Product, StockMovement

# Shared SELECT fragment that derives current_stock directly from the ledger.
_PRODUCT_SELECT = """
    SELECT
        p.id,
        p.sku,
        p.name,
        p.category,
        p.unit_price,
        p.reorder_level,
        p.is_active,
        p.created_at,
        p.updated_at,
        COALESCE(
            SUM(
                CASE
                    WHEN m.movement_type = 'RECEIVE' THEN m.quantity
                    WHEN m.movement_type = 'ISSUE' THEN -m.quantity
                    ELSE 0
                END
            ),
            0
        ) AS current_stock
    FROM products p
    LEFT JOIN stock_movements m ON m.product_id = p.id
"""


def _row_to_product(row: sqlite3.Row) -> Product:
    """Map a SQLite row to a Product dataclass."""
    return Product(
        id=row["id"],
        sku=row["sku"],
        name=row["name"],
        category=row["category"],
        unit_price=row["unit_price"],
        reorder_level=row["reorder_level"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        current_stock=int(row["current_stock"]),
    )


def _row_to_movement(row: sqlite3.Row) -> StockMovement:
    """Map a SQLite row to a StockMovement dataclass."""
    return StockMovement(
        id=row["id"],
        product_id=row["product_id"],
        sku=row["sku"],
        product_name=row["product_name"],
        movement_type=row["movement_type"],
        quantity=int(row["quantity"]),
        reference=row["reference"],
        movement_at=row["movement_at"],
    )


class ProductRepository:
    """Handles SQL operations for the products table."""

    def insert(
        self,
        conn: sqlite3.Connection,
        sku: str,
        name: str,
        category: str,
        unit_price: float,
        reorder_level: int,
        timestamp: str,
    ) -> int:
        """Insert a new product row and return its generated ID."""
        cursor = conn.execute(
            """
            INSERT INTO products (
                sku, name, category, unit_price, reorder_level, is_active, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (sku, name, category, unit_price, reorder_level, timestamp, timestamp),
        )
        return int(cursor.lastrowid)

    def update(
        self,
        conn: sqlite3.Connection,
        product_id: int,
        sku: str,
        name: str,
        category: str,
        unit_price: float,
        reorder_level: int,
        timestamp: str,
    ) -> None:
        """Update editable attributes of an existing product."""
        conn.execute(
            """
            UPDATE products
            SET sku = ?, name = ?, category = ?, unit_price = ?, reorder_level = ?, updated_at = ?
            WHERE id = ?
            """,
            (sku, name, category, unit_price, reorder_level, timestamp, product_id),
        )

    def set_active(
        self,
        conn: sqlite3.Connection,
        product_id: int,
        is_active: bool,
        timestamp: str,
    ) -> None:
        """Activate or deactivate a product without deleting its history."""
        conn.execute(
            """
            UPDATE products
            SET is_active = ?, updated_at = ?
            WHERE id = ?
            """,
            (1 if is_active else 0, timestamp, product_id),
        )

    def get_by_id(self, conn: sqlite3.Connection, product_id: int) -> Product | None:
        """Fetch a single product with calculated stock by ID."""
        row = conn.execute(
            f"{_PRODUCT_SELECT} WHERE p.id = ? GROUP BY p.id",
            (product_id,),
        ).fetchone()
        return _row_to_product(row) if row else None

    def get_by_sku(self, conn: sqlite3.Connection, sku: str) -> Product | None:
        """Fetch a single product with calculated stock by SKU."""
        row = conn.execute(
            f"{_PRODUCT_SELECT} WHERE p.sku = ? GROUP BY p.id",
            (sku,),
        ).fetchone()
        return _row_to_product(row) if row else None

    def list_all(
        self,
        conn: sqlite3.Connection,
        include_inactive: bool = False,
    ) -> list[Product]:
        """List all products (active only by default) ordered by SKU."""
        where_clause = "" if include_inactive else "WHERE p.is_active = 1"
        rows = conn.execute(
            f"{_PRODUCT_SELECT} {where_clause} GROUP BY p.id ORDER BY p.sku ASC"
        ).fetchall()
        return [_row_to_product(row) for row in rows]

    def search(
        self,
        conn: sqlite3.Connection,
        query: str,
        include_inactive: bool = False,
    ) -> list[Product]:
        """Search products by partial match on SKU, name, or category."""
        pattern = f"%{query}%"
        active_filter = "" if include_inactive else "AND p.is_active = 1"
        rows = conn.execute(
            f"""
            {_PRODUCT_SELECT}
            WHERE (p.sku LIKE ? OR p.name LIKE ? OR p.category LIKE ?)
            {active_filter}
            GROUP BY p.id
            ORDER BY p.sku ASC
            """,
            (pattern, pattern, pattern),
        ).fetchall()
        return [_row_to_product(row) for row in rows]

    def list_low_stock(self, conn: sqlite3.Connection) -> list[Product]:
        """Return active products whose current stock is at or below reorder_level."""
        rows = conn.execute(
            f"""
            {_PRODUCT_SELECT}
            WHERE p.is_active = 1
            GROUP BY p.id
            HAVING current_stock <= p.reorder_level
            ORDER BY current_stock ASC, p.sku ASC
            """
        ).fetchall()
        return [_row_to_product(row) for row in rows]


class StockMovementRepository:
    """Handles append-only SQL operations for stock movements."""

    def insert(
        self,
        conn: sqlite3.Connection,
        product_id: int,
        movement_type: str,
        quantity: int,
        reference: str,
        movement_at: str,
    ) -> int:
        """Append a new stock movement record and return its ID."""
        cursor = conn.execute(
            """
            INSERT INTO stock_movements (product_id, movement_type, quantity, reference, movement_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (product_id, movement_type, quantity, reference, movement_at),
        )
        return int(cursor.lastrowid)

    def get_by_id(self, conn: sqlite3.Connection, movement_id: int) -> StockMovement | None:
        """Fetch a single stock movement joined with its product details."""
        row = conn.execute(
            """
            SELECT m.id, m.product_id, p.sku, p.name AS product_name,
                   m.movement_type, m.quantity, m.reference, m.movement_at
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id
            WHERE m.id = ?
            """,
            (movement_id,),
        ).fetchone()
        return _row_to_movement(row) if row else None

    def list_for_product(
        self,
        conn: sqlite3.Connection,
        product_id: int,
    ) -> list[StockMovement]:
        """Return chronological movement history for a product (newest first)."""
        rows = conn.execute(
            """
            SELECT m.id, m.product_id, p.sku, p.name AS product_name,
                   m.movement_type, m.quantity, m.reference, m.movement_at
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id
            WHERE m.product_id = ?
            ORDER BY m.movement_at DESC, m.id DESC
            """,
            (product_id,),
        ).fetchall()
        return [_row_to_movement(row) for row in rows]

    def list_by_date(self, conn: sqlite3.Connection, date_str: str) -> list[StockMovement]:
        """Return all stock movements recorded on a given YYYY-MM-DD date."""
        rows = conn.execute(
            """
            SELECT m.id, m.product_id, p.sku, p.name AS product_name,
                   m.movement_type, m.quantity, m.reference, m.movement_at
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id
            WHERE substr(m.movement_at, 1, 10) = ?
            ORDER BY m.movement_at ASC, m.id ASC
            """,
            (date_str,),
        ).fetchall()
        return [_row_to_movement(row) for row in rows]

    def summarize_by_date(
        self,
        conn: sqlite3.Connection,
        date_str: str,
    ) -> list[DailyMovementSummary]:
        """Aggregate total received and issued quantities per product for a date."""
        rows = conn.execute(
            """
            SELECT
                p.sku,
                p.name AS product_name,
                COALESCE(SUM(CASE WHEN m.movement_type = 'RECEIVE' THEN m.quantity ELSE 0 END), 0) AS total_received,
                COALESCE(SUM(CASE WHEN m.movement_type = 'ISSUE' THEN m.quantity ELSE 0 END), 0) AS total_issued
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id
            WHERE substr(m.movement_at, 1, 10) = ?
            GROUP BY p.id
            ORDER BY p.sku ASC
            """,
            (date_str,),
        ).fetchall()
        return [
            DailyMovementSummary(
                date=date_str,
                sku=row["sku"],
                product_name=row["product_name"],
                total_received=int(row["total_received"]),
                total_issued=int(row["total_issued"]),
            )
            for row in rows
        ]

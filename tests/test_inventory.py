"""Unit and acceptance tests for the Inventory & Stock Control System."""

import csv
from pathlib import Path
import sqlite3
import tempfile
import unittest

from inventory.database import Database
from inventory.exceptions import (
    DuplicateSKUError,
    InactiveProductError,
    InsufficientStockError,
    ValidationError,
)
from inventory.service import InventoryService


class InventoryServiceTestCase(unittest.TestCase):
    """Covers acceptance criteria, validation, stock calculations, and persistence."""

    def setUp(self) -> None:
        self.db = Database(":memory:")
        self.service = InventoryService(self.db)

    def tearDown(self) -> None:
        self.db.close()

    def test_duplicate_sku_is_rejected_case_insensitively(self) -> None:
        self.service.add_product("ELEC-001", "USB-C Cable", "Cables", 15.0, 5)
        with self.assertRaises(DuplicateSKUError) as ctx:
            self.service.add_product("elec-001", "Duplicate Cable", "Cables", 15.0, 5)
        self.assertIn("ELEC-001", str(ctx.exception))

    def test_receive_and_issue_calculates_exact_stock(self) -> None:
        self.service.add_product("ELEC-002", "65W Charger", "Chargers", 29.99, 5)
        self.service.receive_stock("ELEC-002", 10, "PO-101 Supplier Delivery")
        self.service.issue_stock("ELEC-002", 3, "INV-201 Counter Sale")

        product = self.service.get_product("ELEC-002")
        self.assertEqual(product.current_stock, 7)

    def test_issue_more_than_available_is_blocked_and_leaves_stock_unchanged(self) -> None:
        self.service.add_product("ELEC-003", "Wireless Mouse", "Peripherals", 24.50, 3)
        self.service.receive_stock("ELEC-003", 5, "PO-102 Initial Stock")

        with self.assertRaises(InsufficientStockError):
            self.service.issue_stock("ELEC-003", 6, "INV-202 Oversell Attempt")

        product = self.service.get_product("ELEC-003")
        self.assertEqual(product.current_stock, 5)

    def test_validation_rules_reject_invalid_inputs(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.add_product("ELEC-010", "   ", "Audio", 10.0, 2)
        with self.assertRaises(ValidationError):
            self.service.add_product("ELEC-011", "Earbuds", "Audio", 0, 2)
        with self.assertRaises(ValidationError):
            self.service.add_product("ELEC-012", "Earbuds", "Audio", -5.0, 2)
        with self.assertRaises(ValidationError):
            self.service.add_product("ELEC-013", "Earbuds", "Audio", 10.0, -1)

        self.service.add_product("ELEC-014", "Earbuds", "Audio", 10.0, 2)
        with self.assertRaises(ValidationError):
            self.service.receive_stock("ELEC-014", 0, "Zero Qty")
        with self.assertRaises(ValidationError):
            self.service.receive_stock("ELEC-014", -3, "Negative Qty")
        with self.assertRaises(ValidationError):
            self.service.receive_stock("ELEC-014", 5, "   ")

    def test_edit_and_deactivate_product(self) -> None:
        self.service.add_product("ELEC-020", "HDMI Cable", "Cables", 9.99, 5)
        self.service.receive_stock("ELEC-020", 8, "PO-105")

        updated = self.service.update_product(
            "ELEC-020", name="HDMI 2.1 Cable", unit_price=14.99, reorder_level=4
        )
        self.assertEqual(updated.name, "HDMI 2.1 Cable")
        self.assertEqual(updated.unit_price, 14.99)
        self.assertEqual(updated.reorder_level, 4)

        deactivated = self.service.deactivate_product("ELEC-020")
        self.assertFalse(deactivated.is_active)

        with self.assertRaises(InactiveProductError):
            self.service.issue_stock("ELEC-020", 1, "Attempt on inactive")

    def test_search_by_sku_name_and_category(self) -> None:
        self.service.add_product("CAB-100", "USB-C Cable", "Cables", 10.0, 5)
        self.service.add_product("AUD-200", "Studio Headphones", "Audio", 99.0, 3)

        self.assertEqual(len(self.service.search_products("CAB-100")), 1)
        self.assertEqual(len(self.service.search_products("Headphones")), 1)
        self.assertEqual(len(self.service.search_products("Cables")), 1)

    def test_low_stock_report_identifies_items_at_or_below_threshold(self) -> None:
        self.service.add_product("LOW-1", "Power Bank", "Power", 30.0, 5)
        self.service.add_product("LOW-2", "USB Hub", "Peripherals", 20.0, 3)
        self.service.add_product("OK-1", "Keyboard", "Peripherals", 60.0, 3)
        self.service.add_product("INACT-1", "Old Adapter", "Power", 10.0, 5)

        self.service.receive_stock("LOW-1", 5, "Exact threshold")
        self.service.receive_stock("LOW-2", 2, "Below threshold")
        self.service.receive_stock("OK-1", 10, "Healthy stock")
        self.service.deactivate_product("INACT-1")

        low_skus = [item.sku for item in self.service.get_low_stock_report()]
        self.assertEqual(low_skus, ["LOW-2", "LOW-1"])

    def test_daily_movement_summary_aggregates_for_target_date(self) -> None:
        self.service.add_product("DAY-1", "SSD 1TB", "Storage", 85.0, 2)
        self.service.receive_stock("DAY-1", 10, "PO-1", movement_at="2026-12-02T09:00:00")
        self.service.issue_stock("DAY-1", 3, "Sale-1", movement_at="2026-12-02T11:00:00")
        self.service.issue_stock("DAY-1", 2, "Sale-2", movement_at="2026-12-02T14:00:00")
        self.service.receive_stock("DAY-1", 4, "PO-2", movement_at="2026-12-01T16:00:00")

        summaries, movements = self.service.get_daily_summary("2026-12-02")
        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].total_received, 10)
        self.assertEqual(summaries[0].total_issued, 5)
        self.assertEqual(summaries[0].net_change, 5)
        self.assertEqual(len(movements), 3)

    def test_csv_export_contains_headers_and_expected_records(self) -> None:
        self.service.add_product("CSV-1", "Webcam HD", "Video", 45.0, 4)
        self.service.receive_stock("CSV-1", 6, "PO-500")
        self.service.issue_stock("CSV-1", 2, "Sale-500")

        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_path = Path(tmp_dir) / "stock_report.csv"
            self.service.export_stock_report_csv(csv_path)

            with csv_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))

        self.assertEqual(
            rows[0],
            [
                "SKU",
                "Name",
                "Category",
                "Unit Price",
                "Current Stock",
                "Reorder Level",
                "Low Stock",
                "Stock Value",
                "Status",
            ],
        )
        self.assertEqual(
            rows[1],
            ["CSV-1", "Webcam HD", "Video", "45.00", "4", "4", "YES", "180.00", "Active"],
        )

    def test_sqlite_persistence_across_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_file = Path(tmp_dir) / "persist.db"

            db1 = Database(db_file)
            svc1 = InventoryService(db1)
            svc1.add_product("PER-1", "Laptop Stand", "Accessories", 35.0, 3)
            svc1.receive_stock("PER-1", 10, "PO-1")
            svc1.issue_stock("PER-1", 3, "Sale-1")
            db1.close()

            db2 = Database(db_file)
            svc2 = InventoryService(db2)
            loaded = svc2.get_product("PER-1")
            history = svc2.get_movement_history("PER-1")
            db2.close()

            self.assertEqual(loaded.current_stock, 7)
            self.assertEqual(len(history), 2)

    def test_movement_history_is_immutable_in_database(self) -> None:
        self.service.add_product("IMM-1", "Router", "Networking", 55.0, 2)
        move = self.service.receive_stock("IMM-1", 5, "PO-99")

        with self.db.connection() as conn:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute(
                    "UPDATE stock_movements SET quantity = 99 WHERE id = ?", (move.id,)
                )
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("DELETE FROM stock_movements WHERE id = ?", (move.id,))


if __name__ == "__main__":
    unittest.main()

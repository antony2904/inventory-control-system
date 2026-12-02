"""Populate the database with sample electronics retail products and movements."""

from datetime import datetime

from inventory.database import Database
from inventory.service import InventoryService

SAMPLE_PRODUCTS = [
    ("ELEC-USB-001", "USB-C Fast Charger 65W", "Chargers", 29.99, 5),
    ("ELEC-CAB-002", "Braided USB-C Cable 2m", "Cables", 12.50, 10),
    ("ELEC-AUD-003", "Wireless Earbuds Pro", "Audio", 79.00, 4),
    ("ELEC-PER-004", "Mechanical Keyboard TKL", "Peripherals", 89.50, 3),
    ("ELEC-PWR-005", "10000mAh Power Bank", "Power", 34.99, 6),
]


def seed_sample_data(service: InventoryService) -> bool:
    """Insert sample products and movements if the catalog is currently empty.

    Returns True if sample data was inserted, or False if products already exist.
    """
    if service.list_products(include_inactive=True):
        return False

    for sku, name, category, price, reorder_level in SAMPLE_PRODUCTS:
        service.add_product(
            sku=sku,
            name=name,
            category=category,
            unit_price=price,
            reorder_level=reorder_level,
        )

    today = datetime.now().strftime("%Y-%m-%d")
    movements = [
        ("ELEC-USB-001", "RECEIVE", 15, "PO-1001 Initial Stock", f"{today}T09:00:00"),
        ("ELEC-USB-001", "ISSUE", 4, "INV-501 Walk-in Sale", f"{today}T11:15:00"),
        ("ELEC-CAB-002", "RECEIVE", 12, "PO-1001 Initial Stock", f"{today}T09:05:00"),
        ("ELEC-CAB-002", "ISSUE", 5, "INV-502 Bundle Sale", f"{today}T13:30:00"),
        ("ELEC-AUD-003", "RECEIVE", 4, "PO-1002 Audio Delivery", f"{today}T09:30:00"),
        ("ELEC-PER-004", "RECEIVE", 10, "PO-1003 Peripherals", f"{today}T10:00:00"),
        ("ELEC-PER-004", "ISSUE", 2, "INV-503 Office Order", f"{today}T14:20:00"),
        ("ELEC-PWR-005", "RECEIVE", 6, "PO-1004 Power Stock", f"{today}T10:15:00"),
        ("ELEC-PWR-005", "ISSUE", 1, "INV-504 Counter Sale", f"{today}T15:00:00"),
    ]

    for sku, move_type, qty, ref, ts in movements:
        if move_type == "RECEIVE":
            service.receive_stock(sku, qty, ref, movement_at=ts)
        else:
            service.issue_stock(sku, qty, ref, movement_at=ts)

    return True


if __name__ == "__main__":
    database = Database("data/inventory.db")
    svc = InventoryService(database)
    inserted = seed_sample_data(svc)
    if inserted:
        print("Sample electronics inventory seeded into data/inventory.db.")
    else:
        print("Database already contains products; skipping seed.")
    database.close()

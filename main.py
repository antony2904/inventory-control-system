"""Command-line interface for the Inventory & Stock Control System."""

import argparse
from datetime import datetime
from pathlib import Path

from inventory.database import Database
from inventory.exceptions import InventoryError
from inventory.models import Product
from inventory.service import InventoryService
from sample_data import seed_sample_data

DEFAULT_DB_PATH = Path("data/inventory.db")
DEFAULT_REPORT_PATH = Path("reports/stock_report.csv")


def _prompt_int(label: str, default: int | None = None) -> int:
    """Prompt the user until a valid integer is entered (or default if blank)."""
    while True:
        suffix = f" [{default}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        try:
            return int(raw)
        except ValueError:
            print("Invalid input: please enter a whole number.")


def _prompt_float(label: str, default: float | None = None) -> float:
    """Prompt the user until a valid decimal number is entered (or default if blank)."""
    while True:
        suffix = f" [{default:.2f}]" if default is not None else ""
        raw = input(f"{label}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        try:
            return float(raw)
        except ValueError:
            print("Invalid input: please enter a valid number.")


def _prompt_optional_text(label: str, current: str) -> str:
    """Prompt for optional text update, keeping current value when left blank."""
    raw = input(f"{label} [{current}]: ").strip()
    return raw if raw else current


def _print_products(products: list[Product], title: str) -> None:
    """Render a clean table of products and stock levels."""
    print(f"\n=== {title} ({len(products)}) ===")
    if not products:
        print("No matching products found.")
        return

    header = (
        f"{'SKU':<14} {'Name':<26} {'Category':<13} "
        f"{'Price':>8} {'Stock':>7} {'Reorder':>8} {'Status':<10}"
    )
    print(header)
    print("-" * len(header))
    for item in products:
        if not item.is_active:
            status = "INACTIVE"
        elif item.is_low_stock:
            status = "LOW STOCK"
        else:
            status = "OK"
        print(
            f"{item.sku:<14} {item.name[:25]:<26} {item.category[:12]:<13} "
            f"{item.unit_price:>8.2f} {item.current_stock:>7} {item.reorder_level:>8} {status:<10}"
        )


def handle_add_product(service: InventoryService) -> None:
    sku = input("SKU (e.g. ELEC-USB-001): ")
    name = input("Product Name: ")
    category = input("Category: ")
    price = _prompt_float("Unit Price")
    reorder = _prompt_int("Reorder Level", default=5)
    product = service.add_product(sku, name, category, price, reorder)
    print(f"Added product {product.sku} ({product.name}) with stock {product.current_stock}.")


def handle_edit_product(service: InventoryService) -> None:
    sku = input("SKU of product to edit: ")
    current = service.get_product(sku)
    print("Press Enter to keep the current value.")
    new_name = _prompt_optional_text("Product Name", current.name)
    new_category = _prompt_optional_text("Category", current.category)
    new_price = _prompt_float("Unit Price", default=current.unit_price)
    new_reorder = _prompt_int("Reorder Level", default=current.reorder_level)
    updated = service.update_product(
        current.sku,
        name=new_name,
        category=new_category,
        unit_price=new_price,
        reorder_level=new_reorder,
    )
    print(f"Updated product {updated.sku} ({updated.name}).")


def handle_deactivate_product(service: InventoryService) -> None:
    sku = input("SKU to deactivate: ")
    product = service.deactivate_product(sku)
    print(f"Product {product.sku} is now deactivated.")


def handle_search_products(service: InventoryService) -> None:
    query = input("Search by SKU, Name, or Category: ")
    results = service.search_products(query, include_inactive=True)
    _print_products(results, f"Search Results for '{query.strip()}'")


def handle_stock_movement(service: InventoryService, movement_type: str) -> None:
    sku = input("Product SKU: ")
    qty = _prompt_int("Quantity")
    reference = input("Reference / Reason (e.g. PO-101 or Sale #42): ")
    if movement_type == "RECEIVE":
        move = service.receive_stock(sku, qty, reference)
    else:
        move = service.issue_stock(sku, qty, reference)
    updated = service.get_product(move.sku)
    print(
        f"Recorded {move.movement_type} of {move.quantity} for {move.sku}. "
        f"New stock: {updated.current_stock}."
    )


def handle_movement_history(service: InventoryService) -> None:
    sku = input("Product SKU: ")
    history = service.get_movement_history(sku)
    print(f"\n=== Movement History for {sku.strip().upper()} ({len(history)}) ===")
    if not history:
        print("No movements recorded yet.")
        return
    for move in history:
        print(
            f"[{move.movement_at}] {move.movement_type:<7} qty={move.quantity:<4} "
            f"ref='{move.reference}'"
        )


def handle_daily_summary(service: InventoryService) -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    raw_date = input(f"Date YYYY-MM-DD [{today}]: ").strip() or today
    summaries, movements = service.get_daily_summary(raw_date)
    print(f"\n=== Daily Movement Summary ({raw_date}) ===")
    if not summaries:
        print("No stock movements recorded on this date.")
        return

    print(f"{'SKU':<14} {'Product':<26} {'Received':>9} {'Issued':>8} {'Net':>7}")
    print("-" * 68)
    for row in summaries:
        print(
            f"{row.sku:<14} {row.product_name[:25]:<26} "
            f"{row.total_received:>9} {row.total_issued:>8} {row.net_change:>+7}"
        )

    print(f"\nTransactions ({len(movements)}):")
    for move in movements:
        print(
            f"  {move.movement_at} | {move.sku:<14} | {move.movement_type:<7} | "
            f"{move.quantity:>4} | {move.reference}"
        )


def handle_export_csv(service: InventoryService) -> None:
    raw_path = input(f"CSV output path [{DEFAULT_REPORT_PATH}]: ").strip()
    output_path = Path(raw_path) if raw_path else DEFAULT_REPORT_PATH
    saved = service.export_stock_report_csv(output_path)
    print(f"Stock report exported to {saved.resolve()}")


def run_cli(db_path: Path, seed: bool = False) -> None:
    """Run the interactive menu loop for staff and store managers."""
    db = Database(db_path)
    service = InventoryService(db)
    if seed and seed_sample_data(service):
        print("Seeded sample electronics products and stock movements.")

    menu = """
--- Inventory & Stock Control System ---
1. View all active products
2. View all products (including inactive)
3. Search products (SKU / Name / Category)
4. Add product
5. Edit product
6. Deactivate product
7. Receive stock
8. Issue stock
9. View product movement history
10. Low-stock report
11. Daily movement summary
12. Export stock report to CSV
0. Exit
"""
    try:
        while True:
            print(menu)
            choice = input("Choose an option: ").strip()
            try:
                if choice == "1":
                    _print_products(service.list_products(), "Active Products")
                elif choice == "2":
                    _print_products(
                        service.list_products(include_inactive=True), "All Products"
                    )
                elif choice == "3":
                    handle_search_products(service)
                elif choice == "4":
                    handle_add_product(service)
                elif choice == "5":
                    handle_edit_product(service)
                elif choice == "6":
                    handle_deactivate_product(service)
                elif choice == "7":
                    handle_stock_movement(service, "RECEIVE")
                elif choice == "8":
                    handle_stock_movement(service, "ISSUE")
                elif choice == "9":
                    handle_movement_history(service)
                elif choice == "10":
                    _print_products(service.get_low_stock_report(), "Low-Stock Report")
                elif choice == "11":
                    handle_daily_summary(service)
                elif choice == "12":
                    handle_export_csv(service)
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Unknown option. Please choose 0-12.")
            except InventoryError as exc:
                print(f"Error: {exc}")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Inventory & Stock Control System")
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="Path to the SQLite database file (default: data/inventory.db).",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Populate sample products if the database is empty.",
    )
    args = parser.parse_args()
    run_cli(db_path=args.db, seed=args.seed)


if __name__ == "__main__":
    main()

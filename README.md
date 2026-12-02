# Inventory & Stock Control System

A clean, modular Python + SQLite application built for a small electronics retailer to manage products, record traceable stock movements, prevent overselling, monitor low-stock alerts, and export CSV reports.

**Live Demo:** https://voltstock-inventory.onrender.com

---

## Project Structure

```text
inventory_control_system/
├── main.py                  # Interactive CLI entry point
├── web_app.py               # Web dashboard + REST API entry point
├── sample_data.py           # Seeds sample electronics products & stock movements
├── schema.sql               # Standalone SQLite schema (tables, indexes, triggers)
├── inventory/
│   ├── __init__.py          # Public package exports
│   ├── exceptions.py        # Domain-specific errors (DuplicateSKUError, InsufficientStockError, etc.)
│   ├── models.py            # Dataclasses: Product, StockMovement, DailyMovementSummary
│   ├── validators.py        # Pure input validation functions
│   ├── database.py          # SQLite connection manager, auto-setup, BEGIN IMMEDIATE transactions
│   ├── repository.py        # Parameterized SQL queries (ProductRepository, StockMovementRepository)
│   ├── service.py           # InventoryService (business logic, reports, CSV export)
│   └── web_server.py        # Stdlib HTTP server serving REST API & frontend assets
├── web/
│   ├── index.html           # VoltStock dashboard UI
│   ├── styles.css           # Dark/Light themes, glassmorphism, and keyframe animations
│   └── app.js               # Interactive frontend controller
├── reports/
│   └── stock_report.csv     # Sample exported stock report
└── tests/
    ├── test_inventory.py    # Unit & acceptance tests (unittest)
    └── test_web_api.py      # HTTP API & static asset integration tests
```

---

## Architecture & Design Decisions (Easy to Explain)

1. **Layered OOP Design (Separation of Concerns)**
   - **Models (`models.py`)**: Immutable dataclasses (`Product`, `StockMovement`, `DailyMovementSummary`) representing clean domain objects.
   - **Validators (`validators.py`)**: Pure functions enforcing business rules (non-blank names/categories, unique normalized SKUs, positive prices and quantities).
   - **Database (`database.py`)**: Handles SQLite connections, automatically runs `schema.sql` on startup, enforces `PRAGMA foreign_keys = ON`, and wraps writes in `BEGIN IMMEDIATE` transactions to prevent race conditions.
   - **Repositories (`repository.py`)**: Encapsulate all SQL queries using parameterized placeholders (`?`) to prevent SQL injection.
   - **Service (`service.py`)**: Coordinates validation, transaction safety, business rules, daily summaries, and CSV exporting.
   - **CLI (`main.py`)**: Thin presentation layer that prompts the user and prints formatted tables.

2. **Ledger-Based Stock Calculation (Single Source of Truth)**
   - Current stock is **not** stored as a separate mutable column that could get out of sync with movement history.
   - Instead, `current_stock` is calculated directly from the `stock_movements` ledger (`SUM(RECEIVE) - SUM(ISSUE)`).
   - SQLite triggers (`prevent_movement_update`, `prevent_movement_delete`) make `stock_movements` **append-only**, ensuring every stock change stays traceable.

3. **Preventing Overselling (Transaction Safety)**
   - Before inserting an `ISSUE` movement, `InventoryService` opens an atomic `BEGIN IMMEDIATE` transaction, checks `current_stock`, and raises `InsufficientStockError` if `quantity > current_stock`.

---

## Quick Start

Requires **Python 3.10+** (uses only Python's standard library — no external packages needed).

### 1. Run the Web Dashboard (Frontend + REST API)

```bash
python web_app.py --seed --open
```

Then visit `http://127.0.0.1:8000` in your browser.

### 2. Run the CLI with Sample Data

```bash
python main.py --seed
```

### 3. Run the Standalone Sample Seeder

```bash
python sample_data.py
```

### 4. Run the Unit & Acceptance Tests

```bash
python -m unittest discover -s tests -v
```

---

## Deploy Online (Render / Railway)

The repository includes `Procfile`, `render.yaml`, and `requirements.txt`, and `web_app.py` automatically reads the `PORT` environment variable.

### Deploy on Render (Blueprint / Web Service)

1. Sign in to [Render](https://render.com) with GitHub.
2. Click **New + → Blueprint** (or **Web Service**) and select `antony2904/inventory-control-system`.
3. Render automatically picks up `render.yaml` (`startCommand: python web_app.py --host 0.0.0.0 --seed` and `/api/health`).

### Deploy on Railway

1. Sign in to [Railway](https://railway.app) and click **New Project → Deploy from GitHub repo**.
2. Select `antony2904/inventory-control-system`; Railway reads `Procfile` automatically.

> **Persistence note:** On free ephemeral instances (such as Render's free tier), the local SQLite file resets on redeploy/restart and re-seeds sample data. Attach a persistent volume and set `INVENTORY_DB_PATH=/path/to/volume/inventory.db` for permanent cloud storage.

---

## Acceptance Criteria Coverage

- **Unique SKU**: Enforced by `UNIQUE COLLATE NOCASE` in SQLite and mapped to `DuplicateSKUError`.
- **Receive & Issue Calculation**: Receiving 10 units and issuing 3 units computes `7` available units.
- **Negative Stock Protection**: Issuing more than available raises `InsufficientStockError` and rolls back safely.
- **Low-Stock Report**: Returns active products where `current_stock <= reorder_level`.
- **Daily Summary & CSV Export**: Aggregates daily `RECEIVE`, `ISSUE`, and net change, and exports formatted CSV stock reports with headers.

"""Launch the Inventory & Stock Control web dashboard and API server."""

import argparse
import os
from pathlib import Path
import webbrowser

from inventory.database import Database
from inventory.service import InventoryService
from inventory.web_server import create_server
from sample_data import seed_sample_data

DEFAULT_DB_PATH = Path(os.environ.get("INVENTORY_DB_PATH", "data/inventory.db"))


def main() -> None:
    env_port = int(os.environ.get("PORT", "8000"))
    env_host = os.environ.get("HOST", "127.0.0.1")

    parser = argparse.ArgumentParser(description="Inventory & Stock Control Web Dashboard")
    parser.add_argument("--host", default=env_host, help="Host interface (default: 127.0.0.1 or $HOST)")
    parser.add_argument("--port", type=int, default=env_port, help="Port number (default: 8000 or $PORT)")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite DB path")
    parser.add_argument("--seed", action="store_true", help="Seed sample data if empty")
    parser.add_argument("--open", action="store_true", help="Open browser automatically")
    args = parser.parse_args()

    db = Database(args.db)
    if args.seed:
        seed_sample_data(InventoryService(db))

    server = create_server(db, host=args.host, port=args.port)
    url = f"http://{args.host}:{server.server_port}"
    print(f"VoltStock Inventory Dashboard running at {url}")
    print("Press Ctrl+C to stop.")

    if args.open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()
        db.close()


if __name__ == "__main__":
    main()

"""Lightweight stdlib HTTP server exposing REST endpoints and serving the frontend."""

from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import csv
import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from inventory.database import Database
from inventory.exceptions import (
    DuplicateSKUError,
    InactiveProductError,
    InsufficientStockError,
    InventoryError,
    ProductNotFoundError,
    ValidationError,
)
from inventory.models import DailyMovementSummary, Product, StockMovement
from inventory.service import InventoryService

DEFAULT_WEB_DIR = Path(__file__).resolve().parent.parent / "web"

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _serialize_product(product: Product) -> dict[str, Any]:
    data = asdict(product)
    data["is_low_stock"] = product.is_low_stock
    data["stock_value"] = product.stock_value
    return data


def _serialize_movement(movement: StockMovement) -> dict[str, Any]:
    return asdict(movement)


def _serialize_daily_summary(summary: DailyMovementSummary) -> dict[str, Any]:
    data = asdict(summary)
    data["net_change"] = summary.net_change
    return data


def _error_status(exc: InventoryError) -> HTTPStatus:
    if isinstance(exc, ProductNotFoundError):
        return HTTPStatus.NOT_FOUND
    if isinstance(exc, (DuplicateSKUError, InsufficientStockError, InactiveProductError)):
        return HTTPStatus.CONFLICT
    if isinstance(exc, ValidationError):
        return HTTPStatus.BAD_REQUEST
    return HTTPStatus.BAD_REQUEST


class InventoryRequestHandler(BaseHTTPRequestHandler):
    """Handles REST API routes and static frontend assets."""

    service: InventoryService
    web_dir: Path

    def log_message(self, format: str, *args: Any) -> None:
        """Keep server logs concise."""
        return

    def _send_json(self, status: HTTPStatus, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_csv(self, filename: str, content: str) -> None:
        body = content.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValidationError("Request body must be valid JSON.") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON body must be an object.")
        return data

    def _serve_static(self, request_path: str) -> None:
        rel_path = "index.html" if request_path in ("", "/") else request_path.lstrip("/")
        candidate = (self.web_dir / rel_path).resolve()
        web_root = self.web_dir.resolve()

        if web_root not in candidate.parents and candidate != web_root:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not candidate.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content = candidate.read_bytes()
        mime = MIME_TYPES.get(candidate.suffix.lower(), "application/octet-stream")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    # ------------------------------------------------------------------
    # HTTP Method Dispatch
    # ------------------------------------------------------------------

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        try:
            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return

            if path == "/api/products":
                include_inactive = params.get("include_inactive", ["false"])[0].lower() == "true"
                query = params.get("q", [""])[0].strip()
                products = (
                    self.service.search_products(query, include_inactive=include_inactive)
                    if query
                    else self.service.list_products(include_inactive=include_inactive)
                )
                self._send_json(
                    HTTPStatus.OK,
                    {"products": [_serialize_product(p) for p in products]},
                )
                return

            if path.startswith("/api/products/") and path.endswith("/movements"):
                sku = unquote(path.removeprefix("/api/products/").removesuffix("/movements"))
                history = self.service.get_movement_history(sku)
                self._send_json(
                    HTTPStatus.OK,
                    {"movements": [_serialize_movement(m) for m in history]},
                )
                return

            if path.startswith("/api/products/"):
                sku = unquote(path.removeprefix("/api/products/"))
                product = self.service.get_product(sku)
                self._send_json(HTTPStatus.OK, {"product": _serialize_product(product)})
                return

            if path == "/api/reports/low-stock":
                low_items = self.service.get_low_stock_report()
                self._send_json(
                    HTTPStatus.OK,
                    {"products": [_serialize_product(p) for p in low_items]},
                )
                return

            if path == "/api/reports/daily":
                date_str = params.get("date", [None])[0]
                summaries, movements = self.service.get_daily_summary(date_str)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "summaries": [_serialize_daily_summary(s) for s in summaries],
                        "movements": [_serialize_movement(m) for m in movements],
                    },
                )
                return

            if path == "/api/reports/export.csv":
                include_inactive = params.get("include_inactive", ["false"])[0].lower() == "true"
                products = self.service.list_products(include_inactive=include_inactive)
                buffer = io.StringIO()
                writer = csv.writer(buffer)
                writer.writerow(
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
                    ]
                )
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
                self._send_csv("stock_report.csv", buffer.getvalue())
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        except InventoryError as exc:
            self._send_json(_error_status(exc), {"error": str(exc)})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()

            if path == "/api/products":
                product = self.service.add_product(
                    sku=str(body.get("sku", "")),
                    name=str(body.get("name", "")),
                    category=str(body.get("category", "")),
                    unit_price=self._parse_float(body.get("unit_price"), "Unit price"),
                    reorder_level=self._parse_int(body.get("reorder_level", 5), "Reorder level"),
                )
                self._send_json(HTTPStatus.CREATED, {"product": _serialize_product(product)})
                return

            if path == "/api/movements":
                movement_type = str(body.get("movement_type", "")).upper()
                sku = str(body.get("sku", ""))
                quantity = self._parse_int(body.get("quantity"), "Quantity")
                reference = str(body.get("reference", ""))

                if movement_type == "RECEIVE":
                    movement = self.service.receive_stock(sku, quantity, reference)
                elif movement_type == "ISSUE":
                    movement = self.service.issue_stock(sku, quantity, reference)
                else:
                    raise ValidationError("Movement type must be RECEIVE or ISSUE.")

                updated = self.service.get_product(movement.sku)
                self._send_json(
                    HTTPStatus.CREATED,
                    {
                        "movement": _serialize_movement(movement),
                        "product": _serialize_product(updated),
                    },
                )
                return

            if path.startswith("/api/products/") and path.endswith("/deactivate"):
                sku = unquote(path.removeprefix("/api/products/").removesuffix("/deactivate"))
                product = self.service.deactivate_product(sku)
                self._send_json(HTTPStatus.OK, {"product": _serialize_product(product)})
                return

            if path.startswith("/api/products/") and path.endswith("/activate"):
                sku = unquote(path.removeprefix("/api/products/").removesuffix("/activate"))
                product = self.service.activate_product(sku)
                self._send_json(HTTPStatus.OK, {"product": _serialize_product(product)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        except InventoryError as exc:
            self._send_json(_error_status(exc), {"error": str(exc)})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()
            if path.startswith("/api/products/"):
                sku = unquote(path.removeprefix("/api/products/"))
                unit_price = (
                    self._parse_float(body["unit_price"], "Unit price")
                    if "unit_price" in body
                    else None
                )
                reorder_level = (
                    self._parse_int(body["reorder_level"], "Reorder level")
                    if "reorder_level" in body
                    else None
                )
                product = self.service.update_product(
                    sku,
                    name=body.get("name"),
                    category=body.get("category"),
                    unit_price=unit_price,
                    reorder_level=reorder_level,
                )
                self._send_json(HTTPStatus.OK, {"product": _serialize_product(product)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
        except InventoryError as exc:
            self._send_json(_error_status(exc), {"error": str(exc)})

    @staticmethod
    def _parse_int(value: Any, field_name: str) -> int:
        if isinstance(value, bool):
            raise ValidationError(f"{field_name} must be a whole number.")
        try:
            if isinstance(value, float) and not value.is_integer():
                raise ValueError
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"{field_name} must be a whole number.") from exc

    @staticmethod
    def _parse_float(value: Any, field_name: str) -> float:
        if isinstance(value, bool):
            raise ValidationError(f"{field_name} must be a numeric value.")
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"{field_name} must be a numeric value.") from exc


def create_server(
    db: Database,
    host: str = "127.0.0.1",
    port: int = 8000,
    web_dir: Path = DEFAULT_WEB_DIR,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer bound to an InventoryService."""
    service = InventoryService(db)

    class BoundHandler(InventoryRequestHandler):
        pass

    BoundHandler.service = service
    BoundHandler.web_dir = Path(web_dir)
    return ThreadingHTTPServer((host, port), BoundHandler)

"""Integration tests for the HTTP API and frontend static asset serving."""

import json
import threading
import unittest
import urllib.error
import urllib.request

from inventory.database import Database
from inventory.web_server import create_server


class WebServerTestCase(unittest.TestCase):
    """Tests REST API routes and static frontend responses against an ephemeral port."""

    def setUp(self) -> None:
        self.db = Database(":memory:")
        self.server = create_server(self.db, host="127.0.0.1", port=0)
        self.port = self.server.server_port
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.db.close()

    def _request(
        self,
        path: str,
        method: str = "GET",
        payload: dict | None = None,
    ) -> tuple[int, str, bytes]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, resp.headers.get("Content-Type", ""), resp.read()
        except urllib.error.HTTPError as err:
            with err:
                return err.code, err.headers.get("Content-Type", ""), err.read()

    def test_serves_frontend_assets(self) -> None:
        for path, expected_mime in [
            ("/", "text/html"),
            ("/styles.css", "text/css"),
            ("/app.js", "application/javascript"),
        ]:
            status, content_type, body = self._request(path)
            self.assertEqual(status, 200)
            self.assertIn(expected_mime, content_type)
            self.assertGreater(len(body), 100)

    def test_product_and_movement_api_lifecycle(self) -> None:
        # 1. Create product
        status, _, body = self._request(
            "/api/products",
            method="POST",
            payload={
                "sku": "WEB-001",
                "name": "Gaming Mouse",
                "category": "Peripherals",
                "unit_price": 49.99,
                "reorder_level": 5,
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body)["product"]["sku"], "WEB-001")

        # 2. Duplicate SKU returns 409 Conflict
        status, _, body = self._request(
            "/api/products",
            method="POST",
            payload={
                "sku": "web-001",
                "name": "Duplicate Mouse",
                "category": "Peripherals",
                "unit_price": 49.99,
                "reorder_level": 5,
            },
        )
        self.assertEqual(status, 409)
        self.assertIn("WEB-001", json.loads(body)["error"])

        # 3. Receive 10 and issue 3 -> 7 available
        status, _, _ = self._request(
            "/api/movements",
            method="POST",
            payload={
                "sku": "WEB-001",
                "movement_type": "RECEIVE",
                "quantity": 10,
                "reference": "PO-900",
            },
        )
        self.assertEqual(status, 201)

        status, _, body = self._request(
            "/api/movements",
            method="POST",
            payload={
                "sku": "WEB-001",
                "movement_type": "ISSUE",
                "quantity": 3,
                "reference": "Sale-900",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(json.loads(body)["product"]["current_stock"], 7)

        # 4. Oversell blocked with 409 Conflict and stock remains 7
        status, _, _ = self._request(
            "/api/movements",
            method="POST",
            payload={
                "sku": "WEB-001",
                "movement_type": "ISSUE",
                "quantity": 8,
                "reference": "Oversell",
            },
        )
        self.assertEqual(status, 409)

        status, _, body = self._request("/api/products/WEB-001")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["product"]["current_stock"], 7)

        # 5. Export CSV endpoint returns valid CSV headers and row
        status, content_type, csv_bytes = self._request("/api/reports/export.csv")
        self.assertEqual(status, 200)
        self.assertIn("text/csv", content_type)
        csv_text = csv_bytes.decode("utf-8")
        self.assertIn("SKU,Name,Category,Unit Price,Current Stock", csv_text)
        self.assertIn("WEB-001,Gaming Mouse,Peripherals,49.99,7,5,NO", csv_text)


if __name__ == "__main__":
    unittest.main()

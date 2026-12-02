"""SQLite connection management, schema setup, and transaction safety."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
import threading
from typing import Iterator

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema.sql"


class Database:
    """Manages SQLite connections, automatic schema creation, and transactions."""

    def __init__(self, db_path: str | Path = "inventory.db", schema_path: Path = DEFAULT_SCHEMA_PATH) -> None:
        self.db_path = str(db_path)
        self.schema_path = Path(schema_path)
        self._memory_conn: sqlite3.Connection | None = None
        self._memory_lock = threading.RLock()

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        else:
            # Keep one shared connection alive for in-memory test databases.
            self._memory_conn = self._open_connection(check_same_thread=False)

        self.initialize_schema()

    def _open_connection(self, check_same_thread: bool = True) -> sqlite3.Connection:
        """Open a SQLite connection configured with Row factory and foreign keys."""
        conn = sqlite3.connect(
            self.db_path,
            timeout=10.0,
            check_same_thread=check_same_thread,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def initialize_schema(self) -> None:
        """Create tables, indexes, and triggers from schema.sql if missing."""
        schema_sql = self.schema_path.read_text(encoding="utf-8")
        with self.connection() as conn:
            conn.executescript(schema_sql)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a database connection and close file-backed connections afterward."""
        if self._memory_conn is not None:
            with self._memory_lock:
                yield self._memory_conn
            return

        conn = self._open_connection()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute operations inside an atomic IMMEDIATE transaction.

        Using BEGIN IMMEDIATE acquires a reserved write lock upfront so stock
        checks and stock deductions cannot race and create negative inventory.
        """
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def close(self) -> None:
        """Close the persistent connection if using an in-memory database."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None

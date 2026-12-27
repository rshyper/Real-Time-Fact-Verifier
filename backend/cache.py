"""Lightweight SQLite cache with TTL expiry for verification responses."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from backend.schemas import VerifyResponse


class SQLiteCache:
    """Stores serialized VerifyResponse payloads keyed by normalized query hash."""

    def __init__(self, db_path: Path, ttl_hours: float = 6.0) -> None:
        self.db_path = Path(db_path)
        self.ttl_seconds = max(0.0, ttl_hours * 3600.0)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, timeout=5.0)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS verify_cache (
                    cache_key TEXT PRIMARY KEY,
                    cleaned_query TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_verify_cache_created_at
                ON verify_cache (created_at)
                """
            )
            conn.commit()

    def get(self, cache_key: str, *, now: float | None = None) -> VerifyResponse | None:
        """Return a cached VerifyResponse if present and not expired, otherwise None."""
        if self.ttl_seconds <= 0:
            return None

        current_time = time.time() if now is None else now
        with self._connect() as conn:
            row = conn.execute(
                "SELECT response_json, created_at FROM verify_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()

            if row is None:
                return None

            response_json, created_at = row
            if (current_time - float(created_at)) >= self.ttl_seconds:
                conn.execute("DELETE FROM verify_cache WHERE cache_key = ?", (cache_key,))
                conn.commit()
                return None

        data = json.loads(response_json)
        data["cached"] = True
        return VerifyResponse.model_validate(data)

    def set(
        self,
        cache_key: str,
        cleaned_query: str,
        response: VerifyResponse,
        *,
        now: float | None = None,
    ) -> None:
        """Insert or replace a cached response entry."""
        if self.ttl_seconds <= 0:
            return

        current_time = time.time() if now is None else now
        payload = response.model_copy(update={"cached": False}).model_dump_json()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO verify_cache (cache_key, cleaned_query, response_json, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    cleaned_query = excluded.cleaned_query,
                    response_json = excluded.response_json,
                    created_at = excluded.created_at
                """,
                (cache_key, cleaned_query, payload, current_time),
            )
            conn.commit()

    def purge_expired(self, *, now: float | None = None) -> int:
        """Delete expired cache rows and return the number of rows removed."""
        current_time = time.time() if now is None else now
        cutoff = current_time - self.ttl_seconds
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM verify_cache WHERE created_at <= ?",
                (cutoff,),
            )
            conn.commit()
            return cursor.rowcount

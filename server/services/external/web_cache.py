"""SQLite cache for search results and fetched pages.

Every query and page is stored, so re-runs are deterministic, cost no API
credits, and still work offline.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path

from services.external.providers.base import SearchHit


class WebCache:
    def __init__(self, path: Path | None):
        self.conn = None
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(path))
            self.conn.executescript(
                "CREATE TABLE IF NOT EXISTS queries (provider TEXT, query TEXT, hits TEXT, ts REAL,"
                " PRIMARY KEY (provider, query));"
                "CREATE TABLE IF NOT EXISTS pages (url TEXT PRIMARY KEY, title TEXT, text TEXT, ts REAL);"
            )

    def get_hits(self, provider: str, query: str) -> list[SearchHit] | None:
        if not self.conn:
            return None
        row = self.conn.execute(
            "SELECT hits FROM queries WHERE provider=? AND query=?", (provider, query)
        ).fetchone()
        return [SearchHit(**h) for h in json.loads(row[0])] if row else None

    def put_hits(self, provider: str, query: str, hits: list[SearchHit]) -> None:
        if self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO queries VALUES (?, ?, ?, ?)",
                (provider, query, json.dumps([asdict(h) for h in hits]), time.time()),
            )
            self.conn.commit()

    def get_page(self, url: str) -> tuple[str, str] | None:
        if not self.conn:
            return None
        row = self.conn.execute("SELECT title, text FROM pages WHERE url=?", (url,)).fetchone()
        return (row[0], row[1]) if row else None

    def put_page(self, url: str, title: str, text: str) -> None:
        if self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO pages VALUES (?, ?, ?, ?)", (url, title, text, time.time())
            )
            self.conn.commit()

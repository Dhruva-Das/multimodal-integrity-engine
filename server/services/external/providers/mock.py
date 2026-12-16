"""Offline provider for tests: returns canned hits for queries containing a keyword."""

from __future__ import annotations

from services.external.providers.base import SearchHit


class MockProvider:
    name = "mock"

    def __init__(self, fixtures: dict[str, list[SearchHit]] | None = None):
        self.fixtures = fixtures or {}

    def available(self) -> bool:
        return bool(self.fixtures)

    def search(self, query: str, limit: int) -> list[SearchHit]:
        q = query.lower()
        for keyword, hits in self.fixtures.items():
            if keyword.lower() in q:
                return hits[:limit]
        return []

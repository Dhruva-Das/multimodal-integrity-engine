from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str
    content: str | None = None  # full page text when the provider returns it
    provider: str = ""


class SearchProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def search(self, query: str, limit: int) -> list[SearchHit]: ...

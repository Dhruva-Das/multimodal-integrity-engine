"""Exa search, a drop-in alternative to Tavily (SEARCH_PROVIDER=exa, EXA_API_KEY)."""

from __future__ import annotations

import httpx

from services.external.providers.base import SearchHit

API = "https://api.exa.ai/search"


class ExaProvider:
    name = "exa"

    def __init__(self, api_key: str | None, timeout: float = 15):
        self.api_key = api_key
        self.timeout = timeout

    def available(self) -> bool:
        return bool(self.api_key)

    def search(self, query: str, limit: int) -> list[SearchHit]:
        r = httpx.post(
            API,
            headers={"x-api-key": self.api_key},
            json={"query": query, "numResults": limit, "contents": {"text": True}},
            timeout=self.timeout,
        )
        r.raise_for_status()
        return [
            SearchHit(
                h.get("title") or "",
                h.get("url", ""),
                (h.get("text") or "")[:500],
                h.get("text"),
                self.name,
            )
            for h in r.json().get("results", [])
        ]

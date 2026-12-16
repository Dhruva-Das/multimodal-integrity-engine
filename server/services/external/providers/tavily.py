"""Tavily web search (free tier ~1,000 credits/month). Used only when TAVILY_API_KEY is set."""

from __future__ import annotations

import httpx

from services.external.providers.base import SearchHit

API = "https://api.tavily.com/search"


class TavilyProvider:
    name = "tavily"

    def __init__(self, api_key: str | None, timeout: float = 15):
        self.api_key = api_key
        self.timeout = timeout

    def available(self) -> bool:
        return bool(self.api_key)

    def search(self, query: str, limit: int) -> list[SearchHit]:
        r = httpx.post(
            API,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "query": query,
                "max_results": limit,
                "include_raw_content": True,
                "search_depth": "basic",
            },
            timeout=self.timeout,
        )
        r.raise_for_status()
        return [
            SearchHit(
                h.get("title", ""),
                h.get("url", ""),
                h.get("content", ""),
                h.get("raw_content") or None,
                self.name,
            )
            for h in r.json().get("results", [])
        ]

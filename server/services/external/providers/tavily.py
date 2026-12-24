"""Tavily web search (free tier ~1,000 credits/month). Used only when TAVILY_API_KEY is set.

TAVILY_API_KEY_FALLBACK takes over when the first key is rejected or out of quota.
"""

from __future__ import annotations

import logging

import httpx

from services.external.providers.base import SearchHit

API = "https://api.tavily.com/search"
KEY_UNUSABLE = {401, 432, 433}  # rejected, plan limit, pay-as-you-go limit

logger = logging.getLogger(__name__)


class TavilyProvider:
    name = "tavily"

    def __init__(self, api_keys: list[str | None], timeout: float = 15):
        self.api_keys = [k for k in api_keys if k]
        self.timeout = timeout

    def available(self) -> bool:
        return bool(self.api_keys)

    def _post(self, query: str, limit: int) -> httpx.Response:
        return httpx.post(
            API,
            headers={"Authorization": f"Bearer {self.api_keys[0]}"},
            json={
                "query": query,
                "max_results": limit,
                "include_raw_content": True,
                "search_depth": "basic",
            },
            timeout=self.timeout,
        )

    def search(self, query: str, limit: int) -> list[SearchHit]:
        r = self._post(query, limit)
        while r.status_code in KEY_UNUSABLE and len(self.api_keys) > 1:
            logger.warning("tavily key unusable (HTTP %s), using the fallback key", r.status_code)
            self.api_keys.pop(0)
            r = self._post(query, limit)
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

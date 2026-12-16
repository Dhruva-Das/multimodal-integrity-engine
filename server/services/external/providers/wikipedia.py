"""Wikipedia search via the public MediaWiki API (no key needed)."""

from __future__ import annotations

import httpx

from services.external.providers.base import SearchHit

API = "https://en.wikipedia.org/w/api.php"


class WikipediaProvider:
    name = "wikipedia"

    def __init__(self, contact: str | None = None, timeout: float = 15):
        ua = "integrity-engine/0.1 (educational project"
        ua += f"; {contact})" if contact else ")"
        self.client = httpx.Client(headers={"User-Agent": ua}, timeout=timeout)

    def available(self) -> bool:
        return True

    def search(self, query: str, limit: int) -> list[SearchHit]:
        r = self.client.get(
            API,
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": limit,
                "format": "json",
            },
        )
        r.raise_for_status()
        titles = [h["title"] for h in r.json().get("query", {}).get("search", [])]
        hits = []
        # full-text extracts come back one page per request, so ask for each title separately
        for title in titles:
            r = self.client.get(
                API,
                params={
                    "action": "query",
                    "prop": "extracts|revisions",
                    "explaintext": 1,
                    "rvprop": "ids",
                    "titles": title,
                    "format": "json",
                    "formatversion": 2,
                },
            )
            r.raise_for_status()
            for page in r.json().get("query", {}).get("pages", []):
                text = page.get("extract") or ""
                if not text:
                    continue
                revid = (page.get("revisions") or [{}])[0].get("revid")
                url = (
                    f"https://en.wikipedia.org/w/index.php?title={page['title'].replace(' ', '_')}"
                )
                url += f"&oldid={revid}" if revid else ""
                hits.append(SearchHit(page["title"], url, text[:500], text, self.name))
        return hits

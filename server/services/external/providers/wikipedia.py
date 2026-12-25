"""Wikipedia search via the public MediaWiki API (no key needed)."""

from __future__ import annotations

import httpx

from services.external.polite_client import PoliteClient
from services.external.providers.base import SearchHit

API = "https://en.wikipedia.org/w/api.php"

# Published limits per minute are 200 for clients whose User-Agent names a contact
# (URL or email) and 10 for the rest; both intervals stay a little below that.
# https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits
INTERVAL_WITH_CONTACT = 0.35
INTERVAL_ANONYMOUS = 6.5


class WikipediaProvider:
    name = "wikipedia"

    def __init__(self, contact: str | None = None, timeout: float = 15):
        ua = "integrity-engine/0.1 (educational project"
        ua += f"; {contact})" if contact else ")"
        interval = INTERVAL_WITH_CONTACT if contact else INTERVAL_ANONYMOUS
        client = httpx.Client(headers={"User-Agent": ua}, timeout=timeout)
        self.client = PoliteClient(client, min_interval=interval)
        self._pages: dict[str, SearchHit | None] = {}  # different queries often find the same page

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
        titles = [h["title"] for h in r.json().get("query", {}).get("search", [])]
        return [page for title in titles if (page := self._page(title))]

    def _page(self, title: str) -> SearchHit | None:
        """Full text of one article (the API returns whole extracts one page at a time)."""
        if title not in self._pages:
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
            pages = r.json().get("query", {}).get("pages", [])
            self._pages[title] = self._to_hit(pages[0]) if pages else None
        return self._pages[title]

    def _to_hit(self, page: dict) -> SearchHit | None:
        text = page.get("extract") or ""
        if not text:
            return None
        revid = (page.get("revisions") or [{}])[0].get("revid")
        url = f"https://en.wikipedia.org/w/index.php?title={page['title'].replace(' ', '_')}"
        url += f"&oldid={revid}" if revid else ""
        return SearchHit(page["title"], url, text[:500], text, self.name)

"""Download a web page and keep only its main text."""

from __future__ import annotations

import logging

import httpx
import trafilatura

logger = logging.getLogger(__name__)
USER_AGENT = "integrity-engine/0.1 (educational project)"


def fetch_text(url: str, timeout: float = 15) -> str | None:
    try:
        r = httpx.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=timeout, follow_redirects=True
        )
        r.raise_for_status()
    except httpx.HTTPError as exc:
        logger.info("could not fetch %s: %s", url, exc)
        return None
    if "html" not in r.headers.get("content-type", "html"):
        return None
    return trafilatura.extract(r.text, include_comments=False, include_tables=False)

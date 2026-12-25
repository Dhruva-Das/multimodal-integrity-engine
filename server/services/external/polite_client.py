"""HTTP GET for public APIs that throttle: spaces requests out and waits when told to."""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx

THROTTLED = {429, 503}


class PoliteClient:
    def __init__(
        self,
        client: httpx.Client,
        min_interval: float,
        retries: int = 2,
        max_wait: float = 65.0,  # these limits are counted per minute
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.client = client
        self.min_interval = min_interval
        self.retries = retries
        self.max_wait = max_wait
        self.sleep = sleep
        self._last = float("-inf")

    def get(self, url: str, params: dict) -> httpx.Response:
        """Raises httpx.HTTPStatusError if the server still refuses after the retries."""
        for attempt in range(self.retries + 1):
            pause = self.min_interval - (time.monotonic() - self._last)
            if pause > 0:
                self.sleep(pause)
            response = self.client.get(url, params=params)
            self._last = time.monotonic()
            if response.status_code not in THROTTLED or attempt == self.retries:
                break
            wait = _retry_after(response, default=5.0 * (attempt + 1))
            if wait > self.max_wait:
                break  # coming back earlier than asked would only prolong the block
            self.sleep(wait)
        response.raise_for_status()
        return response


def _retry_after(response: httpx.Response, default: float) -> float:
    try:
        return max(float(response.headers["retry-after"]), 1.0)
    except (KeyError, ValueError):
        return default

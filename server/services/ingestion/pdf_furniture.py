"""Remove running headers, footers and page numbers from PDF pages.

A line is treated as furniture when it sits in the top or bottom band of the
page and the same (normalised) text recurs on enough pages. Page numbers are
normalised to '#', so "Page 3 of 12" and "Page 4 of 12" count as the same line.
Cross-document repetition (a shared case prompt) is NOT handled here; that is
the template mask's job, so it gets reported instead of silently dropped.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from rapidfuzz import fuzz

from config.engine_config import PdfConfig

_DIGITS = re.compile(r"\d+")
_ROMAN = re.compile(r"\b[ivxlcdm]+\b")
_SPACES = re.compile(r"\s+")
_PAGE_NUMBER = re.compile(r"^\W*(page\s*)?(#|[ivxlcdm]+)(\s*(of|/)\s*#)?\W*$")


@dataclass
class PdfLine:
    text: str
    page: int  # 1-based
    block: int  # text block (paragraph) index on the page, 1-based
    x0: float
    y0: float
    x1: float
    y1: float
    page_height: float

    @property
    def rel_top(self) -> float:
        """0 at the top of the page, 1 at the bottom (PDF y grows upwards)."""
        return 1.0 - self.y1 / self.page_height if self.page_height else 0.5

    @property
    def rel_bottom(self) -> float:
        return 1.0 - self.y0 / self.page_height if self.page_height else 0.5


def furniture_key(text: str) -> str:
    key = text.casefold()
    key = _DIGITS.sub("#", key)
    key = _ROMAN.sub("#", key)
    key = key.rstrip(". ")
    return _SPACES.sub(" ", key).strip()


def _band(line: PdfLine, band: float) -> str | None:
    if line.rel_bottom <= band:
        return "top"
    if line.rel_top >= 1.0 - band:
        return "bottom"
    return None


def remove_furniture(
    pages: list[list[PdfLine]], cfg: PdfConfig
) -> tuple[list[list[PdfLine]], list[str]]:
    n_pages = len(pages)
    removed: list[str] = []

    # page numbers are always removed when they sit in a band
    candidates: dict[tuple[str, str], set[int]] = defaultdict(set)
    for page_lines in pages:
        for line in page_lines:
            band = _band(line, cfg.furniture_band)
            if band:
                candidates[(band, furniture_key(line.text))].add(line.page)

    repeated: set[tuple[str, str]] = set()
    if n_pages > 2:
        need = max(cfg.furniture_min_pages, cfg.furniture_min_page_frac * n_pages)
        odd = {p for p in range(1, n_pages + 1) if p % 2}
        even = set(range(1, n_pages + 1)) - odd
        keys = list(candidates)
        for i, key in enumerate(keys):
            # fuzzy merge running titles that vary slightly between pages
            pages_seen = set(candidates[key])
            for other in keys[i + 1 :]:
                if other[0] == key[0] and fuzz.ratio(key[1], other[1]) >= 90:
                    pages_seen |= candidates[other]
            alt = (
                len(odd) >= 2
                and len(even) >= 2
                and (
                    len(pages_seen & odd) >= max(2, cfg.furniture_min_page_frac * len(odd))
                    or len(pages_seen & even) >= max(2, cfg.furniture_min_page_frac * len(even))
                )
            )
            if len(pages_seen) >= need or alt:
                repeated.add(key)

    kept_pages: list[list[PdfLine]] = []
    for page_lines in pages:
        total_chars = sum(len(ln.text) for ln in page_lines) or 1
        stripped_chars = 0
        # never strip more than ~20% of a page, but sparse pages (title pages, short
        # test files) still get their header and page number removed
        strip_budget = max(
            cfg.furniture_max_strip_frac * total_chars, cfg.furniture_min_strip_chars
        )
        kept: list[PdfLine] = []
        for line in page_lines:
            band = _band(line, cfg.furniture_band)
            key = furniture_key(line.text)
            too_long = len(line.text.split()) > cfg.furniture_max_words
            is_furniture = (
                band is not None
                and not too_long
                and (_PAGE_NUMBER.match(key) is not None or (band, key) in repeated)
            )
            if is_furniture and stripped_chars + len(line.text) <= strip_budget:
                stripped_chars += len(line.text)
                removed.append(f"p.{line.page}: {line.text.strip()}")
                continue
            kept.append(line)
        kept_pages.append(kept)
    return kept_pages, removed

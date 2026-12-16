"""Human-readable locations for reports: 'p.2 ¶3 l.4-9', 'p.≈2 ¶14', '00:00:01 - 00:00:24'."""

from __future__ import annotations

from models.document_models import Location
from models.enums import Modality, PageSource
from utils.time_utils import format_span


def page_label(loc: Location) -> str | None:
    if loc.page_start is None:
        return None
    approx = "≈" if loc.page_source is PageSource.ESTIMATED else ""
    if loc.page_end and loc.page_end != loc.page_start:
        return f"pp.{approx}{loc.page_start}–{loc.page_end}"
    return f"p.{approx}{loc.page_start}"


def short_location(loc: Location | None) -> str:
    if loc is None:
        return "?"
    if loc.modality is Modality.AUDIO and loc.t_start is not None:
        return format_span(loc.t_start, loc.t_end or loc.t_start)
    parts = []
    if loc.modality is Modality.PDF and loc.page_start is not None and loc.line_start is not None:
        if loc.page_end != loc.page_start:
            return f"p.{loc.page_start} l.{loc.line_start} – p.{loc.page_end} l.{loc.line_end}"
        parts.append(f"p.{loc.page_start}")
        if loc.paragraph_start:
            parts.append(f"¶{loc.paragraph_start}")
        lines = f"l.{loc.line_start}"
        if loc.line_end and loc.line_end != loc.line_start:
            lines += f"–{loc.line_end}"
        parts.append(lines)
        return " ".join(parts)
    page = page_label(loc)
    if page and loc.modality is not Modality.KB:
        parts.append(page)
    if loc.paragraph_start:
        para = f"¶{loc.paragraph_start}"
        if loc.paragraph_end and loc.paragraph_end != loc.paragraph_start:
            para += f"–{loc.paragraph_end}"
        parts.append(para)
    if loc.heading_path and loc.modality is not Modality.KB:
        parts.append(f'§"{loc.heading_path[-1][:40]}"')
    return " ".join(parts) or "?"


def location_fields(loc: Location | None, prefix: str) -> dict:
    """Fields for the brief's `location` object, e.g. query_page / matched_timestamp."""
    if loc is None:
        return {}
    out: dict = {}
    if loc.modality is Modality.AUDIO and loc.t_start is not None:
        out[f"{prefix}_timestamp"] = format_span(loc.t_start, loc.t_end or loc.t_start)
        return out
    if loc.page_start is not None and loc.modality is not Modality.KB:
        out[f"{prefix}_page"] = loc.page_start
    if loc.paragraph_start is not None:
        out[f"{prefix}_paragraph"] = loc.paragraph_start
    if loc.line_start is not None:
        out[f"{prefix}_lines"] = [loc.line_start, loc.line_end]
    return out


def detailed_location(loc: Location | None) -> dict:
    if loc is None:
        return {}
    out = {
        "page_start": loc.page_start,
        "page_end": loc.page_end,
        "page_source": str(loc.page_source) if loc.page_source else None,
        "paragraph": loc.paragraph_start,
        "lines": [loc.line_start, loc.line_end] if loc.line_start is not None else None,
        "heading_path": loc.heading_path or None,
        "timestamp": format_span(loc.t_start, loc.t_end or loc.t_start)
        if loc.t_start is not None
        else None,
        "display": short_location(loc),
    }
    return {k: v for k, v in out.items() if v is not None}

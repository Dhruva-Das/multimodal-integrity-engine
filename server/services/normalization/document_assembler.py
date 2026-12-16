"""Join extractor units into one display text and remember where each char came from.

The offset map is what lets any span of text (a sentence, a matched passage)
be traced back to its page/paragraph/line or audio timestamps.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field

from models.document_models import Location, TextUnit
from services.normalization.text_cleaner import clean_text, should_dehyphenate, strip_bullet


@dataclass
class AssembledText:
    text: str
    spans: list[tuple[int, int]] = field(default_factory=list)  # char span per unit
    units: list[TextUnit] = field(default_factory=list)
    starts: list[int] = field(default_factory=list)

    def units_in(self, start: int, end: int) -> list[int]:
        """Indices of units overlapping [start, end)."""
        i = max(bisect_right(self.starts, start) - 1, 0)
        out = []
        while i < len(self.spans) and self.spans[i][0] < end:
            if self.spans[i][1] > start:
                out.append(i)
            i += 1
        return out

    def location(self, start: int, end: int) -> Location | None:
        idx = self.units_in(start, end)
        if not idx:
            return None
        first, last = self.units[idx[0]].location, self.units[idx[-1]].location
        loc = first.merge(last) if len(idx) > 1 else first
        if len(idx) > 2:
            loc.bboxes = [b for i in idx for b in self.units[i].location.bboxes]
        return loc


def assemble(units: list[TextUnit]) -> AssembledText:
    """Clean every unit and join them; paragraph breaks become blank lines."""
    out: list[str] = []
    spans: list[tuple[int, int]] = []
    kept: list[TextUnit] = []
    pos = 0
    pending_break = ""

    for unit in units:
        text = clean_text(unit.text)
        if unit.kind in ("body", "list"):
            text, is_list = strip_bullet(text)
            if is_list:
                unit.kind = "list"
                pending_break = "\n\n" if out else ""
        if not text:
            if unit.break_after == "\n\n":
                pending_break = "\n\n"
            continue

        if out:
            prev = out[-1]
            if pending_break != "\n\n" and should_dehyphenate(prev, text):
                # glue the halves of a hyphenated word back together
                out[-1] = prev[:-1]
                pos -= 1
                s, _ = spans[-1]
                spans[-1] = (s, pos)
                sep = ""
            else:
                sep = "\n\n" if pending_break == "\n\n" else " "
            out.append(sep)
            pos += len(sep)

        spans.append((pos, pos + len(text)))
        out.append(text)
        kept.append(unit)
        pos += len(text)
        # list items and table cells end a "paragraph" so they never merge into prose
        pending_break = "\n\n" if unit.kind in ("list", "table", "heading") else unit.break_after

    text = "".join(out)
    return AssembledText(text, spans, kept, [s for s, _ in spans])

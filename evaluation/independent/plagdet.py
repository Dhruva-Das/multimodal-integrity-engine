"""PAN text-alignment scores (Potthast et al., 2010): macro precision and recall,
granularity and plagdet, on character spans in both the suspicious and the source text.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    pair: str
    q_start: int
    q_end: int
    s_start: int
    s_end: int

    @property
    def size(self) -> int:
        return self.q_end - self.q_start + self.s_end - self.s_start


def _overlap(a: int, b: int, c: int, d: int) -> tuple[int, int] | None:
    lo, hi = max(a, c), min(b, d)
    return (lo, hi) if lo < hi else None


def _touches(a: Span, b: Span) -> bool:
    return (
        a.pair == b.pair
        and _overlap(a.q_start, a.q_end, b.q_start, b.q_end) is not None
        and _overlap(a.s_start, a.s_end, b.s_start, b.s_end) is not None
    )


def _covered(intervals: list[tuple[int, int]]) -> int:
    total, end = 0, -1
    for lo, hi in sorted(intervals):
        total += max(0, hi - max(lo, end))
        end = max(end, hi)
    return total


def _share(span: Span, others: list[Span]) -> float:
    """Part of span covered by the others that touch it on both sides."""
    hits = [o for o in others if _touches(span, o)]
    q = [_overlap(span.q_start, span.q_end, o.q_start, o.q_end) for o in hits]
    s = [_overlap(span.s_start, span.s_end, o.s_start, o.s_end) for o in hits]
    return (_covered(q) + _covered(s)) / span.size if hits else 0.0


def pair_totals(cases: list[Span], detections: list[Span]) -> tuple:
    """Sums for one document pair. Pairs never touch each other, so these simply add up."""
    counts = [n for c in cases if (n := sum(_touches(c, d) for d in detections))]
    return (
        sum(_share(c, detections) for c in cases),
        len(cases),
        sum(_share(d, cases) for d in detections),
        len(detections),
        sum(counts),
        len(counts),
    )


def combine(totals: list[tuple]) -> dict:
    recall_sum, cases, precision_sum, detections, touching, found = (
        sum(column) for column in zip(*totals, strict=True)
    )
    recall = recall_sum / cases if cases else 0.0
    precision = precision_sum / detections if detections else 0.0
    granularity = touching / found if found else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "granularity": round(granularity, 3),
        "plagdet": round(f1 / math.log2(1 + granularity), 3),
    }


def plagdet(cases: list[Span], detections: list[Span]) -> dict:
    return combine([pair_totals(cases, detections)])

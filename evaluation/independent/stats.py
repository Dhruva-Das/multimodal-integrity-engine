"""Intervals and scores shared by the independent evaluation."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence


def wilson(hits: int, n: int, z: float = 1.96) -> list[float] | None:
    """95% interval for a proportion; behaves well for small n and rates near 0 or 1."""
    if n == 0:
        return None
    p, z2 = hits / n, z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def rate(hits: int, n: int) -> dict:
    return {
        "hits": hits,
        "n": n,
        "rate": round(hits / n, 3) if n else None,
        "ci95": wilson(hits, n),
    }


def bootstrap(
    groups: Sequence[Sequence], score: Callable[[list], float | None], rounds: int, seed: int
) -> list[float] | None:
    """Percentile interval, resampling whole groups (documents, or one student's answers)."""
    rng = random.Random(seed)
    values = []
    for _ in range(rounds):
        sample = [item for g in rng.choices(groups, k=len(groups)) for item in g]
        if (value := score(sample)) is not None:
            values.append(value)
    if not values:
        return None
    values.sort()
    return [round(values[int(q * (len(values) - 1))], 3) for q in (0.025, 0.975)]

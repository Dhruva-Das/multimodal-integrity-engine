"""Exact cosine search over L2-normalised vectors.

FAISS IndexFlatIP is exact (no approximation), which is what we want at this
scale. range_search returns every pair above a threshold rather than a fixed
top-k, so a template repeated in many documents can't crowd out real matches.
A NumPy implementation is kept as a fallback and to test against.
"""

from __future__ import annotations

import numpy as np

try:
    import faiss
except ImportError:  # pragma: no cover
    faiss = None


class VectorIndex:
    def __init__(self, dim: int, use_faiss: bool = True):
        self.dim = dim
        self.use_faiss = use_faiss and faiss is not None
        self._vecs = np.zeros((0, dim), dtype=np.float32)
        self._faiss = faiss.IndexFlatIP(dim) if self.use_faiss else None

    def __len__(self) -> int:
        return self._vecs.shape[0]

    def add(self, vecs: np.ndarray) -> None:
        vecs = np.ascontiguousarray(vecs, dtype=np.float32)
        self._vecs = np.vstack([self._vecs, vecs])
        if self._faiss is not None:
            self._faiss.add(vecs)

    def range_search(self, queries: np.ndarray, threshold: float) -> list[list[tuple[int, float]]]:
        """For every query, all (row, cosine) with cosine >= threshold."""
        queries = np.ascontiguousarray(queries, dtype=np.float32)
        if len(self) == 0 or len(queries) == 0:
            return [[] for _ in range(len(queries))]
        if self._faiss is not None:
            lims, dist, ids = self._faiss.range_search(queries, float(threshold))
            return [
                list(
                    zip(
                        ids[lims[i] : lims[i + 1]].tolist(),
                        dist[lims[i] : lims[i + 1]].tolist(),
                        strict=True,
                    )
                )
                for i in range(len(queries))
            ]
        sims = queries @ self._vecs.T
        return [
            [(int(j), float(sims[i, j])) for j in np.nonzero(sims[i] >= threshold)[0]]
            for i in range(len(queries))
        ]

    def vectors(self) -> np.ndarray:
        return self._vecs

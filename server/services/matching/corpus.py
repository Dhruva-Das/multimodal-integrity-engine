"""Documents plus their sentence / window / chunk embeddings, encoded in one pass."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from models.document_models import Document
from services.representation.encoder import Encoder
from services.representation.vector_index import VectorIndex


@dataclass
class EmbeddedDoc:
    doc: Document
    sent_vecs: np.ndarray
    win_vecs: np.ndarray
    chunk_vecs: np.ndarray
    external: bool = False
    title: str | None = None
    url: str | None = None

    @property
    def doc_id(self) -> str:
        return self.doc.doc_id


@dataclass
class WindowIndex:
    index: VectorIndex
    owner: list[tuple[int, int]] = field(default_factory=list)  # row -> (doc position, window idx)


def embed_documents(
    docs: list[Document], encoder: Encoder, external: bool = False
) -> list[EmbeddedDoc]:
    texts: list[str] = []
    spans = []
    for d in docs:
        start = len(texts)
        texts += [s.text for s in d.sentences]
        texts += [w.text for w in d.windows]
        texts += [c.text for c in d.chunks]
        spans.append((start, len(d.sentences), len(d.windows), len(d.chunks)))
    vecs = encoder.encode(texts) if texts else np.zeros((0, 384), dtype=np.float32)
    dim = vecs.shape[1] if len(vecs) else 384

    out = []
    for d, (start, ns, nw, nc) in zip(docs, spans, strict=True):
        a, b, c = start + ns, start + ns + nw, start + ns + nw + nc
        out.append(
            EmbeddedDoc(
                d,
                vecs[start:a] if ns else np.zeros((0, dim), np.float32),
                vecs[a:b] if nw else np.zeros((0, dim), np.float32),
                vecs[b:c] if nc else np.zeros((0, dim), np.float32),
                external=external,
                title=d.meta.get("title"),
                url=d.meta.get("url"),
            )
        )
    return out


def build_window_index(edocs: list[EmbeddedDoc]) -> WindowIndex:
    dim = next((e.win_vecs.shape[1] for e in edocs if len(e.win_vecs)), 384)
    wi = WindowIndex(VectorIndex(dim))
    for pos, e in enumerate(edocs):
        if len(e.win_vecs):
            wi.index.add(e.win_vecs)
            wi.owner += [(pos, w) for w in range(len(e.win_vecs))]
    return wi

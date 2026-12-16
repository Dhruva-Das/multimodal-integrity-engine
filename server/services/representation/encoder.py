"""Sentence-transformer encoder with an on-disk embedding cache.

Vectors are L2-normalised, so a dot product between two of them *is* their
cosine similarity. That is what lets FAISS's inner-product index do exact
cosine search.
"""

from __future__ import annotations

import logging
import sqlite3
from functools import cached_property
from pathlib import Path
from threading import Lock

import numpy as np

from config import settings
from utils.hashing import text_hash

logger = logging.getLogger(__name__)
_ENCODERS: dict[str, Encoder] = {}
_LOCK = Lock()


class EmbeddingCache:
    def __init__(self, path: Path | None):
        self.conn = None
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(path), check_same_thread=False)
            self.conn.execute("CREATE TABLE IF NOT EXISTS emb (h TEXT PRIMARY KEY, v BLOB)")

    def get_many(self, hashes: list[str]) -> dict[str, np.ndarray]:
        if not self.conn or not hashes:
            return {}
        out = {}
        for i in range(0, len(hashes), 500):
            part = hashes[i : i + 500]
            marks = ",".join("?" * len(part))
            for h, blob in self.conn.execute(f"SELECT h, v FROM emb WHERE h IN ({marks})", part):
                out[h] = np.frombuffer(blob, dtype=np.float32)
        return out

    def put_many(self, items: dict[str, np.ndarray]) -> None:
        if self.conn and items:
            self.conn.executemany(
                "INSERT OR REPLACE INTO emb VALUES (?, ?)",
                [(h, v.astype(np.float32).tobytes()) for h, v in items.items()],
            )
            self.conn.commit()


class Encoder:
    def __init__(
        self,
        name: str,
        revision: str | None = None,
        batch_size: int = 64,
        cache_dir: Path | None = None,
    ):
        self.name = name
        self.revision = revision
        self.batch_size = batch_size
        short = name.split("/")[-1]
        self.cache = EmbeddingCache(cache_dir / f"{short}.sqlite" if cache_dir else None)

    @cached_property
    def model(self):
        from sentence_transformers import SentenceTransformer

        logger.info("loading embedder %s", self.name)
        return SentenceTransformer(
            self.name,
            device="cpu",
            revision=self.revision,
            cache_folder=str(settings.MODEL_CACHE_DIR / "hf"),
        )

    @property
    def max_tokens(self) -> int:
        return int(self.model.max_seq_length)

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer.tokenize(text))

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        hashes = [text_hash(t) for t in texts]
        cached = self.cache.get_many(list(set(hashes)))
        missing = sorted(
            {h: t for h, t in zip(hashes, texts, strict=True) if h not in cached}.items()
        )
        if missing:
            vecs = self.model.encode(
                [t for _, t in missing],
                batch_size=self.batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            ).astype(np.float32)
            fresh = {h: v for (h, _), v in zip(missing, vecs, strict=True)}
            self.cache.put_many(fresh)
            cached.update(fresh)
        return np.stack([cached[h] for h in hashes]).astype(np.float32)


def get_encoder(
    name: str, revision: str | None = None, batch_size: int = 64, cache_dir: Path | None = None
) -> Encoder:
    with _LOCK:
        if name not in _ENCODERS:
            _ENCODERS[name] = Encoder(name, revision, batch_size, cache_dir)
        return _ENCODERS[name]

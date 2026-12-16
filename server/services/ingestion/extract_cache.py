"""On-disk cache of extraction results keyed by file hash + extractor settings.

Re-running the CLI on the same folder then skips PDF parsing and ASR entirely.
Pickle is fine here: the cache is local, never shared and never committed.
"""

from __future__ import annotations

import pickle
from pathlib import Path

from models.document_models import ExtractionResult

CACHE_VERSION = "2"  # bump when extractor output changes (2: OCR)


class ExtractCache:
    def __init__(self, root: Path | None):
        self.root = root
        if root:
            root.mkdir(parents=True, exist_ok=True)

    def _path(self, sha256: str, key: str) -> Path:
        return self.root / f"{sha256[:24]}_{key}_v{CACHE_VERSION}.pkl"

    def get(self, sha256: str, key: str) -> ExtractionResult | None:
        if not self.root:
            return None
        path = self._path(sha256, key)
        if not path.exists():
            return None
        try:
            return pickle.loads(path.read_bytes())
        except Exception:
            path.unlink(missing_ok=True)
            return None

    def put(self, sha256: str, key: str, result: ExtractionResult) -> None:
        if self.root and not result.failed:
            self._path(sha256, key).write_bytes(pickle.dumps(result))

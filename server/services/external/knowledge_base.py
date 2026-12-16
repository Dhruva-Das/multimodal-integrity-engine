"""Load the local reference corpus (Wikipedia extracts + public-domain case sources).

Two header styles are accepted:
  * 'key: value' lines ending with a line of '=' characters (Wikipedia extracts)
  * YAML-style front matter between '---' lines (case sources)
"""

from __future__ import annotations

import logging
from pathlib import Path

from config.engine_config import SegmentConfig
from models.document_models import Document
from services.external.text_document import document_from_text

logger = logging.getLogger(__name__)


def parse_kb_file(raw: str) -> tuple[dict, str]:
    lines = raw.splitlines()
    meta: dict = {}
    body_start = 0
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                body_start = i + 1
                break
            if ":" in line and not line.startswith(" "):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    else:
        for i, line in enumerate(lines):
            if set(line.strip()) == {"="} and len(line.strip()) > 10:
                body_start = i + 1
                break
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    meta.setdefault("title", meta.get("source_title", ""))
    meta.setdefault("url", meta.get("source_url", meta.get("permalink", "")))
    return meta, "\n".join(lines[body_start:])


def load_knowledge_base(kb_dir: str | Path, cfg: SegmentConfig) -> list[Document]:
    root = Path(kb_dir)
    if not root.exists():
        logger.info("no reference corpus at %s; external matching uses web sources only", root)
        return []
    docs = []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in (".txt", ".md") or path.name.upper().startswith(
            ("ATTRIBUTION", "README")
        ):
            continue
        meta, body = parse_kb_file(path.read_text(encoding="utf-8", errors="replace"))
        if not body.strip():
            continue
        meta.update(path=str(path), source="local_kb")
        doc_id = f"kb:{path.relative_to(root).as_posix()}"
        doc = document_from_text(doc_id, body, meta, cfg)
        if doc.sentences:
            docs.append(doc)
    logger.info("loaded %d reference documents from %s", len(docs), root)
    return docs

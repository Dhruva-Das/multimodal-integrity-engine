"""Find submission files in the input folder.

Only known submission types are picked up. Metadata such as
dataset_manifest.json or notes.md is skipped and listed, never ingested.
Files with an unknown extension are sniffed: a PDF saved as .bin is still a PDF.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from config.engine_config import DiscoverConfig
from models.enums import FileKind
from services.ingestion.file_sniffer import expected_kind, sniff


@dataclass
class Candidate:
    path: Path
    doc_id: str
    declared_ext: str
    kind: FileKind
    extension_mismatch: bool = False


@dataclass
class DiscoveryResult:
    candidates: list[Candidate] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)


def _is_hidden(rel: Path) -> bool:
    return any(part.startswith((".", "~$", "__")) for part in rel.parts)


def discover(input_dir: str | Path, cfg: DiscoverConfig) -> DiscoveryResult:
    root = Path(input_dir).resolve()
    allow = {e.lower() for e in cfg.allow_ext}
    skip = {e.lower() for e in cfg.skip_ext}
    result = DiscoveryResult()

    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        # don't follow links that point outside the input folder
        try:
            path.resolve().relative_to(root)
        except ValueError:
            continue
        rel = path.relative_to(root)
        doc_id = rel.as_posix()
        ext = path.suffix.lower()

        if _is_hidden(rel):
            continue
        if ext in skip:
            result.skipped.append({"file": doc_id, "reason": "not a submission (metadata)"})
            continue

        if path.stat().st_size == 0:
            # can't sniff an empty file; trust the extension so it gets a proper report
            kind = expected_kind(ext)
            result.candidates.append(Candidate(path, doc_id, ext, kind))
            continue

        kind = sniff(path)
        if ext in allow or ext == ".doc":
            mismatch = kind is not FileKind.UNKNOWN and kind is not expected_kind(ext)
            if kind is FileKind.UNKNOWN:
                kind = expected_kind(ext)  # extractor will report it as corrupted
            result.candidates.append(Candidate(path, doc_id, ext, kind, mismatch))
        elif cfg.sniff_unknown and kind is not FileKind.UNKNOWN:
            result.candidates.append(Candidate(path, doc_id, ext, kind, extension_mismatch=True))
        else:
            result.candidates.append(Candidate(path, doc_id, ext, FileKind.UNKNOWN))

    return result

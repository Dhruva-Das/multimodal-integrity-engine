"""Run the right extractor for every discovered file, isolated and time-boxed.

Documents run in a process pool (PDFium is not thread-safe, and a hung parser
has to be killable, which threads can't do). Media runs in its own single
worker so the Whisper model loads once. Any crash or timeout becomes an issue
on that one document; the batch always continues.
"""

from __future__ import annotations

import hashlib
import logging
import os
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import contextmanager

from pebble import CONSTS, ProcessPool

from config.engine_config import EngineConfig
from models.document_models import Document, ExtractionResult, Issue
from models.enums import FileKind, IssueCode, Modality, Severity
from services.ingestion.discovery import Candidate
from services.ingestion.extract_cache import ExtractCache
from utils.hashing import sha256_file

logger = logging.getLogger(__name__)
STAGE = "extract"

# Windows can need more than pebble's default 3 s to end a worker holding a loaded model
CONSTS.term_timeout = 15


@contextmanager
def _worker_pool(size: int):
    """A pool whose slow shutdown can't lose results that were already collected."""
    pool = ProcessPool(max_workers=size)
    try:
        yield pool
    finally:
        pool.close()
        try:
            pool.join()
        except RuntimeError as exc:
            logger.warning("an extraction worker was slow to exit: %s", exc)


def _issue(code, severity, message, hint=None) -> Issue:
    return Issue(code, severity, message, STAGE, hint)


def run_extractor(path: str, kind: str, cfg_json: dict, fast_asr: bool) -> ExtractionResult:
    """Top-level so it can be pickled into worker processes."""
    cfg = EngineConfig.model_validate(cfg_json)
    if kind == FileKind.PDF:
        from services.ingestion.pdf_extractor import extract_pdf

        return extract_pdf(path, cfg.pdf, cfg.limits)
    if kind == FileKind.DOCX:
        from services.ingestion.docx_extractor import extract_docx

        return extract_docx(path, cfg.docx)
    if kind == FileKind.MEDIA:
        from services.ingestion.media_extractor import extract_media

        return extract_media(path, cfg.media, cfg.limits, fast=fast_asr)
    raise ValueError(f"no extractor for {kind}")


def _precheck(doc: Document, cand: Candidate, cfg: EngineConfig) -> bool:
    """Problems we can report without running an extractor. Returns False to skip."""
    size = cand.path.stat().st_size
    if size == 0:
        doc.add_issue(
            _issue(
                IssueCode.EMPTY_FILE,
                Severity.ERROR,
                "file is empty (0 bytes)",
                "Ask the submitter to upload the file again",
            )
        )
        return False
    if size > cfg.limits.max_file_mb * 1024 * 1024:
        doc.add_issue(
            _issue(
                IssueCode.TOO_LARGE,
                Severity.ERROR,
                f"file is {size / 1e6:.0f} MB (limit {cfg.limits.max_file_mb:g} MB)",
            )
        )
        return False
    if cand.kind is FileKind.LEGACY_DOC:
        doc.add_issue(
            _issue(
                IssueCode.LEGACY_FORMAT,
                Severity.ERROR,
                "legacy .doc format is not supported",
                "Save it as .docx or PDF",
            )
        )
        return False
    if cand.kind is FileKind.ENCRYPTED_OOXML:
        doc.add_issue(
            _issue(
                IssueCode.ENCRYPTED,
                Severity.ERROR,
                "document is password protected",
                "Ask the submitter for an unprotected copy",
            )
        )
        return False
    if cand.kind is FileKind.UNKNOWN:
        doc.add_issue(
            _issue(
                IssueCode.UNSUPPORTED_TYPE,
                Severity.ERROR,
                f"unsupported file type ({cand.declared_ext or 'no extension'})",
                "Submit PDF, DOCX or MP4",
            )
        )
        return False
    if cand.extension_mismatch:
        doc.add_issue(
            _issue(
                IssueCode.EXTENSION_MISMATCH,
                Severity.WARNING,
                f"file named {cand.declared_ext} is actually {cand.kind}",
            )
        )
    return True


def _timeout_for(cand: Candidate, cfg: EngineConfig) -> float:
    lim = cfg.limits
    if cand.kind is FileKind.MEDIA:
        try:
            from services.ingestion.audio_decoder import open_container

            with open_container(cand.path) as c:
                seconds = (c.duration or 0) / 1_000_000
        except Exception:
            seconds = 60
        seconds = min(seconds, lim.max_media_minutes * 60)
        return 120 + lim.media_timeout_factor * seconds
    est_pages = max(1, cand.path.stat().st_size // 60_000)
    return lim.doc_timeout_s + lim.per_page_timeout_s * min(est_pages, lim.max_pages)


def _cache_key(cand: Candidate, cfg: EngineConfig, fast_asr: bool) -> str:
    section = (
        cfg.media
        if cand.kind is FileKind.MEDIA
        else (cfg.pdf if cand.kind is FileKind.PDF else cfg.docx)
    )
    blob = f"{cand.kind}|{section.model_dump_json()}|{fast_asr}".encode()
    return hashlib.sha1(blob).hexdigest()[:10]


def _apply(doc: Document, result: ExtractionResult) -> None:
    for issue in result.issues:
        doc.add_issue(issue)
    doc.meta["extraction"] = result.meta
    doc.meta["extractor"] = result.extractor
    doc.meta["units"] = result.units


def extract_all(
    candidates: list[Candidate],
    cfg: EngineConfig,
    workers: int = 2,
    fast_asr: bool = False,
    cache: ExtractCache | None = None,
) -> list[Document]:
    cache = cache or ExtractCache(None)
    cfg_json = cfg.model_dump(mode="json")
    docs: dict[str, Document] = {}
    jobs: list[tuple[Document, Candidate, str]] = []

    for cand in candidates:
        sha = sha256_file(cand.path)
        modality = {
            FileKind.PDF: Modality.PDF,
            FileKind.DOCX: Modality.DOCX,
            FileKind.MEDIA: Modality.AUDIO,
        }.get(cand.kind)
        doc = Document(
            doc_id=cand.doc_id,
            path=cand.path,
            file_name=cand.path.name,
            file_sha256=sha,
            kind=cand.kind,
            declared_ext=cand.declared_ext,
            modality=modality,
        )
        docs[cand.doc_id] = doc
        if not _precheck(doc, cand, cfg):
            continue
        key = _cache_key(cand, cfg, fast_asr)
        cached = cache.get(sha, key)
        if cached is not None:
            _apply(doc, cached)
            continue
        jobs.append((doc, cand, key))

    if workers <= 0:  # inline mode for tests and debugging
        for doc, cand, key in jobs:
            _finish(
                doc,
                cand,
                key,
                cache,
                lambda c=cand: run_extractor(str(c.path), c.kind, cfg_json, fast_asr),
            )
        return [docs[c.doc_id] for c in candidates]

    doc_jobs = [j for j in jobs if j[1].kind is not FileKind.MEDIA]
    media_jobs = [j for j in jobs if j[1].kind is FileKind.MEDIA]
    if media_jobs:
        # fetch the Whisper model here, so a first-run download can't eat a worker's timeout
        from services.ingestion.transcriber import ensure_model_downloaded

        ensure_model_downloaded(cfg.media, fast_asr)
    n_doc_workers = max(1, min(workers, len(doc_jobs), os.cpu_count() or 1))

    with (
        _worker_pool(n_doc_workers) as doc_pool,
        _worker_pool(1) as media_pool,
    ):
        futures = []
        for doc, cand, key in doc_jobs + media_jobs:
            pool = media_pool if cand.kind is FileKind.MEDIA else doc_pool
            fut = pool.schedule(
                run_extractor,
                args=(str(cand.path), str(cand.kind), cfg_json, fast_asr),
                timeout=_timeout_for(cand, cfg),
            )
            futures.append((doc, cand, key, fut))
        for doc, cand, key, fut in futures:
            _finish(doc, cand, key, cache, fut.result)

    return [docs[c.doc_id] for c in candidates]


def _finish(doc: Document, cand: Candidate, key: str, cache: ExtractCache, get_result) -> None:
    try:
        result = get_result()
    except FutureTimeout:
        doc.add_issue(
            _issue(
                IssueCode.TIMEOUT,
                Severity.ERROR,
                "extraction took too long and was stopped",
                "The file may be very large or malformed",
            )
        )
        return
    except Exception as exc:
        logger.exception("extractor crashed on %s", cand.doc_id)
        doc.add_issue(
            _issue(
                IssueCode.INTERNAL_ERROR,
                Severity.ERROR,
                f"extractor crashed: {type(exc).__name__}: {exc}",
            )
        )
        return
    cache.put(doc.file_sha256, key, result)
    _apply(doc, result)

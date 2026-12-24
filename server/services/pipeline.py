"""The whole engine, stage by stage, for one folder of submissions.

discover -> extract (process pool) -> sentences -> masks -> windows/chunks ->
embeddings -> peer matching -> external matching -> AI likelihood ->
coverage / matrix / risk -> reports.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from config import settings
from config.engine_config import EngineConfig, load_engine_config
from models.document_models import Document, Issue
from models.enums import Flag, IssueCode, Modality, Severity
from services.ai_detection.detector import assess_ai
from services.external.knowledge_base import load_knowledge_base
from services.external.web_cache import WebCache
from services.external.web_search import default_providers, search_sources
from services.ingestion.discovery import discover
from services.ingestion.extract_cache import ExtractCache
from services.ingestion.extraction_runner import extract_all, run_extractor
from services.ingestion.file_sniffer import sniff
from services.masking.mask_runner import apply_masks
from services.matching.corpus import embed_documents
from services.matching.matcher import MatchResult, run_matching
from services.normalization.language_check import looks_non_english
from services.normalization.segmenter import segment_document
from services.reporting.annotator import write_highlighted_copy
from services.reporting.json_report import build_json_report
from services.reporting.markdown_report import build_markdown_report
from services.reporting.summary_report import build_summary, matrix_csv, summary_markdown
from services.representation.chunker import build_chunks
from services.representation.encoder import get_encoder
from services.representation.windows import build_windows
from services.scoring.coverage import compute_coverage
from services.scoring.graph import find_clusters, flag_shared_external_sources
from services.scoring.pair_matrix import build_pair_matrix
from services.scoring.risk import decide_risk
from utils.file_utils import report_stem, write_json, write_text

logger = logging.getLogger(__name__)
ENGINE_VERSION = "0.1.0"
LOW_TEXT_WORDS = 50


@dataclass
class RunOptions:
    input_dir: Path
    output_dir: Path
    template_paths: list[Path] = field(default_factory=list)
    reference_dir: Path | None = None
    config_path: Path | None = None
    workers: int = 2
    fast_asr: bool = False
    ai_enabled: bool = True
    offline: bool = False
    verify: bool = False
    annotate: bool = False
    cache_dir: Path | None = Path(".cache")


@dataclass
class BatchResult:
    reports: list[dict]
    summary: dict
    output_dir: Path


def _stage(name: str, start: float) -> float:
    now = time.perf_counter()
    logger.info("%-22s %6.1fs", name, now - start)
    return now


def _body_text(doc: Document) -> str:
    body = [s.text for s in doc.sentences if s.kind == "body"]
    return " ".join(body or [s.text for s in doc.sentences])


def _post_extraction_flags(docs: list[Document]) -> None:
    by_sha: dict[str, list[Document]] = defaultdict(list)
    for d in docs:
        by_sha[d.file_sha256].append(d)
    for group in by_sha.values():
        if len(group) > 1:
            for d in group:
                d.flags.add(Flag.DUPLICATE_EXACT)
                others = ", ".join(o.doc_id for o in group if o is not d)
                d.add_issue(
                    Issue(
                        IssueCode.DUPLICATE_EXACT,
                        Severity.INFO,
                        f"byte-identical to {others}",
                        "discover",
                    )
                )
    for d in docs:
        if (
            not d.failed
            and d.modality in (Modality.PDF, Modality.DOCX)
            and looks_non_english(_body_text(d))
        ):
            d.add_issue(
                Issue(
                    IssueCode.NON_ENGLISH,
                    Severity.WARNING,
                    "text does not look like English; semantic matching and AI scores are unreliable",
                    "segment",
                )
            )
        codes = {i.code for i in d.issues}
        if IssueCode.NON_ENGLISH in codes:
            d.flags.add(Flag.NON_ENGLISH)
        if codes & {IssueCode.NO_TEXT_LAYER, IssueCode.PARTIAL_TEXT_LAYER}:
            d.flags.add(Flag.OCR_REQUIRED)
        if d.meta.get("extraction", {}).get("asr_low_confidence"):
            d.flags.add(Flag.ASR_LOW_CONFIDENCE)
        if not d.failed and d.sentences and d.total_words < LOW_TEXT_WORDS:
            d.flags.add(Flag.LOW_TEXT)
        if not d.failed and not d.sentences:
            d.add_issue(
                Issue(IssueCode.LOW_TEXT, Severity.ERROR, "no readable text found", "segment")
            )


def _apply_submitters(docs: list[Document], input_dir: Path) -> None:
    """Optional submitters.csv (file,submitter_id): files from the same team are never
    matched against each other (e.g. a team's own report and its pitch video)."""
    path = input_dir / "submitters.csv"
    if not path.exists():
        return
    import csv

    with open(path, newline="", encoding="utf-8") as f:
        mapping = {
            row["file"].strip(): row["submitter_id"].strip()
            for row in csv.DictReader(f)
            if row.get("file") and row.get("submitter_id")
        }
    for d in docs:
        d.submitter_id = mapping.get(d.doc_id) or mapping.get(d.file_name)


def _template_sentences(paths: list[Path], cfg: EngineConfig) -> list:
    """Sentences of organiser-supplied template files (PDF, DOCX or plain text)."""
    from models.enums import FileKind
    from services.external.text_document import document_from_text

    sentences = []
    cfg_json = cfg.model_dump(mode="json")
    for path in paths:
        kind = sniff(path)
        if kind in (FileKind.PDF, FileKind.DOCX):
            result = run_extractor(str(path), str(kind), cfg_json, False)
            doc = Document(
                path.name, path, path.name, "", kind, path.suffix, meta={"units": result.units}
            )
            segment_document(doc, cfg.segment)
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            doc = document_from_text(path.name, text, {"title": path.name}, cfg.segment)
        sentences += doc.sentences
    return sentences


def _prepare(docs: list[Document], encoder, cfg: EngineConfig) -> None:
    for d in docs:
        build_windows(d, cfg.segment, encoder.count_tokens)
        build_chunks(d, cfg.segment, encoder.count_tokens)


def _external_sources(
    active: list[Document], opts: RunOptions, cfg: EngineConfig
) -> tuple[list[Document], dict]:
    kb_dir = opts.reference_dir or Path(cfg.external.kb_dir)
    kb_docs = load_knowledge_base(kb_dir, cfg.segment)
    info: dict = {"reference_docs": len(kb_docs), "web_search": "off", "web": None}
    online = not (opts.offline or settings.INTEGRITY_OFFLINE or cfg.external.online == "off")
    providers = default_providers(cfg) if online else []
    if online and not providers:
        logger.warning("no web search provider configured, using the local reference corpus only")
    if providers:
        cache_root = opts.cache_dir / "web" if opts.cache_dir else None
        cache = WebCache(cache_root / "web.sqlite" if cache_root else None)
        web_docs, log = search_sources(active, cfg, providers, cache)
        kb_docs += web_docs
        if log.unanswered:
            logger.warning(
                "web search incomplete: %s queries got no answer, see WEB_SEARCH_INCOMPLETE",
                log.unanswered,
            )
        info["web_search"] = "incomplete" if log.unanswered else "complete"
        info["web"] = {
            "queries": log.queries,
            "cache_hits": log.cache_hits,
            "unanswered": log.unanswered,
            "providers": sorted(log.providers_used),
            "errors": log.errors[:20],
            "sources": log.sources,
        }
    return kb_docs, info


def run_pipeline(opts: RunOptions) -> BatchResult:
    t0 = t = time.perf_counter()
    cfg = load_engine_config(opts.config_path or settings.ENGINE_CONFIG_PATH)
    cfg.ai.enabled = cfg.ai.enabled and opts.ai_enabled
    cfg.evidence.verify = cfg.evidence.verify or opts.verify

    found = discover(opts.input_dir, cfg.discover)
    cache = ExtractCache(opts.cache_dir / "extract" if opts.cache_dir else None)
    docs = extract_all(
        found.candidates, cfg, workers=opts.workers, fast_asr=opts.fast_asr, cache=cache
    )
    t = _stage(f"extract ({len(docs)} files)", t)

    _apply_submitters(docs, opts.input_dir)
    for d in docs:
        segment_document(d, cfg.segment, cfg.masks.quote_min_chars)
    _post_extraction_flags(docs)
    active = [d for d in docs if not d.failed and d.sentences]

    template = _template_sentences(opts.template_paths, cfg) if opts.template_paths else None
    mask_report = apply_masks(active, cfg.masks, template)
    t = _stage("sentences + masks", t)

    encoder = get_encoder(
        cfg.embedder.name,
        cfg.embedder.revision,
        cfg.embedder.batch_size,
        (opts.cache_dir / "emb") if opts.cache_dir else None,
    )
    _prepare(active, encoder, cfg)
    edocs = embed_documents(active, encoder)
    peer = run_matching(edocs, edocs, encoder, cfg)
    t = _stage("peer matching", t)

    # nothing assessable (empty folder, only broken files): skip loading the reference corpus
    kb_docs, external_info = _external_sources(active, opts, cfg) if active else ([], {})
    if kb_docs:
        _prepare(kb_docs, encoder, cfg)
        external = run_matching(
            edocs, embed_documents(kb_docs, encoder, external=True), encoder, cfg
        )
    else:
        external = MatchResult()
    t = _stage(f"external ({len(kb_docs)} sources)", t)

    ai = {d.doc_id: assess_ai(d, cfg.ai) for d in active}
    t = _stage("ai likelihood", t)

    matrix = build_pair_matrix(active, peer.evidence)
    clusters = find_clusters(active, matrix, cfg.risk)
    flag_shared_external_sources(active, external.evidence)

    by_id = {d.doc_id: d for d in docs}
    manifest = {
        "engine_version": ENGINE_VERSION,
        "config_hash": cfg.config_hash(),
        "embedder": cfg.embedder.name,
        "ai_model": cfg.ai.classifier if cfg.ai.enabled else None,
        "web_search": external_info.get("web_search", "off"),
    }
    reports = []
    for d in docs:
        cov = (
            None
            if d.failed or not d.sentences
            else compute_coverage(d, peer.evidence, external.evidence)
        )
        matches = peer.matches.get(d.doc_id, []) + external.matches.get(d.doc_id, [])
        risk = decide_risk(d, cov, matches, ai.get(d.doc_id), cfg.risk)
        doc_manifest = {
            **manifest,
            "file_sha256": d.file_sha256,
            "extractor": d.meta.get("extractor"),
        }
        report = build_json_report(
            d,
            by_id,
            cov,
            matches,
            peer.suspects.get(d.doc_id, []),
            ai.get(d.doc_id),
            risk,
            doc_manifest,
        )
        reports.append(report)
        stem = report_stem(d.doc_id)
        write_json(opts.output_dir / f"{stem}.json", report)
        write_text(opts.output_dir / f"{stem}.md", build_markdown_report(report))
        if opts.annotate:
            write_highlighted_copy(d, matches, opts.output_dir / "highlighted", stem)

    shared = [
        {
            "label": c.label,
            "df": c.df,
            "documents": sorted(c.docs),
            "reason": c.reason,
            "preview": c.preview,
            "verify": c.verify,
        }
        for c in mask_report.clusters
    ]
    elapsed = round(time.perf_counter() - t0, 1)
    run_info = {
        **manifest,
        "documents": len(docs),
        "elapsed_s": elapsed,
        "template_files": [p.name for p in opts.template_paths],
        **external_info,
    }
    summary = build_summary(reports, matrix, clusters, shared, found.skipped, run_info)
    write_json(opts.output_dir / "summary.json", summary)
    write_text(opts.output_dir / "summary.md", summary_markdown(summary))
    write_text(
        opts.output_dir / "similarity_matrix.csv",
        matrix_csv(sorted(d.doc_id for d in active), matrix),
    )
    write_json(
        opts.output_dir / "run_manifest.json",
        {
            **run_info,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "inputs": [
                {"file": d.doc_id, "sha256": d.file_sha256, "status": str(d.status)} for d in docs
            ],
            "config": cfg.model_dump(mode="json"),
        },
    )
    _stage("reports", t)
    logger.info("done in %.1fs", elapsed)
    return BatchResult(reports, summary, opts.output_dir)

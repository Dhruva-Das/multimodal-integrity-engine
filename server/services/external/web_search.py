"""Find candidate external sources on the web for each submission.

For each document: build a few queries, ask the providers in order
(Wikipedia if a contact is set, Tavily/Exa if a key is set, then the mock), keep only
results whose text actually overlaps the document (the PAN "download filter"),
fetch full text when the provider didn't return it, and turn each page into a
reference Document. Everything is cached; any network problem just means
fewer sources, never a failed run. A document whose queries got no answer is
flagged WEB_SEARCH_INCOMPLETE, so 0% external is not mistaken for a clean check.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from config import settings
from config.engine_config import EngineConfig
from models.document_models import Document
from models.enums import Flag
from services.external.keyphrases import build_queries
from services.external.page_fetcher import fetch_text
from services.external.providers.base import SearchHit, SearchProvider
from services.external.providers.exa import ExaProvider
from services.external.providers.mock import MockProvider
from services.external.providers.tavily import TavilyProvider
from services.external.providers.wikipedia import WikipediaProvider
from services.external.text_document import document_from_text
from services.external.web_cache import WebCache
from services.normalization.match_text import normalize_for_matching
from utils.text_metrics import containment, word_ngrams

logger = logging.getLogger(__name__)
GIVE_UP_AFTER = 3  # failures in a row before a provider is skipped for the rest of the run


@dataclass
class WebSearchLog:
    queries: int = 0
    cache_hits: int = 0
    unanswered: int = 0  # queries that no provider answered
    failures: dict[str, int] = field(default_factory=dict)  # current streak per provider
    providers_used: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)


def default_providers(cfg: EngineConfig) -> list[SearchProvider]:
    providers: list[SearchProvider] = []
    for name in cfg.external.providers:
        # without a contact Wikipedia allows 10 requests a minute, too few for a batch
        if name == "wikipedia" and settings.WIKIPEDIA_USER_AGENT_CONTACT:
            providers.append(
                WikipediaProvider(
                    settings.WIKIPEDIA_USER_AGENT_CONTACT, cfg.external.request_timeout_s
                )
            )
        elif name == "tavily":
            if settings.SEARCH_PROVIDER == "exa":
                providers.append(ExaProvider(settings.EXA_API_KEY, cfg.external.request_timeout_s))
            else:
                providers.append(
                    TavilyProvider(
                        [settings.TAVILY_API_KEY, settings.TAVILY_API_KEY_FALLBACK],
                        cfg.external.request_timeout_s,
                    )
                )
        elif name == "mock":
            providers.append(MockProvider())
    return [p for p in providers if p.available()]


def passes_download_filter(hit_text: str, doc_grams5: set, doc_grams4: set) -> bool:
    """Keep a page only if it shares real wording with the document (PAN download filter).
    Both sides go through the same match-text normalisation."""
    tokens = normalize_for_matching(hit_text).split()
    if word_ngrams(tokens, 5) & doc_grams5:
        return True
    g4 = word_ngrams(tokens, 4)
    return bool(g4) and containment(g4, doc_grams4) >= 0.5


def search_sources(
    docs: list[Document],
    cfg: EngineConfig,
    providers: list[SearchProvider],
    cache: WebCache,
) -> tuple[list[Document], WebSearchLog]:
    log = WebSearchLog()
    found: dict[str, Document] = {}
    for doc in docs:
        if doc.failed or not doc.sentences:
            continue
        tokens = " ".join(s.match_text for s in doc.sentences if s.assessable).split()
        grams5, grams4 = word_ngrams(tokens, 5), word_ngrams(tokens, 4)
        for query in build_queries(doc, cfg.external.max_queries_per_doc):
            hits = _query(query, providers, cache, cfg, log)
            if hits is None:
                log.unanswered += 1
                doc.flags.add(Flag.WEB_SEARCH_INCOMPLETE)
                continue
            for hit in hits:
                if hit.url in found:
                    continue
                text = hit.content
                if not text:
                    cached = cache.get_page(hit.url)
                    text = cached[1] if cached else None
                if not text and passes_download_filter(hit.snippet, grams5, grams4):
                    text = fetch_text(hit.url, cfg.external.request_timeout_s)
                    if text:
                        cache.put_page(hit.url, hit.title, text)
                if not text or not passes_download_filter(text, grams5, grams4):
                    continue
                meta = {"title": hit.title, "url": hit.url, "source": f"web:{hit.provider}"}
                web_doc = document_from_text(f"web:{hit.url}", text, meta, cfg.segment)
                if web_doc.sentences:
                    found[hit.url] = web_doc
                    log.sources.append(
                        {
                            "url": hit.url,
                            "title": hit.title,
                            "provider": hit.provider,
                            "found_for": doc.doc_id,
                        }
                    )
    return list(found.values()), log


def _query(
    query: str,
    providers: list[SearchProvider],
    cache: WebCache,
    cfg: EngineConfig,
    log: WebSearchLog,
) -> list[SearchHit] | None:
    """Hits from all providers, or None when none of them could answer."""
    hits: list[SearchHit] = []
    answered = False
    for provider in providers:
        cached = cache.get_hits(provider.name, query)
        if cached is not None:
            log.cache_hits += 1
            answered = True
            hits.extend(cached)
            continue
        if log.failures.get(provider.name, 0) >= GIVE_UP_AFTER:
            continue
        try:
            result = provider.search(query, cfg.external.results_per_query)
            log.queries += 1
            log.providers_used.add(provider.name)
            log.failures[provider.name] = 0
            answered = True
            cache.put_hits(provider.name, query, result)
            hits.extend(result)
        except Exception as exc:  # quota, network, bad key: move on to the next provider
            streak = log.failures.get(provider.name, 0) + 1
            log.failures[provider.name] = streak
            log.errors.append(f"{provider.name}: {type(exc).__name__}")
            logger.info("provider %s failed for %r: %s", provider.name, query, exc)
            if streak == GIVE_UP_AFTER:
                logger.warning("provider %s keeps failing, skipped from here on", provider.name)
    return hits if answered else None

from pathlib import Path

from config.engine_config import EngineConfig, SegmentConfig
from services.external.keyphrases import build_queries
from services.external.knowledge_base import load_knowledge_base, parse_kb_file
from services.external.providers.base import SearchHit
from services.external.providers.mock import MockProvider
from services.external.web_cache import WebCache
from services.external.web_search import passes_download_filter, search_sources
from tests.doc_factory import make_doc
from utils.text_metrics import word_ngrams

WIKI = """title: Dark store
url: https://en.wikipedia.org/wiki/Dark_store
revid: 123
==========================================================
A dark store is a retail outlet that exists only to fulfil online orders.
Customers cannot visit it; staff pick items for delivery riders instead.
"""
CASE = """---
id: CS1
source_title: Parcel economics
source_url: https://example.gov/report
---
## Background
Between 2008 and 2020, total mail volume decreased while parcel volume grew.
"""
COPIED = (
    "A dark store is a retail outlet that exists only to fulfil online orders. "
    "GreenCart opened four of them in Indore last year to serve the city centre."
)


def test_parse_both_header_styles():
    meta, body = parse_kb_file(WIKI)
    assert meta["title"] == "Dark store" and body.startswith("A dark store")
    meta, body = parse_kb_file(CASE)
    assert meta["title"] == "Parcel economics" and meta["url"] == "https://example.gov/report"
    assert "## Background" in body


def test_load_kb_skips_attribution(tmp_path: Path):
    (tmp_path / "wikipedia").mkdir()
    (tmp_path / "wikipedia" / "Dark_store.txt").write_text(WIKI, encoding="utf-8")
    (tmp_path / "ATTRIBUTION.md").write_text("licence notes", encoding="utf-8")
    docs = load_knowledge_base(tmp_path, SegmentConfig())
    assert [d.doc_id for d in docs] == ["kb:wikipedia/Dark_store.txt"]
    assert docs[0].meta["url"].endswith("Dark_store")


def test_download_filter():
    doc_tokens = COPIED.lower().split()
    g5, g4 = word_ngrams(doc_tokens, 5), word_ngrams(doc_tokens, 4)
    assert passes_download_filter("a retail outlet that exists only to fulfil orders", g5, g4)
    assert not passes_download_filter("monsoon rains delayed the sowing season", g5, g4)


def test_search_sources_with_mock_provider(tmp_path):
    doc = make_doc("sub.docx", COPIED)
    hits = [
        SearchHit(
            "Dark store",
            "https://en.wikipedia.org/wiki/Dark_store",
            "snippet",
            WIKI.split("=" * 58)[1],
            "mock",
        )
    ]
    provider = MockProvider({"": hits})  # matches every query
    cache = WebCache(tmp_path / "web.sqlite")
    sources, log = search_sources([doc], EngineConfig(), [provider], cache)
    assert len(sources) == 1 and sources[0].meta["url"].endswith("Dark_store")
    assert log.queries >= 1
    _, log2 = search_sources([doc], EngineConfig(), [provider], cache)
    assert log2.queries == 0 and log2.cache_hits >= 1


def test_queries_include_exact_phrase():
    doc = make_doc("sub.docx", COPIED + " " + COPIED.replace("Indore", "Bhopal"))
    queries = build_queries(doc)
    assert queries and queries[0].startswith('"')

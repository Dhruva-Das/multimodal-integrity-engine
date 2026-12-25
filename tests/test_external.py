from pathlib import Path

import httpx
import pytest

from config import settings
from config.engine_config import EngineConfig, SegmentConfig
from models.enums import Flag
from services.external.keyphrases import build_queries
from services.external.knowledge_base import load_knowledge_base, parse_kb_file
from services.external.polite_client import PoliteClient
from services.external.providers.base import SearchHit
from services.external.providers import tavily
from services.external.providers.mock import MockProvider
from services.external.providers.wikipedia import WikipediaProvider
from services.external.web_cache import WebCache
from services.external.web_search import default_providers, passes_download_filter, search_sources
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


def _polite(responses, **kwargs):
    """PoliteClient over canned (status, headers) replies; also returns the waits it made."""
    replies, waits = iter(responses), []

    def handler(request):
        status, headers = next(replies)
        return httpx.Response(status, headers=headers)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return PoliteClient(client, min_interval=0, sleep=waits.append, **kwargs), waits


def test_throttled_request_waits_as_long_as_asked():
    client, waits = _polite([(429, {"retry-after": "7"}), (200, {})])
    assert client.get("https://example.org", {}).status_code == 200
    assert waits == [7]


def test_long_block_is_not_waited_out():
    client, waits = _polite([(429, {"retry-after": "600"})])
    with pytest.raises(httpx.HTTPStatusError):
        client.get("https://example.org", {})
    assert waits == []


class BrokenProvider:
    name = "broken"
    calls = 0

    def available(self):
        return True

    def search(self, query, limit):
        self.calls += 1
        raise httpx.ConnectError("down")


def test_unanswered_queries_flag_the_document_and_stop_the_provider(tmp_path):
    docs = [make_doc(f"sub_{i}.docx", COPIED + f" Variant {i} differs a little.") for i in range(4)]
    provider = BrokenProvider()
    _, log = search_sources(docs, EngineConfig(), [provider], WebCache(tmp_path / "w.sqlite"))
    assert provider.calls == 3
    assert log.unanswered >= 4
    assert all(Flag.WEB_SEARCH_INCOMPLETE in d.flags for d in docs)


def test_a_second_provider_covers_for_the_first(tmp_path):
    doc = make_doc("sub.docx", COPIED)
    hit = SearchHit("Dark store", "https://example.org/d", "", WIKI.split("=" * 58)[1], "mock")
    providers = [BrokenProvider(), MockProvider({"": [hit]})]
    sources, log = search_sources([doc], EngineConfig(), providers, WebCache(tmp_path / "w.sqlite"))
    assert sources and log.unanswered == 0
    assert Flag.WEB_SEARCH_INCOMPLETE not in doc.flags


def test_wikipedia_pace_stays_within_the_published_limits():
    assert 60 / WikipediaProvider(None).client.min_interval < 10
    assert 60 / WikipediaProvider("https://example.org/tool").client.min_interval < 200


@pytest.mark.parametrize("status, keys_used", [(432, ["one", "two"]), (429, ["one"])])
def test_fallback_key_covers_quota_but_not_throttling(monkeypatch, status, keys_used):
    seen = []

    def post(url, headers, **kwargs):
        key = headers["Authorization"].removeprefix("Bearer ")
        seen.append(key)
        code = status if key == "one" else 200
        return httpx.Response(code, json={"results": []}, request=httpx.Request("POST", url))

    monkeypatch.setattr(tavily.httpx, "post", post)
    provider = tavily.TavilyProvider(["one", "two"])
    if status == 429:
        with pytest.raises(httpx.HTTPStatusError):
            provider.search("dark store", 5)
    else:
        assert provider.search("dark store", 5) == []
    assert seen == keys_used


def test_web_search_needs_a_key_or_a_contact(monkeypatch):
    for name in ("TAVILY_API_KEY", "TAVILY_API_KEY_FALLBACK", "WIKIPEDIA_USER_AGENT_CONTACT"):
        monkeypatch.setattr(settings, name, None)
    assert default_providers(EngineConfig()) == []
    monkeypatch.setattr(settings, "TAVILY_API_KEY", "key")
    assert [p.name for p in default_providers(EngineConfig())] == ["tavily"]

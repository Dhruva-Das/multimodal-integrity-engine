import docx

from config.engine_config import EngineConfig
from models.enums import DocStatus, IssueCode
from services.ingestion.discovery import discover
from services.ingestion.extract_cache import ExtractCache
from services.ingestion.extraction_runner import extract_all


def _folder(tmp_path):
    d = docx.Document()
    d.add_paragraph("Dark stores let GreenCart promise fifteen minute delivery.")
    d.save(tmp_path / "ok.docx")
    (tmp_path / "empty.pdf").write_bytes(b"")
    (tmp_path / "legacy.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
    (tmp_path / "broken.docx").write_bytes(b"PK\x03\x04 nope")
    return tmp_path


def _run(tmp_path, workers, cache=None):
    cfg = EngineConfig()
    cands = discover(_folder(tmp_path), cfg.discover).candidates
    return {d.doc_id: d for d in extract_all(cands, cfg, workers=workers, cache=cache)}


def test_failures_are_isolated_inline(tmp_path):
    docs = _run(tmp_path, workers=0)
    assert docs["ok.docx"].status is DocStatus.OK
    assert docs["ok.docx"].meta["units"][0].text.startswith("Dark stores")
    assert docs["empty.pdf"].issues[0].code is IssueCode.EMPTY_FILE
    assert docs["legacy.doc"].issues[0].code is IssueCode.LEGACY_FORMAT
    assert docs["broken.docx"].issues[0].code is IssueCode.CORRUPTED


def test_process_pool_and_cache(tmp_path):
    cache = ExtractCache(tmp_path / ".cache")
    docs = _run(tmp_path, workers=2, cache=cache)
    assert docs["ok.docx"].status is DocStatus.OK
    assert list((tmp_path / ".cache").glob("*.pkl"))
    again = _run(tmp_path, workers=2, cache=cache)
    assert again["ok.docx"].meta["units"][0].text == docs["ok.docx"].meta["units"][0].text

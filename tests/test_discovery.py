import io
import zipfile

from config.engine_config import DiscoverConfig
from models.enums import FileKind
from services.ingestion.discovery import discover
from services.ingestion.file_sniffer import sniff


def _docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


def test_sniff_by_content(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.7\n...")
    (tmp_path / "b.bin").write_bytes(_docx_bytes())
    (tmp_path / "c.mp3").write_bytes(b"ID3\x04\x00" + b"\x00" * 50)
    (tmp_path / "d.wav").write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\x00" * 40)
    (tmp_path / "e.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40)
    assert sniff(tmp_path / "a.pdf") is FileKind.PDF
    assert sniff(tmp_path / "b.bin") is FileKind.DOCX
    assert sniff(tmp_path / "c.mp3") is FileKind.MEDIA
    assert sniff(tmp_path / "d.wav") is FileKind.MEDIA
    assert sniff(tmp_path / "e.mp4") is FileKind.MEDIA


def test_discovery_skips_manifest_and_flags_mismatch(tmp_path):
    (tmp_path / "dataset_manifest.json").write_text("{}")
    (tmp_path / "notes.md").write_text("hi")
    (tmp_path / ".hidden.pdf").write_bytes(b"%PDF-1.7")
    (tmp_path / "report.pdf").write_bytes(_docx_bytes())  # docx with a .pdf name
    (tmp_path / "empty.pdf").write_bytes(b"")
    sub = tmp_path / "team"
    sub.mkdir()
    (sub / "x.pdf").write_bytes(b"%PDF-1.4")

    result = discover(tmp_path, DiscoverConfig())
    ids = {c.doc_id: c for c in result.candidates}

    assert set(ids) == {"report.pdf", "empty.pdf", "team/x.pdf"}
    assert ids["report.pdf"].kind is FileKind.DOCX
    assert ids["report.pdf"].extension_mismatch
    assert ids["empty.pdf"].kind is FileKind.PDF
    assert {s["file"] for s in result.skipped} == {"dataset_manifest.json", "notes.md"}

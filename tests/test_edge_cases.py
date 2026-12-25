"""Awkward inputs the graders may throw at the engine. None of them may crash a batch."""

import subprocess
import sys
from pathlib import Path

import docx
import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

from config.engine_config import EngineConfig, LimitsConfig, MediaConfig
from models.enums import FileKind, IssueCode
from services.ingestion.discovery import discover
from services.ingestion.extraction_runner import extract_all
from services.ingestion.file_sniffer import sniff
from services.ingestion.media_extractor import extract_media
from services.ingestion.media_probe import probe_media
from tests.media_fixtures import FFMPEG

ASR_DIR = Path(__file__).resolve().parents[1] / "data_raw" / "asr"


def _pdf(path, text="Dark stores serve online orders only."):
    c = canvas.Canvas(str(path))
    c.drawString(72, 720, text)
    c.save()
    return path


def _codes(doc):
    return [i.code for i in doc.issues]


def test_encrypted_pdf_is_reported(tmp_path):
    plain = _pdf(tmp_path / "plain.pdf")
    writer = PdfWriter(clone_from=PdfReader(str(plain)))
    writer.encrypt(user_password="secret", owner_password="owner")
    with open(tmp_path / "locked.pdf", "wb") as f:
        writer.write(f)
    plain.unlink()
    docs = extract_all(
        discover(tmp_path, EngineConfig().discover).candidates, EngineConfig(), workers=0
    )
    assert IssueCode.ENCRYPTED in _codes(docs[0])


def test_password_protected_docx_container(tmp_path):
    # an encrypted .docx is an OLE file holding an "EncryptedPackage" stream
    blob = (
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512 + "EncryptedPackage".encode("utf-16-le")
    )
    (tmp_path / "secret.docx").write_bytes(blob + b"\x00" * 512)
    assert sniff(tmp_path / "secret.docx") is FileKind.ENCRYPTED_OOXML
    docs = extract_all(
        discover(tmp_path, EngineConfig().discover).candidates, EngineConfig(), workers=0
    )
    assert _codes(docs[0])[0] is IssueCode.ENCRYPTED


def test_docx_renamed_to_pdf_is_read_by_content(tmp_path):
    d = docx.Document()
    d.add_paragraph("Quick commerce depends on dense demand around each dark store.")
    d.save(tmp_path / "report.pdf")
    docs = extract_all(
        discover(tmp_path, EngineConfig().discover).candidates, EngineConfig(), workers=0
    )
    assert IssueCode.EXTENSION_MISMATCH in _codes(docs[0])
    assert not docs[0].failed
    assert docs[0].meta["units"][0].text.startswith("Quick commerce")


def test_unknown_binary_and_nested_folder(tmp_path):
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "blob.xyz").write_bytes(b"\x01\x02\x03" * 100)
    _pdf(tmp_path / "team" / "x.pdf")
    docs = {
        d.doc_id: d
        for d in extract_all(
            discover(tmp_path, EngineConfig().discover).candidates, EngineConfig(), workers=0
        )
    }
    assert set(docs) == {"team/blob.xyz", "team/x.pdf"}
    assert _codes(docs["team/blob.xyz"])[0] is IssueCode.UNSUPPORTED_TYPE


def test_noise_only_audio_has_no_speech(tmp_path):
    out = tmp_path / "noise.mp4"
    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anoisesrc=color=brown:amplitude=0.3:duration=4",
            "-c:a",
            "aac",
            str(out),
        ],
        check=True,
    )
    result = probe_media(out, MediaConfig(), LimitsConfig())
    assert result.issues and result.issues[0].code in (IssueCode.NO_SPEECH, IssueCode.SILENT_AUDIO)


@pytest.mark.slow
@pytest.mark.skipif(not (ASR_DIR / "libri_02.flac").exists(), reason="speech sample not downloaded")
def test_mp3_goes_through_speech_to_text(tmp_path):
    mp3 = tmp_path / "pitch.mp3"
    subprocess.run(
        [
            FFMPEG,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(ASR_DIR / "libri_02.flac"),
            "-c:a",
            "libmp3lame",
            str(mp3),
        ],
        check=True,
    )
    assert sniff(mp3) is FileKind.MEDIA
    result = extract_media(mp3, MediaConfig(), LimitsConfig(), fast=True)
    assert not result.failed
    assert "hawkeye" in " ".join(u.text for u in result.units).lower()


def test_missing_input_folder_cli(tmp_path):
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [
            sys.executable,
            str(root / "run_integrity_check.py"),
            "--input_dir",
            str(tmp_path / "missing"),
            "--output_dir",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2 and "not found" in proc.stderr


@pytest.mark.slow
def test_single_file_batch_has_no_peers(tmp_path):
    from services.pipeline import RunOptions, run_pipeline

    src = tmp_path / "in"
    src.mkdir()
    d = docx.Document()
    d.add_paragraph("Our team studied grocery delivery in Indore for three months this year.")
    d.save(src / "only.docx")
    result = run_pipeline(
        RunOptions(
            input_dir=src,
            output_dir=tmp_path / "out",
            workers=0,
            ai_enabled=False,
            offline=True,
            reference_dir=tmp_path / "none",
            cache_dir=None,
        )
    )
    (report,) = result.reports
    assert report["scores"]["peer_similarity_percentage"] == 0.0
    assert report["total_integrity_risk"] == "LOW"


def test_empty_folder_cli_exits_cleanly(tmp_path):
    root = Path(__file__).resolve().parents[1]
    (tmp_path / "in").mkdir()
    proc = subprocess.run(
        [
            sys.executable,
            str(root / "run_integrity_check.py"),
            "--input_dir",
            str(tmp_path / "in"),
            "--output_dir",
            str(tmp_path / "out"),
            "--offline",
            "--no-ai",
            "--no-cache",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2 and "no submissions" in proc.stdout


def test_slow_worker_shutdown_does_not_lose_the_batch(tmp_path, monkeypatch):
    """A busy machine once took over 3 s to end a worker, which failed a finished batch."""
    import pebble.pool.process as pool_process

    calls = []
    real_stop = pool_process.stop_process

    def slow_stop(process):
        real_stop(process)
        calls.append(process.pid)
        raise RuntimeError("Unable to terminate PID")

    monkeypatch.setattr(pool_process, "stop_process", slow_stop)
    _pdf(tmp_path / "a.pdf")
    docs = extract_all(
        discover(tmp_path, EngineConfig().discover).candidates, EngineConfig(), workers=1
    )
    assert calls and not docs[0].issues
    assert "Dark stores" in " ".join(u.text for u in docs[0].meta["units"])

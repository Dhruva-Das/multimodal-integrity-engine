"""The assignment's five scenarios, run through the real pipeline once (slow)."""

import json
from pathlib import Path

import docx
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

from services.pipeline import RunOptions, run_pipeline
from tests.doc_factory import CITATIONS, HEADER, original_text
from tests.media_fixtures import audio_to_mp4, silent_mp4
from tests.test_matching import PARAPHRASE, SOURCE

ANSWERS = [
    "We would deepen the existing cities first. Order density per store is the lever that moves "
    "contribution margin, and our store-level model shows breakeven at roughly nine hundred orders "
    "a day. Opening new cities now would spread the marketing budget thin and delay that point.",
    "Our recommendation is a franchise model for new cities. Local partners would fund the store "
    "fit-out and staffing, while GreenCart keeps the app, the brand and procurement. This limits "
    "capital at risk and lets the company test demand before committing its own money.",
    "The biggest problem we found is the discount habit. Customers acquired with coupons churn "
    "within weeks, so we propose a paid membership with free delivery above a basket threshold, "
    "and an end to blanket coupons in all three cities by next quarter.",
    "Electric two-wheelers should replace petrol scooters across the rider fleet. Battery swapping "
    "partners already operate in two of the cities, fuel is the largest variable cost per order, "
    "and the switch would also support a cleaner brand story for investors.",
    "We focus on assortment. Dark stores carry too many slow-moving items; trimming the catalogue "
    "to the top two thousand products would free shelf space for fresh produce, reduce wastage, and "
    "raise the average basket because shoppers find what they came for.",
]
ASR_DIR = Path(__file__).resolve().parents[1] / "data_raw" / "asr"
SPOKEN = (
    "Notwithstanding the high resolution of Hawkeye he fully comprehended all the "
    "difficulties and danger he was about to incur."
)


def _docx(path, paragraphs):
    d = docx.Document()
    for p in paragraphs:
        d.add_paragraph(p)
    d.save(path)


def _pdf(path, paragraphs):
    style = getSampleStyleSheet()["BodyText"]
    SimpleDocTemplate(str(path), pagesize=A4).build([Paragraph(p, style) for p in paragraphs])


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    src = tmp_path_factory.mktemp("in")
    out = tmp_path_factory.mktemp("out")
    has_speech = (ASR_DIR / "libri_02.flac").exists()
    # S1 cross-modal: a PDF paragraph read aloud in a video
    _pdf(
        src / "report.pdf",
        [original_text(50, 6), SPOKEN + " He then explained the plan.", original_text(51, 6)],
    )
    if has_speech:
        audio_to_mp4(ASR_DIR / "libri_02.flac", src / "pitch.mp4")
    # S2 paraphrase
    _docx(src / "para_source.docx", [SOURCE])
    _docx(src / "para_copy.docx", [PARAPHRASE])
    # S3 degraded
    (src / "empty.pdf").write_bytes(b"")
    silent_mp4(src / "silent.mp4")
    # S4 shared template, original answers
    for i in range(5):
        _docx(src / f"team{i}.docx", [HEADER, *CITATIONS.split("\n\n"), ANSWERS[i]])
    (src / "dataset_manifest.json").write_text("{}")

    result = run_pipeline(
        RunOptions(
            input_dir=src,
            output_dir=out,
            workers=0,
            ai_enabled=False,
            offline=True,
            reference_dir=src / "no_kb",
            fast_asr=True,
            cache_dir=None,
        )
    )
    return {r["document_id"]: r for r in result.reports}, result.summary, out, has_speech


@pytest.mark.slow
def test_s1_cross_modal(run):
    reports, _, _, has_speech = run
    if not has_speech:
        pytest.skip("speech sample not downloaded")
    pitch = reports["pitch.mp4"]
    assert pitch["total_integrity_risk"] == "HIGH"
    m = pitch["multimodal_matches"][0]
    assert m["matched_file"] == "report.pdf"
    assert "query_timestamp" in m["location"] and m["location"]["matched_page"] == 1
    assert reports["report.pdf"]["multimodal_matches"][0]["location"]["matched_timestamp"]


@pytest.mark.slow
def test_s2_paraphrase(run):
    reports = run[0]
    r = reports["para_copy.docx"]
    assert r["total_integrity_risk"] in ("HIGH", "MEDIUM")
    types = {m["match_type"] for m in r["peer_matches"]}
    assert "PARAPHRASE" in types
    assert all(m["lexical"]["jaccard"] < 0.5 for m in r["peer_matches"])


@pytest.mark.slow
def test_s3_degraded_files_do_not_stop_the_batch(run):
    reports = run[0]
    assert reports["empty.pdf"]["total_integrity_risk"] == "UNABLE_TO_ASSESS"
    assert reports["empty.pdf"]["issues"][0]["code"] == "EMPTY_FILE"
    assert reports["silent.mp4"]["issues"][0]["code"] == "SILENT_AUDIO"
    assert reports["para_source.docx"]["status"] == "ok"


@pytest.mark.slow
def test_s4_shared_template_is_not_plagiarism(run):
    reports, summary, _, _ = run
    for i in range(5):
        r = reports[f"team{i}.docx"]
        assert r["total_integrity_risk"] == "LOW", r["risk_rationale"]
        assert r["excluded"]["excluded_percentage"] > 20
    assert any(p["label"] == "TEMPLATE" and p["df"] == 5 for p in summary["shared_passages"])


@pytest.mark.slow
def test_s5_batch_outputs(run):
    reports, summary, out, _ = run
    assert {s["file"] for s in summary["skipped_files"]} == {"dataset_manifest.json"}
    for doc_id in reports:
        assert (out / f"{doc_id}.json").exists() and (out / f"{doc_id}.md").exists()
    for name in ("summary.json", "summary.md", "similarity_matrix.csv", "run_manifest.json"):
        assert (out / name).exists()
    body = json.loads((out / "para_copy.docx.json").read_text(encoding="utf-8"))
    for key in (
        "document_id",
        "total_integrity_risk",
        "scores",
        "peer_matches",
        "multimodal_matches",
        "explanations",
    ):
        assert key in body

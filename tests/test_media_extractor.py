"""End-to-end ASR on a real LibriSpeech clip muxed into an MP4 (slow, needs the model)."""

import json
from pathlib import Path

import pytest

from config.engine_config import LimitsConfig, MediaConfig
from services.ingestion.media_extractor import extract_media
from tests.media_fixtures import audio_to_mp4
from utils.text_metrics import words

ASR_DIR = Path(__file__).resolve().parents[1] / "data_raw" / "asr"


@pytest.mark.slow
@pytest.mark.skipif(not (ASR_DIR / "libri_02.flac").exists(), reason="speech sample not downloaded")
def test_transcribes_mp4_with_timestamps(tmp_path):
    ref = next(
        json.loads(line)
        for line in (ASR_DIR / "manifest.jsonl").read_text().splitlines()
        if '"libri_02.flac"' in line
    )
    mp4 = audio_to_mp4(ASR_DIR / "libri_02.flac", tmp_path / "pitch.mp4")

    result = extract_media(mp4, MediaConfig(), LimitsConfig(), fast=True)

    assert not result.failed, result.issues
    hyp = words(" ".join(u.text for u in result.units))
    expected = words(ref["reference_text"])
    overlap = len(set(hyp) & set(expected)) / len(set(expected))
    assert overlap > 0.7
    times = [(u.location.t_start, u.location.t_end) for u in result.units]
    assert all(s <= e for s, e in times)
    assert times == sorted(times)
    assert result.meta["language"] == "en"

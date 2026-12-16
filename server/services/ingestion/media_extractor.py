"""MP4 / MP3 / WAV -> timestamped words.

probe (silence, no audio, no speech) -> faster-whisper -> hallucination filter.
Each kept word becomes a TextUnit carrying its start/end time, so sentences
built later can be cited as HH:MM:SS - HH:MM:SS.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from config.engine_config import LimitsConfig, MediaConfig
from models.document_models import ExtractionResult, Issue, Location, TextUnit
from models.enums import IssueCode, Modality, Severity
from services.ingestion.hallucination_filter import filter_transcript
from services.ingestion.media_probe import STAGE, probe_media
from services.ingestion.transcriber import transcribe


def extract_media(
    path: str | Path, cfg: MediaConfig, limits: LimitsConfig, fast: bool = False
) -> ExtractionResult:
    result = ExtractionResult(extractor="faster-whisper")
    probe = probe_media(path, cfg, limits)
    result.issues.extend(probe.issues)
    if probe.audio is not None:
        result.meta.update(
            duration=round(probe.audio.duration, 2),
            has_video=probe.audio.has_video,
            peak_dbfs=probe.peak_dbfs,
            rms_dbfs=probe.rms_dbfs,
            speech_seconds=round(probe.speech_seconds, 2),
        )
    if not probe.ok:
        return result

    transcript = transcribe(probe.audio.samples, cfg, fast=fast)
    result.extractor = f"faster-whisper/{transcript.model}"
    result.meta.update(
        language=transcript.language,
        language_prob=round(transcript.language_prob, 3),
        duration_after_vad=round(transcript.duration_after_vad, 2),
    )

    filtered = filter_transcript(transcript, probe.speech_regions)
    result.meta["asr_filtered"] = filtered.removed
    result.meta["asr_filtered_frac"] = round(filtered.filtered_frac, 3)

    if not filtered.words:
        result.issues.append(
            Issue(
                IssueCode.NO_SPEECH_AFTER_ASR,
                Severity.ERROR,
                "speech-to-text produced no reliable words",
                STAGE,
                "Listen to the clip; it may be music, noise or very unclear speech",
            )
        )
        return result

    if transcript.language != "en" and transcript.language_prob >= 0.6:
        result.issues.append(
            Issue(
                IssueCode.NON_ENGLISH,
                Severity.WARNING,
                f"spoken language detected as '{transcript.language}'",
                STAGE,
            )
        )

    logprobs = [s.avg_logprob for s in transcript.segments]
    mean_logprob = float(np.mean(logprobs)) if logprobs else -9.0
    result.meta["asr_mean_logprob"] = round(mean_logprob, 3)
    result.meta["asr_low_confidence"] = (
        mean_logprob < cfg.low_conf_avg_logprob
        or filtered.filtered_frac > cfg.max_filtered_frac
        or filtered.unreliable_words > 0.2 * len(filtered.words)
    )

    for word in filtered.words:
        loc = Location(Modality.AUDIO, t_start=round(word.start, 2), t_end=round(word.end, 2))
        result.units.append(TextUnit(word.text, loc, "body", " "))
    result.units[-1].break_after = "\n\n"
    return result

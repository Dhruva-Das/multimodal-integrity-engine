"""Checks that run before speech-to-text.

Each failure gets its own status so a reviewer can tell "no audio track" from
"silent audio" from "noise but no speech". Silence is caught here, before
Whisper ever sees it, because silence is what Whisper hallucinates on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

from config.engine_config import LimitsConfig, MediaConfig
from models.document_models import Issue
from models.enums import IssueCode, Severity
from services.ingestion.audio_decoder import (
    SAMPLE_RATE,
    AudioDecodeError,
    DecodedAudio,
    NoAudioStream,
    decode_audio,
)

STAGE = "extract.media"


@dataclass
class ProbeResult:
    audio: DecodedAudio | None = None
    issues: list[Issue] = field(default_factory=list)
    peak_dbfs: float | None = None
    rms_dbfs: float | None = None
    speech_seconds: float = 0.0
    speech_regions: list[tuple[float, float]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity is Severity.ERROR for i in self.issues)


def _fail(result: ProbeResult, code: IssueCode, message: str, hint: str | None = None):
    result.issues.append(Issue(code, Severity.ERROR, message, STAGE, hint))
    return result


def _dbfs(value: float) -> float:
    return 20 * np.log10(max(value, 1e-10))


def speech_regions(samples: np.ndarray) -> list[tuple[float, float]]:
    opts = VadOptions(
        threshold=0.5, min_speech_duration_ms=250, min_silence_duration_ms=500, speech_pad_ms=200
    )
    stamps = get_speech_timestamps(samples, opts, sampling_rate=SAMPLE_RATE)
    return [(s["start"] / SAMPLE_RATE, s["end"] / SAMPLE_RATE) for s in stamps]


def probe_media(path: str | Path, cfg: MediaConfig, limits: LimitsConfig) -> ProbeResult:
    path = Path(path)
    result = ProbeResult()

    if path.stat().st_size == 0:
        return _fail(result, IssueCode.EMPTY_FILE, "file is empty (0 bytes)")

    max_seconds = limits.max_media_minutes * 60
    try:
        audio = decode_audio(path, max_seconds=max_seconds)
    except NoAudioStream:
        return _fail(
            result,
            IssueCode.NO_AUDIO_STREAM,
            "video has no audio track",
            "Ask for a version of the pitch with sound",
        )
    except AudioDecodeError as exc:
        code = IssueCode.CORRUPTED if "cannot open" in str(exc) else IssueCode.CORRUPTED_AUDIO
        return _fail(result, code, str(exc), "Re-export the media file")

    result.audio = audio
    if audio.duration < 0.1:
        return _fail(result, IssueCode.EMPTY_AUDIO, "audio track is empty")
    if audio.duration >= max_seconds - 0.5:
        result.issues.append(
            Issue(
                IssueCode.LIMIT_TRUNCATED,
                Severity.WARNING,
                f"only the first {limits.max_media_minutes:g} minutes were transcribed",
                STAGE,
            )
        )

    peak = float(np.max(np.abs(audio.samples)))
    rms = float(np.sqrt(np.mean(audio.samples**2)))
    result.peak_dbfs, result.rms_dbfs = round(_dbfs(peak), 1), round(_dbfs(rms), 1)
    if result.peak_dbfs < cfg.silent_peak_dbfs:
        return _fail(
            result, IssueCode.SILENT_AUDIO, f"audio track is silent (peak {result.peak_dbfs} dBFS)"
        )

    # bring quiet recordings up before VAD so low-volume speech isn't missed
    gain = 10 ** ((cfg.normalize_peak_dbfs - result.peak_dbfs) / 20)
    audio.samples = np.clip(audio.samples * gain, -1.0, 1.0).astype(np.float32)

    result.speech_regions = speech_regions(audio.samples)
    result.speech_seconds = sum(e - s for s, e in result.speech_regions)
    ratio = result.speech_seconds / audio.duration
    if result.speech_seconds < cfg.min_speech_s or ratio < cfg.min_speech_ratio:
        return _fail(
            result,
            IssueCode.NO_SPEECH,
            f"no speech detected ({result.speech_seconds:.1f}s of speech)",
            "The track contains only silence, noise or music",
        )
    return result

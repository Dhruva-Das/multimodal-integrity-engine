"""faster-whisper wrapper. The model is loaded once per process and reused."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from threading import Lock

import numpy as np

from config import settings
from config.engine_config import MediaConfig

logger = logging.getLogger(__name__)

_MODELS: dict[tuple[str, str, str], object] = {}
_LOCK = Lock()


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float


@dataclass
class Segment:
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    segments: list[Segment]
    language: str
    language_prob: float
    duration_after_vad: float
    model: str


def _device() -> tuple[str, str]:
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda", "float16"
    except ImportError:
        pass
    return "cpu", "int8"


def get_model(name: str, device: str, compute_type: str):
    from faster_whisper import WhisperModel

    key = (name, device, compute_type)
    with _LOCK:
        if key not in _MODELS:
            logger.info("loading whisper model %s on %s (%s)", name, device, compute_type)
            _MODELS[key] = WhisperModel(
                name,
                device=device,
                compute_type=compute_type,
                download_root=str(settings.MODEL_CACHE_DIR / "whisper"),
            )
        return _MODELS[key]


def model_name(cfg: MediaConfig, fast: bool) -> tuple[str, str, str]:
    device, compute_type = _device()
    if device == "cuda":
        return cfg.asr_model_gpu, device, compute_type
    return (cfg.asr_model_cpu_fast if fast else cfg.asr_model_cpu), device, cfg.compute_type_cpu


def ensure_model_downloaded(cfg: MediaConfig, fast: bool = False) -> None:
    """Download (not load) the Whisper weights in the calling process."""
    from faster_whisper.utils import download_model

    name, _, _ = model_name(cfg, fast)
    try:
        download_model(name, cache_dir=str(settings.MODEL_CACHE_DIR / "whisper"))
    except Exception as exc:  # offline with a cached model is fine; the worker will say otherwise
        logger.warning("could not check whisper model %s: %s", name, exc)


def transcribe(samples: np.ndarray, cfg: MediaConfig, fast: bool = False) -> Transcript:
    name, device, compute_type = model_name(cfg, fast)
    model = get_model(name, device, compute_type)

    segments_iter, info = model.transcribe(
        samples,  # ndarray input: skips faster-whisper's own decoder
        language=None,
        beam_size=cfg.beam_size,
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        condition_on_previous_text=False,
        vad_filter=True,
        vad_parameters=dict(
            threshold=0.5,
            min_speech_duration_ms=250,
            min_silence_duration_ms=500,
            speech_pad_ms=200,
        ),
        no_speech_threshold=0.6,
        log_prob_threshold=-1.0,
        compression_ratio_threshold=2.4,
        word_timestamps=True,
        hallucination_silence_threshold=2.0,
        initial_prompt=None,  # never prompt with candidate source text
    )

    segments = []
    for seg in segments_iter:  # lazy generator: decoding happens here
        words = [Word(w.word.strip(), w.start, w.end, w.probability) for w in (seg.words or [])]
        segments.append(
            Segment(
                seg.start,
                seg.end,
                seg.text.strip(),
                seg.avg_logprob,
                seg.no_speech_prob,
                seg.compression_ratio,
                [w for w in words if w.text],
            )
        )
    return Transcript(
        segments, info.language, info.language_probability, info.duration_after_vad, name
    )

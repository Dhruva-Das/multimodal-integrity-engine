"""Decode the first audio stream of a media file to 16 kHz mono float32.

We decode ourselves with PyAV instead of letting faster-whisper do it: its
decoder passes an argument that PyAV 19 removed, and handing it a NumPy array
avoids that path entirely. PyAV ships its own FFmpeg libraries, so no system
ffmpeg is needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import av
import numpy as np

SAMPLE_RATE = 16000


class NoAudioStream(Exception):
    pass


class AudioDecodeError(Exception):
    pass


@dataclass
class DecodedAudio:
    samples: np.ndarray  # float32 in [-1, 1]
    sample_rate: int
    duration: float
    has_video: bool


def open_container(path: str | Path):
    """av.open without the metadata_errors argument (gone in PyAV 19)."""
    return av.open(str(path))


def decode_audio(path: str | Path, max_seconds: float | None = None) -> DecodedAudio:
    try:
        container = open_container(path)
    except (av.error.FFmpegError, OSError) as exc:
        raise AudioDecodeError(f"cannot open media: {exc}") from exc

    with container:
        if not container.streams.audio:
            raise NoAudioStream("file has no audio stream")
        has_video = bool(container.streams.video)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        chunks: list[np.ndarray] = []
        total = 0
        limit = int(max_seconds * SAMPLE_RATE) if max_seconds else None
        try:
            for frame in container.decode(audio=0):
                for out in resampler.resample(frame):
                    arr = out.to_ndarray().reshape(-1)
                    chunks.append(arr)
                    total += arr.size
                if limit and total >= limit:
                    break
            for out in resampler.resample(None):  # flush
                chunks.append(out.to_ndarray().reshape(-1))
        except (av.error.FFmpegError, ValueError) as exc:
            if not chunks:
                raise AudioDecodeError(f"audio stream could not be decoded: {exc}") from exc
            # keep what decoded before the corruption

    if not chunks:
        samples = np.zeros(0, dtype=np.float32)
    else:
        samples = np.concatenate(chunks).astype(np.float32) / 32768.0
    if limit:
        samples = samples[:limit]
    return DecodedAudio(samples, SAMPLE_RATE, samples.size / SAMPLE_RATE, has_video)

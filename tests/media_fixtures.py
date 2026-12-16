"""Small media files built on the fly for tests (needs imageio-ffmpeg)."""

from __future__ import annotations

import math
import shlex
import struct
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
BLACK = "-f lavfi -i color=c=black:s=320x240:d={s}"
H264 = "-c:v libx264 -pix_fmt yuv420p"


def write_wav(path: Path, seconds: float = 2.0, freq: float = 440.0, amp: float = 0.3) -> Path:
    rate = 16000
    frames = (
        struct.pack("<h", int(32767 * amp * math.sin(2 * math.pi * freq * i / rate)))
        for i in range(int(seconds * rate))
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(frames))
    return path


def _ffmpeg(cmd: str, out: Path) -> Path:
    args = [FFMPEG, "-y", "-loglevel", "error", *shlex.split(cmd), str(out)]
    subprocess.run(args, check=True)
    return out


def silent_mp4(path: Path, seconds: int = 3) -> Path:
    audio = "-f lavfi -i anullsrc=r=16000:cl=mono"
    return _ffmpeg(
        f"{BLACK.format(s=seconds)} {audio} -t {seconds} {H264} -c:a aac -shortest", path
    )


def video_only_mp4(path: Path, seconds: int = 3) -> Path:
    return _ffmpeg(f"{BLACK.format(s=seconds)} {H264} -an", path)


def tone_mp4(path: Path, seconds: int = 3) -> Path:
    audio = f"-f lavfi -i sine=frequency=440:duration={seconds}"
    return _ffmpeg(f"{BLACK.format(s=seconds)} {audio} {H264} -c:a aac -shortest", path)


def audio_to_mp4(wav: Path, out: Path) -> Path:
    """Mux a speech WAV over a black frame, like a slide-and-voice pitch video."""
    return _ffmpeg(
        f"-f lavfi -i color=c=black:s=320x240 -i {shlex.quote(str(wav))} {H264} -c:a aac -shortest",
        out,
    )

"""Check that every heavy dependency installs, loads and runs on this machine.

Run once after `pip install -r requirements.txt`:

    python scripts/smoke_test.py

It downloads the models into server/ML_MODELS on first run (~1 GB).
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "server" / "ML_MODELS"
os.environ.setdefault("HF_HOME", str(MODEL_DIR / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

results: list[tuple[str, bool, str]] = []


def check(name):
    def wrap(fn):
        start = time.perf_counter()
        try:
            detail = fn() or ""
            results.append((name, True, f"{detail} ({time.perf_counter() - start:.1f}s)"))
        except Exception as exc:  # report and keep going
            traceback.print_exc()
            results.append((name, False, f"{type(exc).__name__}: {exc}"))
        return fn

    return wrap


def _sine_wav_bytes(seconds: float = 1.0, rate: int = 16000) -> bytes:
    import math
    import struct
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)))
            for i in range(int(seconds * rate))
        )
        w.writeframes(frames)
    return buf.getvalue()


@check("pyav decode")
def _pyav():
    import av
    import numpy as np

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(_sine_wav_bytes())
        path = f.name
    container = av.open(path)
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    for frame in container.decode(audio=0):
        for out in resampler.resample(frame):
            chunks.append(out.to_ndarray().reshape(-1))
    container.close()
    os.unlink(path)
    samples = np.concatenate(chunks).astype("float32") / 32768.0
    return f"av {av.__version__}, {samples.size} samples"


@check("faster-whisper on ndarray")
def _whisper():
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(
        "base", device="cpu", compute_type="int8", download_root=str(MODEL_DIR / "whisper")
    )
    audio = np.zeros(16000 * 2, dtype="float32")
    segments, info = model.transcribe(audio, vad_filter=True, language="en")
    text = " ".join(s.text for s in segments)
    return f"silence -> {text!r}, duration_after_vad={info.duration_after_vad}"


@check("pdfminer + pypdfium2")
def _pdf():
    import pypdfium2 as pdfium
    from pdfminer.high_level import extract_text
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, "GreenCart operates dark stores in tier-2 cities.")
    c.save()
    data = buf.getvalue()
    text = extract_text(io.BytesIO(data)).strip()
    pdf = pdfium.PdfDocument(data)
    page_text = pdf[0].get_textpage().get_text_range().strip()
    return f"pdfminer={text[:30]!r} pdfium={page_text[:30]!r}"


@check("python-docx")
def _docx():
    import docx

    d = docx.Document()
    d.add_paragraph("Quick commerce needs dense demand.")
    buf = io.BytesIO()
    d.save(buf)
    buf.seek(0)
    return docx.Document(buf).paragraphs[0].text


@check("sentence-transformers + faiss range_search")
def _embed():
    import faiss
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    vecs = model.encode(
        [
            "The company relies on vertical integration of suppliers.",
            "Its core advantage is built on integrating its suppliers vertically.",
            "Monsoon rains delayed the harvest this year.",
        ],
        normalize_embeddings=True,
    ).astype("float32")
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(vecs)
    lims, dist, ids = index.range_search(vecs[:1], 0.5)
    return f"max_seq_length={model.max_seq_length}, hits={list(zip(ids.tolist(), dist.round(3).tolist(), strict=True))}"


@check("ai detector (ModernBERT)")
def _ai():
    from transformers import pipeline

    clf = pipeline("text-classification", model="tabularisai/ai-text-detection", device="cpu")
    out = clf("Quick commerce in smaller cities depends on order density and rider utilisation.")
    return str(out)


if __name__ == "__main__":
    print(f"python {sys.version.split()[0]}, models -> {MODEL_DIR}")
    width = max(len(n) for n, _, _ in results)
    failed = 0
    for name, ok, detail in results:
        failed += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {name:<{width}}  {detail}")
    sys.exit(1 if failed else 0)

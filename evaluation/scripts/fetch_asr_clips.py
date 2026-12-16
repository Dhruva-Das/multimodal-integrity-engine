"""Download a handful of short real-speech clips (<= 15 s) with reference transcripts for an ASR WER sanity check.

Sources (via the Hugging Face datasets-server rows/filter API; audio URLs are
signed and expire, so bytes are downloaded immediately):
  * openslr/librispeech_asr  clean/test   - read US/other English audiobooks, CC BY 4.0
  * edinburghcstr/edacc      default/test - conversational accented English (Indian English + one other), CC BY-SA 4.0 per card
  * mispeech/speechocean762  default/test - Mandarin-L1 adult speakers reading English, CC BY 4.0 (OpenSLR 101)

Writes data_raw/asr/<clip_id>.<flac|wav> and data_raw/asr/manifest.jsonl with
{file, reference_text, dataset, split, row_idx, speaker, accent, duration_s, licence, url, retrieved}.
The build script later muxes these into MP4 (imageio-ffmpeg) to exercise the MP4 path.

Usage: python -I evaluation/scripts/fetch_asr_clips.py
Standard library only.
"""

from __future__ import annotations

import datetime as _dt
import io
import json
import time
import urllib.parse
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data_raw" / "asr"
UA = "integrity-engine-eval/0.1 (educational project)"
API = "https://datasets-server.huggingface.co"
MAX_S, MIN_S = 15.0, 3.0


def get_json(path: str, params: dict) -> dict:
    req = urllib.request.Request(
        f"{API}/{path}?{urllib.parse.urlencode(params)}", headers={"User-Agent": UA}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def get_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def duration(data: bytes) -> float | None:
    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data)) as w:
            return w.getnframes() / w.getframerate()
    if data[:4] == b"fLaC":  # STREAMINFO is the first metadata block
        si = data[8 : 8 + 34]
        rate = (si[10] << 12) | (si[11] << 4) | (si[12] >> 4)
        total = ((si[13] & 0x0F) << 32) | int.from_bytes(si[14:18], "big")
        return total / rate if rate else None
    return None


PLAN = [
    # tag, dataset, config, split, where (filter) or None, wanted, extra row filter, licence
    (
        "libri",
        "openslr/librispeech_asr",
        "clean",
        "test",
        None,
        3,
        lambda r: True,
        "CC BY 4.0 (LibriSpeech, OpenSLR SLR12)",
    ),
    (
        "edacc_in",
        "edinburghcstr/edacc",
        "default",
        "test",
        "\"accent\"='Indian English'",
        3,
        lambda r: len(r["text"].split()) >= 12,
        "CC BY-SA 4.0 (EdAcc dataset card; wording ambiguous, see DATASETS.md)",
    ),
    (
        "edacc_ng",
        "edinburghcstr/edacc",
        "default",
        "test",
        "\"accent\"='Nigerian English'",
        1,
        lambda r: len(r["text"].split()) >= 12,
        "CC BY-SA 4.0 (EdAcc dataset card; wording ambiguous, see DATASETS.md)",
    ),
    (
        "so762",
        "mispeech/speechocean762",
        "default",
        "test",
        '"age">=18',
        2,
        lambda r: len(r["text"].split()) >= 6,
        "CC BY 4.0 (OpenSLR SLR101; HF card says Apache-2.0)",
    ),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    today = _dt.date.today().isoformat()
    manifest, speakers = [], set()
    for tag, ds, cfg, split, where, wanted, ok, lic in PLAN:
        got, offset = 0, 0
        while got < wanted and offset < 600:
            params = {"dataset": ds, "config": cfg, "split": split, "offset": offset, "length": 50}
            data = get_json(
                "filter" if where else "rows", params | ({"where": where} if where else {})
            )
            rows = data.get("rows", [])
            if not rows:
                break
            for item in rows:
                r = item["row"]
                spk = str(r.get("speaker", r.get("speaker_id", "")))
                if got >= wanted or not ok(r) or (ds, spk) in speakers:
                    continue
                audio = get_bytes(r["audio"][0]["src"])
                d = duration(audio)
                if d is None or not (MIN_S <= d <= MAX_S):
                    continue
                ext = "flac" if audio[:4] == b"fLaC" else "wav"
                cid = f"{tag}_{got + 1:02d}"
                (OUT / f"{cid}.{ext}").write_bytes(audio)
                speakers.add((ds, spk))
                manifest.append(
                    {
                        "file": f"{cid}.{ext}",
                        "reference_text": r["text"],
                        "dataset": ds,
                        "config": cfg,
                        "split": split,
                        "row_idx": item["row_idx"],
                        "speaker": spk,
                        "accent": r.get("accent")
                        or ("Mandarin L1" if "speechocean" in ds else "US/other (LibriSpeech)"),
                        "duration_s": round(d, 2),
                        "licence": lic,
                        "url": f"https://huggingface.co/datasets/{ds}",
                        "retrieved": today,
                    }
                )
                got += 1
                print(f"ok   {cid}: {d:.1f}s  {r['text'][:70]}")
                time.sleep(0.3)
            offset += 50
        if got < wanted:
            print(f"warn {tag}: only {got}/{wanted} clips found")
    with (OUT / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for m in manifest:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

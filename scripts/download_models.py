"""Download every model the engine uses into server/ML_MODELS, for offline runs.

python scripts/download_models.py            # embedder, AI detector, whisper 'small'
python scripts/download_models.py --fast     # also whisper 'base' (used by --asr-fast)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from config import settings  # noqa: E402
from config.engine_config import EngineConfig  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fast", action="store_true", help="also fetch the small Whisper model")
    args = parser.parse_args()
    cfg = EngineConfig()
    hf_cache = str(settings.MODEL_CACHE_DIR / "hf")

    from sentence_transformers import SentenceTransformer

    print(f"embedder: {cfg.embedder.name}")
    SentenceTransformer(cfg.embedder.name, cache_folder=hf_cache, revision=cfg.embedder.revision)

    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    print(f"ai detector: {cfg.ai.classifier}")
    AutoTokenizer.from_pretrained(cfg.ai.classifier, cache_dir=hf_cache)
    AutoModelForSequenceClassification.from_pretrained(cfg.ai.classifier, cache_dir=hf_cache)

    print(f"zero-shot scorer: {cfg.ai.zero_shot_model}")
    from transformers import AutoModelForCausalLM

    AutoTokenizer.from_pretrained(cfg.ai.zero_shot_model, cache_dir=hf_cache)
    AutoModelForCausalLM.from_pretrained(cfg.ai.zero_shot_model, cache_dir=hf_cache)

    from sentence_transformers import CrossEncoder

    print(f"cross-encoder (--verify): {cfg.evidence.cross_encoder}")
    CrossEncoder(cfg.evidence.cross_encoder, cache_folder=hf_cache)

    from faster_whisper import WhisperModel

    names = [cfg.media.asr_model_cpu] + ([cfg.media.asr_model_cpu_fast] if args.fast else [])
    for name in names:
        print(f"whisper: {name}")
        WhisperModel(
            name,
            device="cpu",
            compute_type="int8",
            download_root=str(settings.MODEL_CACHE_DIR / "whisper"),
        )
    print(f"done, models are in {settings.MODEL_CACHE_DIR}")


if __name__ == "__main__":
    main()

"""Run the integrity engine over a folder of submissions.

python run_integrity_check.py --input_dir ./sample_submissions --output_dir ./reports
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "server"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Multimodal submission integrity check")
    p.add_argument(
        "--input_dir", required=True, type=Path, help="folder with PDF/DOCX/MP4 submissions"
    )
    p.add_argument("--output_dir", required=True, type=Path, help="where reports are written")
    p.add_argument(
        "--template",
        action="append",
        type=Path,
        default=[],
        help="case prompt / template file to exclude (repeatable)",
    )
    p.add_argument(
        "--reference_dir",
        type=Path,
        default=None,
        help="reference corpus for external similarity (default: reference_corpus/)",
    )
    p.add_argument("--config", type=Path, default=None, help="YAML file overriding thresholds")
    p.add_argument(
        "--workers", type=int, default=2, help="parallel extraction workers (0 = inline)"
    )
    p.add_argument(
        "--asr-fast", action="store_true", help="smaller Whisper model (faster, less accurate)"
    )
    p.add_argument("--no-ai", action="store_true", help="skip AI-likelihood scoring")
    p.add_argument(
        "--offline", action="store_true", help="no web search, local reference corpus only"
    )
    p.add_argument("--no-cache", action="store_true", help="don't read or write .cache/")
    p.add_argument(
        "--verify",
        action="store_true",
        help="re-check borderline paraphrases with a cross-encoder (slower)",
    )
    p.add_argument(
        "--annotate",
        action="store_true",
        help="also write highlighted copies of PDF/DOCX files to <output>/highlighted",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpcore", "sentence_transformers", "faster_whisper", "transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    if not args.input_dir.is_dir():
        print(f"error: input folder not found: {args.input_dir}", file=sys.stderr)
        return 2
    missing = [t for t in args.template if not t.is_file()]
    if missing:
        print(f"error: template file not found: {missing[0]}", file=sys.stderr)
        return 2

    from services.pipeline import RunOptions, run_pipeline

    result = run_pipeline(
        RunOptions(
            input_dir=args.input_dir,
            output_dir=args.output_dir,
            template_paths=args.template,
            reference_dir=args.reference_dir or (ROOT / "reference_corpus"),
            config_path=args.config,
            workers=args.workers,
            fast_asr=args.asr_fast,
            ai_enabled=not args.no_ai,
            offline=args.offline,
            verify=args.verify,
            annotate=args.annotate,
            cache_dir=None if args.no_cache else ROOT / ".cache",
        )
    )
    if not result.reports:
        print("no submissions found in", args.input_dir)
        return 2

    print(f"\n{'document':<34} {'risk':<17} {'peer%':>6} {'ext%':>6} {'AI%':>5}")
    for r in sorted(result.reports, key=lambda r: r["document_id"]):
        s = r["scores"]
        ai = (
            "-" if s["ai_generated_probability"] is None else f"{s['ai_generated_probability']:.0f}"
        )
        print(
            f"{r['document_id'][:34]:<34} {r['total_integrity_risk']:<17} "
            f"{s['peer_similarity_percentage']:>6} {s['external_similarity_percentage']:>6} {ai:>5}"
        )
    print(f"\nreports written to {result.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

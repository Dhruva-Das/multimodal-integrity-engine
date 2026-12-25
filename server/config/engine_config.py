"""Detection thresholds and limits.

Defaults below are the values from the design doc. Any of them can be
overridden with a YAML file (see default.yaml) passed via --config or
ENGINE_CONFIG_PATH. Thresholds are kept per embedding model because cosine
distributions differ between models.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class DiscoverConfig(BaseModel):
    allow_ext: list[str] = [".pdf", ".docx", ".mp4", ".mov", ".m4a", ".m4v", ".mp3", ".wav"]
    skip_ext: list[str] = [".json", ".md", ".csv", ".txt", ".yaml", ".yml"]
    sniff_unknown: bool = True


class LimitsConfig(BaseModel):
    max_file_mb: float = 50
    max_pages: int = 300
    max_media_minutes: float = 15
    doc_timeout_s: float = 30
    per_page_timeout_s: float = 2
    media_timeout_factor: float = 3


class PdfConfig(BaseModel):
    fallback_char_ratio: float = 0.5
    garbled_frac: float = 0.01
    min_chars_per_page: int = 20
    ocr: str = "auto"  # auto = use RapidOCR on image-only pages when installed; off
    ocr_dpi: int = 250
    furniture_band: float = 0.09
    furniture_min_page_frac: float = 0.40
    furniture_min_pages: int = 3
    furniture_max_strip_frac: float = 0.20
    furniture_min_strip_chars: int = 200
    furniture_max_words: int = 25


class DocxConfig(BaseModel):
    include_footnotes: bool = True
    include_textboxes: bool = True
    est_words_per_page: int = 450


class MediaConfig(BaseModel):
    silent_peak_dbfs: float = -55.0
    normalize_peak_dbfs: float = -3.0
    min_speech_s: float = 0.3
    min_speech_ratio: float = 0.02
    asr_model_cpu: str = "small"
    asr_model_cpu_fast: str = "base"
    asr_model_gpu: str = "large-v3-turbo"
    compute_type_cpu: str = "int8"
    beam_size: int = 5
    low_conf_avg_logprob: float = -0.8
    max_filtered_frac: float = 0.20


class SegmentConfig(BaseModel):
    window_max_sentences: int = 3
    window_min_words: int = 15
    window_max_words: int = 60
    window_max_tokens: int = 128
    whole_doc_window_below_words: int = 15
    chunk_target_tokens: int = 240
    chunk_min_tokens: int = 120
    chunk_max_tokens: int = 254
    chunk_overlap_sentences: int = 2
    sentence_max_words: int = 60
    sentence_min_words: int = 4


class EmbedderConfig(BaseModel):
    name: str = "sentence-transformers/all-MiniLM-L6-v2"
    revision: str | None = None
    batch_size: int = 64


class ModelThresholds(BaseModel):
    seed: float = 0.70
    sent_paraphrase: float = 0.80
    sent_with_context: float = 0.72
    window_context: float = 0.80
    suspect: float = 0.70


class LexicalConfig(BaseModel):
    min_words_verbatim: int = 8
    min_words_paraphrase: int = 12
    lexical_min_cos: float = 0.5  # shared n-grams with unrelated meaning are generic phrases
    verbatim_containment: float = 0.80
    verbatim_lev: float = 0.90
    near_containment: float = 0.50
    audio_char5_containment: float = 0.5
    audio_word3_shared: int = 2


class EvidenceConfig(BaseModel):
    min_pair_words: int = 20
    min_single_verbatim_words: int = 12
    passage_gap_sentences: int = 1
    isolated_paraphrase_min_cos: float = 0.88
    # a neighbouring paraphrase only backs this one up if its counterpart sits within
    # this many sentences of ours in the source (rules out topical hits stitched together
    # from all over a long article)
    paraphrase_source_window: int = 8
    # a pair matched on meaning alone counts only if some sentence also shares this much
    # wording (3-gram containment); otherwise two honest answers to one question match
    min_shared_wording_peer: float = 0.25
    min_shared_wording_external: float = 0.0
    # ... unless the match runs through most of the submission, as a full rewrite does
    full_rewrite_coverage: float = 0.70
    verify: bool = False  # --verify: cross-encoder second look at suspects
    cross_encoder: str = "cross-encoder/stsb-distilroberta-base"
    cross_encoder_promote: float = 0.80


class MaskConfig(BaseModel):
    template_file_containment: float = 0.6
    template_file_lev: float = 0.85
    min_docs_assessable: int = 4
    df_min_abs: int = 4
    df_min_frac: float = 0.15
    group_containment: float = 0.6
    member_set_jaccard: float = 0.8
    position_frac: float = 0.20
    position_quorum: float = 0.8
    max_block_frac: float = 0.85
    min_unmasked_words: int = 40
    dominance: float = 0.8
    boilerplate_max_words: int = 40
    quote_min_chars: int = 40
    quote_heavy_frac: float = 0.30
    template_heavy_frac: float = 0.50


class ExternalConfig(BaseModel):
    kb_dir: str = "reference_corpus"
    online: str = "auto"  # auto | off
    providers: list[str] = ["wikipedia", "tavily", "mock"]
    max_queries_per_doc: int = 5
    results_per_query: int = 5
    request_timeout_s: float = 15
    cache_dir: str = ".cache/web"


class AIConfig(BaseModel):
    enabled: bool = True
    classifier: str = "tabularisai/ai-text-detection"
    zero_shot: bool = True  # second signal; used only when config/ai_calibration.json exists
    zero_shot_model: str = "Qwen/Qwen2.5-0.5B"
    disagreement: float = 0.4
    window_tokens: int = 512
    stride: int = 384
    min_tokens_score: int = 50
    min_tokens_band: int = 200
    band_low: float = 30
    band_elevated: float = 70


class RiskConfig(BaseModel):
    high_overall: float = 35
    high_passage_words: int = 80
    high_passage_min_overall: float = 15
    high_overall_with_ai: float = 20
    medium_overall: float = 10
    medium_passage_words: int = 40
    medium_ai_min_tokens: int = 300
    cluster_edge_pct: float = 20
    ring_min_size: int = 3


class EngineConfig(BaseModel):
    discover: DiscoverConfig = DiscoverConfig()
    limits: LimitsConfig = LimitsConfig()
    pdf: PdfConfig = PdfConfig()
    docx: DocxConfig = DocxConfig()
    media: MediaConfig = MediaConfig()
    segment: SegmentConfig = SegmentConfig()
    embedder: EmbedderConfig = EmbedderConfig()
    thresholds: dict[str, ModelThresholds] = Field(
        default_factory=lambda: {
            "all-MiniLM-L6-v2": ModelThresholds(),
            "all-mpnet-base-v2": ModelThresholds(
                seed=0.68,
                sent_paraphrase=0.78,
                sent_with_context=0.70,
                window_context=0.78,
                suspect=0.68,
            ),
        }
    )
    lexical: LexicalConfig = LexicalConfig()
    evidence: EvidenceConfig = EvidenceConfig()
    masks: MaskConfig = MaskConfig()
    external: ExternalConfig = ExternalConfig()
    ai: AIConfig = AIConfig()
    risk: RiskConfig = RiskConfig()

    @property
    def model_thresholds(self) -> ModelThresholds:
        short = self.embedder.name.split("/")[-1]
        return self.thresholds.get(short, ModelThresholds())

    def config_hash(self) -> str:
        blob = json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:12]


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_engine_config(path: str | Path | None = None) -> EngineConfig:
    """Defaults, optionally overridden by a YAML file."""
    if path is None:
        return EngineConfig()
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    merged = _deep_merge(EngineConfig().model_dump(mode="json"), data)
    return EngineConfig.model_validate(merged)

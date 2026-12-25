from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:  # so f-strings and json.dumps show the plain value
        return self.value


class FileKind(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    MEDIA = "media"  # mp4 / mov / m4a / mp3 / wav
    LEGACY_DOC = "legacy_doc"
    ENCRYPTED_OOXML = "encrypted_ooxml"
    UNKNOWN = "unknown"


class Modality(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    AUDIO = "audio"
    KB = "kb"


class DocStatus(StrEnum):
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class IssueCode(StrEnum):
    EMPTY_FILE = "EMPTY_FILE"
    TOO_LARGE = "TOO_LARGE"
    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    EXTENSION_MISMATCH = "EXTENSION_MISMATCH"
    LEGACY_FORMAT = "LEGACY_FORMAT"
    ENCRYPTED = "ENCRYPTED"
    CORRUPTED = "CORRUPTED"
    CORRUPTED_PARTIAL = "CORRUPTED_PARTIAL"
    NO_TEXT_LAYER = "NO_TEXT_LAYER"
    PARTIAL_TEXT_LAYER = "PARTIAL_TEXT_LAYER"
    GARBLED_TEXT = "GARBLED_TEXT"
    EXTRACTOR_FALLBACK = "EXTRACTOR_FALLBACK"
    LOW_TEXT = "LOW_TEXT"
    NON_ENGLISH = "NON_ENGLISH"
    NO_AUDIO_STREAM = "NO_AUDIO_STREAM"
    CORRUPTED_AUDIO = "CORRUPTED_AUDIO"
    EMPTY_AUDIO = "EMPTY_AUDIO"
    SILENT_AUDIO = "SILENT_AUDIO"
    NO_SPEECH = "NO_SPEECH"
    NO_SPEECH_AFTER_ASR = "NO_SPEECH_AFTER_ASR"
    TIMEOUT = "TIMEOUT"
    LIMIT_TRUNCATED = "LIMIT_TRUNCATED"
    DUPLICATE_EXACT = "DUPLICATE_EXACT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class PageSource(StrEnum):
    PDF = "pdf"
    RENDERED = "rendered"
    EXPLICIT = "explicit"
    ESTIMATED = "estimated"
    NONE = "none"


class MaskLabel(StrEnum):
    TEMPLATE = "TEMPLATE"
    BOILERPLATE = "BOILERPLATE"
    QUOTED_ATTRIBUTED = "QUOTED_ATTRIBUTED"
    BIBLIOGRAPHY = "BIBLIOGRAPHY"


class MatchLabel(StrEnum):
    VERBATIM = "VERBATIM"
    NEAR_VERBATIM = "NEAR_VERBATIM"
    PARAPHRASE = "PARAPHRASE"
    PARAPHRASE_SUSPECT = "PARAPHRASE_SUSPECT"

    @property
    def counted(self) -> bool:
        return self is not MatchLabel.PARAPHRASE_SUSPECT

    @property
    def rank(self) -> int:
        """Higher is stronger evidence; used to pick the best source per sentence."""
        return {
            MatchLabel.VERBATIM: 3,
            MatchLabel.NEAR_VERBATIM: 2,
            MatchLabel.PARAPHRASE: 1,
            MatchLabel.PARAPHRASE_SUSPECT: 0,
        }[self]


class SourceKind(StrEnum):
    PEER = "peer"
    EXTERNAL = "external"
    SAME_SUBMITTER = "same_submitter"


class Flag(StrEnum):
    TEMPLATE_HEAVY = "TEMPLATE_HEAVY"
    QUOTE_HEAVY = "QUOTE_HEAVY"
    RING_MEMBER = "RING_MEMBER"
    VERIFY_AUTO_TEMPLATE = "VERIFY_AUTO_TEMPLATE"
    NO_ASSESSABLE_TEXT = "NO_ASSESSABLE_TEXT"
    LOW_TEXT = "LOW_TEXT"
    ASR_LOW_CONFIDENCE = "ASR_LOW_CONFIDENCE"
    OCR_REQUIRED = "OCR_REQUIRED"
    NON_ENGLISH = "NON_ENGLISH"
    DUPLICATE_EXACT = "DUPLICATE_EXACT"
    SHARED_EXTERNAL_SOURCE = "SHARED_EXTERNAL_SOURCE"
    WEB_SEARCH_INCOMPLETE = "WEB_SEARCH_INCOMPLETE"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNABLE_TO_ASSESS = "UNABLE_TO_ASSESS"


class AIBand(StrEnum):
    LOW = "LOW"
    INCONCLUSIVE = "INCONCLUSIVE"
    ELEVATED = "ELEVATED"
    INSUFFICIENT_TEXT = "INSUFFICIENT_TEXT"
    DISABLED = "DISABLED"

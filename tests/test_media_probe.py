from config.engine_config import LimitsConfig, MediaConfig
from models.enums import IssueCode
from services.ingestion.media_probe import probe_media
from tests.media_fixtures import silent_mp4, tone_mp4, video_only_mp4, write_wav


def _code(path):
    result = probe_media(path, MediaConfig(), LimitsConfig())
    return result.issues[0].code if result.issues else None


def test_probe_ladder_statuses(tmp_path):
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"garbage" * 50)

    assert _code(empty) is IssueCode.EMPTY_FILE
    assert _code(junk) is IssueCode.CORRUPTED
    assert _code(video_only_mp4(tmp_path / "noaudio.mp4")) is IssueCode.NO_AUDIO_STREAM
    assert _code(silent_mp4(tmp_path / "silent.mp4")) is IssueCode.SILENT_AUDIO
    # a steady tone has energy but is not speech
    assert _code(tone_mp4(tmp_path / "tone.mp4")) is IssueCode.NO_SPEECH
    assert _code(write_wav(tmp_path / "tone.wav")) is IssueCode.NO_SPEECH

"""Work out what a file really is from its first bytes, not its extension."""

from __future__ import annotations

import zipfile
from pathlib import Path

from models.enums import FileKind

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MEDIA_EXTS = {".mp4", ".mov", ".m4a", ".m4v", ".mp3", ".wav"}


def _looks_like_mp3(head: bytes) -> bool:
    if head.startswith(b"ID3"):
        return True
    # MPEG audio frame sync: 11 set bits
    return len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0


def sniff(path: str | Path) -> FileKind:
    path = Path(path)
    with open(path, "rb") as f:
        head = f.read(2048)
    if not head:
        return FileKind.UNKNOWN

    if b"%PDF-" in head[:1024]:
        return FileKind.PDF

    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile:
            # truncated zip with a docx extension is still "a broken docx"
            return FileKind.DOCX if path.suffix.lower() == ".docx" else FileKind.UNKNOWN
        return FileKind.DOCX if "word/document.xml" in names else FileKind.UNKNOWN

    if head.startswith(OLE_MAGIC):
        # A password-protected .docx is an OLE container holding "EncryptedPackage"
        with open(path, "rb") as f:
            blob = f.read(1 << 20)
        if "EncryptedPackage".encode("utf-16-le") in blob:
            return FileKind.ENCRYPTED_OOXML
        return FileKind.LEGACY_DOC

    if head[4:8] == b"ftyp":
        return FileKind.MEDIA
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return FileKind.MEDIA
    if _looks_like_mp3(head):
        return FileKind.MEDIA

    return FileKind.UNKNOWN


def expected_kind(ext: str) -> FileKind:
    ext = ext.lower()
    if ext == ".pdf":
        return FileKind.PDF
    if ext == ".docx":
        return FileKind.DOCX
    if ext == ".doc":
        return FileKind.LEGACY_DOC
    if ext in MEDIA_EXTS:
        return FileKind.MEDIA
    return FileKind.UNKNOWN

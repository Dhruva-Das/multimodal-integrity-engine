import re
from pathlib import Path

from fastapi import HTTPException, UploadFile

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
MAX_UPLOAD_MB = 200


def safe_filename(name: str | None) -> str:
    base = Path(name or "upload").name  # drop any client-side directories
    cleaned = _SAFE.sub("_", base).strip("._")
    return cleaned or "upload"


async def save_upload(upload: UploadFile, folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    name = safe_filename(upload.filename)
    target = folder / name
    stem, suffix, n = target.stem, target.suffix, 1
    while target.exists():
        target = folder / f"{stem}_{n}{suffix}"
        n += 1
    size = 0
    with open(target, "wb") as out:
        while chunk := await upload.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB * 1024 * 1024:
                out.close()
                target.unlink(missing_ok=True)
                raise HTTPException(413, f"{name} is larger than {MAX_UPLOAD_MB} MB")
            out.write(chunk)
    return target.name

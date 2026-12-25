from __future__ import annotations

import json

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from models.api_models import BatchCreated, BatchStatus
from utils.file_utils import report_stem
from utils.upload_utils import save_upload

router = APIRouter(prefix="/v1/batches", tags=["batches"])


def _runner(request: Request):
    return request.app.state.job_runner


@router.post("", response_model=BatchCreated, status_code=202)
async def create_batch(
    request: Request,
    files: list[UploadFile] = File(..., description="PDF / DOCX / MP4 / MP3 / WAV submissions"),
    template: list[UploadFile] | None = File(None, description="optional case prompt to exclude"),
    offline: bool = Form(False),
    no_ai: bool = Form(False),
):
    batch_id, root = _runner(request).new_batch()
    names = [await save_upload(f, root / "input") for f in files]
    templates = [await save_upload(t, root / "template") for t in template or []]
    options = {"templates": templates, "offline": offline, "no_ai": no_ai}
    # the 202 is only sent once the job is on disk
    request.app.state.job_store.add(batch_id, names, options)
    return BatchCreated(batch_id=batch_id, status="queued", files=names)


@router.get("/{batch_id}", response_model=BatchStatus)
def get_batch(batch_id: str, request: Request):
    job = request.app.state.job_store.get(batch_id)
    if job is None:
        raise HTTPException(404, "batch not found")
    return BatchStatus(**job)


@router.get("/{batch_id}/summary")
def get_summary(batch_id: str, request: Request):
    folder = _runner(request).reports_dir(batch_id)
    path = folder / "summary.json" if folder else None
    if path is None or not path.exists():
        raise HTTPException(404, "summary not ready")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/{batch_id}/reports/{document_id:path}")
def get_report(
    batch_id: str,
    document_id: str,
    request: Request,
    format: str = Query("json", pattern="^(json|md)$"),
):
    folder = _runner(request).reports_dir(batch_id)
    if folder is None:
        raise HTTPException(404, "batch not found or not finished")
    path = folder / f"{report_stem(document_id)}.{format}"
    if not path.exists():
        raise HTTPException(404, "report not found")
    if format == "md":
        return PlainTextResponse(path.read_text(encoding="utf-8"), media_type="text/markdown")
    return FileResponse(path, media_type="application/json")

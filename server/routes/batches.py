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
    runner = _runner(request)
    batch_id, root = runner.new_batch()
    names = [await save_upload(f, root / "input") for f in files]
    args: list[str] = []
    for t in template or []:
        saved = await save_upload(t, root / "template")
        args += ["--template", str(root / "template" / saved)]
    if offline:
        args.append("--offline")
    if no_ai:
        args.append("--no-ai")
    runner.submit(batch_id, names, args)
    return BatchCreated(batch_id=batch_id, status="queued", files=names)


@router.get("/{batch_id}", response_model=BatchStatus)
def get_batch(batch_id: str, request: Request):
    status = _runner(request).status(batch_id)
    if status is None:
        raise HTTPException(404, "batch not found")
    return BatchStatus(**status)


@router.get("/{batch_id}/summary")
def get_summary(batch_id: str, request: Request):
    root = _runner(request).batch_dir(batch_id)
    path = root / "reports" / "summary.json" if root else None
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
    root = _runner(request).batch_dir(batch_id)
    if root is None:
        raise HTTPException(404, "batch not found")
    path = root / "reports" / f"{report_stem(document_id)}.{format}"
    if not path.exists():
        raise HTTPException(404, "report not found")
    if format == "md":
        return PlainTextResponse(path.read_text(encoding="utf-8"), media_type="text/markdown")
    return FileResponse(path, media_type="application/json")

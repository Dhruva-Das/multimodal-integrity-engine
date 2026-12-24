from __future__ import annotations

from pydantic import BaseModel, Field


class BatchCreated(BaseModel):
    batch_id: str
    status: str
    files: list[str]


class BatchStatus(BaseModel):
    batch_id: str
    status: str = Field(description="queued | running | done | failed")
    files: list[str] = []
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None
    attempts: int = 0
    error: str | None = None
    reports: list[str] = []

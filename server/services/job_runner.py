"""Local job runner for the API.

Each batch runs the CLI in its own subprocess, one batch at a time. That keeps
heavy model work out of the web process (no FastAPI BackgroundTasks), survives
crashes in a single batch, and needs no extra infrastructure. In production the
same interface would sit on a real queue (Celery + RabbitMQ).
"""

from __future__ import annotations

import json
import logging
import queue
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from config.settings import PROJECT_DIR

logger = logging.getLogger(__name__)
CLI = PROJECT_DIR / "run_integrity_check.py"


class LocalJobRunner:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._queue: queue.Queue[tuple[str, list[str]]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # --- batch folders -------------------------------------------------
    def new_batch(self) -> tuple[str, Path]:
        batch_id = uuid.uuid4().hex[:12]
        root = self.data_dir / batch_id
        (root / "input").mkdir(parents=True)
        return batch_id, root

    def batch_dir(self, batch_id: str) -> Path | None:
        if not batch_id.isalnum():
            return None
        root = self.data_dir / batch_id
        return root if root.is_dir() else None

    def status(self, batch_id: str) -> dict | None:
        root = self.batch_dir(batch_id)
        if root is None or not (root / "status.json").exists():
            return None
        return json.loads((root / "status.json").read_text(encoding="utf-8"))

    def _write_status(self, bid: str, **fields) -> None:
        path = self.data_dir / bid / "status.json"
        current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        current.update(fields)
        path.write_text(json.dumps(current, indent=2), encoding="utf-8")

    # --- queue -----------------------------------------------------------
    def submit(self, batch_id: str, files: list[str], extra_args: list[str]) -> None:
        self._write_status(
            batch_id, batch_id=batch_id, status="queued", files=files, created_at=time.time()
        )
        self._queue.put((batch_id, extra_args))

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="batch-runner", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                batch_id, extra = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            self._run(batch_id, extra)

    def _run(self, batch_id: str, extra: list[str]) -> None:
        root = self.data_dir / batch_id
        self._write_status(batch_id, status="running", started_at=time.time())
        cmd = [
            sys.executable,
            str(CLI),
            "--input_dir",
            str(root / "input"),
            "--output_dir",
            str(root / "reports"),
            *extra,
        ]
        with open(root / "run.log", "w", encoding="utf-8") as log:
            proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(PROJECT_DIR))
        reports = (
            sorted(p.name for p in (root / "reports").glob("*.json"))
            if (root / "reports").exists()
            else []
        )
        if proc.returncode == 0:
            self._write_status(batch_id, status="done", finished_at=time.time(), reports=reports)
        else:
            tail = (root / "run.log").read_text(encoding="utf-8", errors="replace")[-800:]
            self._write_status(
                batch_id,
                status="failed",
                finished_at=time.time(),
                error=f"exit code {proc.returncode}: {tail}",
                reports=reports,
            )
            logger.warning("batch %s failed with exit code %s", batch_id, proc.returncode)

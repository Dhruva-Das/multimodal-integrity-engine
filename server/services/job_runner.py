"""Runs queued batches for the API.

Each batch runs the CLI in its own subprocess, one batch at a time. That keeps
heavy model work out of the web process and contains a crash to one batch. The
queue itself is in job_store.py. This is durable on a single machine; several
machines would need a shared database or a broker instead of SQLite.
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from config.settings import PROJECT_DIR
from services.job_store import JobStore

logger = logging.getLogger(__name__)
CLI = [sys.executable, str(PROJECT_DIR / "run_integrity_check.py")]
BAD_INPUT = 2  # the CLI's exit code for unusable input; retrying cannot help


class JobRunner:
    def __init__(
        self,
        data_dir: Path,
        store: JobStore,
        cli: list[str] | None = None,
        timeout: float = 4 * 3600,
        retry_delay: float = 10.0,
        poll: float = 0.5,
    ):
        self.data_dir = data_dir
        self.store = store
        self.cli = cli or CLI
        self.timeout = timeout
        self.retry_delay = retry_delay
        self.poll = poll
        self.owner = uuid.uuid4().hex
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # --- batch folders -------------------------------------------------
    def new_batch(self) -> tuple[str, Path]:
        batch_id = uuid.uuid4().hex[:12]
        root = self.data_dir / batch_id
        (root / "input").mkdir(parents=True)
        return batch_id, root

    def reports_dir(self, batch_id: str) -> Path | None:
        """Folder with the finished reports, or None while there are none."""
        job = self.store.get(batch_id)
        if job is None or job["status"] != "done":
            return None
        return self._attempt_dir(job) / "reports"

    def _attempt_dir(self, job: dict) -> Path:
        return self.data_dir / job["batch_id"] / f"attempt_{job['attempts']}"

    # --- lifecycle -------------------------------------------------------
    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="batch-runner", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=8)  # docker stop allows 10 s before it kills us

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                job = self.store.claim(self.owner)
                if job is not None:
                    self._run(job)
                    continue
            except Exception:
                # an unfinished job is picked up again once its lease goes stale
                logger.exception("batch runner error, continuing")
            self._stop.wait(self.poll)

    # --- one attempt -----------------------------------------------------
    def _command(self, job: dict, out: Path) -> list[str]:
        root = self.data_dir / job["batch_id"]
        options = job["options"]
        cmd = [*self.cli, "--input_dir", str(root / "input"), "--output_dir", str(out)]
        for name in options.get("templates", []):
            cmd += ["--template", str(root / "template" / name)]
        if options.get("offline"):
            cmd.append("--offline")
        if options.get("no_ai"):
            cmd.append("--no-ai")
        return cmd

    def _run(self, job: dict) -> None:
        batch_id = job["batch_id"]
        attempt = self._attempt_dir(job)
        # a released attempt reuses its number, so clear what it left behind
        shutil.rmtree(attempt, ignore_errors=True)
        attempt.mkdir(parents=True)
        out = attempt / "reports"
        log_path = attempt / "run.log"
        logger.info("batch %s: attempt %s", batch_id, job["attempts"])

        with open(log_path, "w", encoding="utf-8") as log:
            proc = subprocess.Popen(
                self._command(job, out),
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=str(PROJECT_DIR),
                start_new_session=os.name != "nt",
            )
            try:
                outcome = self._watch(job, proc)
            finally:
                if proc.poll() is None:
                    _kill_tree(proc)

        if outcome == "stopped":
            self.store.release(job)
        elif outcome == "lost":
            logger.warning("batch %s: lease lost, attempt abandoned", batch_id)
        elif outcome == "timeout":
            self.store.fail(job, f"timed out after {self.timeout:.0f} s")
        elif proc.returncode == 0:
            self.store.finish(job, sorted(p.name for p in out.glob("*.json")))
        else:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-800:]
            error = f"exit code {proc.returncode}: {tail}"
            logger.warning("batch %s: exit code %s", batch_id, proc.returncode)
            if proc.returncode == BAD_INPUT:
                self.store.fail(job, error)
            else:
                self.store.retry(job, error, self.retry_delay * job["attempts"])

    def _watch(self, job: dict, proc: subprocess.Popen) -> str:
        """Wait for the CLI, keeping the lease alive. Says why the wait ended."""
        deadline = time.monotonic() + self.timeout
        beat_every = self.store.stale_after / 5
        next_beat = 0.0
        while proc.poll() is None:
            now = time.monotonic()
            if self._stop.is_set():
                return "stopped"
            if now >= deadline:
                return "timeout"
            if now >= next_beat:
                if not self.store.heartbeat(job):
                    return "lost"
                next_beat = now + beat_every
            self._stop.wait(self.poll)
        return "exited"


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stop the CLI together with its extraction workers."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=5)

"""Batch jobs in SQLite, so the queue survives a restart of the API.

A running job holds a lease: its owner refreshes heartbeat_at while the CLI is
working. If the server dies the heartbeat stops, and the next claim after
stale_after seconds picks the job up again. Delivery is therefore at least once,
which is safe because every attempt writes to its own folder.

The attempt is counted when the job is claimed, not when it fails, so a batch
that takes the whole server down cannot be retried for ever.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    batch_id     TEXT PRIMARY KEY,
    status       TEXT NOT NULL,
    files        TEXT NOT NULL,
    options      TEXT NOT NULL,
    created_at   REAL NOT NULL,
    not_before   REAL NOT NULL,
    started_at   REAL,
    finished_at  REAL,
    heartbeat_at REAL,
    owner        TEXT,
    attempts     INTEGER NOT NULL DEFAULT 0,
    error        TEXT,
    reports      TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS jobs_by_status ON jobs (status, created_at);
"""


class JobStore:
    def __init__(self, path: Path, stale_after: float = 30.0, max_attempts: int = 3):
        self.path = path
        self.stale_after = stale_after
        self.max_attempts = max_attempts
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as db:
            for statement in SCHEMA.split(";"):
                db.execute(statement)

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        # One short connection per call: safe across threads and uvicorn workers.
        # The default rollback journal is kept because WAL needs shared memory,
        # which Docker bind mounts on Windows and macOS don't provide reliably.
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def add(self, batch_id: str, files: list[str], options: dict) -> None:
        now = time.time()
        with self._tx() as db:
            db.execute(
                "INSERT INTO jobs (batch_id, status, files, options, created_at, not_before)"
                " VALUES (?, 'queued', ?, ?, ?, ?)",
                (batch_id, json.dumps(files), json.dumps(options), now, now),
            )

    def get(self, batch_id: str) -> dict | None:
        with self._tx() as db:
            row = db.execute("SELECT * FROM jobs WHERE batch_id = ?", (batch_id,)).fetchone()
        return _to_job(row) if row else None

    def ping(self) -> None:
        with self._tx() as db:
            db.execute("SELECT 1 FROM jobs LIMIT 1")

    def claim(self, owner: str) -> dict | None:
        """Take the oldest job that is due, or None.

        Only one live job runs at a time, whatever the number of API workers,
        because a single batch already fills the memory of a small machine.
        """
        now = time.time()
        stale = now - self.stale_after
        with self._tx() as db:
            db.execute(
                "UPDATE jobs SET status = 'failed', finished_at = ?, owner = NULL,"
                " error = 'worker lost ' || attempts || ' times, giving up'"
                " WHERE status = 'running' AND heartbeat_at < ? AND attempts >= ?",
                (now, stale, self.max_attempts),
            )
            if db.execute(
                "SELECT 1 FROM jobs WHERE status = 'running' AND heartbeat_at >= ?", (stale,)
            ).fetchone():
                return None
            row = db.execute(
                "SELECT batch_id FROM jobs WHERE status = 'running'"
                " OR (status = 'queued' AND not_before <= ?) ORDER BY created_at LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return None
            db.execute(
                "UPDATE jobs SET status = 'running', owner = ?, attempts = attempts + 1,"
                " started_at = ?, heartbeat_at = ?, error = NULL WHERE batch_id = ?",
                (owner, now, now, row["batch_id"]),
            )
            row = db.execute("SELECT * FROM jobs WHERE batch_id = ?", (row["batch_id"],)).fetchone()
        return _to_job(row)

    # Every update below names the owner and the attempt, so a worker that lost
    # its lease cannot overwrite the result of the one that took over.
    def _update(self, job: dict, assignments: str, values: tuple) -> bool:
        with self._tx() as db:
            cursor = db.execute(
                f"UPDATE jobs SET {assignments}"
                " WHERE batch_id = ? AND status = 'running' AND owner = ? AND attempts = ?",
                (*values, job["batch_id"], job["owner"], job["attempts"]),
            )
            return cursor.rowcount == 1

    def heartbeat(self, job: dict) -> bool:
        """Extend the lease. False means another worker has taken the job."""
        return self._update(job, "heartbeat_at = ?", (time.time(),))

    def finish(self, job: dict, reports: list[str]) -> bool:
        return self._update(
            job,
            "status = 'done', finished_at = ?, reports = ?, error = NULL",
            (time.time(), json.dumps(reports)),
        )

    def fail(self, job: dict, error: str) -> bool:
        return self._update(
            job, "status = 'failed', finished_at = ?, error = ?", (time.time(), error)
        )

    def retry(self, job: dict, error: str, delay: float) -> bool:
        """Queue the job again after delay, or fail it if its attempts are used up."""
        if job["attempts"] >= self.max_attempts:
            return self.fail(job, error)
        return self._update(
            job,
            "status = 'queued', owner = NULL, not_before = ?, error = ?",
            (time.time() + delay, error),
        )

    def release(self, job: dict) -> bool:
        """Hand the job back on a clean shutdown without using up an attempt."""
        return self._update(
            job, "status = 'queued', owner = NULL, attempts = attempts - 1, not_before = 0", ()
        )


def _to_job(row: sqlite3.Row) -> dict:
    job = dict(row)
    for key in ("files", "options", "reports"):
        job[key] = json.loads(job[key])
    return job

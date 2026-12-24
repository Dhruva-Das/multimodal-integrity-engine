"""Runs a JobRunner in its own process so the crash test can kill it."""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from services.job_runner import JobRunner  # noqa: E402
from services.job_store import JobStore  # noqa: E402

data = Path(sys.argv[1])
fake = [sys.executable, str(ROOT / "tests" / "fake_cli.py")]
JobRunner(data, JobStore(data / "jobs.db", stale_after=1.5), cli=fake, poll=0.05).start()
time.sleep(60)

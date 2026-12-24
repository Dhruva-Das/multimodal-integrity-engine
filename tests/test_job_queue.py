import subprocess
import sys
import time
from pathlib import Path

import pytest

from services.job_runner import JobRunner
from services.job_store import JobStore

TESTS = Path(__file__).parent
FAKE = [sys.executable, str(TESTS / "fake_cli.py")]


def wait_for(check, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if value := check():
            return value
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


def wait_status(store, batch_id, status):
    return wait_for(lambda: (j := store.get(batch_id))["status"] == status and j)


@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path / "jobs.db", stale_after=1.5)


@pytest.fixture
def make_runner(tmp_path, store):
    runners = []

    def make(**kwargs):
        runner = JobRunner(
            tmp_path, store, **{"cli": FAKE, "poll": 0.05, "retry_delay": 0, **kwargs}
        )
        runners.append(runner)
        return runner

    yield make
    for runner in runners:
        runner.stop()


def submit(runner, **control):
    batch_id, root = runner.new_batch()
    for name, text in control.items():
        (root / "input" / name).write_text(text)
    runner.store.add(batch_id, list(control), {})
    return batch_id


def test_jobs_waiting_at_shutdown_run_after_restart(tmp_path, store, make_runner):
    batch_id = submit(make_runner())  # accepted, but this runner never starts
    runner = make_runner()
    runner.store = JobStore(tmp_path / "jobs.db")
    runner.start()
    job = wait_status(store, batch_id, "done")
    assert job["attempts"] == 1
    assert "summary.json" in job["reports"]


def test_job_recovers_when_the_server_is_killed(tmp_path, store, make_runner):
    batch_id = submit(make_runner(), hang="1")
    server = subprocess.Popen([sys.executable, str(TESTS / "queue_server.py"), str(tmp_path)])
    try:
        log = tmp_path / batch_id / "attempt_1" / "run.log"
        wait_for(lambda: log.exists() and "hanging" in log.read_text())
    finally:
        server.kill()  # no cleanup handlers run, as in a crash or an OOM kill
        server.wait()
    assert store.get(batch_id)["status"] == "running"

    runner = make_runner()
    runner.start()
    job = wait_status(store, batch_id, "done")
    assert job["attempts"] == 2
    # the half-written report of the first attempt is not what gets served
    assert runner.reports_dir(batch_id).parent.name == "attempt_2"


def test_clean_stop_returns_the_job_without_using_an_attempt(tmp_path, store, make_runner):
    runner = make_runner()
    batch_id = submit(runner, hang="1")
    runner.start()
    log = tmp_path / batch_id / "attempt_1" / "run.log"
    wait_for(lambda: log.exists() and "hanging" in log.read_text())
    runner.stop()
    job = store.get(batch_id)
    assert (job["status"], job["attempts"]) == ("queued", 0)


def test_failures_are_retried_up_to_the_limit(store, make_runner):
    runner = make_runner()
    batch_id = submit(runner, exit="1")
    runner.start()
    job = wait_status(store, batch_id, "failed")
    assert job["attempts"] == store.max_attempts
    assert "simulated failure" in job["error"]
    assert runner.reports_dir(batch_id) is None


def test_bad_input_is_not_retried(store, make_runner):
    runner = make_runner()
    batch_id = submit(runner, exit="2")
    runner.start()
    assert wait_status(store, batch_id, "failed")["attempts"] == 1


def test_timeout_fails_the_job(store, make_runner):
    runner = make_runner(timeout=0.5)
    batch_id = submit(runner, hang="1")
    runner.start()
    assert "timed out" in wait_status(store, batch_id, "failed")["error"]


def test_runner_survives_an_unexpected_error(store, make_runner, monkeypatch):
    runner = make_runner()
    real, calls = store.claim, []

    def flaky(owner):
        calls.append(owner)
        if len(calls) == 1:
            raise OSError("disk hiccup")
        return real(owner)

    monkeypatch.setattr(store, "claim", flaky)
    batch_id = submit(runner)
    runner.start()
    wait_status(store, batch_id, "done")
    assert runner.is_alive()


def test_one_live_job_at_a_time_across_workers(store):
    store.add("a", [], {})
    store.add("b", [], {})
    first = store.claim("worker-1")
    assert first["batch_id"] == "a"
    assert store.claim("worker-2") is None
    store.finish(first, [])
    assert store.claim("worker-2")["batch_id"] == "b"


def test_worker_that_lost_its_lease_cannot_write(tmp_path):
    store = JobStore(tmp_path / "jobs.db", stale_after=0.05)
    store.add("a", [], {})
    old = store.claim("worker-1")
    time.sleep(0.1)
    new = store.claim("worker-2")
    assert new["attempts"] == 2
    assert not store.heartbeat(old)
    assert not store.finish(old, ["stale.json"])
    assert store.finish(new, ["good.json"])
    assert store.get("a")["reports"] == ["good.json"]


def test_job_that_keeps_killing_the_server_is_given_up(tmp_path):
    store = JobStore(tmp_path / "jobs.db", stale_after=0.05, max_attempts=2)
    store.add("a", [], {})
    for _ in range(2):
        assert store.claim("w")
        time.sleep(0.1)
    assert store.claim("w") is None
    job = store.get("a")
    assert job["status"] == "failed" and "worker lost" in job["error"]

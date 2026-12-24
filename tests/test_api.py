import io
import sys
import time
from pathlib import Path

import docx
import pytest
import yaml
from fastapi.testclient import TestClient

import app as app_module
from config import settings
from services import job_runner

ROOT = Path(__file__).resolve().parents[1]
FAKE = [sys.executable, str(ROOT / "tests" / "fake_cli.py")]


def _docx_bytes(text):
    d = docx.Document()
    d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "AI_AUTH_TOKEN", None)
    monkeypatch.setattr(job_runner, "CLI", FAKE)
    with TestClient(app_module.app) as c:
        yield c


def _post(client, name="report.docx", text="Dark stores in Indore.", **data):
    return client.post("/v1/batches", files=[("files", (name, _docx_bytes(text)))], data=data)


def _wait(client, batch_id, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        job = client.get(f"/v1/batches/{batch_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.1)
    raise AssertionError(f"batch still {job['status']}")


def test_batch_lifecycle(client):
    r = _post(client, "../../evil name.docx", offline="true")
    assert r.status_code == 202
    body = r.json()
    assert body["files"] == ["evil_name.docx"]
    assert client.app.state.job_store.get(body["batch_id"])["options"]["offline"] is True

    assert _wait(client, body["batch_id"], 15)["status"] == "done"
    assert client.get(f"/v1/batches/{body['batch_id']}/summary").json() == {"attempt": "attempt_1"}
    assert client.get("/v1/batches/doesnotexist").status_code == 404


def test_reports_are_hidden_until_the_batch_is_done(client):
    runner = client.app.state.job_runner
    runner.stop()
    batch_id = _post(client).json()["batch_id"]
    partial = runner.data_dir / batch_id / "attempt_1" / "reports"
    partial.mkdir(parents=True)
    (partial / "summary.json").write_text("{}")
    assert client.get(f"/v1/batches/{batch_id}/summary").status_code == 404


def test_health_reports_a_dead_runner(client):
    assert client.get("/health").status_code == 200
    client.app.state.job_runner.stop()
    assert client.get("/health").status_code == 503


def test_token_uses_the_bearer_scheme(client, monkeypatch):
    monkeypatch.setattr(settings, "AI_AUTH_TOKEN", "s3cret")
    url = "/v1/batches/doesnotexist"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get(url, headers={"Authorization": "s3cret"}).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer s3cret"}).status_code == 404


def test_compose_mounts_match_the_paths_the_app_uses():
    service = yaml.safe_load((ROOT / "docker-compose.yaml").read_text())["services"]["app"]
    mounted = {v.split(":")[1] for v in service["volumes"]}
    models = type(settings).model_fields["MODEL_CACHE_DIR"].default.relative_to(ROOT)
    data = type(settings).model_fields["DATA_DIR"].default.relative_to(ROOT)
    assert f"/app/{models.as_posix()}" in mounted
    assert f"/app/{data.parent.as_posix()}" in mounted
    assert service["environment"]["SERVER_HOST"] == "0.0.0.0"


@pytest.mark.slow
def test_real_batch_through_the_api(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "AI_AUTH_TOKEN", None)
    with TestClient(app_module.app) as client:
        batch_id = _post(client, offline="true", no_ai="true").json()["batch_id"]
        job = _wait(client, batch_id, 240)
        assert job["status"] == "done", job["error"]
        url = f"/v1/batches/{batch_id}/reports/report.docx"
        assert client.get(url).json()["document_id"] == "report.docx"

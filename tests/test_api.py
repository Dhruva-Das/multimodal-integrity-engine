import io

import docx
from fastapi.testclient import TestClient

import app as app_module
from config import settings


def _docx_bytes(text):
    d = docx.Document()
    d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_batch_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    submitted = []
    with TestClient(app_module.app) as client:
        runner = client.app.state.job_runner
        monkeypatch.setattr(
            runner, "_queue", type("Q", (), {"put": lambda self, x: submitted.append(x)})()
        )
        files = [
            (
                "files",
                (
                    "../../evil name.docx",
                    _docx_bytes("Dark stores in Indore."),
                    "application/octet-stream",
                ),
            )
        ]
        r = client.post("/v1/batches", files=files, data={"offline": "true"})
        assert r.status_code == 202
        body = r.json()
        assert body["files"] == ["evil_name.docx"]
        assert submitted and "--offline" in submitted[0][1]

        status = client.get(f"/v1/batches/{body['batch_id']}").json()
        assert status["status"] == "queued"
        assert client.get("/v1/batches/doesnotexist").status_code == 404
        assert client.get(f"/v1/batches/{body['batch_id']}/summary").status_code == 404

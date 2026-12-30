import io

from docx import Document
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.config import Settings
from tests.test_extraction import INV, PO, TEXT, Fake

UP, REV = {"X-API-Key": "u"}, {"X-API-Key": "r"}


def files(text=TEXT):
    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph(text)
    doc.save(buf)
    return {k: (f"{k}.docx", buf.getvalue()) for k in ("invoice", "po")}


def client(tmp_path, inv=INV):
    settings = Settings(_env_file=None, api_keys="u:uploader,r:reviewer",
                        database_url=f"sqlite:///{tmp_path}/t.db")
    return TestClient(create_app(settings, Fake(inv, PO)))


def test_approval_flow(tmp_path):
    c, f = client(tmp_path), files()
    run = c.post("/runs", files=f, headers=UP).json()
    assert run["status"] == "matched"
    assert c.post("/runs", files=f, headers=UP).json()["id"] == run["id"]
    url, body = f"/runs/{run['id']}/decision", {"action": "approved"}
    assert c.post(url, json=body, headers=UP).status_code == 403
    done = c.post(url, json=body, headers=REV).json()
    assert done["approval"]["reviewer"] == "reviewer"
    assert [e["event"] for e in done["audit"]] == ["run_created", "approved"]
    assert c.post(url, json=body, headers=REV).status_code == 409


def test_exception_needs_comment_and_auth(tmp_path):
    c = client(tmp_path, {**INV, "currency": "USD"})
    assert c.post("/runs", files=files()).status_code == 401
    run = c.post("/runs", files=files(), headers=UP).json()
    url = f"/runs/{run['id']}/decision"
    assert c.post(url, json={"action": "approved"}, headers=REV).status_code == 422

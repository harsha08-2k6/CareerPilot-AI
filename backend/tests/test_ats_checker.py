import io
import os
import sys
import tempfile
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ["DATABASE_URL"] = f"sqlite:///{BACKEND_DIR / 'test_ats_careerpilot.db'}"
os.environ["DEMO_MODE"] = "true"
os.environ["UPLOAD_DIR"] = str(BACKEND_DIR / "test_storage_ats" / "uploads")
os.environ["GENERATED_DIR"] = str(BACKEND_DIR / "test_storage_ats" / "generated")

from app.core.database import Base, engine
from app.main import app


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    db_file = BACKEND_DIR / "test_ats_careerpilot.db"
    if db_file.exists():
        db_file.unlink()


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    if text:
        page.insert_text((50, 50), text)
    return doc.tobytes()


def _make_docx(text: str) -> bytes:
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


SAMPLE_RESUME_TEXT = (
    "Aarav Sharma\naarav@example.com | +91-9876543210 | Bengaluru, India\n"
    "Education\nB.Tech Computer Science and Engineering (Cybersecurity), 2027\n"
    "Technical Skills\nPython, FastAPI, PostgreSQL, Linux, Docker\n"
    "Projects\nPacket Analyzer Tool\n"
    "- Built a network packet analyzer in Python and Linux reducing triage time by 35%.\n"
)

SAMPLE_JD = (
    "We are hiring a Cybersecurity Intern in Bengaluru. "
    "Required skills: Python, Linux, Network Security, SIEM, Docker, OWASP. "
    "Preferred: FastAPI, Kubernetes, AWS. Currently pursuing B.Tech CSE."
)


def _register_and_login(client: TestClient, email: str) -> dict:
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "ATS Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": email,
        "password": "Password123!",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_ats_auth_required(client: TestClient):
    res = client.get("/api/ats/history")
    assert res.status_code == 401


def test_ats_pdf_and_docx_analysis_and_keywords(client: TestClient):
    headers = _register_and_login(client, "ats.user1@example.com")

    # 1. PDF analysis
    pdf_bytes = _make_pdf(SAMPLE_RESUME_TEXT)
    res_pdf = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"job_description": SAMPLE_JD, "job_title": "Cybersecurity Intern", "company": "Zscaler"},
    )
    assert res_pdf.status_code == 200, res_pdf.text
    data = res_pdf.json()
    assert 0 <= data["ats_score"] <= 100
    assert data["status_label"] in {"Strong", "Good", "Needs Improvement"}
    assert "skills_match" in data["category_scores"]
    assert any(k.lower() == "python" for k in data["matched_keywords"])
    assert any(k.lower() in {"siem", "owasp", "network security"} for k in data["missing_important_keywords"])
    assert len(data["recommendations"]) >= 1

    # 2. DOCX analysis
    docx_bytes = _make_docx(SAMPLE_RESUME_TEXT)
    res_docx = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("resume.docx", io.BytesIO(docx_bytes), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"job_description": SAMPLE_JD, "job_title": "Cybersecurity Intern", "company": "Zscaler"},
    )
    assert res_docx.status_code == 200, res_docx.text
    assert res_docx.json()["ats_score"] > 0

    # 3. Improve + download PDF & DOCX
    imp = client.post(
        "/api/ats/improve",
        headers=headers,
        json={
            "resume_content": data["parsed_resume"],
            "job_description": SAMPLE_JD,
            "selected_instructions": ["Prioritize verified matching skills"],
            "job_title": "Cybersecurity Intern",
            "company": "Zscaler",
        },
    )
    assert imp.status_code == 200, imp.text
    imp_data = imp.json()
    assert "improved_content" in imp_data
    assert imp_data["original_content"]["email"] == imp_data["improved_content"]["email"]

    dl_pdf = client.post(
        "/api/ats/download",
        headers=headers,
        json={"content": imp_data["improved_content"], "format": "pdf", "filename_stem": "ats_test"},
    )
    assert dl_pdf.status_code == 200
    assert dl_pdf.content.startswith(b"%PDF")

    dl_docx = client.post(
        "/api/ats/download",
        headers=headers,
        json={"content": imp_data["improved_content"], "format": "docx", "filename_stem": "ats_test"},
    )
    assert dl_docx.status_code == 200
    assert dl_docx.content.startswith(b"PK")


def test_ats_validation_errors_and_scanned_pdf(client: TestClient):
    headers = _register_and_login(client, "ats.errors@example.com")

    # Invalid extension
    bad_ext = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("notes.txt", io.BytesIO(b"hello world"), "text/plain")},
        data={"job_description": SAMPLE_JD},
    )
    assert bad_ext.status_code == 400

    # Spoofed PDF magic bytes
    bad_sig = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("fake.pdf", io.BytesIO(b"NOT_A_PDF_HEADER"), "application/pdf")},
        data={"job_description": SAMPLE_JD},
    )
    assert bad_sig.status_code == 400

    # Scanned / empty PDF
    blank_pdf = _make_pdf("")
    scanned = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("scanned.pdf", io.BytesIO(blank_pdf), "application/pdf")},
        data={"job_description": SAMPLE_JD},
    )
    assert scanned.status_code == 400
    assert "scanned" in scanned.json()["detail"].lower()

    # Missing job description
    pdf_bytes = _make_pdf(SAMPLE_RESUME_TEXT)
    no_jd = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"job_description": "short"},
    )
    assert no_jd.status_code == 400


def test_ats_ai_failure_fallback_and_temp_file_cleanup(client: TestClient, monkeypatch):
    from app.ai.provider import AIProviderService

    async def _ai_fail(*args, **kwargs):
        raise RuntimeError("Simulated Gemini outage")

    monkeypatch.setattr(AIProviderService, "generate_json", _ai_fail)

    before_tmp = set(os.listdir(tempfile.gettempdir()))
    headers = _register_and_login(client, "ats.fallback@example.com")
    pdf_bytes = _make_pdf(SAMPLE_RESUME_TEXT)
    res = client.post(
        "/api/ats/analyze",
        headers=headers,
        files={"file": ("resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"job_description": SAMPLE_JD, "job_title": "Security Analyst"},
    )
    assert res.status_code == 200, res.text
    assert len(res.json()["recommendations"]) >= 1
    after_tmp = set(os.listdir(tempfile.gettempdir()))
    new_pdfs = [f for f in (after_tmp - before_tmp) if f.endswith(".pdf")]
    assert new_pdfs == []


def test_ats_history_isolation_and_delete(client: TestClient):
    h1 = _register_and_login(client, "ats.hist1@example.com")
    h2 = _register_and_login(client, "ats.hist2@example.com")

    pdf_bytes = _make_pdf(SAMPLE_RESUME_TEXT)
    r1 = client.post(
        "/api/ats/analyze",
        headers=h1,
        files={"file": ("resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"job_description": SAMPLE_JD, "job_title": "SOC Intern"},
    )
    assert r1.status_code == 200
    aid = r1.json()["analysis_id"]

    # User 2 cannot see or delete User 1's history
    h2_list = client.get("/api/ats/history", headers=h2).json()
    assert all(item["id"] != aid for item in h2_list)
    del_forbidden = client.delete(f"/api/ats/history/{aid}", headers=h2)
    assert del_forbidden.status_code == 404

    # User 1 can see and delete their history
    h1_list = client.get("/api/ats/history", headers=h1).json()
    assert any(item["id"] == aid for item in h1_list)
    del_ok = client.delete(f"/api/ats/history/{aid}", headers=h1)
    assert del_ok.status_code == 204

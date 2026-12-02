import io
import os
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

# Ensure backend root is on sys.path and use isolated test DB
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ["DATABASE_URL"] = f"sqlite:///{BACKEND_DIR / 'test_careerpilot.db'}"
os.environ["UPLOAD_DIR"] = str(BACKEND_DIR / "test_storage" / "uploads")
os.environ["GENERATED_DIR"] = str(BACKEND_DIR / "test_storage" / "generated")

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
    db_file = BACKEND_DIR / "test_careerpilot.db"
    if db_file.exists():
        db_file.unlink()


def _make_sample_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), text)
    return doc.tobytes()


def test_auth_flow_and_isolation(client: TestClient):
    # Register User A
    r = client.post("/api/auth/register", json={
        "email": "studenta@example.com",
        "password": "StrongPassword123!",
        "full_name": "Student A",
    })
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "studenta@example.com"

    # Login User A
    r = client.post("/api/auth/login", json={
        "email": "studenta@example.com",
        "password": "StrongPassword123!",
    })
    assert r.status_code == 200
    tokens_a = r.json()
    headers_a = {"Authorization": f"Bearer {tokens_a['access_token']}"}

    # Me
    r = client.get("/api/auth/me", headers=headers_a)
    assert r.status_code == 200
    assert r.json()["full_name"] == "Student A"

    # Upload PDF Resume as User A
    pdf_bytes = _make_sample_pdf_bytes(
        "Student A\nstudenta@example.com\n+91 9876543210\n"
        "B.Tech Computer Science and Engineering 2027 CGPA: 8.9\n"
        "Skills: Python, SQL, FastAPI, PostgreSQL, Docker, PySpark\n"
        "https://github.com/studenta https://linkedin.com/in/studenta\n"
        "Projects\nData Pipeline Project\n- Built ETL pipeline with Python and PostgreSQL"
    )
    r = client.post(
        "/api/resumes/upload",
        headers=headers_a,
        files={"file": ("resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"title": "Data Engineering Resume", "category": "data_engineering", "is_primary": "true", "sync_to_profile": "true"},
    )
    assert r.status_code == 201, r.text
    resume_a = r.json()
    assert "Python" in resume_a["parsed_data"]["skills"]["programming_languages"]

    # Check profile synced
    r = client.get("/api/profile", headers=headers_a)
    assert r.status_code == 200
    prof = r.json()
    assert prof["email"] == "studenta@example.com"
    assert len(prof["skills"]) >= 3

    # Register User B and verify isolation
    client.post("/api/auth/register", json={
        "email": "studentb@example.com",
        "password": "StrongPassword123!",
        "full_name": "Student B",
    })
    r_b = client.post("/api/auth/login", json={
        "email": "studentb@example.com",
        "password": "StrongPassword123!",
    })
    headers_b = {"Authorization": f"Bearer {r_b.json()['access_token']}"}

    # User B should see 0 resumes
    r = client.get("/api/resumes", headers=headers_b)
    assert r.status_code == 200
    assert r.json() == []

    # User B cannot delete User A's resume
    r = client.delete(f"/api/resumes/{resume_a['id']}", headers=headers_b)
    assert r.status_code == 404

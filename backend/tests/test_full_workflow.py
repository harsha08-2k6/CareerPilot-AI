import io
import os
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ["DATABASE_URL"] = f"sqlite:///{BACKEND_DIR / 'test_full_careerpilot.db'}"
os.environ["DEMO_MODE"] = "true"
os.environ["UPLOAD_DIR"] = str(BACKEND_DIR / "test_storage_full" / "uploads")
os.environ["GENERATED_DIR"] = str(BACKEND_DIR / "test_storage_full" / "generated")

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
    db_file = BACKEND_DIR / "test_full_careerpilot.db"
    if db_file.exists():
        db_file.unlink()


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), text)
    return doc.tobytes()


def test_end_to_end_career_workflow(client: TestClient):
    # 1. Register & login
    client.post("/api/auth/register", json={
        "email": "dataeng@example.com",
        "password": "Password123!",
        "full_name": "Aarav Sharma",
    })
    login = client.post("/api/auth/login", json={
        "email": "dataeng@example.com",
        "password": "Password123!",
    })
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 2. Upload resume
    pdf = _make_pdf(
        "Aarav Sharma\ndataeng@example.com\n"
        "B.Tech Computer Science and Engineering 2027 CGPA: 8.8\n"
        "Skills: Python, SQL, PostgreSQL, PySpark, FastAPI, Docker, AWS\n"
        "Projects\nStreaming ETL Engine\n- Built batch and streaming ETL pipelines using Python and PostgreSQL"
    )
    up = client.post(
        "/api/resumes/upload",
        headers=headers,
        files={"file": ("resume.pdf", io.BytesIO(pdf), "application/pdf")},
        data={"title": "Data Engineering Resume", "category": "data_engineering", "is_primary": "true"},
    )
    assert up.status_code == 201
    resume_id = up.json()["id"]

    # Update graduation year explicitly to 2027
    prof_up = client.put("/api/profile", headers=headers, json={"graduation_year": 2027, "current_degree": "B.Tech CSE"})
    assert prof_up.status_code == 200
    assert prof_up.json()["graduation_year"] == 2027

    # 3. Job Discovery (demo_board only for deterministic fast test)
    disc = client.post("/api/jobs/search", headers=headers, json={"sources": ["demo_board"], "include_demo": True})
    assert disc.status_code == 200
    assert disc.json()["discovered"] >= 4

    # 4. Check matching & Not eligible enforcement
    jobs_res = client.get("/api/jobs", headers=headers)
    assert jobs_res.status_code == 200
    all_jobs = jobs_res.json()
    ineligible_jobs = [j for j in all_jobs if j["match"] and j["match"]["eligibility_status"] == "Not eligible"]
    eligible_jobs = [j for j in all_jobs if j["match"] and j["match"]["eligibility_status"] in {"Eligible", "Possibly eligible"}]
    assert len(ineligible_jobs) >= 1  # 2025 batch job must be Not eligible for 2027 student
    assert len(eligible_jobs) >= 3
    assert all(j["is_india_verified"] is True for j in all_jobs)

    target_job = eligible_jobs[0]

    # 5. Resume Tailoring & PDF/DOCX downloads
    tailor_res = client.post("/api/resumes/tailor", headers=headers, json={"resume_id": resume_id, "job_id": target_job["id"]})
    assert tailor_res.status_code == 201, tailor_res.text
    version_id = tailor_res.json()["id"]

    dl_pdf = client.get(f"/api/resumes/{version_id}/download?format=pdf", headers=headers)
    assert dl_pdf.status_code == 200
    assert dl_pdf.content.startswith(b"%PDF")

    dl_docx = client.get(f"/api/resumes/{version_id}/download?format=docx", headers=headers)
    assert dl_docx.status_code == 200
    assert dl_docx.content.startswith(b"PK")

    # 6. Application creation, preparation, sensitive question check, and submission
    app_create = client.post("/api/applications", headers=headers, json={"job_id": target_job["id"], "resume_version_id": version_id})
    assert app_create.status_code == 201
    app_id = app_create.json()["id"]

    prep = client.post(f"/api/applications/{app_id}/prepare", headers=headers)
    assert prep.status_code == 200
    assert prep.json()["status"] in {"Resume Ready", "Ready to Apply"}
    assert "application_form_data" in prep.json()
    assert any(a["is_sensitive"] and a["needs_user_input"] for a in prep.json()["answers"])

    # Update form data and verify it persists back to reusable profile
    fd_res = client.put(
        f"/api/applications/{app_id}/form-data",
        headers=headers,
        json={"form_data": {"current_city": "Hyderabad", "phone": "+91 9876543210", "college": "KL University", "work_authorization_india": "Indian Citizen"}, "save_to_profile": True},
    )
    assert fd_res.status_code == 200
    assert fd_res.json()["status"] == "Ready to Apply"
    assert client.get("/api/profile", headers=headers).json()["current_city"] == "Hyderabad"

    # Manual submit confirmation
    sub = client.post(f"/api/applications/{app_id}/submit", headers=headers, json={"confirm_manual_submission": True})
    assert sub.status_code == 200
    assert sub.json()["status"] == "Applied"
    assert sub.json()["submission_confirmed"] is True
    assert len(sub.json()["submission_logs"]) >= 1

    # 7. Auto-apply safety checks
    cfg = client.get("/api/automation/settings", headers=headers).json()
    assert cfg["auto_apply_enabled"] is False  # Default OFF

    # Enabling without confirmation must fail
    bad_enable = client.put("/api/automation/settings", headers=headers, json={"auto_apply_enabled": True})
    assert bad_enable.status_code == 400

    # Global pause & stop
    assert client.post("/api/automation/pause", headers=headers).status_code == 200
    assert client.post("/api/automation/stop", headers=headers).status_code == 200

    # 8. Email classification & draft
    cls_res = client.post("/api/email/classify", headers=headers, json={
        "subject": f"Interview Invitation - {target_job['company']}",
        "sender": "recruiting@example.com",
        "body": "We would like to schedule a technical round interview with you.",
        "application_id": app_id,
    })
    assert cls_res.status_code == 200
    assert cls_res.json()["classification"]["category"] == "interview"
    assert cls_res.json()["auto_updated"] is True

    draft_res = client.post("/api/email/draft", headers=headers, json={
        "draft_type": "interview_confirm",
        "company": target_job["company"],
        "job_title": target_job["title"],
    })
    assert draft_res.status_code == 200
    assert "Interview Confirmation" in draft_res.json()["draft"]["subject"]

    # 9. Interview preparation workspace
    int_res = client.post("/api/interviews/generate", headers=headers, json={"application_id": app_id})
    assert int_res.status_code == 200
    assert len(int_res.json()["prep_workspace"]["technical_questions"]) > 0

    # 10. Analytics
    dash = client.get("/api/analytics/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["cards"]["interviews_scheduled"] >= 1


def test_concurrent_job_search_no_lock(client: TestClient):
    from concurrent.futures import ThreadPoolExecutor

    client.post("/api/auth/register", json={
        "email": "concurrent@example.com",
        "password": "Password123!",
        "full_name": "Concurrent Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": "concurrent@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    def run_search():
        return client.post(
            "/api/jobs/search",
            headers=headers,
            json={"sources": ["demo_board"], "include_demo": True},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(run_search) for _ in range(4)]
        responses = [f.result() for f in futures]

    for resp in responses:
        assert resp.status_code == 200, resp.text


def test_india_location_validator():
    from app.integrations.job_sources.india_filter import validate_india_location

    assert validate_india_location("Hyderabad, Telangana, India").is_india_verified is True
    assert validate_india_location("Bengaluru").is_india_verified is True
    assert validate_india_location("Remote, India").is_india_verified is True
    assert validate_india_location("Visakhapatnam").city == "Visakhapatnam"

    # Non-India and ambiguous remote must be excluded
    assert validate_india_location("San Francisco, USA").is_india_verified is False
    assert validate_india_location("London, UK").is_india_verified is False
    assert validate_india_location("Remote").is_india_verified is False
    assert validate_india_location("").is_india_verified is False
    assert validate_india_location("Bengaluru", description="Requires relocation to USA").is_india_verified is False


def test_source_registry_and_search_summary(client: TestClient):
    client.post("/api/auth/register", json={
        "email": "registry@example.com",
        "password": "Password123!",
        "full_name": "Registry Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": "registry@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Verify all 50+ registered sources are returned with direct search URLs
    res = client.get("/api/jobs/sources?q=Data+Engineering", headers=headers)
    assert res.status_code == 200
    sources = res.json()
    assert len(sources) >= 50
    names = {s["name"] for s in sources}
    assert {"linkedin_jobs", "naukri", "internshala", "aicte_internship", "greenhouse_india", "google_careers_india"}.issubset(names)

    # Toggle a source off and back on
    tog = client.put("/api/jobs/sources/arbeitnow", headers=headers, json={"is_active": False})
    assert tog.status_code == 200
    assert tog.json()["is_active"] is False
    client.put("/api/jobs/sources/arbeitnow", headers=headers, json={"is_active": True})

    # Run search on demo_board and verify SearchHistory & summary_text
    s_res = client.post("/api/jobs/search", headers=headers, json={"sources": ["demo_board"], "include_demo": True})
    assert s_res.status_code == 200
    data = s_res.json()
    assert "summary_text" in data
    assert data["india_verified_count"] >= 4
    assert len(data["direct_search_links"]) >= 40

    hist = client.get("/api/jobs/search-history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) >= 1


def test_complete_career_profile_and_master_resume(client: TestClient):
    client.post("/api/auth/register", json={
        "email": "cyberprofile@example.com",
        "password": "Password123!",
        "full_name": "Cyber Candidate",
    })
    login = client.post("/api/auth/login", json={
        "email": "cyberprofile@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Save full 10-section profile
    prof_payload = {
        "full_name": "Cyber Candidate",
        "phone": "+91 9876543210",
        "current_city": "Hyderabad",
        "state": "Telangana",
        "country": "India",
        "career_objective": "Seeking Cybersecurity and Software Engineering internships in India.",
        "preferred_roles": ["Cybersecurity Intern", "SOC Analyst"],
        "preferred_locations": ["Hyderabad", "Bengaluru"],
        "current_degree": "BTech Computer Science and Engineering",
        "specialization": "Cybersecurity",
        "college": "KL University",
        "graduation_year": 2027,
        "education_items": [
            {
                "institution": "KL University",
                "degree": "BTech CSE",
                "specialization": "Cybersecurity",
                "status": "Pursuing",
                "start_year": 2023,
                "graduation_year": 2027,
                "gpa_or_percentage": "9.1",
            }
        ],
        "skills": [
            {"name": "Python", "category": "Programming Languages", "proficiency": "Advanced"},
            {"name": "Network Security", "category": "Cybersecurity", "proficiency": "Intermediate"},
            {"name": "Linux", "category": "Operating Systems", "proficiency": "Intermediate"},
        ],
        "projects": [
            {
                "title": "Packet Sniffer & Intrusion Detector",
                "description": "Built a Python packet analyzer.",
                "tech_stack": ["Python", "Linux"],
                "is_featured": True,
            }
        ],
        "coding_profiles": [
            {"platform": "TryHackMe", "username": "cybersec_dev", "profile_url": "https://tryhackme.com/p/cybersec_dev", "labs_completed": 25, "data_source": "user_provided"}
        ],
        "certifications": [
            {"name": "Google Cybersecurity Certificate", "issuer": "Coursera"}
        ],
        "achievement_items": [
            {"category": "CTF Competition", "title": "Top 10 University CTF", "organization": "KLU"}
        ],
    }
    put_res = client.put("/api/profile", headers=headers, json=prof_payload)
    assert put_res.status_code == 200, put_res.text
    assert len(put_res.json()["coding_profiles"]) == 1
    assert len(put_res.json()["achievement_items"]) == 1

    # Check weighted completion score == 100%
    comp = client.get("/api/profile/completion", headers=headers)
    assert comp.status_code == 200
    assert comp.json()["completion_percentage"] == 100

    # Build & download Master Resume
    mr = client.post("/api/profile/master-resume", headers=headers, json={"hidden_sections": []})
    assert mr.status_code == 200
    assert "TryHackMe" in " ".join(mr.json()["coding_profiles"])

    pdf = client.get("/api/profile/master-resume/download?format=pdf", headers=headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")

    docx = client.get("/api/profile/master-resume/download?format=docx", headers=headers)
    assert docx.status_code == 200
    assert docx.content.startswith(b"PK")


def test_resume_filter_toggle_and_pagination(client: TestClient):
    client.post("/api/auth/register", json={
        "email": "toggle@example.com",
        "password": "Password123!",
        "full_name": "Toggle Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": "toggle@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Set graduation year 2027 so 2025-only job is Not eligible
    client.put("/api/profile", headers=headers, json={
        "graduation_year": 2027,
        "current_degree": "BTech CSE",
        "skills": [{"name": "Python", "category": "Programming Languages"}],
    })

    # Stage 1: Discover jobs
    s_res = client.post("/api/jobs/search", headers=headers, json={"sources": ["demo_board"], "include_demo": True})
    assert s_res.status_code == 200
    assert "source_statuses" in s_res.json()

    # Toggle OFF: shows ALL verified India jobs (including Not eligible / low match)
    off_res = client.get("/api/jobs/browse?india_only=true&resume_filter=false&limit=2&offset=0", headers=headers)
    assert off_res.status_code == 200
    off_data = off_res.json()
    assert off_data["total"] >= 4
    assert len(off_data["items"]) == 2
    assert off_data["has_more"] is True

    # Toggle ON with min_score=60: excludes Not eligible jobs
    on_res = client.get("/api/jobs/browse?india_only=true&resume_filter=true&min_score=60", headers=headers)
    assert on_res.status_code == 200
    on_items = on_res.json()["items"]
    assert all(j["match"]["eligibility_status"] != "Not eligible" and j["match"]["overall_score"] >= 60 for j in on_items)

    # Persist toggle preference
    put_set = client.put("/api/automation/settings", headers=headers, json={"resume_filter_enabled": True, "resume_filter_min_score": 70.0})
    assert put_set.status_code == 200
    assert put_set.json()["resume_filter_enabled"] is True
    assert put_set.json()["resume_filter_min_score"] == 70.0


def test_upsert_source_link_handles_in_session_duplicates(client: TestClient):
    from types import SimpleNamespace
    from app.api.jobs import _upsert_source_link
    from app.core.database import SessionLocal
    from app.models.job import Job, JobSourceLink

    db = SessionLocal()
    try:
        job = Job(
            external_id="zscaler-5123489007",
            dedup_hash="zscaler-sec-eng-bengaluru",
            source_name="greenhouse_india",
            company="Zscaler",
            title="Security Software Engineer",
            location="Bengaluru, India",
            city="Bengaluru",
            country="India",
            is_india_verified=True,
            description="Security engineering role in Bengaluru.",
            application_url="https://boards.greenhouse.io/zscaler/jobs/5123489007",
        )
        db.add(job)
        db.flush()

        item_one = SimpleNamespace(
            source_name="greenhouse_india",
            application_url="https://boards.greenhouse.io/zscaler/jobs/5123489007",
            external_id="zscaler-5123489007",
        )
        item_two = SimpleNamespace(
            source_name="greenhouse_india",
            application_url="https://boards.greenhouse.io/zscaler/jobs/5210010007",
            external_id="zscaler-5210010007",
        )

        _upsert_source_link(db, job, item_one, is_official=True)
        _upsert_source_link(db, job, item_two, is_official=True)
        db.commit()

        links = (
            db.query(JobSourceLink)
            .filter(JobSourceLink.job_id == job.id, JobSourceLink.source_name == "greenhouse_india")
            .all()
        )
        assert len(links) == 1
        assert links[0].source_url == "https://boards.greenhouse.io/zscaler/jobs/5210010007"
    finally:
        db.close()


def test_google_careers_internship_discovery_and_diagnostics(client: TestClient, monkeypatch):
    import json
    import httpx
    from app.integrations.job_sources.india_filter import validate_india_location

    # Also verify India remote detection in description
    remote_india = validate_india_location(
        "Remote",
        title="Cybersecurity Intern",
        description="This position is remote in India for B.Tech CSE students.",
    )
    assert remote_india.is_india_verified is True
    assert remote_india.normalized_location == "Remote, India"

    client.post("/api/auth/register", json={
        "email": "google.intern@example.com",
        "password": "Password123!",
        "full_name": "Google Intern Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": "google.intern@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    ds1_payload = [
        [
            [
                "109976286780105414",
                "Software Engineering Intern, Summer 2027",
                "https://www.google.com/about/careers/applications/signin?jobId=test",
                [None, "<ul><li>Build scalable security and distributed systems.</li></ul>"],
                [None, "<h3>Minimum qualifications:</h3><ul><li>Currently pursuing BTech in Computer Science.</li></ul>"],
                "projects/gweb-careers-proto",
                None,
                "Google",
                "en-US",
                [["Bengaluru, Karnataka, India", [], "Bengaluru", "560038", "KA", "IN"]],
                [None, "<p>Join Google Engineering in Bengaluru for a summer internship.</p>"],
                [2],
                [1796123314, 0],
            ],
            [
                "999999999999999999",
                "Security Intern, Mountain View",
                "https://www.google.com/about/careers/applications/signin?jobId=us",
                [None, "<ul><li>US security role.</li></ul>"],
                [None, "<h3>Minimum qualifications:</h3><ul><li>Must reside in US.</li></ul>"],
                "projects/gweb-careers-proto",
                None,
                "Google",
                "en-US",
                [["Mountain View, CA, USA", [], "Mountain View", "94043", "CA", "US"]],
                [None, "<p>US-only internship.</p>"],
                [2],
                [1796123314, 0],
            ],
        ],
        None,
        2,
        20,
    ]
    fixture_html = (
        "<html><script>AF_initDataCallback({key: 'ds:1', hash: '1', data:"
        + json.dumps(ds1_payload)
        + ", sideChannel: {}});</script></html>"
    )

    class _FakeResp:
        status_code = 200
        text = fixture_html

    async def _fake_get(self, url, *args, **kwargs):
        return _FakeResp()

    monkeypatch.setattr(httpx.AsyncClient, "get", _fake_get)

    search_res = client.post(
        "/api/jobs/search",
        headers=headers,
        json={
            "query": "",
            "sources": ["google_careers_india"],
            "include_demo": False,
            "india_only": True,
            "force_refresh": True,
            "limit_per_source": 50,
        },
    )
    assert search_res.status_code == 200, search_res.text
    s_data = search_res.json()
    assert s_data["discovered"] >= 1
    assert "diagnostics" in s_data
    assert len(s_data["queries_used"]) >= 5

    browse_res = client.get(
        "/api/jobs/browse?india_only=true&resume_filter=false&source=google_careers_india",
        headers=headers,
    )
    assert browse_res.status_code == 200
    items = browse_res.json()["items"]
    assert any(
        j["title"] == "Software Engineering Intern, Summer 2027"
        and j["company"] == "Google"
        and j["city"] == "Bengaluru"
        and "google.com/about/careers/applications/jobs/results/109976286780105414" in j["application_url"]
        for j in items
    )
    assert all("Mountain View" not in j["location"] for j in items)

    diag_res = client.get("/api/jobs/diagnostics", headers=headers)
    assert diag_res.status_code == 200
    diag = diag_res.json()
    assert diag["sources_checked"] == 1
    assert any(
        s["name"] == "google_careers_india"
        and s["status"] in {"Working", "Partial"}
        and s.get("pages_retrieved", 0) >= 1
        for s in diag["source_coverage"]
    )


def test_missing_credentials_and_source_failure_isolation(client: TestClient, monkeypatch):
    from app.integrations.job_sources.connectors import AmazonJobsIndiaSource

    async def _boom(self, query: str = "", limit: int = 250):
        raise RuntimeError("Simulated upstream timeout")

    monkeypatch.setattr(AmazonJobsIndiaSource, "fetch_jobs_with_meta", _boom)

    client.post("/api/auth/register", json={
        "email": "isolation@example.com",
        "password": "Password123!",
        "full_name": "Isolation Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": "isolation@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    res = client.post(
        "/api/jobs/search",
        headers=headers,
        json={
            "query": "",
            "sources": ["adzuna_india", "amazon_jobs_india", "demo_board"],
            "include_demo": True,
            "india_only": True,
            "force_refresh": True,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    statuses = {s["name"]: s for s in data["source_statuses"]}
    assert statuses["adzuna_india"]["status"] == "Credentials required"
    assert statuses["amazon_jobs_india"]["status"] == "Failed"
    assert statuses["demo_board"]["status"] in {"Working", "Partial"}
    assert statuses["demo_board"]["valid_jobs"] >= 4


def test_discover_browse_hides_duplicate_cards():
    from types import SimpleNamespace
    from app.api.jobs import _dedup_jobs_for_display

    jobs = [
        SimpleNamespace(
            company="Amazon",
            title="Software Development Engineer Intern",
            city="Bengaluru",
            application_url="https://www.amazon.jobs/en/jobs/101/sde-intern",
        ),
        SimpleNamespace(
            company="Amazon",
            title="Software Development Engineer Intern",
            city="Bengaluru",
            application_url="https://www.amazon.jobs/en/jobs/102/sde-intern",
        ),
        SimpleNamespace(
            company="Google",
            title="Software Engineering Intern",
            city="Hyderabad",
            application_url="https://www.google.com/about/careers/applications/jobs/results/201",
        ),
    ]
    deduped = _dedup_jobs_for_display(jobs)
    assert len(deduped) == 2
    assert [j.company for j in deduped] == ["Amazon", "Google"]


def test_same_company_different_job_ids_not_merged(client: TestClient):
    from app.api.jobs import _find_duplicate_job
    from app.core.database import SessionLocal
    from app.integrations.job_sources.base import NormalizedJob
    from app.models.job import Job

    db = SessionLocal()
    try:
        j1 = Job(
            external_id="google-111",
            dedup_hash=NormalizedJob(
                external_id="google-111",
                title="Software Engineering Intern",
                company="Google",
                description="Team A",
                application_url="https://www.google.com/about/careers/applications/jobs/results/111-swe-intern",
                source_name="google_careers_india",
                city="Bengaluru",
            ).dedup_hash,
            source_name="google_careers_india",
            company="Google",
            title="Software Engineering Intern",
            location="Bengaluru, India",
            city="Bengaluru",
            country="India",
            is_india_verified=True,
            description="Team A",
            application_url="https://www.google.com/about/careers/applications/jobs/results/111-swe-intern",
        )
        db.add(j1)
        db.commit()

        second_posting = NormalizedJob(
            external_id="google-222",
            title="Software Engineering Intern",
            company="Google",
            description="Team B",
            application_url="https://www.google.com/about/careers/applications/jobs/results/222-swe-intern",
            source_name="google_careers_india",
            city="Bengaluru",
        )
        assert _find_duplicate_job(db, second_posting) is None

        cross_source_posting = NormalizedJob(
            external_id="adzuna-999",
            title="Software Engineering Intern",
            company="Google",
            description="Team A",
            application_url="https://www.adzuna.in/land/ad/999",
            source_name="adzuna_india",
            city="Bengaluru",
        )
        assert _find_duplicate_job(db, cross_source_posting) is not None
    finally:
        db.close()


def test_multi_provider_attribution_and_credentials(client: TestClient, monkeypatch):
    import httpx
    from app.core.config import get_settings

    # Verify missing credentials report "Credentials required" for new aggregators
    client.post("/api/auth/register", json={
        "email": "multiprovider@example.com",
        "password": "Password123!",
        "full_name": "Multi Provider Tester",
    })
    login = client.post("/api/auth/login", json={
        "email": "multiprovider@example.com",
        "password": "Password123!",
    })
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    cred_res = client.post(
        "/api/jobs/search",
        headers=headers,
        json={
            "query": "",
            "sources": ["serpapi_google_jobs", "apify_india_jobs", "jooble_india_api"],
            "force_refresh": True,
        },
    )
    assert cred_res.status_code == 200
    st_map = {s["name"]: s for s in cred_res.json()["source_statuses"]}
    assert st_map["serpapi_google_jobs"]["status"] == "Credentials required"
    assert st_map["apify_india_jobs"]["status"] == "Credentials required"
    assert st_map["jooble_india_api"]["status"] == "Credentials required"

    # Mock SerpApi response with SERPAPI_API_KEY set to verify accurate attribution
    settings = get_settings()
    monkeypatch.setattr(settings, "SERPAPI_API_KEY", "test-serpapi-key")

    class _FakeSerpResp:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {
                "jobs_results": [
                    {
                        "job_id": "serp-job-101",
                        "title": "Cybersecurity Intern",
                        "company_name": "Razorpay",
                        "location": "Bengaluru, Karnataka, India",
                        "via": "via LinkedIn",
                        "description": "Security engineering internship in Bengaluru.",
                        "apply_options": [{"title": "Apply on LinkedIn", "link": "https://www.linkedin.com/jobs/view/999999"}],
                    }
                ]
            }

    async def _fake_serp_get(self, url, *args, **kwargs):
        return _FakeSerpResp()

    monkeypatch.setattr(httpx.AsyncClient, "get", _fake_serp_get)

    serp_res = client.post(
        "/api/jobs/search",
        headers=headers,
        json={
            "query": "Cybersecurity Intern",
            "sources": ["serpapi_google_jobs"],
            "force_refresh": True,
        },
    )
    assert serp_res.status_code == 200, serp_res.text
    browse = client.get("/api/jobs/browse?source=serpapi_google_jobs&resume_filter=false", headers=headers)
    assert browse.status_code == 200
    items = browse.json()["items"]
    assert any(
        j["title"] == "Cybersecurity Intern"
        and j["aggregator_provider"] == "serpapi_google_jobs"
        and j["original_board"] == "LinkedIn"
        and j["application_url"] == "https://www.linkedin.com/jobs/view/999999"
        for j in items
    )

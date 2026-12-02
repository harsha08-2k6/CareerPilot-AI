import uuid
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.ai.resume_parser import ResumeParserService
from app.ai.resume_tailoring import ResumeTailoringService
from app.api.deps import get_current_user, record_audit_log
from app.core.config import get_settings
from app.core.database import get_db
from app.models.job import Job
from app.models.resume import Resume, ResumeVersion
from app.models.user import (
    CandidateProfile,
    Certification,
    Education,
    Project,
    Skill,
    User,
)
from app.schemas.resume import (
    ResumeAnalyzeRequest,
    ResumeResponse,
    ResumeTailorRequest,
    ResumeVersionResponse,
    ResumeVersionUpdate,
)
from app.services.resume_generator import ResumeGeneratorService

router = APIRouter(prefix="/api/resumes", tags=["Resumes"])

ALLOWED_EXTENSIONS = {".pdf", ".docx"}


def _validate_file_magic(content: bytes, ext: str) -> bool:
    if ext == ".pdf":
        return content.startswith(b"%PDF")
    if ext == ".docx":
        return content.startswith(b"PK\x03\x04")
    return False


def _sync_parsed_to_profile(db: Session, user: User, parsed: Dict[str, Any]) -> None:
    profile = db.query(CandidateProfile).filter(CandidateProfile.user_id == user.id).first()
    if not profile:
        profile = CandidateProfile(user_id=user.id, full_name=user.full_name, email=user.email)
        db.add(profile)
        db.flush()

    for key in ["full_name", "email", "phone", "location", "headline", "summary", "linkedin_url", "github_url", "portfolio_url"]:
        val = parsed.get(key)
        if val and not getattr(profile, key):
            setattr(profile, key, val)

    if parsed.get("other_links") and not profile.other_links:
        profile.other_links = parsed["other_links"]
    if parsed.get("work_experience") and not profile.work_experience:
        profile.work_experience = parsed["work_experience"]
    if parsed.get("achievements") and not profile.achievements:
        profile.achievements = parsed["achievements"]

    # Education
    edu_list = parsed.get("education") or []
    if edu_list and not db.query(Education).filter(Education.profile_id == profile.id).count():
        for edu in edu_list:
            if not edu.get("institution") and not edu.get("degree"):
                continue
            db.add(Education(
                profile_id=profile.id,
                institution=edu.get("institution", "") or "Unknown Institution",
                degree=edu.get("degree", "") or "Degree",
                field_of_study=edu.get("field_of_study", "") or "",
                start_year=edu.get("start_year"),
                graduation_year=edu.get("graduation_year"),
                gpa_or_percentage=str(edu.get("gpa_or_percentage", "") or ""),
                is_current=bool(edu.get("is_current", False)),
            ))
            if edu.get("degree") and not profile.current_degree:
                profile.current_degree = edu["degree"]
            if edu.get("institution") and not profile.college:
                profile.college = edu["institution"]
            if edu.get("graduation_year") and not profile.graduation_year:
                profile.graduation_year = edu["graduation_year"]

    # Skills
    skills_dict = parsed.get("skills") or {}
    existing_skills = {
        s.name.lower() for s in db.query(Skill).filter(Skill.profile_id == profile.id).all()
    }
    category_map = {
        "programming_languages": "programming_language",
        "frameworks": "framework",
        "databases": "database",
        "cloud_platforms": "cloud",
        "technical_skills": "technical",
    }
    for src_key, cat in category_map.items():
        for skill_name in skills_dict.get(src_key, []):
            clean = str(skill_name).strip()
            if clean and clean.lower() not in existing_skills:
                existing_skills.add(clean.lower())
                db.add(Skill(profile_id=profile.id, name=clean, category=cat, is_verified=True))

    # Projects
    proj_list = parsed.get("projects") or []
    if proj_list and not db.query(Project).filter(Project.profile_id == profile.id).count():
        for proj in proj_list:
            if not proj.get("title"):
                continue
            db.add(Project(
                profile_id=profile.id,
                title=proj["title"][:255],
                description=proj.get("description", ""),
                bullets=proj.get("bullets", []) or [],
                tech_stack=proj.get("tech_stack", []) or [],
                project_url=proj.get("project_url", ""),
            ))

    # Certifications
    cert_list = parsed.get("certifications") or []
    if cert_list and not db.query(Certification).filter(Certification.profile_id == profile.id).count():
        for cert in cert_list:
            if not cert.get("name"):
                continue
            db.add(Certification(
                profile_id=profile.id,
                name=cert["name"][:255],
                issuer=cert.get("issuer", ""),
                issue_date=cert.get("issue_date", ""),
                credential_url=cert.get("credential_url", ""),
            ))


@router.get("", response_model=List[ResumeResponse])
def list_resumes(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Resume)
        .filter(Resume.user_id == current_user.id)
        .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
        .all()
    )


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    title: str = Form(default="Primary Resume"),
    category: str = Form(default="general"),
    is_primary: bool = Form(default=True),
    sync_to_profile: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    filename = Path(file.filename or "resume.pdf").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF and DOCX files are supported")

    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) == 0 or len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File must be non-empty and under {settings.MAX_UPLOAD_SIZE_MB}MB",
        )
    if not _validate_file_magic(content, ext):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file signature for PDF/DOCX")

    user_dir = Path(settings.UPLOAD_DIR) / current_user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4()}{ext}"
    stored_path = user_dir / stored_name
    stored_path.write_bytes(content)

    parser = ResumeParserService()
    try:
        raw_text = parser.extract_text(str(stored_path), ext.lstrip("."))
    except Exception as exc:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to extract resume text: {exc}")

    parsed_data = await parser.parse_resume_text(raw_text)

    if is_primary:
        db.query(Resume).filter(Resume.user_id == current_user.id).update({"is_primary": False})

    resume = Resume(
        user_id=current_user.id,
        title=title.strip() or filename,
        category=category.strip() or "general",
        original_filename=filename,
        file_path=str(stored_path),
        file_type=ext.lstrip("."),
        file_size_bytes=len(content),
        raw_text=raw_text,
        parsed_data=parsed_data,
        is_primary=is_primary,
    )
    db.add(resume)
    if sync_to_profile:
        _sync_parsed_to_profile(db, current_user, parsed_data)

    db.commit()
    db.refresh(resume)
    record_audit_log(db, current_user.id, "resume.upload", "resume", resume.id)
    return resume


@router.post("/analyze", response_model=ResumeResponse)
async def analyze_resume(
    payload: ResumeAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.query(Resume).filter(Resume.id == payload.resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")

    parser = ResumeParserService()
    parsed = await parser.parse_resume_text(resume.raw_text)
    resume.parsed_data = parsed
    if payload.sync_to_profile:
        _sync_parsed_to_profile(db, current_user, parsed)
    db.commit()
    db.refresh(resume)
    return resume


@router.put("/{resume_id}/primary", response_model=ResumeResponse)
def set_primary_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    db.query(Resume).filter(Resume.user_id == current_user.id).update({"is_primary": False})
    resume.is_primary = True
    db.commit()
    db.refresh(resume)
    return resume


@router.delete("/{resume_id}")
def delete_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.query(Resume).filter(Resume.id == resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    Path(resume.file_path).unlink(missing_ok=True)
    db.delete(resume)
    db.commit()
    record_audit_log(db, current_user.id, "resume.delete", "resume", resume_id)
    return {"message": "Resume deleted"}


@router.get("/versions", response_model=List[ResumeVersionResponse])
def list_resume_versions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(ResumeVersion)
        .filter(ResumeVersion.user_id == current_user.id)
        .order_by(ResumeVersion.created_at.desc())
        .all()
    )


@router.post("/tailor", response_model=ResumeVersionResponse, status_code=status.HTTP_201_CREATED)
async def tailor_resume(
    payload: ResumeTailorRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.query(Resume).filter(Resume.id == payload.resume_id, Resume.user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    job = db.query(Job).filter(Job.id == payload.job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    profile = (
        db.query(CandidateProfile)
        .options(
            joinedload(CandidateProfile.skills),
            joinedload(CandidateProfile.projects),
            joinedload(CandidateProfile.education_items),
            joinedload(CandidateProfile.certifications),
        )
        .filter(CandidateProfile.user_id == current_user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=404, detail="Candidate profile not found")

    tailor_svc = ResumeTailoringService()
    result = await tailor_svc.tailor(profile, resume, job)

    version_id = str(uuid.uuid4())
    generator = ResumeGeneratorService()
    pdf_path = generator.generate_pdf(result["tailored_content"], f"tailored_{version_id}", current_user.id)
    docx_path = generator.generate_docx(result["tailored_content"], f"tailored_{version_id}", current_user.id)

    version = ResumeVersion(
        id=version_id,
        user_id=current_user.id,
        base_resume_id=resume.id,
        job_id=job.id,
        version_name=payload.version_name or f"{job.company} - {job.title}",
        original_content=result["original_content"],
        tailored_content=result["tailored_content"],
        modifications=result["modifications"],
        accepted_changes={m.get("id", f"mod_{i}"): True for i, m in enumerate(result["modifications"])},
        is_verified=True,
        pdf_path=pdf_path,
        docx_path=docx_path,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    record_audit_log(db, current_user.id, "resume.tailor", "resume_version", version.id)
    return version


@router.put("/versions/{version_id}", response_model=ResumeVersionResponse)
def update_resume_version(
    version_id: str,
    payload: ResumeVersionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    version = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.id == version_id, ResumeVersion.user_id == current_user.id)
        .first()
    )
    if not version:
        raise HTTPException(status_code=404, detail="Resume version not found")

    if payload.tailored_content is not None:
        version.tailored_content = payload.tailored_content
        generator = ResumeGeneratorService()
        version.pdf_path = generator.generate_pdf(version.tailored_content, f"tailored_{version.id}", current_user.id)
        version.docx_path = generator.generate_docx(version.tailored_content, f"tailored_{version.id}", current_user.id)
    if payload.accepted_changes is not None:
        version.accepted_changes = payload.accepted_changes
    if payload.is_verified is not None:
        version.is_verified = payload.is_verified

    db.commit()
    db.refresh(version)
    return version


@router.get("/{item_id}/download")
def download_resume(
    item_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|docx)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    version = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.id == item_id, ResumeVersion.user_id == current_user.id)
        .first()
    )
    if version:
        file_path = version.pdf_path if format == "pdf" else version.docx_path
        if not file_path or not Path(file_path).exists():
            generator = ResumeGeneratorService()
            if format == "pdf":
                file_path = generator.generate_pdf(version.tailored_content, f"tailored_{version.id}", current_user.id)
                version.pdf_path = file_path
            else:
                file_path = generator.generate_docx(version.tailored_content, f"tailored_{version.id}", current_user.id)
                version.docx_path = file_path
            db.commit()
        media_type = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        safe_name = version.version_name.replace(" ", "_").replace("/", "-")
        return FileResponse(path=file_path, media_type=media_type, filename=f"{safe_name}.{format}")

    resume = db.query(Resume).filter(Resume.id == item_id, Resume.user_id == current_user.id).first()
    if resume and Path(resume.file_path).exists():
        return FileResponse(path=resume.file_path, filename=resume.original_filename)

    raise HTTPException(status_code=404, detail="Resume or version not found")

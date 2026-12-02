from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, record_audit_log
from app.core.database import get_db
from app.models.user import (
    Achievement,
    CandidateProfile,
    Certification,
    CodingProfile,
    Education,
    Project,
    Skill,
    User,
    WorkExperience,
)
from app.schemas.profile import ProfileResponse, ProfileUpdate
from app.services.profile_service import (
    build_master_resume_content,
    calculate_profile_completion,
    fetch_public_coding_profile,
)
from app.services.resume_generator import ResumeGeneratorService

router = APIRouter(prefix="/api/profile", tags=["Profile"])


class CodingFetchRequest(BaseModel):
    platform: str
    username: str


class MasterResumeRequest(BaseModel):
    section_order: Optional[list[str]] = None
    hidden_sections: Optional[list[str]] = None


def _get_or_create_profile(db: Session, user: User) -> CandidateProfile:
    profile = (
        db.query(CandidateProfile)
        .options(
            joinedload(CandidateProfile.education_items),
            joinedload(CandidateProfile.skills),
            joinedload(CandidateProfile.projects),
            joinedload(CandidateProfile.coding_profiles),
            joinedload(CandidateProfile.certifications),
            joinedload(CandidateProfile.work_experience_items),
            joinedload(CandidateProfile.achievement_items),
        )
        .filter(CandidateProfile.user_id == user.id)
        .first()
    )
    if not profile:
        profile = CandidateProfile(user_id=user.id, full_name=user.full_name, email=user.email)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("", response_model=ProfileResponse)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _get_or_create_profile(db, current_user)


@router.get("/completion")
def get_profile_completion(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = _get_or_create_profile(db, current_user)
    return calculate_profile_completion(profile)


@router.post("/coding-profiles/fetch")
async def fetch_coding_profile_stats(
    payload: CodingFetchRequest,
    current_user: User = Depends(get_current_user),
):
    return await fetch_public_coding_profile(payload.platform, payload.username)


@router.post("/master-resume")
def generate_master_resume(
    payload: MasterResumeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user)
    cfg = dict(profile.master_resume_config or {})
    if payload.section_order is not None:
        cfg["section_order"] = payload.section_order
    if payload.hidden_sections is not None:
        cfg["hidden_sections"] = payload.hidden_sections
    profile.master_resume_config = cfg
    db.commit()
    return build_master_resume_content(profile, cfg)


@router.get("/master-resume/download")
def download_master_resume(
    format: str = Query(default="pdf", pattern="^(pdf|docx)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user)
    content = build_master_resume_content(profile)
    gen = ResumeGeneratorService()
    if format == "pdf":
        path = gen.generate_pdf(content, f"master_resume_{current_user.id[:8]}", current_user.id)
        media = "application/pdf"
    else:
        path = gen.generate_docx(content, f"master_resume_{current_user.id[:8]}", current_user.id)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(path=path, media_type=media, filename=f"Master_Resume.{format}")


@router.put("", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user)

    nested_keys = {
        "education_items", "skills", "projects", "coding_profiles",
        "certifications", "work_experience_items", "achievement_items",
    }
    data = payload.model_dump(exclude_unset=True)
    for field, val in data.items():
        if field not in nested_keys and hasattr(profile, field):
            setattr(profile, field, val)

    if payload.full_name is not None:
        current_user.full_name = payload.full_name

    if payload.education_items is not None:
        db.query(Education).filter(Education.profile_id == profile.id).delete()
        for item in payload.education_items:
            db.add(Education(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    if payload.skills is not None:
        db.query(Skill).filter(Skill.profile_id == profile.id).delete()
        seen = set()
        for item in payload.skills:
            key = item.name.strip().lower()
            if key and key not in seen:
                seen.add(key)
                db.add(Skill(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    if payload.projects is not None:
        db.query(Project).filter(Project.profile_id == profile.id).delete()
        for item in payload.projects:
            db.add(Project(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    if payload.coding_profiles is not None:
        db.query(CodingProfile).filter(CodingProfile.profile_id == profile.id).delete()
        for item in payload.coding_profiles:
            db.add(CodingProfile(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    if payload.certifications is not None:
        db.query(Certification).filter(Certification.profile_id == profile.id).delete()
        for item in payload.certifications:
            db.add(Certification(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    if payload.work_experience_items is not None:
        db.query(WorkExperience).filter(WorkExperience.profile_id == profile.id).delete()
        for item in payload.work_experience_items:
            db.add(WorkExperience(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    if payload.achievement_items is not None:
        db.query(Achievement).filter(Achievement.profile_id == profile.id).delete()
        for item in payload.achievement_items:
            db.add(Achievement(profile_id=profile.id, **item.model_dump(exclude={"id"})))

    db.commit()
    record_audit_log(db, current_user.id, "profile.update", "candidate_profile", profile.id)
    return _get_or_create_profile(db, current_user)


@router.post("/verify")
def verify_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = _get_or_create_profile(db, current_user)
    profile.is_verified_by_user = True
    db.commit()
    return {"message": "Candidate profile marked as verified", "is_verified_by_user": True}

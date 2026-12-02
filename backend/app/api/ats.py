import re
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai.ats_checker import ATSCheckerService, validate_and_extract_resume_text
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.job import Job
from app.models.resume import ATSAnalysis
from app.models.user import User
from app.schemas.ats import ATSDownloadRequest, ATSHistoryResponse, ATSImproveRequest
from app.services.resume_generator import ResumeGeneratorService

router = APIRouter(prefix="/api/ats", tags=["ATS Resume Checker"])


@router.post("/analyze")
async def analyze_resume_ats(
    file: UploadFile = File(...),
    job_description: str = Form(default=""),
    job_id: Optional[str] = Form(default=None),
    job_title: str = Form(default=""),
    company: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resolved_title = job_title.strip()
    resolved_company = company.strip()
    resolved_jd = job_description.strip()

    if job_id:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Selected job not found.")
        if not resolved_title:
            resolved_title = job.title
        if not resolved_company:
            resolved_company = job.company
        if not resolved_jd:
            skills_text = ", ".join((job.required_skills or []) + (job.preferred_skills or []))
            resolved_jd = f"{job.description}\nRequired Skills: {skills_text}".strip()

    if len(resolved_jd) < 30:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a meaningful job description (at least 30 characters) or select a job.",
        )

    file_bytes = await file.read()
    try:
        raw_text, _ = validate_and_extract_resume_text(file_bytes, file.filename or "resume.pdf")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    service = ATSCheckerService()
    result = await service.analyze_resume(
        raw_text=raw_text,
        filename=file.filename or "resume.pdf",
        job_description=resolved_jd,
        job_title=resolved_title,
        company=resolved_company,
    )

    record = ATSAnalysis(
        user_id=current_user.id,
        job_id=job_id or None,
        job_title=resolved_title or "Custom Job Description",
        company=resolved_company,
        resume_filename=(file.filename or "resume.pdf")[:255],
        ats_score=result["ats_score"],
        status_label=result["status_label"],
        category_scores=result["category_scores"],
        matched_keywords=result["matched_keywords"],
        missing_keywords=result["missing_important_keywords"],
        suggested_keywords=result["suggested_keywords"],
        issues=result["issues"],
        recommendations=result["recommendations"],
        analysis_summary=result["analysis_summary"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "analysis_id": record.id,
        "job_id": record.job_id,
        "job_title": record.job_title,
        "company": record.company,
        "created_at": record.created_at,
        **result,
    }


@router.post("/improve")
async def improve_resume_ats(
    payload: ATSImproveRequest,
    current_user: User = Depends(get_current_user),
):
    service = ATSCheckerService()
    return await service.improve_resume(
        resume_content=payload.resume_content,
        job_description=payload.job_description,
        selected_instructions=payload.selected_instructions,
        job_title=payload.job_title,
        company=payload.company,
    )


@router.post("/download")
def download_improved_resume(
    payload: ATSDownloadRequest,
    current_user: User = Depends(get_current_user),
):
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", payload.filename_stem or "improved_ats_resume")[:80]
    generator = ResumeGeneratorService()
    if payload.format == "docx":
        path = generator.generate_docx(payload.content, safe_stem, current_user.id)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = f"{safe_stem}.docx"
    else:
        path = generator.generate_pdf(payload.content, safe_stem, current_user.id)
        media_type = "application/pdf"
        filename = f"{safe_stem}.pdf"
    return FileResponse(path=path, media_type=media_type, filename=filename)


@router.get("/history", response_model=List[ATSHistoryResponse])
def list_ats_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(ATSAnalysis)
        .filter(ATSAnalysis.user_id == current_user.id)
        .order_by(ATSAnalysis.created_at.desc())
        .limit(30)
        .all()
    )


@router.delete("/history/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ats_history(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(ATSAnalysis)
        .filter(ATSAnalysis.id == analysis_id, ATSAnalysis.user_id == current_user.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="ATS analysis record not found.")
    db.delete(rec)
    db.commit()
    return None

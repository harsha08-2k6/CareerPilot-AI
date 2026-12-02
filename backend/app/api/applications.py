import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.ai.application_answers import ApplicationAnswerService
from app.ai.resume_tailoring import ResumeTailoringService
from app.api.deps import get_current_user, record_audit_log
from app.automation.playwright_runner import PlaywrightApplicationRunner, detect_portal_support
from app.core.database import get_db
from app.models.application import Application, ApplicationAnswer, ApplicationEvent, ApplicationSubmissionLog
from app.models.job import Job, JobMatch, JobSource
from app.models.resume import Resume, ResumeVersion
from app.models.user import CandidateProfile, User
from app.schemas.applications import (
    ApplicationAnswerUpdate,
    ApplicationCreate,
    ApplicationFormDataUpdate,
    ApplicationResponse,
    ApplicationStatusUpdate,
    ApplicationSubmitRequest,
    VALID_APPLICATION_STATUSES,
)
from app.services.resume_generator import ResumeGeneratorService

router = APIRouter(prefix="/api/applications", tags=["Applications"])


def _serialize_app(app_obj: Application) -> ApplicationResponse:
    resp = ApplicationResponse.model_validate(app_obj)
    if app_obj.job:
        resp.job_title = app_obj.job.title
        resp.company = app_obj.job.company
        resp.location = app_obj.job.location
        resp.portal_compatibility = detect_portal_support(
            app_obj.application_url or app_obj.job.application_url,
            source_name=app_obj.job.source_name,
            is_demo=app_obj.job.is_demo,
        )
        if not resp.portal_name:
            resp.portal_name = resp.portal_compatibility.get("portal", app_obj.job.source_name)
    return resp


def _load_app(db: Session, application_id: str, user_id: str) -> Optional[Application]:
    return (
        db.query(Application)
        .options(
            joinedload(Application.job),
            joinedload(Application.answers),
            joinedload(Application.events),
            joinedload(Application.submission_logs),
        )
        .filter(Application.id == application_id, Application.user_id == user_id)
        .first()
    )


@router.get("", response_model=List[ApplicationResponse])
def list_applications(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    company: Optional[str] = Query(default=None),
    min_score: Optional[float] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Application)
        .options(
            joinedload(Application.job),
            joinedload(Application.answers),
            joinedload(Application.events),
        )
        .filter(Application.user_id == current_user.id)
    )
    if status_filter and status_filter != "all":
        q = q.filter(Application.status == status_filter)
    if min_score is not None:
        q = q.filter(Application.match_score >= min_score)

    apps = q.order_by(Application.updated_at.desc()).all()
    if company:
        comp_low = company.lower()
        apps = [a for a in apps if a.job and comp_low in a.job.company.lower()]
    return [_serialize_app(a) for a in apps]


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == payload.job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    existing = (
        db.query(Application)
        .options(joinedload(Application.job), joinedload(Application.answers), joinedload(Application.events))
        .filter(Application.user_id == current_user.id, Application.job_id == job.id)
        .first()
    )
    if existing:
        return _serialize_app(existing)

    jm = db.query(JobMatch).filter(JobMatch.user_id == current_user.id, JobMatch.job_id == job.id).first()
    app_rec = Application(
        user_id=current_user.id,
        job_id=job.id,
        resume_version_id=payload.resume_version_id,
        status="Saved",
        application_mode=payload.application_mode,
        application_url=job.application_url,
        match_score=jm.overall_score if jm else None,
        notes=payload.notes,
    )
    db.add(app_rec)
    db.flush()
    db.add(ApplicationEvent(application_id=app_rec.id, event_type="created", title="Added to Application Tracker", details={}))
    db.commit()
    db.refresh(app_rec)
    app_rec = (
        db.query(Application)
        .options(joinedload(Application.job), joinedload(Application.answers), joinedload(Application.events))
        .filter(Application.id == app_rec.id)
        .first()
    )
    return _serialize_app(app_rec)


@router.post("/{application_id}/prepare", response_model=ApplicationResponse)
async def prepare_application(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_rec = (
        db.query(Application)
        .options(joinedload(Application.job), joinedload(Application.answers), joinedload(Application.events))
        .filter(Application.id == application_id, Application.user_id == current_user.id)
        .first()
    )
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")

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
        raise HTTPException(status_code=400, detail="Complete your candidate profile first")

    # Tailor resume if not yet tailored
    if not app_rec.resume_version_id:
        resume = (
            db.query(Resume)
            .filter(Resume.user_id == current_user.id)
            .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
            .first()
        )
        if resume:
            tailor_svc = ResumeTailoringService()
            t_res = await tailor_svc.tailor(profile, resume, app_rec.job)
            vid = str(uuid.uuid4())
            gen = ResumeGeneratorService()
            pdf_path = gen.generate_pdf(t_res["tailored_content"], f"tailored_{vid}", current_user.id)
            docx_path = gen.generate_docx(t_res["tailored_content"], f"tailored_{vid}", current_user.id)
            rv = ResumeVersion(
                id=vid,
                user_id=current_user.id,
                base_resume_id=resume.id,
                job_id=app_rec.job_id,
                version_name=f"{app_rec.job.company} - {app_rec.job.title}",
                original_content=t_res["original_content"],
                tailored_content=t_res["tailored_content"],
                modifications=t_res["modifications"],
                accepted_changes={m.get("id", f"mod_{i}"): True for i, m in enumerate(t_res["modifications"])},
                is_verified=True,
                pdf_path=pdf_path,
                docx_path=docx_path,
            )
            db.add(rv)
            db.flush()
            app_rec.resume_version_id = rv.id

    # Prepare form data & answers from verified profile
    db.query(ApplicationAnswer).filter(ApplicationAnswer.application_id == app_rec.id).delete()
    answer_svc = ApplicationAnswerService()
    form_data = answer_svc.build_standard_fields(profile)
    prepared_answers = await answer_svc.prepare_answers(profile, app_rec.job)
    for ans in prepared_answers:
        db.add(ApplicationAnswer(application_id=app_rec.id, **ans))

    compat = detect_portal_support(
        app_rec.application_url or app_rec.job.application_url,
        source_name=app_rec.job.source_name,
        is_demo=app_rec.job.is_demo,
    )
    app_rec.portal_name = compat.get("portal", app_rec.job.source_name)
    app_rec.application_form_data = form_data
    app_rec.status = "Ready to Apply" if not form_data.get("missing_required_fields") else "Resume Ready"
    db.add(ApplicationEvent(
        application_id=app_rec.id,
        event_type="prepared",
        title="Tailored Resume & Answers Prepared",
        details={"answers_count": len(prepared_answers)},
    ))
    db.commit()

    return _serialize_app(_load_app(db, app_rec.id, current_user.id))


@router.put("/{application_id}/form-data", response_model=ApplicationResponse)
def update_application_form_data(
    application_id: str,
    payload: ApplicationFormDataUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_rec = _load_app(db, application_id, current_user.id)
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")

    merged = {**(app_rec.application_form_data or {}), **payload.form_data}
    required_keys = ["full_name", "email", "phone", "current_city", "college", "degree", "graduation_year"]
    merged["missing_required_fields"] = [k for k in required_keys if not merged.get(k)]
    app_rec.application_form_data = merged
    if not merged["missing_required_fields"]:
        app_rec.status = "Ready to Apply"

    if payload.save_to_profile:
        profile = db.query(CandidateProfile).filter(CandidateProfile.user_id == current_user.id).first()
        if profile:
            field_map = {
                "full_name": "full_name",
                "email": "email",
                "phone": "phone",
                "current_city": "current_city",
                "state": "state",
                "country": "country",
                "college": "college",
                "degree": "current_degree",
                "specialization": "specialization",
                "education_status": "education_status",
                "linkedin_url": "linkedin_url",
                "github_url": "github_url",
                "portfolio_url": "portfolio_url",
                "work_authorization_india": "work_authorization_india",
                "expected_stipend_salary": "expected_stipend_salary",
                "availability": "availability",
            }
            for src_k, dst_attr in field_map.items():
                if src_k in payload.form_data and payload.form_data[src_k]:
                    setattr(profile, dst_attr, payload.form_data[src_k])
            if payload.form_data.get("graduation_year"):
                try:
                    profile.graduation_year = int(payload.form_data["graduation_year"])
                except (ValueError, TypeError):
                    pass
            if "willing_to_relocate_india" in payload.form_data:
                profile.willing_to_relocate_india = bool(payload.form_data["willing_to_relocate_india"])

    db.commit()
    return _serialize_app(_load_app(db, application_id, current_user.id))


@router.put("/{application_id}/answers", response_model=ApplicationResponse)
def update_application_answer(
    application_id: str,
    payload: ApplicationAnswerUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_rec = db.query(Application).filter(Application.id == application_id, Application.user_id == current_user.id).first()
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")
    ans = db.query(ApplicationAnswer).filter(
        ApplicationAnswer.id == payload.answer_id,
        ApplicationAnswer.application_id == application_id,
    ).first()
    if not ans:
        raise HTTPException(status_code=404, detail="Answer not found")
    ans.answer = payload.answer
    ans.needs_user_input = False
    ans.is_verified = True
    db.commit()
    app_rec = (
        db.query(Application)
        .options(joinedload(Application.job), joinedload(Application.answers), joinedload(Application.events))
        .filter(Application.id == application_id)
        .first()
    )
    return _serialize_app(app_rec)


@router.post("/{application_id}/submit", response_model=ApplicationResponse)
async def submit_application(
    application_id: str,
    payload: ApplicationSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_rec = (
        db.query(Application)
        .options(joinedload(Application.job), joinedload(Application.answers), joinedload(Application.events))
        .filter(Application.id == application_id, Application.user_id == current_user.id)
        .first()
    )
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")

    if payload.confirm_manual_submission:
        app_rec.status = "Applied"
        app_rec.applied_at = datetime.now(timezone.utc)
        app_rec.submission_confirmed = True
        if payload.external_application_id:
            app_rec.external_application_id = payload.external_application_id
        db.add(ApplicationSubmissionLog(
            application_id=app_rec.id,
            user_id=current_user.id,
            portal_name=app_rec.portal_name or (app_rec.job.source_name if app_rec.job else ""),
            method_used="manual_confirm",
            status="confirmed",
            confirmation_id=app_rec.external_application_id,
            message="User confirmed manual submission on official portal.",
        ))
        db.add(ApplicationEvent(
            application_id=app_rec.id,
            event_type="submitted",
            title="Manually Submitted & Confirmed",
            details={"external_id": app_rec.external_application_id},
        ))
        db.commit()
        record_audit_log(db, current_user.id, "application.submit_manual", "application", app_rec.id)
        return _serialize_app(_load_app(db, app_rec.id, current_user.id))

    # Automated submission via Playwright runner (only if source permits)
    profile = db.query(CandidateProfile).options(joinedload(CandidateProfile.skills)).filter(CandidateProfile.user_id == current_user.id).first()
    rv = db.query(ResumeVersion).filter(ResumeVersion.id == app_rec.resume_version_id).first() if app_rec.resume_version_id else None
    src = db.query(JobSource).filter(JobSource.name == app_rec.job.source_name).first() if app_rec.job else None

    answer_svc = ApplicationAnswerService()
    fields = {**(answer_svc.build_standard_fields(profile) if profile else {}), **(app_rec.application_form_data or {})}
    runner = PlaywrightApplicationRunner()
    res = await runner.submit_application(
        application_url=app_rec.application_url,
        fields=fields,
        resume_pdf_path=rv.pdf_path if rv else None,
        is_demo=app_rec.job.is_demo if app_rec.job else False,
        is_source_permitted=bool(src and src.is_auto_apply_permitted),
    )

    db.add(ApplicationSubmissionLog(
        application_id=app_rec.id,
        user_id=current_user.id,
        portal_name=app_rec.portal_name or (app_rec.job.source_name if app_rec.job else ""),
        method_used=res.mode_used,
        status=res.status,
        confirmation_id=res.external_application_id,
        message=res.message,
        details={"filled_fields": res.filled_fields, "resume_attached": res.resume_attached},
    ))

    if res.confirmed:
        app_rec.status = "Applied"
        app_rec.applied_at = datetime.now(timezone.utc)
        app_rec.submission_confirmed = True
        app_rec.external_application_id = res.external_application_id
        db.add(ApplicationEvent(
            application_id=app_rec.id,
            event_type="submitted",
            title="Automated Submission Confirmed",
            details={"message": res.message, "external_id": res.external_application_id},
        ))
    else:
        app_rec.status = "Ready to Apply"
        db.add(ApplicationEvent(
            application_id=app_rec.id,
            event_type="prepared",
            title="Portal Submission Requires Review / Official Link",
            details={"message": res.message},
        ))
    db.commit()
    return _serialize_app(_load_app(db, app_rec.id, current_user.id))


@router.put("/{application_id}/status", response_model=ApplicationResponse)
def update_application_status(
    application_id: str,
    payload: ApplicationStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.status not in VALID_APPLICATION_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of {VALID_APPLICATION_STATUSES}")

    app_rec = (
        db.query(Application)
        .options(joinedload(Application.job), joinedload(Application.answers), joinedload(Application.events))
        .filter(Application.id == application_id, Application.user_id == current_user.id)
        .first()
    )
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")

    old_status = app_rec.status
    app_rec.status = payload.status
    if payload.status == "Applied" and not app_rec.applied_at:
        app_rec.applied_at = datetime.now(timezone.utc)
    if payload.notes is not None:
        app_rec.notes = payload.notes
    if payload.interview_date is not None:
        app_rec.interview_date = payload.interview_date
    if payload.assessment_deadline is not None:
        app_rec.assessment_deadline = payload.assessment_deadline
    if payload.recruiter_contact is not None:
        app_rec.recruiter_contact = payload.recruiter_contact
    if payload.next_follow_up_date is not None:
        app_rec.next_follow_up_date = payload.next_follow_up_date

    if old_status != payload.status:
        db.add(ApplicationEvent(
            application_id=app_rec.id,
            event_type="status_change",
            title=f"Status changed from {old_status} to {payload.status}",
            details={"from": old_status, "to": payload.status},
        ))

    db.commit()
    db.refresh(app_rec)
    return _serialize_app(app_rec)


@router.delete("/{application_id}")
def delete_application(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_rec = db.query(Application).filter(Application.id == application_id, Application.user_id == current_user.id).first()
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")
    db.delete(app_rec)
    db.commit()
    return {"message": "Application deleted"}

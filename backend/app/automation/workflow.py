import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.ai.application_answers import ApplicationAnswerService
from app.ai.matching_engine import ResumeMatchingService
from app.ai.resume_tailoring import ResumeTailoringService
from app.automation.playwright_runner import PlaywrightApplicationRunner
from app.core.config import get_settings
from app.integrations.job_sources.connectors import get_registered_sources
from app.models.application import Application, ApplicationAnswer, ApplicationEvent
from app.models.automation import AutomationLog, AutomationSetting, Notification
from app.models.job import Job, JobMatch, JobSource
from app.models.resume import Resume, ResumeVersion
from app.models.user import CandidateProfile, User
from app.services.resume_generator import ResumeGeneratorService

logger = logging.getLogger(__name__)


def _log_step(db: Session, user_id: str, run_id: str, step: str, status: str, message: str, details: dict | None = None) -> None:
    db.add(AutomationLog(
        user_id=user_id,
        run_id=run_id,
        step=step,
        status=status,
        message=message,
        details=details or {},
    ))
    db.commit()


async def run_career_automation_pipeline(db: Session, user: User, query: str = "") -> dict:
    """Resumable 15-step career automation pipeline with strict safety & limit checks."""
    run_id = str(uuid.uuid4())[:12]
    settings = get_settings()
    auto_cfg = db.query(AutomationSetting).filter(AutomationSetting.user_id == user.id).first()
    if not auto_cfg:
        auto_cfg = AutomationSetting(user_id=user.id)
        db.add(auto_cfg)
        db.commit()
        db.refresh(auto_cfg)

    _log_step(db, user.id, run_id, "init", "info", "Started CareerPilot automation workflow.")

    # Step 1-4: Search approved sources, normalize, deduplicate, verify availability
    sources = get_registered_sources(include_demo=settings.DEMO_MODE)
    if auto_cfg.approved_sources:
        allowed = {s.lower() for s in auto_cfg.approved_sources}
        sources = [s for s in sources if s.name.lower() in allowed]

    discovered = 0
    for src in sources:
        try:
            items = await src.fetch_jobs(query=query, limit=15)
            src_rec = db.query(JobSource).filter(JobSource.name == src.name).first()
            if not src_rec:
                src_rec = JobSource(
                    name=src.name,
                    display_name=src.display_name,
                    source_type=src.source_type,
                    base_url=src.base_url,
                    is_auto_apply_permitted=src.is_auto_apply_permitted,
                )
                db.add(src_rec)
                db.flush()
            for item in items:
                if db.query(Job).filter(Job.dedup_hash == item.dedup_hash).first():
                    continue
                db.add(Job(
                    source_id=src_rec.id,
                    external_id=item.external_id,
                    dedup_hash=item.dedup_hash,
                    title=item.title,
                    company=item.company,
                    description=item.description,
                    required_skills=item.required_skills,
                    preferred_skills=item.preferred_skills,
                    minimum_qualification=item.minimum_qualification,
                    graduation_year_min=item.graduation_year_min,
                    graduation_year_max=item.graduation_year_max,
                    location=item.location,
                    country=item.country,
                    city=item.city,
                    is_india_verified=item.is_india_verified,
                    work_mode=item.work_mode,
                    opportunity_type=item.opportunity_type,
                    required_experience=item.required_experience,
                    internship_duration=item.internship_duration,
                    compensation=item.compensation,
                    stipend_numeric=item.stipend_numeric,
                    application_url=item.application_url,
                    source_name=item.source_name,
                    verification_status=item.verification_status,
                    is_demo=item.is_demo,
                    posted_at=item.posted_at,
                    deadline_at=item.deadline_at,
                ))
                discovered += 1
            db.commit()
        except Exception as exc:
            _log_step(db, user.id, run_id, f"source_{src.name}", "warning", f"Source {src.name} failed, continuing: {exc}")

    _log_step(db, user.id, run_id, "discovery", "success", f"Discovered {discovered} new unique jobs.")

    profile = (
        db.query(CandidateProfile)
        .options(
            joinedload(CandidateProfile.skills),
            joinedload(CandidateProfile.projects),
            joinedload(CandidateProfile.education_items),
            joinedload(CandidateProfile.certifications),
        )
        .filter(CandidateProfile.user_id == user.id)
        .first()
    )
    resume = (
        db.query(Resume)
        .filter(Resume.user_id == user.id)
        .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
        .first()
    )
    if not profile or not resume:
        _log_step(db, user.id, run_id, "profile_check", "warning", "Upload a resume and verify your profile before matching/applying.")
        return {"run_id": run_id, "discovered": discovered, "matched": 0, "prepared": 0, "submitted": 0}

    # Step 5-9: Match & check eligibility & filter preferences
    matcher = ResumeMatchingService()
    tailor_svc = ResumeTailoringService()
    generator = ResumeGeneratorService()
    answer_svc = ApplicationAnswerService()
    runner = PlaywrightApplicationRunner()

    active_jobs = db.query(Job).filter(Job.is_expired.is_(False)).all()
    matched_count = 0
    prepared_count = 0
    submitted_count = 0

    # Check daily & weekly limits
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = now - timedelta(days=7)
    applied_today = db.query(Application).filter(
        Application.user_id == user.id,
        Application.status == "Applied",
        Application.applied_at >= today_start,
    ).count()
    applied_week = db.query(Application).filter(
        Application.user_id == user.id,
        Application.status == "Applied",
        Application.applied_at >= week_start,
    ).count()

    for job in active_jobs:
        try:
            m_res = await matcher.match_job(profile, job, resume=resume, weights=auto_cfg.scoring_weights)
            jm = db.query(JobMatch).filter(JobMatch.user_id == user.id, JobMatch.job_id == job.id).first()
            if jm:
                for k, v in m_res.items():
                    setattr(jm, k, v)
            else:
                jm = JobMatch(user_id=user.id, job_id=job.id, resume_id=resume.id, **m_res)
                db.add(jm)
            db.commit()
            matched_count += 1

            # Skip if ineligible or below threshold
            if m_res["eligibility_status"] != "Eligible" or m_res["overall_score"] < auto_cfg.min_match_score:
                continue

            # Skip if application already exists
            existing_app = db.query(Application).filter(Application.user_id == user.id, Application.job_id == job.id).first()
            if existing_app:
                continue

            # Step 10: Tailor resume
            rv: Optional[ResumeVersion] = None
            if auto_cfg.resume_tailoring_enabled:
                t_res = await tailor_svc.tailor(profile, resume, job)
                vid = str(uuid.uuid4())
                pdf_path = generator.generate_pdf(t_res["tailored_content"], f"tailored_{vid}", user.id)
                docx_path = generator.generate_docx(t_res["tailored_content"], f"tailored_{vid}", user.id)
                rv = ResumeVersion(
                    id=vid,
                    user_id=user.id,
                    base_resume_id=resume.id,
                    job_id=job.id,
                    version_name=f"{job.company} - {job.title}",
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

            # Step 11: Prepare answers
            answers = await answer_svc.prepare_answers(profile, job)
            has_unanswered_sensitive = any(a["needs_user_input"] for a in answers)

            # Determine mode
            can_auto = (
                auto_cfg.auto_apply_enabled
                and not auto_cfg.auto_apply_paused
                and auto_cfg.has_confirmed_auto_apply
                and not auto_cfg.require_review_before_submit
                and not has_unanswered_sensitive
                and applied_today < auto_cfg.max_applications_per_day
                and applied_week < auto_cfg.max_applications_per_week
            )
            src_rec = db.query(JobSource).filter(JobSource.name == job.source_name).first()
            is_src_permitted = bool(src_rec and src_rec.is_auto_apply_permitted)

            app_rec = Application(
                user_id=user.id,
                job_id=job.id,
                resume_version_id=rv.id if rv else None,
                status="Ready to Apply" if not can_auto else "Awaiting Approval",
                application_mode="auto_apply" if can_auto else "assisted",
                application_url=job.application_url,
                match_score=m_res["overall_score"],
            )
            db.add(app_rec)
            db.flush()
            for a in answers:
                db.add(ApplicationAnswer(application_id=app_rec.id, **a))
            prepared_count += 1

            # Step 12-13: Submit only if all auto-apply conditions are satisfied
            if can_auto and is_src_permitted:
                fields = answer_svc.build_standard_fields(profile)
                sub_res = await runner.submit_application(
                    application_url=job.application_url,
                    fields=fields,
                    resume_pdf_path=rv.pdf_path if rv else None,
                    is_demo=job.is_demo,
                    is_source_permitted=is_src_permitted,
                )
                if sub_res.confirmed:
                    app_rec.status = "Applied"
                    app_rec.applied_at = datetime.now(timezone.utc)
                    app_rec.submission_confirmed = True
                    app_rec.external_application_id = sub_res.external_application_id
                    applied_today += 1
                    applied_week += 1
                    submitted_count += 1
                    db.add(ApplicationEvent(
                        application_id=app_rec.id,
                        event_type="submitted",
                        title="Auto-Apply Submitted",
                        details={"message": sub_res.message, "external_id": sub_res.external_application_id},
                    ))
                else:
                    app_rec.status = "Awaiting Approval"
                    db.add(ApplicationEvent(
                        application_id=app_rec.id,
                        event_type="prepared",
                        title="Requires User Review",
                        details={"message": sub_res.message},
                    ))
            else:
                db.add(ApplicationEvent(
                    application_id=app_rec.id,
                    event_type="prepared",
                    title="Application Prepared",
                    details={"score": m_res["overall_score"]},
                ))

            db.commit()
        except Exception as exc:
            logger.exception("Error processing job %s in pipeline: %s", job.id, exc)
            _log_step(db, user.id, run_id, "job_error", "error", f"Failed on {job.title}: {exc}")
            db.rollback()
            continue

    # Step 14: Notify user
    db.add(Notification(
        user_id=user.id,
        title="Automation Run Completed",
        message=f"Discovered {discovered} jobs, matched {matched_count}, prepared {prepared_count}, submitted {submitted_count}.",
        category="automation",
        action_url="/applications",
    ))
    db.commit()
    _log_step(db, user.id, run_id, "complete", "success", f"Run complete: {discovered} discovered, {prepared_count} prepared, {submitted_count} submitted.")
    return {
        "run_id": run_id,
        "discovered": discovered,
        "matched": matched_count,
        "prepared": prepared_count,
        "submitted": submitted_count,
    }

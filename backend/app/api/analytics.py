from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.application import Application
from app.models.automation import AutomationSetting
from app.models.job import Job, JobMatch
from app.models.user import User

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/dashboard")
def get_dashboard_analytics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    jobs_q = db.query(Job).filter(Job.is_expired.is_(False), Job.is_india_verified.is_(True))
    if not settings.DEMO_MODE:
        jobs_q = jobs_q.filter(Job.is_demo.is_(False))
    total_jobs = jobs_q.count()
    matches = db.query(JobMatch).filter(JobMatch.user_id == current_user.id).all()
    matching_jobs = sum(1 for m in matches if m.overall_score >= 60 and m.eligibility_status in {"Eligible", "Possibly eligible"})
    avg_match_score = round(sum(m.overall_score for m in matches) / len(matches), 1) if matches else 0.0

    apps = db.query(Application).options(joinedload(Application.job)).filter(Application.user_id == current_user.id).all()
    submitted_count = sum(1 for a in apps if a.status in {"Applied", "Assessment", "Interview", "Offer"})
    interviews_count = sum(1 for a in apps if a.status == "Interview")
    offers_count = sum(1 for a in apps if a.status == "Offer")

    auto_cfg = db.query(AutomationSetting).filter(AutomationSetting.user_id == current_user.id).first()

    # Upcoming deadlines
    now = datetime.now(timezone.utc)
    upcoming_jobs = (
        db.query(Job)
        .filter(Job.is_expired.is_(False), Job.deadline_at.isnot(None))
        .order_by(Job.deadline_at.asc())
        .limit(5)
        .all()
    )

    # Top resume suggestions aggregated
    suggestions = []
    for m in sorted(matches, key=lambda x: x.overall_score, reverse=True)[:5]:
        for s in (m.resume_suggestions or []):
            if s not in suggestions:
                suggestions.append(s)

    return {
        "cards": {
            "total_jobs_discovered": total_jobs,
            "jobs_matching_resume": matching_jobs,
            "applications_submitted": submitted_count,
            "interviews_scheduled": interviews_count,
            "offers_received": offers_count,
            "average_match_score": avg_match_score,
        },
        "auto_apply_status": {
            "enabled": auto_cfg.auto_apply_enabled if auto_cfg else False,
            "paused": auto_cfg.auto_apply_paused if auto_cfg else False,
            "min_match_score": auto_cfg.min_match_score if auto_cfg else 75.0,
        },
        "upcoming_deadlines": [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "deadline_at": j.deadline_at,
                "days_left": max(0, (j.deadline_at.replace(tzinfo=timezone.utc) - now).days) if j.deadline_at else None,
            }
            for j in upcoming_jobs
        ],
        "resume_suggestions": suggestions[:5],
    }


@router.get("/applications")
def get_application_analytics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    apps = db.query(Application).options(joinedload(Application.job)).filter(Application.user_id == current_user.id).all()
    status_counts = Counter(a.status for a in apps)
    mode_counts = Counter(a.application_mode for a in apps)
    source_counts = Counter(a.job.source_name for a in apps if a.job)
    return {
        "total_applications": len(apps),
        "by_status": [{"status": k, "count": v} for k, v in status_counts.items()],
        "by_mode": [{"mode": k, "count": v} for k, v in mode_counts.items()],
        "by_source": [{"source": k, "count": v} for k, v in source_counts.items()],
    }


@router.get("/match-performance")
def get_match_performance(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    matches = db.query(JobMatch).filter(JobMatch.user_id == current_user.id).all()
    cat_counts = Counter(m.category for m in matches)
    elig_counts = Counter(m.eligibility_status for m in matches)
    missing_counter = Counter()
    for m in matches:
        for sk in (m.missing_skills or []):
            missing_counter[sk] += 1
    return {
        "total_matched": len(matches),
        "by_category": [{"category": k, "count": v} for k, v in cat_counts.items()],
        "by_eligibility": [{"status": k, "count": v} for k, v in elig_counts.items()],
        "top_missing_skills": [{"skill": k, "count": v} for k, v in missing_counter.most_common(10)],
    }

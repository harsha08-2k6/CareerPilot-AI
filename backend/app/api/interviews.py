from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.ai.interview_prep import InterviewPreparationService
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.application import Application, Interview
from app.models.automation import Notification
from app.models.user import CandidateProfile, User

router = APIRouter(prefix="/api/interviews", tags=["Interviews & Notifications"])


class InterviewCreateRequest(BaseModel):
    application_id: str
    round_name: str = "Technical Interview"
    scheduled_at: Optional[datetime] = None


class InterviewProgressUpdate(BaseModel):
    progress: Dict[str, Any]


@router.get("")
def list_interviews(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = (
        db.query(Interview)
        .options(joinedload(Interview.application).joinedload(Application.job))
        .filter(Interview.user_id == current_user.id)
        .order_by(Interview.created_at.desc())
        .all()
    )
    return [
        {
            "id": i.id,
            "application_id": i.application_id,
            "round_name": i.round_name,
            "scheduled_at": i.scheduled_at,
            "prep_workspace": i.prep_workspace,
            "progress": i.progress,
            "company": i.application.job.company if i.application and i.application.job else "",
            "job_title": i.application.job.title if i.application and i.application.job else "",
            "created_at": i.created_at,
        }
        for i in items
    ]


@router.post("/generate")
async def generate_interview_workspace(
    payload: InterviewCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_rec = (
        db.query(Application)
        .options(joinedload(Application.job))
        .filter(Application.id == payload.application_id, Application.user_id == current_user.id)
        .first()
    )
    if not app_rec or not app_rec.job:
        raise HTTPException(status_code=404, detail="Application not found")

    profile = (
        db.query(CandidateProfile)
        .options(joinedload(CandidateProfile.skills), joinedload(CandidateProfile.projects))
        .filter(CandidateProfile.user_id == current_user.id)
        .first()
    )
    if not profile:
        raise HTTPException(status_code=400, detail="Candidate profile not found")

    prep_svc = InterviewPreparationService()
    workspace = await prep_svc.generate_workspace(profile, app_rec.job)

    interview = Interview(
        user_id=current_user.id,
        application_id=app_rec.id,
        round_name=payload.round_name,
        scheduled_at=payload.scheduled_at or app_rec.interview_date,
        prep_workspace=workspace,
        progress={"completed_items": []},
    )
    db.add(interview)
    db.commit()
    db.refresh(interview)
    return {
        "id": interview.id,
        "application_id": interview.application_id,
        "round_name": interview.round_name,
        "scheduled_at": interview.scheduled_at,
        "prep_workspace": interview.prep_workspace,
        "progress": interview.progress,
        "company": app_rec.job.company,
        "job_title": app_rec.job.title,
    }


@router.put("/{interview_id}/progress")
def update_interview_progress(
    interview_id: str,
    payload: InterviewProgressUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    interview = db.query(Interview).filter(Interview.id == interview_id, Interview.user_id == current_user.id).first()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview workspace not found")
    interview.progress = payload.progress
    db.commit()
    return {"id": interview.id, "progress": interview.progress}


@router.get("/notifications")
def list_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return items


@router.put("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == current_user.id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return {"id": notif.id, "is_read": True}

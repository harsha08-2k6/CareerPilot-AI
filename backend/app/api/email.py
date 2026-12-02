from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.ai.email_classifier import EmailClassificationService
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import encrypt_secret
from app.models.application import Application, ApplicationEvent
from app.models.automation import EmailConnection, Notification
from app.models.user import User

router = APIRouter(prefix="/api/email", tags=["Email Integration"])


class EmailClassifyRequest(BaseModel):
    subject: str
    sender: str
    body: str
    application_id: Optional[str] = None


class EmailDraftRequest(BaseModel):
    draft_type: str = "follow_up"  # follow_up | thank_you | interview_confirm | status_inquiry
    company: str
    job_title: str
    context: str = ""


class GmailConnectCallback(BaseModel):
    email_address: str
    access_token: str = "demo-oauth-token"
    refresh_token: str = "demo-refresh-token"


@router.get("/connections")
def list_connections(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conns = db.query(EmailConnection).filter(EmailConnection.user_id == current_user.id).all()
    return [
        {
            "id": c.id,
            "provider": c.provider,
            "email_address": c.email_address,
            "is_active": c.is_active,
            "last_synced_at": c.last_synced_at,
        }
        for c in conns
    ]


@router.get("/oauth-url")
def get_gmail_oauth_url(current_user: User = Depends(get_current_user)):
    settings = get_settings()
    if not settings.GOOGLE_CLIENT_ID:
        return {
            "configured": False,
            "message": "GOOGLE_CLIENT_ID not set. Configure Gmail OAuth credentials in .env or use local email classification.",
            "auth_url": "",
        }
    scope = "https://www.googleapis.com/auth/gmail.readonly"
    url = (
        f"https://accounts.google.com/o/oauth2/v2/auth?client_id={settings.GOOGLE_CLIENT_ID}"
        f"&redirect_uri={settings.GOOGLE_REDIRECT_URI}&response_type=code&scope={scope}&access_type=offline"
    )
    return {"configured": True, "auth_url": url}


@router.post("/connect")
def connect_email(
    payload: GmailConnectCallback,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = EmailConnection(
        user_id=current_user.id,
        provider="gmail",
        email_address=payload.email_address,
        encrypted_access_token=encrypt_secret(payload.access_token),
        encrypted_refresh_token=encrypt_secret(payload.refresh_token),
        is_active=True,
        last_synced_at=datetime.now(timezone.utc),
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    return {"id": conn.id, "email_address": conn.email_address, "is_active": True}


@router.post("/classify")
async def classify_and_match_email(
    payload: EmailClassifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = EmailClassificationService()
    result = await svc.classify_email(payload.subject, payload.sender, payload.body)

    matched_app = None
    if payload.application_id:
        matched_app = (
            db.query(Application)
            .options(joinedload(Application.job))
            .filter(Application.id == payload.application_id, Application.user_id == current_user.id)
            .first()
        )
    else:
        apps = db.query(Application).options(joinedload(Application.job)).filter(Application.user_id == current_user.id).all()
        hay = f"{payload.subject} {payload.sender} {payload.body}".lower()
        for a in apps:
            if a.job and a.job.company.lower() in hay:
                matched_app = a
                break

    auto_updated = False
    if matched_app and result.get("suggested_status") and float(result.get("confidence", 0)) >= 0.8:
        matched_app.status = result["suggested_status"]
        db.add(ApplicationEvent(
            application_id=matched_app.id,
            event_type="email_detected",
            title=f"Email classified as {result['category']} -> {result['suggested_status']}",
            details={"subject": payload.subject, "confidence": result.get("confidence")},
        ))
        db.add(Notification(
            user_id=current_user.id,
            title=f"Application Update: {matched_app.job.company if matched_app.job else ''}",
            message=f"Detected {result['category']} email: status updated to {result['suggested_status']}.",
            category="email",
            action_url="/applications",
        ))
        db.commit()
        auto_updated = True

    return {
        "classification": result,
        "matched_application_id": matched_app.id if matched_app else None,
        "auto_updated": auto_updated,
        "requires_confirmation": not auto_updated and bool(result.get("suggested_status")),
    }


@router.post("/draft")
async def draft_email_reply(
    payload: EmailDraftRequest,
    current_user: User = Depends(get_current_user),
):
    svc = EmailClassificationService()
    draft = await svc.draft_reply(
        draft_type=payload.draft_type,
        candidate_name=current_user.full_name or "Candidate",
        company=payload.company,
        job_title=payload.job_title,
        context=payload.context,
    )
    return {
        "draft": draft,
        "note": "Draft generated for your review. CareerPilot AI never sends emails without explicit user action.",
    }

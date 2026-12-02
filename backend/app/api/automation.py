from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log
from app.automation.workflow import run_career_automation_pipeline
from app.core.database import get_db
from app.models.automation import AutomationLog, AutomationSetting
from app.models.user import User
from app.schemas.automation import (
    AutomationLogResponse,
    AutomationSettingsResponse,
    AutomationSettingsUpdate,
    AutomationStartRequest,
)

router = APIRouter(prefix="/api/automation", tags=["Automation"])


def _get_or_create_settings(db: Session, user: User) -> AutomationSetting:
    cfg = db.query(AutomationSetting).filter(AutomationSetting.user_id == user.id).first()
    if not cfg:
        cfg = AutomationSetting(
            user_id=user.id,
            auto_apply_enabled=False,
            auto_apply_paused=False,
            has_confirmed_auto_apply=False,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


@router.get("/settings", response_model=AutomationSettingsResponse)
def get_automation_settings(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _get_or_create_settings(db, current_user)


@router.put("/settings", response_model=AutomationSettingsResponse)
def update_automation_settings(
    payload: AutomationSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_settings(db, current_user)
    data = payload.model_dump(exclude_unset=True)

    # Require explicit confirmation before enabling auto-apply for the first time
    if data.get("auto_apply_enabled") is True and not (cfg.has_confirmed_auto_apply or data.get("has_confirmed_auto_apply")):
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation is required before enabling Auto-Apply for the first time.",
        )

    for k, v in data.items():
        setattr(cfg, k, v)
    db.commit()
    db.refresh(cfg)
    record_audit_log(db, current_user.id, "automation.settings_update", "automation_setting", cfg.id)
    return cfg


@router.post("/start")
async def start_automation(
    payload: AutomationStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = await run_career_automation_pipeline(db, current_user, query=payload.query)
    record_audit_log(db, current_user.id, "automation.start", "automation_run", result["run_id"], details=result)
    return result


@router.post("/pause")
def pause_auto_apply(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cfg = _get_or_create_settings(db, current_user)
    cfg.auto_apply_paused = True
    db.commit()
    record_audit_log(db, current_user.id, "automation.pause", "automation_setting", cfg.id)
    return {"message": "Auto-apply paused globally", "auto_apply_paused": True}


@router.post("/stop")
def stop_all_automations(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cfg = _get_or_create_settings(db, current_user)
    cfg.auto_apply_enabled = False
    cfg.auto_apply_paused = True
    db.commit()
    record_audit_log(db, current_user.id, "automation.stop_all", "automation_setting", cfg.id)
    return {"message": "All automations stopped and auto-apply disabled", "auto_apply_enabled": False}


@router.get("/logs", response_model=List[AutomationLogResponse])
def get_automation_logs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(AutomationLog)
        .filter(AutomationLog.user_id == current_user.id)
        .order_by(AutomationLog.created_at.desc())
        .limit(100)
        .all()
    )

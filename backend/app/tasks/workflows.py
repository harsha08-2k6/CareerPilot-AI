import asyncio
import logging

from app.automation.workflow import run_career_automation_pipeline
from app.core.database import SessionLocal
from app.models.user import User
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.workflows.run_user_automation_task", bind=True, max_retries=2)
def run_user_automation_task(self, user_id: str, query: str = ""):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
        if not user:
            return {"status": "user_not_found"}
        return asyncio.run(run_career_automation_pipeline(db, user, query=query))
    except Exception as exc:
        logger.exception("Celery automation task failed for user %s", user_id)
        raise self.retry(exc=exc, countdown=30)
    finally:
        db.close()


@celery_app.task(name="app.tasks.workflows.scheduled_job_sync")
def scheduled_job_sync():
    db = SessionLocal()
    try:
        users = db.query(User).filter(User.is_active.is_(True)).all()
        for user in users:
            try:
                asyncio.run(run_career_automation_pipeline(db, user, query=""))
            except Exception as exc:
                logger.warning("Scheduled sync failed for user %s: %s", user.id, exc)
        return {"users_processed": len(users)}
    finally:
        db.close()

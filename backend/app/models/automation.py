from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import new_uuid, utcnow


class AutomationSetting(Base):
    __tablename__ = "automation_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    auto_apply_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_apply_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_confirmed_auto_apply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resume_tailoring_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_review_before_submit: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    min_match_score: Mapped[float] = mapped_column(Float, default=75.0, nullable=False)
    resume_filter_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resume_filter_min_score: Mapped[float] = mapped_column(Float, default=60.0, nullable=False)
    preferred_roles: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_companies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_locations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    work_mode_preference: Mapped[str] = mapped_column(String(50), default="any", nullable=False)
    opportunity_type_preference: Mapped[str] = mapped_column(String(50), default="any", nullable=False)
    min_stipend: Mapped[float | None] = mapped_column(Float, nullable=True)

    max_applications_per_day: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    max_applications_per_week: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    approved_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    approved_companies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    graduation_year_eligibility: Mapped[int | None] = mapped_column(Integer, nullable=True)

    scoring_weights: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {
            "required_skills": 0.35,
            "preferred_skills": 0.15,
            "education_eligibility": 0.20,
            "projects_experience": 0.20,
            "location_preferences": 0.10,
        },
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="automation_setting")


class AutomationLog(Base):
    __tablename__ = "automation_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    run_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    step: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="info", nullable=False)  # info | success | warning | error
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmailConnection(Base):
    __tablename__ = "email_connections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(50), default="gmail", nullable=False)
    email_address: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_access_token: Mapped[str] = mapped_column(Text, default="", nullable=False)
    encrypted_refresh_token: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="email_connections")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="info", nullable=False)  # deadline | interview | assessment | automation | email | info
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    action_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="notifications")

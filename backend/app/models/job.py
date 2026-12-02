from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import new_uuid, utcnow


class JobSource(Base):
    __tablename__ = "job_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="general_portal", nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), default="api", nullable=False)
    search_method: Mapped[str] = mapped_column(String(50), default="direct_search_link", nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    direct_search_url_template: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    api_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reliability_level: Mapped[str] = mapped_column(String(40), default="high", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_auto_apply_permitted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    jobs: Mapped[list["Job"]] = relationship(back_populates="source")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("job_sources.id", ondelete="SET NULL"), index=True, nullable=True)
    external_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    dedup_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    title: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    company: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    required_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    eligibility_criteria: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    minimum_qualification: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    graduation_year_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    graduation_year_max: Mapped[int | None] = mapped_column(Integer, nullable=True)

    location: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="", index=True, nullable=False)
    state: Mapped[str] = mapped_column(String(120), default="", index=True, nullable=False)
    city: Mapped[str] = mapped_column(String(120), default="", index=True, nullable=False)
    is_india_verified: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    company_logo: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    job_category: Mapped[str] = mapped_column(String(80), default="Technology", index=True, nullable=False)
    work_mode: Mapped[str] = mapped_column(String(50), default="onsite", nullable=False)
    opportunity_type: Mapped[str] = mapped_column(String(50), default="internship", nullable=False)
    required_experience: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    internship_duration: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    compensation: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    stipend_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)

    application_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), default="direct", nullable=False)
    aggregator_provider: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    original_board: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(50), default="verified", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_expired: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)

    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    source: Mapped["JobSource | None"] = relationship(back_populates="jobs")
    job_skills: Mapped[list["JobSkill"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    source_links: Mapped[list["JobSourceLink"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    matches: Mapped[list["JobMatch"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class JobSourceLink(Base):
    __tablename__ = "job_source_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    is_official: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="source_links")

    __table_args__ = (UniqueConstraint("job_id", "source_name", name="uq_job_source_links_job_source"),)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="Technology", nullable=False)
    careers_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    ats_provider: Mapped[str] = mapped_column(String(60), default="direct", nullable=False)  # greenhouse | lever | direct
    ats_slug: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class JobSearchHistory(Base):
    __tablename__ = "job_search_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    query: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    sources_checked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sources_succeeded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sources_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    opportunities_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matched_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    india_verified_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    internships_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fresher_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source_statuses: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class JobSearchTask(Base):
    __tablename__ = "job_search_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="completed", nullable=False)  # running | completed | failed
    query: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    sources_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sources_succeeded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sources_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JobSkill(Base):
    __tablename__ = "job_skills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    skill_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="job_skills")


class JobMatch(Base):
    __tablename__ = "job_matches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    resume_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)

    overall_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="Low Match", nullable=False)
    eligibility_status: Mapped[str] = mapped_column(String(30), default="ELIGIBLE", nullable=False)  # ELIGIBLE | INELIGIBLE | NEEDS_REVIEW
    ineligibility_reasons: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    matched_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    missing_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    why_matches: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    why_not_matches: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    resume_suggestions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    job: Mapped["Job"] = relationship(back_populates="matches")

    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_job_matches_user_job"),
        Index("ix_job_matches_user_score", "user_id", "overall_score"),
    )

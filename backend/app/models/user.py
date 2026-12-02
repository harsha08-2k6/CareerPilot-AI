import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    resumes: Mapped[list["Resume"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    applications: Mapped[list["Application"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    automation_setting: Mapped["AutomationSetting"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    email_connections: Mapped[list["EmailConnection"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    # Section 1: Personal Information
    full_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    professional_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    alternate_phone: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    headline: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    location: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    current_city: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="India", nullable=False)
    current_address: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    linkedin_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    github_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    portfolio_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    website_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    photo_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    other_links: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # Section 2: Career Objective & Preferences
    career_objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    current_degree: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    specialization: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    education_status: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    college: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    preferred_roles: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_industries: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_locations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    work_mode_preference: Mapped[str] = mapped_column(String(50), default="any", nullable=False)
    opportunity_types: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    availability: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    expected_stipend: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    expected_salary: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    expected_stipend_salary: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    earliest_joining_date: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    notice_period: Mapped[str] = mapped_column(String(80), default="", nullable=False)

    # Section 10: Additional Information
    work_authorization_india: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    willing_to_relocate_india: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    willing_to_travel: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preferred_employment_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    languages_known: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    communication_skills: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    soft_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    extracurricular_activities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # Legacy JSON fields + Master Resume config
    work_experience: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    achievements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    master_resume_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_verified_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="profile")
    education_items: Mapped[list["Education"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    skills: Mapped[list["Skill"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    projects: Mapped[list["Project"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    coding_profiles: Mapped[list["CodingProfile"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    certifications: Mapped[list["Certification"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    work_experience_items: Mapped[list["WorkExperience"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    achievement_items: Mapped[list["Achievement"]] = relationship(back_populates="profile", cascade="all, delete-orphan")


class Education(Base):
    __tablename__ = "education"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    institution: Mapped[str] = mapped_column(String(255), nullable=False)
    degree: Mapped[str] = mapped_column(String(255), nullable=False)
    field_of_study: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    specialization: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    education_level: Mapped[str] = mapped_column(String(80), default="Undergraduate", nullable=False)
    start_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Pursuing", nullable=False)  # Pursuing | Completed
    gpa_or_percentage: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    grading_scale: Mapped[str] = mapped_column(String(40), default="10.0 CGPA", nullable=False)
    relevant_coursework: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    academic_achievements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="education_items")


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Other Skills", nullable=False)
    proficiency: Mapped[str] = mapped_column(String(50), default="Intermediate", nullable=False)
    experience_duration: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    last_used: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="skills")

    __table_args__ = (Index("ix_skills_profile_name", "profile_id", "name"),)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    problem_statement: Mapped[str] = mapped_column(Text, default="", nullable=False)
    solution: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bullets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    key_features: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    tech_stack: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    user_role: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    project_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    live_demo_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Software / Security", nullable=False)
    achievements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    start_date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    end_date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="projects")


class CodingProfile(Base):
    __tablename__ = "coding_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    platform: Mapped[str] = mapped_column(String(80), nullable=False)
    username: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    profile_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    rating: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    global_rank: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    problems_solved: Mapped[int | None] = mapped_column(Integer, nullable=True)
    labs_completed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    badges: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    data_source: Mapped[str] = mapped_column(String(40), default="user_provided", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="coding_profiles")


class Certification(Base):
    __tablename__ = "certifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    issuer: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    issue_date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    expiration_date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    credential_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    credential_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="certifications")


class WorkExperience(Base):
    __tablename__ = "work_experiences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    employment_type: Mapped[str] = mapped_column(String(80), default="Internship", nullable=False)
    location: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    start_date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    end_date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    responsibilities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    technologies_used: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    achievements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Completed", nullable=False)
    company_website: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="work_experience_items")


class Achievement(Base):
    __tablename__ = "achievements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Hackathon", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    organization: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    date: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verification_link: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="achievement_items")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    resource_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

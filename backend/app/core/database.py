from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings

settings = get_settings()

connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False, "timeout": 30}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_columns() -> None:
    """Safely add new columns to existing databases without deleting existing data."""
    inspector = inspect(engine)
    table_updates = {
        "jobs": {
            "country": "VARCHAR(80) NOT NULL DEFAULT ''",
            "state": "VARCHAR(120) NOT NULL DEFAULT ''",
            "city": "VARCHAR(120) NOT NULL DEFAULT ''",
            "is_india_verified": "BOOLEAN NOT NULL DEFAULT 0",
            "company_logo": "VARCHAR(500) NOT NULL DEFAULT ''",
            "job_category": "VARCHAR(80) NOT NULL DEFAULT 'Technology'",
            "required_experience": "VARCHAR(120) NOT NULL DEFAULT ''",
            "internship_duration": "VARCHAR(80) NOT NULL DEFAULT ''",
            "last_verified_at": "DATETIME",
            "aggregator_provider": "VARCHAR(120) NOT NULL DEFAULT ''",
            "original_board": "VARCHAR(120) NOT NULL DEFAULT ''",
        },
        "job_search_history": {
            "sources_succeeded": "INTEGER NOT NULL DEFAULT 0",
            "sources_failed": "INTEGER NOT NULL DEFAULT 0",
            "source_statuses": "TEXT NOT NULL DEFAULT '[]'",
        },
        "automation_settings": {
            "resume_filter_enabled": "BOOLEAN NOT NULL DEFAULT 0",
            "resume_filter_min_score": "FLOAT NOT NULL DEFAULT 60.0",
        },
        "job_sources": {
            "category": "VARCHAR(80) NOT NULL DEFAULT 'general_portal'",
            "search_method": "VARCHAR(50) NOT NULL DEFAULT 'direct_search_link'",
            "direct_search_url_template": "VARCHAR(1000) NOT NULL DEFAULT ''",
            "api_available": "BOOLEAN NOT NULL DEFAULT 0",
            "reliability_level": "VARCHAR(40) NOT NULL DEFAULT 'high'",
            "last_error": "TEXT NOT NULL DEFAULT ''",
        },
        "candidate_profiles": {
            "professional_name": "VARCHAR(255) NOT NULL DEFAULT ''",
            "alternate_phone": "VARCHAR(50) NOT NULL DEFAULT ''",
            "current_city": "VARCHAR(120) NOT NULL DEFAULT ''",
            "state": "VARCHAR(120) NOT NULL DEFAULT ''",
            "country": "VARCHAR(80) NOT NULL DEFAULT 'India'",
            "current_address": "VARCHAR(500) NOT NULL DEFAULT ''",
            "website_url": "VARCHAR(500) NOT NULL DEFAULT ''",
            "photo_url": "VARCHAR(500) NOT NULL DEFAULT ''",
            "career_objective": "TEXT NOT NULL DEFAULT ''",
            "specialization": "VARCHAR(255) NOT NULL DEFAULT ''",
            "education_status": "VARCHAR(120) NOT NULL DEFAULT ''",
            "preferred_industries": "TEXT NOT NULL DEFAULT '[]'",
            "expected_stipend": "VARCHAR(120) NOT NULL DEFAULT ''",
            "expected_salary": "VARCHAR(120) NOT NULL DEFAULT ''",
            "work_authorization_india": "VARCHAR(120) NOT NULL DEFAULT ''",
            "willing_to_relocate_india": "BOOLEAN NOT NULL DEFAULT 1",
            "willing_to_travel": "BOOLEAN NOT NULL DEFAULT 0",
            "expected_stipend_salary": "VARCHAR(120) NOT NULL DEFAULT ''",
            "earliest_joining_date": "VARCHAR(80) NOT NULL DEFAULT ''",
            "notice_period": "VARCHAR(80) NOT NULL DEFAULT ''",
            "preferred_employment_type": "VARCHAR(80) NOT NULL DEFAULT ''",
            "languages_known": "TEXT NOT NULL DEFAULT '[]'",
            "communication_skills": "VARCHAR(255) NOT NULL DEFAULT ''",
            "soft_skills": "TEXT NOT NULL DEFAULT '[]'",
            "extracurricular_activities": "TEXT NOT NULL DEFAULT '[]'",
            "master_resume_config": "TEXT NOT NULL DEFAULT '{}'",
        },
        "education": {
            "specialization": "VARCHAR(255) NOT NULL DEFAULT ''",
            "education_level": "VARCHAR(80) NOT NULL DEFAULT 'Undergraduate'",
            "status": "VARCHAR(40) NOT NULL DEFAULT 'Pursuing'",
            "grading_scale": "VARCHAR(40) NOT NULL DEFAULT '10.0 CGPA'",
            "relevant_coursework": "TEXT NOT NULL DEFAULT '[]'",
            "academic_achievements": "TEXT NOT NULL DEFAULT '[]'",
        },
        "skills": {
            "experience_duration": "VARCHAR(60) NOT NULL DEFAULT ''",
            "last_used": "VARCHAR(60) NOT NULL DEFAULT ''",
        },
        "projects": {
            "problem_statement": "TEXT NOT NULL DEFAULT ''",
            "solution": "TEXT NOT NULL DEFAULT ''",
            "key_features": "TEXT NOT NULL DEFAULT '[]'",
            "user_role": "VARCHAR(120) NOT NULL DEFAULT ''",
            "live_demo_url": "VARCHAR(500) NOT NULL DEFAULT ''",
            "category": "VARCHAR(80) NOT NULL DEFAULT 'Software / Security'",
            "achievements": "TEXT NOT NULL DEFAULT '[]'",
            "is_featured": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "certifications": {
            "expiration_date": "VARCHAR(50) NOT NULL DEFAULT ''",
            "credential_id": "VARCHAR(120) NOT NULL DEFAULT ''",
            "description": "TEXT NOT NULL DEFAULT ''",
        },
        "applications": {
            "portal_name": "VARCHAR(120) NOT NULL DEFAULT ''",
            "application_form_data": "TEXT NOT NULL DEFAULT '{}'",
        },
    }
    with engine.begin() as conn:
        for table_name, cols in table_updates.items():
            if not inspector.has_table(table_name):
                continue
            existing = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_def in cols.items():
                if col_name not in existing:
                    if settings.DATABASE_URL.startswith("postgresql"):
                        if "BOOLEAN" in col_def:
                            col_def = col_def.replace("DEFAULT 0", "DEFAULT FALSE").replace("DEFAULT 1", "DEFAULT TRUE")
                        if col_def == "DATETIME":
                            col_def = "TIMESTAMP"
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))

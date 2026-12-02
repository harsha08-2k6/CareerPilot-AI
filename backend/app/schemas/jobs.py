from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class JobSearchRequest(BaseModel):
    query: str = ""
    queries: Optional[List[str]] = None
    sources: Optional[List[str]] = None
    include_demo: bool = False
    india_only: bool = True
    force_refresh: bool = False
    only_new: bool = False
    limit_per_source: int = Field(default=250, ge=1, le=500)


class JobMatchResponse(BaseModel):
    id: str
    job_id: str
    overall_score: float
    category: str
    eligibility_status: str
    ineligibility_reasons: List[str]
    score_breakdown: Dict[str, Any]
    matched_skills: List[str]
    missing_skills: List[str]
    why_matches: List[str]
    why_not_matches: List[str]
    resume_suggestions: List[str]
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobSourceLinkResponse(BaseModel):
    id: str
    source_name: str
    source_url: str
    external_id: str
    is_official: bool
    last_verified_at: datetime

    model_config = {"from_attributes": True}


class JobSourceResponse(BaseModel):
    id: str
    name: str
    display_name: str
    category: str
    source_type: str
    search_method: str
    base_url: str
    direct_search_url: str = ""
    api_available: bool
    reliability_level: str
    is_active: bool
    last_synced_at: Optional[datetime]
    last_error: str

    model_config = {"from_attributes": True}


class JobSourceToggle(BaseModel):
    is_active: bool


class JobSearchHistoryResponse(BaseModel):
    id: str
    query: str
    sources_checked: int
    sources_succeeded: int = 0
    sources_failed: int = 0
    opportunities_found: int
    matched_count: int
    india_verified_count: int
    internships_count: int
    fresher_count: int
    source_statuses: List[Dict[str, Any]] = Field(default_factory=list)
    summary_text: str
    created_at: datetime

    model_config = {"from_attributes": True}


class JobResponse(BaseModel):
    id: str
    title: str
    company: str
    company_logo: str = ""
    job_category: str = "Technology"
    description: str
    required_skills: List[str]
    preferred_skills: List[str]
    minimum_qualification: str
    graduation_year_min: Optional[int]
    graduation_year_max: Optional[int]
    location: str
    country: str = ""
    state: str = ""
    city: str = ""
    is_india_verified: bool = False
    work_mode: str
    opportunity_type: str
    required_experience: str = ""
    internship_duration: str = ""
    compensation: str
    stipend_numeric: Optional[float]
    application_url: str
    source_name: str
    aggregator_provider: str = ""
    original_board: str = ""
    verification_status: str
    is_demo: bool
    is_expired: bool
    posted_at: Optional[datetime]
    deadline_at: Optional[datetime]
    last_verified_at: Optional[datetime] = None
    created_at: datetime
    source_links: List[JobSourceLinkResponse] = Field(default_factory=list)
    match: Optional[JobMatchResponse] = None

    model_config = {"from_attributes": True}


class JobBrowseResponse(BaseModel):
    items: List[JobResponse]
    total: int
    limit: int
    offset: int
    has_more: bool

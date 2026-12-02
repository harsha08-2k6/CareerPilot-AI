from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AutomationSettingsUpdate(BaseModel):
    auto_apply_enabled: Optional[bool] = None
    auto_apply_paused: Optional[bool] = None
    has_confirmed_auto_apply: Optional[bool] = None
    resume_tailoring_enabled: Optional[bool] = None
    require_review_before_submit: Optional[bool] = None
    min_match_score: Optional[float] = Field(default=None, ge=0, le=100)
    resume_filter_enabled: Optional[bool] = None
    resume_filter_min_score: Optional[float] = Field(default=None, ge=0, le=100)
    preferred_roles: Optional[List[str]] = None
    preferred_companies: Optional[List[str]] = None
    preferred_locations: Optional[List[str]] = None
    work_mode_preference: Optional[str] = None
    opportunity_type_preference: Optional[str] = None
    min_stipend: Optional[float] = None
    max_applications_per_day: Optional[int] = Field(default=None, ge=1, le=50)
    max_applications_per_week: Optional[int] = Field(default=None, ge=1, le=200)
    approved_sources: Optional[List[str]] = None
    approved_companies: Optional[List[str]] = None
    graduation_year_eligibility: Optional[int] = None
    scoring_weights: Optional[Dict[str, float]] = None


class AutomationSettingsResponse(BaseModel):
    id: str
    user_id: str
    auto_apply_enabled: bool
    auto_apply_paused: bool
    has_confirmed_auto_apply: bool
    resume_tailoring_enabled: bool
    require_review_before_submit: bool
    min_match_score: float
    resume_filter_enabled: bool = False
    resume_filter_min_score: float = 60.0
    preferred_roles: List[str]
    preferred_companies: List[str]
    preferred_locations: List[str]
    work_mode_preference: str
    opportunity_type_preference: str
    min_stipend: Optional[float]
    max_applications_per_day: int
    max_applications_per_week: int
    approved_sources: List[str]
    approved_companies: List[str]
    graduation_year_eligibility: Optional[int]
    scoring_weights: Dict[str, float]
    updated_at: datetime

    model_config = {"from_attributes": True}


class AutomationStartRequest(BaseModel):
    query: str = ""


class AutomationLogResponse(BaseModel):
    id: str
    run_id: str
    step: str
    status: str
    message: str
    details: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}

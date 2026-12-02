from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

VALID_APPLICATION_STATUSES = [
    "Saved",
    "Discovered",
    "Recommended",
    "Resume Ready",
    "Ready to Apply",
    "Awaiting Approval",
    "Applied",
    "Assessment",
    "Interview",
    "Offer",
    "Rejected",
    "Withdrawn",
    "Expired",
]


class ApplicationCreate(BaseModel):
    job_id: str
    application_mode: str = "assisted"
    resume_version_id: Optional[str] = None
    notes: str = ""


class ApplicationAnswerItem(BaseModel):
    id: str
    question: str
    answer: str
    needs_user_input: bool
    is_sensitive: bool
    is_verified: bool

    model_config = {"from_attributes": True}


class ApplicationEventItem(BaseModel):
    id: str
    event_type: str
    title: str
    details: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class ApplicationStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None
    interview_date: Optional[datetime] = None
    assessment_deadline: Optional[datetime] = None
    recruiter_contact: Optional[str] = None
    next_follow_up_date: Optional[datetime] = None


class ApplicationAnswerUpdate(BaseModel):
    answer_id: str
    answer: str


class ApplicationSubmitRequest(BaseModel):
    confirm_manual_submission: bool = False
    external_application_id: Optional[str] = None


class ApplicationFormDataUpdate(BaseModel):
    form_data: Dict[str, Any]
    save_to_profile: bool = True


class ApplicationSubmissionLogItem(BaseModel):
    id: str
    portal_name: str
    method_used: str
    status: str
    confirmation_id: str
    message: str
    details: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class ApplicationResponse(BaseModel):
    id: str
    user_id: str
    job_id: str
    resume_version_id: Optional[str]
    status: str
    application_mode: str
    portal_name: str = ""
    external_application_id: str
    application_url: str
    application_form_data: Dict[str, Any] = Field(default_factory=dict)
    match_score: Optional[float]
    applied_at: Optional[datetime]
    assessment_deadline: Optional[datetime]
    interview_date: Optional[datetime]
    next_follow_up_date: Optional[datetime]
    recruiter_contact: str
    notes: str
    submission_confirmed: bool
    created_at: datetime
    updated_at: datetime
    job_title: str = ""
    company: str = ""
    location: str = ""
    portal_compatibility: Dict[str, Any] = Field(default_factory=dict)
    answers: List[ApplicationAnswerItem] = Field(default_factory=list)
    events: List[ApplicationEventItem] = Field(default_factory=list)
    submission_logs: List[ApplicationSubmissionLogItem] = Field(default_factory=list)

    model_config = {"from_attributes": True}

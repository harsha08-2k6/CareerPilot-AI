from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ATSImproveRequest(BaseModel):
    resume_content: Dict[str, Any]
    job_description: str = Field(..., min_length=20)
    selected_instructions: List[str] = Field(default_factory=list)
    job_title: str = ""
    company: str = ""


class ATSDownloadRequest(BaseModel):
    content: Dict[str, Any]
    format: str = Field(default="pdf", pattern="^(pdf|docx)$")
    filename_stem: str = "improved_ats_resume"


class ATSHistoryResponse(BaseModel):
    id: str
    job_id: Optional[str] = None
    job_title: str
    company: str
    resume_filename: str
    ats_score: float
    status_label: str
    category_scores: Dict[str, Any]
    matched_keywords: List[str]
    missing_keywords: List[str]
    suggested_keywords: List[str]
    issues: List[Dict[str, Any]]
    recommendations: List[Dict[str, Any]]
    analysis_summary: str
    created_at: datetime

    model_config = {"from_attributes": True}

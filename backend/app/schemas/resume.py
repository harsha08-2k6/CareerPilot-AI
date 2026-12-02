from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ResumeResponse(BaseModel):
    id: str
    user_id: str
    title: str
    category: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    raw_text: str
    parsed_data: Dict[str, Any]
    is_primary: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ResumeAnalyzeRequest(BaseModel):
    resume_id: str
    sync_to_profile: bool = True


class ResumeTailorRequest(BaseModel):
    resume_id: str
    job_id: str
    version_name: Optional[str] = None


class ResumeVersionUpdate(BaseModel):
    tailored_content: Optional[Dict[str, Any]] = None
    accepted_changes: Optional[Dict[str, bool]] = None
    is_verified: Optional[bool] = None


class ResumeVersionResponse(BaseModel):
    id: str
    user_id: str
    base_resume_id: str
    job_id: Optional[str]
    version_name: str
    original_content: Dict[str, Any]
    tailored_content: Dict[str, Any]
    modifications: List[Dict[str, Any]]
    accepted_changes: Dict[str, Any]
    is_verified: bool
    pdf_path: str
    docx_path: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

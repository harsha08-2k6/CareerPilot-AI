from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EducationItem(BaseModel):
    id: Optional[str] = None
    institution: str
    degree: str
    field_of_study: str = ""
    specialization: str = ""
    education_level: str = "Undergraduate"
    start_year: Optional[int] = None
    graduation_year: Optional[int] = None
    status: str = "Pursuing"
    gpa_or_percentage: str = ""
    grading_scale: str = "10.0 CGPA"
    relevant_coursework: List[str] = Field(default_factory=list)
    academic_achievements: List[str] = Field(default_factory=list)
    is_current: bool = False


class SkillItem(BaseModel):
    id: Optional[str] = None
    name: str
    category: str = "Other Skills"
    proficiency: str = "Intermediate"
    experience_duration: str = ""
    last_used: str = ""
    is_verified: bool = True


class ProjectItem(BaseModel):
    id: Optional[str] = None
    title: str
    description: str = ""
    problem_statement: str = ""
    solution: str = ""
    bullets: List[str] = Field(default_factory=list)
    key_features: List[str] = Field(default_factory=list)
    tech_stack: List[str] = Field(default_factory=list)
    user_role: str = ""
    project_url: str = ""
    live_demo_url: str = ""
    category: str = "Software / Security"
    achievements: List[str] = Field(default_factory=list)
    is_featured: bool = False
    start_date: str = ""
    end_date: str = ""


class CodingProfileItem(BaseModel):
    id: Optional[str] = None
    platform: str
    username: str = ""
    profile_url: str = ""
    rating: str = ""
    global_rank: str = ""
    problems_solved: Optional[int] = None
    labs_completed: Optional[int] = None
    badges: List[str] = Field(default_factory=list)
    data_source: str = "user_provided"


class CertificationItem(BaseModel):
    id: Optional[str] = None
    name: str
    issuer: str = ""
    issue_date: str = ""
    expiration_date: str = ""
    credential_id: str = ""
    credential_url: str = ""
    description: str = ""


class WorkExperienceItem(BaseModel):
    id: Optional[str] = None
    company_name: str
    job_title: str
    employment_type: str = "Internship"
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    is_current: bool = False
    responsibilities: List[str] = Field(default_factory=list)
    technologies_used: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    status: str = "Completed"
    company_website: str = ""


class AchievementItem(BaseModel):
    id: Optional[str] = None
    category: str = "Hackathon"
    title: str
    organization: str = ""
    date: str = ""
    description: str = ""
    verification_link: str = ""


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    professional_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    alternate_phone: Optional[str] = None
    headline: Optional[str] = None
    summary: Optional[str] = None
    location: Optional[str] = None
    current_city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    current_address: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    website_url: Optional[str] = None
    photo_url: Optional[str] = None
    other_links: Optional[List[str]] = None
    career_objective: Optional[str] = None
    current_degree: Optional[str] = None
    specialization: Optional[str] = None
    education_status: Optional[str] = None
    college: Optional[str] = None
    graduation_year: Optional[int] = None
    cgpa: Optional[float] = None
    preferred_roles: Optional[List[str]] = None
    preferred_industries: Optional[List[str]] = None
    preferred_locations: Optional[List[str]] = None
    work_mode_preference: Optional[str] = None
    opportunity_types: Optional[List[str]] = None
    availability: Optional[str] = None
    expected_stipend: Optional[str] = None
    expected_salary: Optional[str] = None
    expected_stipend_salary: Optional[str] = None
    earliest_joining_date: Optional[str] = None
    notice_period: Optional[str] = None
    work_authorization_india: Optional[str] = None
    willing_to_relocate_india: Optional[bool] = None
    willing_to_travel: Optional[bool] = None
    preferred_employment_type: Optional[str] = None
    languages_known: Optional[List[str]] = None
    communication_skills: Optional[str] = None
    soft_skills: Optional[List[str]] = None
    extracurricular_activities: Optional[List[str]] = None
    work_experience: Optional[List[Dict[str, Any]]] = None
    achievements: Optional[List[str]] = None
    master_resume_config: Optional[Dict[str, Any]] = None
    is_verified_by_user: Optional[bool] = None
    education_items: Optional[List[EducationItem]] = None
    skills: Optional[List[SkillItem]] = None
    projects: Optional[List[ProjectItem]] = None
    coding_profiles: Optional[List[CodingProfileItem]] = None
    certifications: Optional[List[CertificationItem]] = None
    work_experience_items: Optional[List[WorkExperienceItem]] = None
    achievement_items: Optional[List[AchievementItem]] = None


class ProfileResponse(BaseModel):
    id: str
    user_id: str
    full_name: str
    professional_name: str = ""
    email: str
    phone: str
    alternate_phone: str = ""
    headline: str
    summary: str
    location: str
    current_city: str = ""
    state: str = ""
    country: str = "India"
    current_address: str = ""
    linkedin_url: str
    github_url: str
    portfolio_url: str
    website_url: str = ""
    photo_url: str = ""
    other_links: List[str]
    career_objective: str = ""
    current_degree: str
    specialization: str = ""
    education_status: str = ""
    college: str
    graduation_year: Optional[int]
    cgpa: Optional[float]
    preferred_roles: List[str]
    preferred_industries: List[str] = Field(default_factory=list)
    preferred_locations: List[str]
    work_mode_preference: str
    opportunity_types: List[str]
    availability: str
    expected_stipend: str = ""
    expected_salary: str = ""
    expected_stipend_salary: str = ""
    earliest_joining_date: str = ""
    notice_period: str = ""
    work_authorization_india: str = ""
    willing_to_relocate_india: bool = True
    willing_to_travel: bool = False
    preferred_employment_type: str = ""
    languages_known: List[str] = Field(default_factory=list)
    communication_skills: str = ""
    soft_skills: List[str] = Field(default_factory=list)
    extracurricular_activities: List[str] = Field(default_factory=list)
    work_experience: List[Dict[str, Any]]
    achievements: List[str]
    master_resume_config: Dict[str, Any] = Field(default_factory=dict)
    is_verified_by_user: bool
    education_items: List[EducationItem] = Field(default_factory=list)
    skills: List[SkillItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    coding_profiles: List[CodingProfileItem] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)
    work_experience_items: List[WorkExperienceItem] = Field(default_factory=list)
    achievement_items: List[AchievementItem] = Field(default_factory=list)
    updated_at: datetime

    model_config = {"from_attributes": True}

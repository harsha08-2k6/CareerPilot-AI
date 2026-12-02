import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class NormalizedJob:
    external_id: str
    title: str
    company: str
    description: str
    application_url: str
    source_name: str
    aggregator_provider: str = ""
    original_board: str = ""
    location: str = ""
    country: str = ""
    state: str = ""
    city: str = ""
    is_india_verified: bool = False
    company_logo: str = ""
    job_category: str = "Technology"
    work_mode: str = "onsite"
    opportunity_type: str = "internship"
    required_experience: str = ""
    internship_duration: str = ""
    compensation: str = ""
    stipend_numeric: Optional[float] = None
    required_skills: List[str] = field(default_factory=list)
    preferred_skills: List[str] = field(default_factory=list)
    minimum_qualification: str = ""
    graduation_year_min: Optional[int] = None
    graduation_year_max: Optional[int] = None
    eligibility_criteria: Dict = field(default_factory=dict)
    posted_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    verification_status: str = "verified"
    is_demo: bool = False

    @property
    def dedup_hash(self) -> str:
        key = f"{self.company.strip().lower()}|{self.title.strip().lower()}|{self.source_name.strip().lower()}|{self.external_id.strip().lower()}"
        return hashlib.sha256(key.encode("utf-8")).hexdigest()


@dataclass
class FetchResult:
    items: List[NormalizedJob]
    pages_retrieved: int = 1
    has_more: bool = False
    total_available: Optional[int] = None
    pagination_note: str = ""
    usage_info: str = ""


class BaseJobSource(ABC):
    name: str
    display_name: str
    source_type: str
    base_url: str
    is_auto_apply_permitted: bool = False
    provider_priority: int = 2  # 1=official_board, 2=broad_aggregator, 3=indian_feed, 4=specialized
    integration_category: str = "aggregator"  # direct_official | aggregator
    refresh_interval_minutes: int = 120

    @abstractmethod
    async def fetch_jobs(self, query: str = "", limit: int = 200) -> List[NormalizedJob]:
        raise NotImplementedError

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 200) -> FetchResult:
        items = await self.fetch_jobs(query=query, limit=limit)
        return FetchResult(items=items, pages_retrieved=1, has_more=False)

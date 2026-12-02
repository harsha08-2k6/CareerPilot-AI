import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, joinedload

from app.ai.matching_engine import ResumeMatchingService
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.integrations.job_sources.connectors import get_registered_sources
from app.integrations.job_sources.query_generator import generate_discovery_queries
from app.integrations.job_sources.registry import REGISTRY_MAP, sync_registry_to_db
from app.models.automation import AutomationSetting
from app.models.job import Job, JobMatch, JobSearchHistory, JobSearchTask, JobSkill, JobSource, JobSourceLink
from app.models.resume import Resume
from app.models.user import CandidateProfile, User
from app.schemas.jobs import (
    JobBrowseResponse,
    JobMatchResponse,
    JobResponse,
    JobSearchHistoryResponse,
    JobSearchRequest,
    JobSourceResponse,
    JobSourceToggle,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["Jobs"])

_search_cache: Dict[str, Tuple[float, list]] = {}
SEARCH_CACHE_TTL_SECONDS = 180.0


def _normalize_title_for_dedup(title: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (title or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _dedup_jobs_for_display(jobs: List[Job]) -> List[Job]:
    """Collapse duplicate job cards (same URL or same company + title + city) for clean display."""
    seen_urls = set()
    seen_keys = set()
    unique: List[Job] = []
    for job in jobs:
        url_key = (job.application_url or "").split("?")[0].rstrip("/").lower()
        title_key = (
            (job.company or "").strip().lower(),
            _normalize_title_for_dedup(job.title),
            (job.city or "").strip().lower(),
        )
        if url_key and url_key in seen_urls:
            continue
        if title_key[0] and title_key[1] and title_key in seen_keys:
            continue
        if url_key:
            seen_urls.add(url_key)
        if title_key[0] and title_key[1]:
            seen_keys.add(title_key)
        unique.append(job)
    return unique


def _is_sqlite_lock_error(exc: OperationalError) -> bool:
    return "locked" in str(exc).lower() or "busy" in str(exc).lower()


def _commit_with_retry(db: Session, max_attempts: int = 3) -> None:
    for attempt in range(max_attempts):
        try:
            db.commit()
            return
        except OperationalError as exc:
            db.rollback()
            if _is_sqlite_lock_error(exc) and attempt < max_attempts - 1:
                time.sleep(0.15 * (attempt + 1))
                continue
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database is temporarily busy. Please retry in a moment.",
            )


def _find_duplicate_job(db: Session, item) -> Optional[Job]:
    by_hash = db.query(Job).filter(Job.dedup_hash == item.dedup_hash).first()
    if by_hash:
        return by_hash
    by_url = db.query(Job).filter(Job.application_url == item.application_url).first()
    if by_url:
        return by_url
    if item.external_id:
        by_ext = (
            db.query(Job)
            .filter(Job.source_name == item.source_name, Job.external_id == item.external_id)
            .first()
        )
        if by_ext:
            return by_ext
    # Cross-source dedup by normalized title + company + city ONLY across different sources,
    # so distinct postings on the same company board with different IDs/URLs stay separate.
    norm_title = _normalize_title_for_dedup(item.title)
    comp_low = (item.company or "").strip().lower()
    candidates = db.query(Job).filter(Job.company.ilike(comp_low)).all()
    for c in candidates:
        if (
            c.source_name != item.source_name
            and _normalize_title_for_dedup(c.title) == norm_title
            and (c.city.lower() == (item.city or "").lower())
        ):
            return c
    return None


def _upsert_source_link(db: Session, job: Job, item, is_official: bool) -> None:
    existing_link = next(
        (
            obj
            for obj in db.new
            if isinstance(obj, JobSourceLink)
            and obj.job_id == job.id
            and obj.source_name == item.source_name
        ),
        None,
    )
    if existing_link is None:
        existing_link = (
            db.query(JobSourceLink)
            .filter(JobSourceLink.job_id == job.id, JobSourceLink.source_name == item.source_name)
            .first()
        )
    now = datetime.now(timezone.utc)
    if existing_link:
        existing_link.source_url = item.application_url
        existing_link.last_verified_at = now
    else:
        db.add(JobSourceLink(
            job_id=job.id,
            source_name=item.source_name,
            source_url=item.application_url,
            external_id=item.external_id,
            is_official=is_official,
            last_verified_at=now,
        ))
    if is_official and item.application_url:
        job.application_url = item.application_url
        job.verification_status = "verified"
    job.last_verified_at = now


def _attach_matches(db: Session, user_id: str, jobs: List[Job]) -> List[JobResponse]:
    job_ids = [j.id for j in jobs]
    matches = {}
    if job_ids:
        rows = db.query(JobMatch).filter(JobMatch.user_id == user_id, JobMatch.job_id.in_(job_ids)).all()
        matches = {m.job_id: m for m in rows}
    result: List[JobResponse] = []
    for job in jobs:
        resp = JobResponse.model_validate(job)
        if job.id in matches:
            resp.match = JobMatchResponse.model_validate(matches[job.id])
        result.append(resp)
    return result


def _filter_jobs_query(
    db: Session,
    q: Optional[str],
    india_only: bool,
    work_mode: Optional[str],
    opportunity_type: Optional[str],
    city: Optional[str],
    state: Optional[str],
    company: Optional[str],
    job_category: Optional[str],
    source: Optional[str],
    min_stipend: Optional[float],
    max_stipend: Optional[float],
    posted_within_days: Optional[int],
    has_deadline: bool,
    fresher_only: bool,
    include_expired: bool,
):
    settings = get_settings()
    query = db.query(Job).options(joinedload(Job.source_links))
    if not settings.DEMO_MODE:
        query = query.filter(Job.is_demo.is_(False))
    if india_only:
        query = query.filter(Job.is_india_verified.is_(True))
    if not include_expired:
        query = query.filter(Job.is_expired.is_(False))
    if work_mode and work_mode != "all":
        query = query.filter(Job.work_mode == work_mode)
    if opportunity_type and opportunity_type != "all":
        query = query.filter(Job.opportunity_type == opportunity_type)
    if source and source != "all":
        query = query.filter(Job.source_name == source)
    if job_category and job_category != "all":
        query = query.filter(Job.job_category == job_category)
    if fresher_only:
        query = query.filter(Job.opportunity_type.in_(["internship", "fresher", "trainee"]))
    if city and city != "all":
        query = query.filter((Job.city.ilike(f"%{city.strip()}%")) | (Job.location.ilike(f"%{city.strip()}%")))
    if state and state != "all":
        query = query.filter(Job.state.ilike(f"%{state.strip()}%"))
    if company:
        query = query.filter(Job.company.ilike(f"%{company.strip()}%"))
    if min_stipend is not None:
        query = query.filter(Job.stipend_numeric.isnot(None), Job.stipend_numeric >= min_stipend)
    if max_stipend is not None:
        query = query.filter(Job.stipend_numeric.isnot(None), Job.stipend_numeric <= max_stipend)
    if posted_within_days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=posted_within_days)
        query = query.filter(Job.posted_at.isnot(None), Job.posted_at >= cutoff)
    if has_deadline:
        query = query.filter(Job.deadline_at.isnot(None))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((Job.title.ilike(like)) | (Job.company.ilike(like)) | (Job.description.ilike(like)))
    return query


@router.get("/sources", response_model=List[JobSourceResponse])
def list_job_sources(
    q: str = Query(default=""),
    category: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sources = sync_registry_to_db(db)
    if category and category != "all":
        sources = [s for s in sources if s.category == category]
    results: List[JobSourceResponse] = []
    for s in sources:
        resp = JobSourceResponse.model_validate(s)
        reg_def = REGISTRY_MAP.get(s.name)
        resp.direct_search_url = reg_def.build_search_url(q) if reg_def else s.base_url
        results.append(resp)
    return results


@router.put("/sources/{source_name}", response_model=JobSourceResponse)
def toggle_job_source(
    source_name: str,
    payload: JobSourceToggle,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sync_registry_to_db(db)
    src = db.query(JobSource).filter(JobSource.name == source_name).first()
    if not src:
        raise HTTPException(status_code=404, detail="Job source not found")
    src.is_active = payload.is_active
    db.commit()
    db.refresh(src)
    resp = JobSourceResponse.model_validate(src)
    reg_def = REGISTRY_MAP.get(src.name)
    resp.direct_search_url = reg_def.build_search_url("") if reg_def else src.base_url
    return resp


@router.get("/search-history", response_model=List[JobSearchHistoryResponse])
def get_search_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(JobSearchHistory)
        .filter(JobSearchHistory.user_id == current_user.id)
        .order_by(JobSearchHistory.created_at.desc())
        .limit(10)
        .all()
    )


@router.get("/diagnostics")
def get_search_diagnostics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return latest search coverage, rejection counts, and sync timestamps for debugging."""
    db_sources = sync_registry_to_db(db)
    latest_history = (
        db.query(JobSearchHistory)
        .filter(JobSearchHistory.user_id == current_user.id)
        .order_by(JobSearchHistory.created_at.desc())
        .first()
    )
    latest_task = (
        db.query(JobSearchTask)
        .filter(JobSearchTask.user_id == current_user.id)
        .order_by(JobSearchTask.created_at.desc())
        .first()
    )
    settings = get_settings()
    active_q = db.query(Job).filter(Job.is_expired.is_(False), Job.is_india_verified.is_(True))
    if not settings.DEMO_MODE:
        active_q = active_q.filter(Job.is_demo.is_(False))
    total_active_india = active_q.count()

    source_coverage = []
    history_status_map = {}
    if latest_history and isinstance(latest_history.source_statuses, list):
        history_status_map = {s.get("name"): s for s in latest_history.source_statuses if isinstance(s, dict)}

    for src in db_sources:
        hist = history_status_map.get(src.name)
        if hist:
            source_coverage.append(hist)
        elif not src.is_active:
            source_coverage.append({
                "name": src.name,
                "display_name": src.display_name,
                "category": src.category,
                "search_method": src.search_method,
                "status": "Not searched (disabled)",
                "count": 0,
                "new_discovered": 0,
                "duplicates": 0,
                "rejected_india": 0,
                "error": "",
            })
        elif src.search_method == "direct_search_link":
            source_coverage.append({
                "name": src.name,
                "display_name": src.display_name,
                "category": src.category,
                "search_method": src.search_method,
                "status": "External search required",
                "count": 0,
                "new_discovered": 0,
                "duplicates": 0,
                "rejected_india": 0,
                "error": "",
            })
        else:
            source_coverage.append({
                "name": src.name,
                "display_name": src.display_name,
                "category": src.category,
                "search_method": src.search_method,
                "status": "Not searched yet",
                "count": 0,
                "new_discovered": 0,
                "duplicates": 0,
                "rejected_india": 0,
                "error": src.last_error or "",
            })

    task_meta = latest_task.result_summary if (latest_task and isinstance(latest_task.result_summary, dict)) else {}
    return {
        "last_successful_sync": latest_history.created_at if latest_history else None,
        "query": latest_history.query if latest_history else "",
        "queries_used": task_meta.get("queries_used", []),
        "total_active_india_jobs": total_active_india,
        "sources_checked": latest_history.sources_checked if latest_history else 0,
        "sources_succeeded": latest_history.sources_succeeded if latest_history else 0,
        "sources_failed": latest_history.sources_failed if latest_history else 0,
        "opportunities_found": latest_history.opportunities_found if latest_history else 0,
        "new_discovered": task_meta.get("discovered", 0),
        "duplicates": task_meta.get("duplicates", 0),
        "rejected_india": task_meta.get("rejected_india", 0),
        "rejected_eligibility": task_meta.get("rejected_eligibility", 0),
        "rejected_resume": task_meta.get("rejected_resume", 0),
        "cache_ttl_seconds": SEARCH_CACHE_TTL_SECONDS,
        "summary_text": latest_history.summary_text if latest_history else "No search run yet.",
        "source_coverage": source_coverage,
    }


@router.get("/browse", response_model=JobBrowseResponse)
def browse_jobs_paginated(
    q: Optional[str] = Query(default=None),
    india_only: bool = Query(default=True),
    resume_filter: bool = Query(default=False),
    min_score: float = Query(default=60.0, ge=0.0, le=100.0),
    work_mode: Optional[str] = Query(default=None),
    opportunity_type: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    company: Optional[str] = Query(default=None),
    job_category: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    skills: Optional[str] = Query(default=None),
    min_stipend: Optional[float] = Query(default=None),
    max_stipend: Optional[float] = Query(default=None),
    posted_within_days: Optional[int] = Query(default=None),
    has_deadline: bool = Query(default=False),
    fresher_only: bool = Query(default=False),
    include_expired: bool = Query(default=False),
    limit: int = Query(default=24, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = _filter_jobs_query(
        db, q, india_only, work_mode, opportunity_type, city, state, company,
        job_category, source, min_stipend, max_stipend, posted_within_days,
        has_deadline, fresher_only, include_expired,
    )
    all_jobs = _dedup_jobs_for_display(query.order_by(Job.created_at.desc()).all())

    if skills:
        skill_terms = [s.strip().lower() for s in skills.split(",") if s.strip()]
        if skill_terms:
            all_jobs = [
                j for j in all_jobs
                if any(
                    term in " ".join(j.required_skills + j.preferred_skills).lower() or term in j.description.lower()
                    for term in skill_terms
                )
            ]

    attached = _attach_matches(db, current_user.id, all_jobs)

    # Apply Resume Match Filter ONLY when enabled by user
    if resume_filter:
        attached = [
            j for j in attached
            if j.match
            and j.match.eligibility_status in {"Eligible", "Possibly eligible"}
            and j.match.overall_score >= min_score
        ]
        attached.sort(key=lambda x: x.match.overall_score if x.match else 0.0, reverse=True)

    total = len(attached)
    page_items = attached[offset: offset + limit]
    return JobBrowseResponse(
        items=page_items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(page_items)) < total,
    )


@router.get("", response_model=List[JobResponse])
def list_jobs(
    q: Optional[str] = Query(default=None),
    india_only: bool = Query(default=True),
    resume_filter: bool = Query(default=False),
    work_mode: Optional[str] = Query(default=None),
    opportunity_type: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    company: Optional[str] = Query(default=None),
    job_category: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    skills: Optional[str] = Query(default=None),
    min_score: Optional[float] = Query(default=None, ge=0.0, le=100.0),
    min_stipend: Optional[float] = Query(default=None),
    max_stipend: Optional[float] = Query(default=None),
    posted_within_days: Optional[int] = Query(default=None),
    has_deadline: bool = Query(default=False),
    fresher_only: bool = Query(default=False),
    include_expired: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = _filter_jobs_query(
        db, q, india_only, work_mode, opportunity_type, city, state, company,
        job_category, source, min_stipend, max_stipend, posted_within_days,
        has_deadline, fresher_only, include_expired,
    )
    jobs = _dedup_jobs_for_display(query.order_by(Job.created_at.desc()).all())

    if skills:
        skill_terms = [s.strip().lower() for s in skills.split(",") if s.strip()]
        if skill_terms:
            jobs = [
                j for j in jobs
                if any(
                    term in " ".join(j.required_skills + j.preferred_skills).lower() or term in j.description.lower()
                    for term in skill_terms
                )
            ]

    attached = _attach_matches(db, current_user.id, jobs)
    if resume_filter:
        threshold = min_score if min_score is not None else 60.0
        attached = [
            j for j in attached
            if j.match and j.match.eligibility_status in {"Eligible", "Possibly eligible"} and j.match.overall_score >= threshold
        ]
    elif min_score is not None:
        attached = [j for j in attached if j.match and j.match.overall_score >= min_score]
    return attached[offset: offset + limit]


@router.get("/recommended", response_model=List[JobResponse])
def recommended_jobs(
    min_score: float = Query(default=60.0, ge=0.0, le=100.0),
    eligible_only: bool = Query(default=True),
    india_only: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    q = (
        db.query(JobMatch, Job)
        .join(Job, Job.id == JobMatch.job_id)
        .options(joinedload(Job.source_links))
        .filter(
            JobMatch.user_id == current_user.id,
            JobMatch.overall_score >= min_score,
            Job.is_expired.is_(False),
        )
    )
    if not settings.DEMO_MODE:
        q = q.filter(Job.is_demo.is_(False))
    if india_only:
        q = q.filter(Job.is_india_verified.is_(True))
    if eligible_only:
        q = q.filter(JobMatch.eligibility_status.in_(["Eligible", "Possibly eligible"]))
    rows = q.order_by(JobMatch.overall_score.desc()).limit(50).all()
    results: List[JobResponse] = []
    for match, job in rows:
        resp = JobResponse.model_validate(job)
        resp.match = JobMatchResponse.model_validate(match)
        results.append(resp)
    return results


@router.post("/search")
async def search_and_discover_jobs(
    payload: JobSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    db_sources = sync_registry_to_db(db)
    active_names = {s.name for s in db_sources if s.is_active}

    include_demo = payload.include_demo and settings.DEMO_MODE
    sources = get_registered_sources(include_demo=include_demo)
    if payload.sources:
        allowed = {s.lower() for s in payload.sources}
        sources = [s for s in sources if s.name.lower() in allowed]
    else:
        sources = [s for s in sources if s.name in active_names or s.name == "demo_board"]

    # Build broad profile-aware queries for diagnostics & multi-query sources
    if payload.queries:
        effective_queries = [q.strip() for q in payload.queries if q and q.strip()]
    else:
        user_profile = (
            db.query(CandidateProfile)
            .options(
                joinedload(CandidateProfile.skills),
                joinedload(CandidateProfile.projects),
                joinedload(CandidateProfile.certifications),
            )
            .filter(CandidateProfile.user_id == current_user.id)
            .first()
        )
        user_resume = (
            db.query(Resume)
            .filter(Resume.user_id == current_user.id)
            .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
            .first()
        )
        effective_queries = generate_discovery_queries(
            user_query=payload.query,
            profile=user_profile,
            resume=user_resume,
        )

    search_started_at = datetime.now(timezone.utc)
    task_rec = JobSearchTask(
        user_id=current_user.id,
        status="running",
        query=payload.query,
        sources_total=len(sources),
    )
    db.add(task_rec)
    _commit_with_retry(db)

    # Stage 1: Fetch from external API adapters (respecting per-provider refresh interval unless force_refresh=True)
    async def fetch_with_cache(src):
        started_at = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        ttl_seconds = max(SEARCH_CACHE_TTL_SECONDS, getattr(src, "refresh_interval_minutes", 3) * 60.0)
        cache_key = f"{src.name}|{payload.query.strip().lower()}|{payload.limit_per_source}"
        cached = None if payload.force_refresh else _search_cache.get(cache_key)
        if cached and (time.time() - cached[0]) < ttl_seconds:
            completed_at = datetime.now(timezone.utc)
            cached_meta = cached[1]
            return {
                "items": cached_meta["items"],
                "pages_retrieved": cached_meta.get("pages_retrieved", 1),
                "has_more": cached_meta.get("has_more", False),
                "total_available": cached_meta.get("total_available"),
                "pagination_note": cached_meta.get("pagination_note", ""),
                "usage_info": cached_meta.get("usage_info", ""),
                "started_at": started_at.isoformat(),
                "completed_at": completed_at.isoformat(),
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "from_cache": True,
            }
        fetch_res = await asyncio.wait_for(
            src.fetch_jobs_with_meta(query=payload.query, limit=payload.limit_per_source),
            timeout=35.0,
        )
        cached_payload = {
            "items": fetch_res.items,
            "pages_retrieved": fetch_res.pages_retrieved,
            "has_more": fetch_res.has_more,
            "total_available": fetch_res.total_available,
            "pagination_note": fetch_res.pagination_note,
            "usage_info": fetch_res.usage_info,
        }
        _search_cache[cache_key] = (time.time(), cached_payload)
        completed_at = datetime.now(timezone.utc)
        return {
            **cached_payload,
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "from_cache": False,
        }

    fetched_batches = await asyncio.gather(
        *(fetch_with_cache(src) for src in sources),
        return_exceptions=True,
    )

    discovered_count = 0
    total_fetched = 0
    total_duplicates = 0
    total_rejected_india = 0
    sources_succeeded = 0
    sources_failed = 0
    source_statuses = []
    now = datetime.now(timezone.utc)
    src_map = {s.name: s for s in db.query(JobSource).all()}

    # Preload dedup & source-link indices in 2 queries to avoid thousands of Postgres round-trips
    existing_jobs_all = db.query(Job).all()
    hash_map = {j.dedup_hash: j for j in existing_jobs_all if j.dedup_hash}
    url_map = {j.application_url: j for j in existing_jobs_all if j.application_url}
    src_ext_map = {(j.source_name, j.external_id): j for j in existing_jobs_all if j.external_id}
    cross_map: Dict[tuple, Job] = {}
    for j in existing_jobs_all:
        ckey = ((j.company or "").strip().lower(), _normalize_title_for_dedup(j.title), (j.city or "").strip().lower())
        if ckey[0] and ckey[1]:
            cross_map.setdefault(ckey, j)
    link_map = {(l.job_id, l.source_name): l for l in db.query(JobSourceLink).all()}

    try:
        for src, batch_result in zip(sources, fetched_batches):
            src_rec = src_map.get(src.name)
            reg_def = REGISTRY_MAP.get(src.name)
            if isinstance(batch_result, Exception):
                sources_failed += 1
                err_msg = str(batch_result)[:300]
                status_label = "Credentials required" if isinstance(batch_result, PermissionError) else "Failed"
                logger.warning("Job source %s failed: %s", src.name, err_msg)
                if src_rec:
                    src_rec.last_error = err_msg
                source_statuses.append({
                    "name": src.name,
                    "display_name": src.display_name,
                    "category": reg_def.category if reg_def else "company_career",
                    "search_method": "api_adapter",
                    "integration_type": "Official career page" if (reg_def and reg_def.reliability_level == "official") else "Automated API",
                    "status": status_label,
                    "count": 0,
                    "raw_results": 0,
                    "valid_jobs": 0,
                    "results_returned": 0,
                    "new_discovered": 0,
                    "duplicates": 0,
                    "rejected_india": 0,
                    "pages_retrieved": 0,
                    "has_more": False,
                    "queries_executed": effective_queries[:5],
                    "pagination_status": "error",
                    "started_at": search_started_at.isoformat(),
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "duration_ms": 0,
                    "from_cache": False,
                    "error": err_msg,
                })
                continue

            batch = batch_result["items"]
            sources_succeeded += 1
            if src_rec:
                src_rec.last_synced_at = now
                src_rec.last_error = ""

            is_official = bool(reg_def and reg_def.reliability_level == "official")
            src_india_count = 0
            src_new_count = 0
            src_dup_count = 0
            src_rejected_india = 0

            for item in batch:
                if payload.india_only and not item.is_india_verified:
                    src_rejected_india += 1
                    total_rejected_india += 1
                    continue
                total_fetched += 1
                src_india_count += 1
                dup = (
                    hash_map.get(item.dedup_hash)
                    or url_map.get(item.application_url)
                    or (src_ext_map.get((item.source_name, item.external_id)) if item.external_id else None)
                )
                if not dup:
                    ckey = ((item.company or "").strip().lower(), _normalize_title_for_dedup(item.title), (item.city or "").strip().lower())
                    cand = cross_map.get(ckey)
                    if cand and cand.source_name != item.source_name:
                        dup = cand

                if dup:
                    src_dup_count += 1
                    total_duplicates += 1
                    if item.description and ("<div>" in (dup.description or "") or "<p>" in (dup.description or "") or "&lt;" in (dup.description or "")):
                        dup.description = item.description
                    existing_l = link_map.get((dup.id, item.source_name))
                    if existing_l:
                        existing_l.source_url = item.application_url
                        existing_l.last_verified_at = now
                    else:
                        new_l = JobSourceLink(
                            job_id=dup.id,
                            source_name=item.source_name,
                            source_url=item.application_url,
                            external_id=item.external_id,
                            is_official=is_official,
                            last_verified_at=now,
                        )
                        db.add(new_l)
                        link_map[(dup.id, item.source_name)] = new_l
                    if is_official and item.application_url:
                        dup.application_url = item.application_url
                        dup.verification_status = "verified"
                    dup.last_verified_at = now
                    continue

                job = Job(
                    source_id=src_rec.id if src_rec else None,
                    external_id=item.external_id,
                    dedup_hash=item.dedup_hash,
                    title=item.title,
                    company=item.company,
                    company_logo=item.company_logo,
                    job_category=item.job_category,
                    description=item.description,
                    required_skills=item.required_skills,
                    preferred_skills=item.preferred_skills,
                    eligibility_criteria=item.eligibility_criteria,
                    minimum_qualification=item.minimum_qualification,
                    graduation_year_min=item.graduation_year_min,
                    graduation_year_max=item.graduation_year_max,
                    location=item.location,
                    country=item.country,
                    state=item.state,
                    city=item.city,
                    is_india_verified=item.is_india_verified,
                    work_mode=item.work_mode,
                    opportunity_type=item.opportunity_type,
                    required_experience=item.required_experience,
                    internship_duration=item.internship_duration,
                    compensation=item.compensation,
                    stipend_numeric=item.stipend_numeric,
                    application_url=item.application_url,
                    source_name=item.source_name,
                    aggregator_provider=item.aggregator_provider,
                    original_board=item.original_board,
                    verification_status=item.verification_status,
                    is_demo=item.is_demo,
                    posted_at=item.posted_at,
                    deadline_at=item.deadline_at,
                    last_verified_at=now,
                )
                db.add(job)
                db.flush()
                hash_map[job.dedup_hash] = job
                url_map[job.application_url] = job
                if job.external_id:
                    src_ext_map[(job.source_name, job.external_id)] = job
                ckey = ((job.company or "").strip().lower(), _normalize_title_for_dedup(job.title), (job.city or "").strip().lower())
                if ckey[0] and ckey[1]:
                    cross_map.setdefault(ckey, job)
                for sk in item.required_skills:
                    db.add(JobSkill(job_id=job.id, skill_name=sk, is_required=True))
                for sk in item.preferred_skills:
                    db.add(JobSkill(job_id=job.id, skill_name=sk, is_required=False))
                new_l = JobSourceLink(
                    job_id=job.id,
                    source_name=item.source_name,
                    source_url=item.application_url,
                    external_id=item.external_id,
                    is_official=is_official,
                    last_verified_at=now,
                )
                db.add(new_l)
                link_map[(job.id, item.source_name)] = new_l
                discovered_count += 1
                src_new_count += 1

            honest_status = (
                "No results"
                if src_india_count == 0
                else ("Partial" if batch_result.get("has_more") else "Working")
            )
            source_statuses.append({
                "name": src.name,
                "display_name": src.display_name,
                "category": reg_def.category if reg_def else "company_career",
                "search_method": "api_adapter",
                "integration_type": "Direct official source" if getattr(src, "integration_category", "") == "direct_official" or is_official else "Aggregator result",
                "status": honest_status,
                "count": src_india_count,
                "raw_results": len(batch),
                "valid_jobs": src_india_count,
                "results_returned": len(batch),
                "new_discovered": src_new_count,
                "duplicates": src_dup_count,
                "rejected_india": src_rejected_india,
                "pages_retrieved": batch_result.get("pages_retrieved", 1),
                "has_more": batch_result.get("has_more", False),
                "total_available": batch_result.get("total_available"),
                "queries_executed": effective_queries[:5],
                "pagination_note": batch_result.get("pagination_note", ""),
                "usage_info": batch_result.get("usage_info", ""),
                "pagination_status": "has_more" if batch_result.get("has_more") else "complete",
                "started_at": batch_result["started_at"],
                "completed_at": batch_result["completed_at"],
                "duration_ms": batch_result["duration_ms"],
                "from_cache": batch_result["from_cache"],
                "error": "",
            })

        # Add coverage entries for direct_search_link and disabled sources
        queried_names = {s.name for s in sources}
        for s in db_sources:
            if s.name in queried_names:
                continue
            if not s.is_active:
                source_statuses.append({
                    "name": s.name,
                    "display_name": s.display_name,
                    "category": s.category,
                    "search_method": s.search_method,
                    "integration_type": "External link only" if s.search_method == "direct_search_link" else "Automated API",
                    "status": "Not searched",
                    "count": 0,
                    "raw_results": 0,
                    "valid_jobs": 0,
                    "results_returned": 0,
                    "new_discovered": 0,
                    "duplicates": 0,
                    "rejected_india": 0,
                    "pagination_status": "not_applicable",
                    "error": "",
                })
            elif s.search_method == "direct_search_link":
                source_statuses.append({
                    "name": s.name,
                    "display_name": s.display_name,
                    "category": s.category,
                    "search_method": s.search_method,
                    "integration_type": "External link only",
                    "status": "External link only",
                    "count": 0,
                    "raw_results": 0,
                    "valid_jobs": 0,
                    "results_returned": 0,
                    "new_discovered": 0,
                    "duplicates": 0,
                    "rejected_india": 0,
                    "pagination_status": "external_link",
                    "error": "",
                })
            else:
                source_statuses.append({
                    "name": s.name,
                    "display_name": s.display_name,
                    "category": s.category,
                    "search_method": s.search_method,
                    "status": "Not searched",
                    "count": 0,
                    "results_returned": 0,
                    "new_discovered": 0,
                    "duplicates": 0,
                    "rejected_india": 0,
                    "pagination_status": "skipped",
                    "error": "",
                })

        # Detect expired jobs
        active_jobs = db.query(Job).filter(Job.is_expired.is_(False), Job.deadline_at.isnot(None)).all()
        for aj in active_jobs:
            if aj.deadline_at and aj.deadline_at.replace(tzinfo=timezone.utc) < now:
                aj.is_expired = True

        _commit_with_retry(db)
    except HTTPException:
        raise
    except OperationalError as exc:
        db.rollback()
        logger.error("Database operational error during job discovery: %s", exc)
        raise HTTPException(status_code=503, detail="Database is temporarily busy. Please retry.")
    except Exception as exc:
        db.rollback()
        logger.exception("Unexpected error saving discovered jobs: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to save discovered jobs.")

    # Stage 2: Resume Matching (independent of Stage 1 discovery; only score unmatched jobs for speed)
    matched_count = await _match_user_jobs(db, current_user, only_unmatched=True)

    active_q = db.query(Job).filter(Job.is_expired.is_(False), Job.is_india_verified.is_(True))
    if not settings.DEMO_MODE:
        active_q = active_q.filter(Job.is_demo.is_(False))
    india_jobs = active_q.all()
    india_verified_count = len(india_jobs)
    internships_count = sum(1 for j in india_jobs if j.opportunity_type == "internship")
    fresher_count = sum(1 for j in india_jobs if j.opportunity_type in {"fresher", "trainee", "full_time"})
    resume_matched_count = (
        db.query(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .filter(
            JobMatch.user_id == current_user.id,
            JobMatch.overall_score >= 60.0,
            JobMatch.eligibility_status.in_(["Eligible", "Possibly eligible"]),
            Job.is_expired.is_(False),
            Job.is_india_verified.is_(True),
        )
        .count()
    )

    rejected_eligibility = (
        db.query(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .filter(
            JobMatch.user_id == current_user.id,
            JobMatch.eligibility_status == "Not eligible",
            Job.is_expired.is_(False),
            Job.is_india_verified.is_(True),
        )
        .count()
    )
    rejected_resume = max(0, india_verified_count - resume_matched_count)

    summary_text = (
        f"Searched {len(sources)} automated sources ({sources_succeeded} succeeded, {sources_failed} unavailable/auth required). "
        f"Found {total_fetched} India listings ({discovered_count} new, {total_duplicates} duplicates). "
        f"{india_verified_count} total active India-verified jobs ({internships_count} internships, {fresher_count} fresher/full-time), "
        f"{resume_matched_count} matching your resume (60%+)."
    )

    completed_at = datetime.now(timezone.utc)
    task_rec.status = "completed"
    task_rec.sources_succeeded = sources_succeeded
    task_rec.sources_failed = sources_failed
    task_rec.completed_at = completed_at
    task_rec.result_summary = {
        "summary_text": summary_text,
        "discovered": discovered_count,
        "duplicates": total_duplicates,
        "rejected_india": total_rejected_india,
        "rejected_eligibility": rejected_eligibility,
        "rejected_resume": rejected_resume,
        "queries_used": effective_queries,
    }

    db.add(JobSearchHistory(
        user_id=current_user.id,
        query=payload.query,
        sources_checked=len(sources),
        sources_succeeded=sources_succeeded,
        sources_failed=sources_failed,
        opportunities_found=total_fetched,
        matched_count=resume_matched_count,
        india_verified_count=india_verified_count,
        internships_count=internships_count,
        fresher_count=fresher_count,
        source_statuses=source_statuses,
        summary_text=summary_text,
    ))
    _commit_with_retry(db)

    direct_links = [
        {
            "name": s.name,
            "display_name": s.display_name,
            "category": s.category,
            "url": REGISTRY_MAP[s.name].build_search_url(payload.query) if s.name in REGISTRY_MAP else s.base_url,
        }
        for s in db_sources
        if s.is_active and s.search_method == "direct_search_link"
    ]

    return {
        "discovered": discovered_count,
        "matched": matched_count,
        "sources_checked": len(sources),
        "sources_succeeded": sources_succeeded,
        "sources_failed": sources_failed,
        "opportunities_found": total_fetched,
        "india_verified_count": india_verified_count,
        "internships_count": internships_count,
        "fresher_count": fresher_count,
        "resume_matched_count": resume_matched_count,
        "source_statuses": source_statuses,
        "summary_text": summary_text,
        "sources_queried": [s.name for s in sources],
        "direct_search_links": direct_links,
        "queries_used": effective_queries,
        "last_successful_sync": completed_at.isoformat(),
        "diagnostics": {
            "search_started_at": search_started_at.isoformat(),
            "search_completed_at": completed_at.isoformat(),
            "queries_used": effective_queries,
            "results_returned": total_fetched,
            "new_discovered": discovered_count,
            "duplicates": total_duplicates,
            "rejected_india": total_rejected_india,
            "rejected_eligibility": rejected_eligibility,
            "rejected_resume": rejected_resume,
            "cache_ttl_seconds": SEARCH_CACHE_TTL_SECONDS,
            "source_coverage": source_statuses,
        },
    }


async def _match_user_jobs(
    db: Session,
    user: User,
    job_ids: Optional[List[str]] = None,
    only_unmatched: bool = False,
) -> int:
    profile = (
        db.query(CandidateProfile)
        .options(
            joinedload(CandidateProfile.skills),
            joinedload(CandidateProfile.projects),
            joinedload(CandidateProfile.education_items),
            joinedload(CandidateProfile.certifications),
            joinedload(CandidateProfile.coding_profiles),
            joinedload(CandidateProfile.work_experience_items),
            joinedload(CandidateProfile.achievement_items),
        )
        .filter(CandidateProfile.user_id == user.id)
        .first()
    )
    if not profile:
        return 0

    resume = (
        db.query(Resume)
        .filter(Resume.user_id == user.id)
        .order_by(Resume.is_primary.desc(), Resume.created_at.desc())
        .first()
    )
    auto_setting = db.query(AutomationSetting).filter(AutomationSetting.user_id == user.id).first()
    weights = auto_setting.scoring_weights if auto_setting else None

    settings = get_settings()
    q = db.query(Job).filter(Job.is_expired.is_(False))
    if not settings.DEMO_MODE:
        q = q.filter(Job.is_demo.is_(False))
    if job_ids:
        q = q.filter(Job.id.in_(job_ids))
    jobs = q.all()

    existing_map = {
        m.job_id: m
        for m in db.query(JobMatch).filter(JobMatch.user_id == user.id).all()
    }
    if only_unmatched and not job_ids:
        jobs = [j for j in jobs if j.id not in existing_map]

    matcher = ResumeMatchingService()
    computed = []
    for job in jobs:
        res = await matcher.match_job(profile, job, resume=resume, weights=weights)
        computed.append((job.id, res))

    for job_id, res in computed:
        existing = existing_map.get(job_id)
        if existing:
            for k, v in res.items():
                setattr(existing, k, v)
            existing.resume_id = resume.id if resume else None
        else:
            db.add(JobMatch(user_id=user.id, job_id=job_id, resume_id=resume.id if resume else None, **res))
    _commit_with_retry(db)
    return len(computed)


@router.post("/match-all")
async def match_all_jobs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    matched = await _match_user_jobs(db, current_user)
    return {"matched": matched}


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).options(joinedload(Job.source_links)).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _attach_matches(db, current_user.id, [job])[0]


@router.post("/{job_id}/match", response_model=JobMatchResponse)
async def match_single_job(job_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    await _match_user_jobs(db, current_user, job_ids=[job_id])
    match = db.query(JobMatch).filter(JobMatch.user_id == current_user.id, JobMatch.job_id == job_id).first()
    return match

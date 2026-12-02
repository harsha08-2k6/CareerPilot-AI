import asyncio
import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import httpx
from bs4 import BeautifulSoup

from app.ai.job_analyzer import JobDescriptionAnalyzer
from app.core.config import get_settings
from app.integrations.job_sources.base import BaseJobSource, FetchResult, NormalizedJob
from app.integrations.job_sources.india_filter import validate_india_location
from app.integrations.job_sources.query_generator import matches_keywords

logger = logging.getLogger(__name__)


async def _get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    max_retries: int = 2,
) -> httpx.Response:
    """GET request with exponential backoff for transient network or 5xx errors (never logs secrets)."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code >= 500 and attempt < max_retries:
                await asyncio.sleep(0.4 * (2 ** attempt))
                continue
            return resp
        except httpx.TransportError as exc:
            last_exc = exc
            if attempt < max_retries:
                await asyncio.sleep(0.4 * (2 ** attempt))
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _strip_html(html_text: str) -> str:
    if not html_text:
        return ""
    unescaped = html.unescape(html.unescape(html_text))
    soup = BeautifulSoup(unescaped, "html.parser")
    text = soup.get_text(separator="\n", strip=True)
    text = text.replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _infer_category(title: str) -> str:
    t = (title or "").lower()
    if any(k in t for k in ("security", "soc", "infosec", "pentest", "appsec", "vulnerability", "forensics", "devsecops", "cyber")):
        return "Cybersecurity"
    if any(k in t for k in ("data", "analytics", "ml", "ai", "machine learning")):
        return "Data & AI"
    if any(k in t for k in ("cloud", "devops", "sre", "infrastructure")):
        return "Cloud & DevOps"
    if any(k in t for k in ("software", "developer", "engineer", "backend", "frontend", "full stack", "java", "python")):
        return "Software Engineering"
    return "Other"


class GreenhouseIndiaSource(BaseJobSource):
    """Official Greenhouse public job board APIs for cybersecurity, MNCs, and Indian startups hiring in India."""

    name = "greenhouse_india"
    display_name = "Official Company Boards (Greenhouse India)"
    source_type = "api"
    base_url = "https://boards-api.greenhouse.io/v1/boards"
    is_auto_apply_permitted = False
    provider_priority = 1
    integration_category = "direct_official"
    refresh_interval_minutes = 60

    BOARDS = [
        ("zscaler", "Zscaler"),
        ("okta", "Okta"),
        ("rubrik", "Rubrik"),
        ("elastic", "Elastic"),
        ("databricks", "Databricks"),
        ("stripe", "Stripe"),
        ("mongodb", "MongoDB"),
        ("coinbase", "Coinbase"),
        ("groww", "Groww"),
        ("airbnb", "Airbnb"),
        ("figma", "Figma"),
        ("gitlab", "GitLab"),
        ("datadog", "Datadog"),
        ("twilio", "Twilio"),
        ("scaleai", "Scale AI"),
    ]

    PRIORITY_KEYWORDS = (
        "intern", "cybersecurity", "security", "soc", "infosec", "appsec",
        "pentest", "vulnerability", "devsecops", "software", "engineer",
        "developer", "data", "ai", "ml", "cloud", "devops", "python", "java",
        "graduate", "trainee", "fresher", "analyst",
    )

    async def fetch_jobs(self, query: str = "", limit: int = 250) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 250) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        candidates = []

        async with httpx.AsyncClient(timeout=12.0) as client:
            async def fetch_board(slug: str, company_name: str):
                try:
                    resp = await client.get(f"{self.base_url}/{slug}/jobs", params={"content": "true"})
                    if resp.status_code != 200:
                        return []
                    return [(slug, company_name, j) for j in resp.json().get("jobs", [])]
                except Exception as exc:
                    logger.warning("Greenhouse board %s fetch failed: %s", slug, repr(exc))
                    return []

            batches = await asyncio.gather(*(fetch_board(s, c) for s, c in self.BOARDS))
            q_low = query.lower().strip()

            for batch in batches:
                for slug, company_name, item in batch:
                    title = item.get("title", "")
                    loc_name = (item.get("location") or {}).get("name", "")
                    val = validate_india_location(loc_name, title=title)
                    if not val.is_india_verified:
                        continue
                    if q_low and not matches_keywords(q_low, title, company_name, loc_name):
                        continue
                    candidates.append((slug, company_name, item, val))

            # Prioritize internships, cybersecurity, and engineering roles first while still discovering broadly
            candidates.sort(
                key=lambda x: (
                    0 if "intern" in x[2].get("title", "").lower() else 1,
                    0 if any(k in x[2].get("title", "").lower() for k in ("security", "cyber", "soc", "infosec", "fresher", "graduate")) else 1,
                    0 if any(k in x[2].get("title", "").lower() for k in self.PRIORITY_KEYWORDS) else 1,
                )
            )
            total_candidates = len(candidates)
            selected = candidates[:limit]
            sem = asyncio.Semaphore(12)

            async def fetch_detail(slug: str, company_name: str, item: dict, val):
                job_id = str(item.get("id", ""))
                desc = _strip_html(item.get("content", ""))
                if not desc:
                    try:
                        async with sem:
                            r = await client.get(f"{self.base_url}/{slug}/jobs/{job_id}")
                        if r.status_code == 200:
                            desc = _strip_html(r.json().get("content", ""))
                    except Exception:
                        desc = item.get("title", "")

                title = item.get("title", "Engineering Role")
                val_full = validate_india_location(val.normalized_location, title=title, description=desc)
                if not val_full.is_india_verified:
                    return None

                analyzed = await analyzer.analyze(title, desc)
                posted = None
                if item.get("updated_at"):
                    try:
                        posted = datetime.fromisoformat(item["updated_at"])
                    except ValueError:
                        posted = None

                return NormalizedJob(
                    external_id=f"{slug}-{job_id}",
                    title=title,
                    company=company_name,
                    description=desc or title,
                    application_url=item.get("absolute_url", f"https://boards.greenhouse.io/{slug}/jobs/{job_id}"),
                    source_name=self.name,
                    location=val_full.normalized_location,
                    country=val_full.country,
                    state=val_full.state,
                    city=val_full.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode="remote" if "remote" in (item.get("location") or {}).get("name", "").lower() else analyzed.get("work_mode", "onsite"),
                    opportunity_type=analyzed.get("opportunity_type", "full_time"),
                    required_experience=analyzed.get("required_experience", ""),
                    internship_duration=analyzed.get("internship_duration", ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    minimum_qualification=analyzed.get("minimum_qualification", ""),
                    graduation_year_min=analyzed.get("graduation_year_min"),
                    graduation_year_max=analyzed.get("graduation_year_max"),
                    posted_at=posted,
                    verification_status="verified",
                    is_demo=False,
                )

            detailed = await asyncio.gather(*(fetch_detail(s, c, it, v) for s, c, it, v in selected))
            items = [j for j in detailed if j is not None]
            return FetchResult(
                items=items,
                pages_retrieved=len(self.BOARDS),
                has_more=total_candidates > limit,
                total_available=total_candidates,
                pagination_note=f"Queried {len(self.BOARDS)} Greenhouse company boards",
            )


class LeverIndiaSource(BaseJobSource):
    """Official Lever public postings API for Indian tech & fintech companies."""

    name = "lever_india"
    display_name = "Official Company Boards (Lever India)"
    source_type = "api"
    base_url = "https://api.lever.co/v0/postings"
    is_auto_apply_permitted = False
    provider_priority = 1
    integration_category = "direct_official"
    refresh_interval_minutes = 60

    BOARDS = [
        ("meesho", "Meesho"),
        ("paytm", "Paytm"),
        ("cred", "CRED"),
        ("spotify", "Spotify"),
        ("zeta", "Zeta"),
    ]

    async def fetch_jobs(self, query: str = "", limit: int = 250) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 250) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        results: List[NormalizedJob] = []
        q_low = query.lower().strip()

        async with httpx.AsyncClient(timeout=12.0) as client:
            async def fetch_board(slug: str, company_name: str):
                try:
                    resp = await client.get(f"{self.base_url}/{slug}", params={"mode": "json"})
                    if resp.status_code != 200:
                        return []
                    return [(slug, company_name, j) for j in resp.json()]
                except Exception as exc:
                    logger.warning("Lever board %s fetch failed: %s", slug, repr(exc))
                    return []

            batches = await asyncio.gather(*(fetch_board(s, c) for s, c in self.BOARDS))
            candidates = []
            for batch in batches:
                for slug, company_name, item in batch:
                    title = item.get("text", "")
                    cats = item.get("categories") or {}
                    loc_name = cats.get("location", "") or cats.get("allLocations", [""])[0] if isinstance(cats.get("allLocations"), list) else cats.get("location", "")
                    val = validate_india_location(loc_name, title=title)
                    if not val.is_india_verified:
                        continue
                    if q_low and not matches_keywords(q_low, title, company_name, loc_name):
                        continue
                    candidates.append((slug, company_name, item, val))

            candidates.sort(
                key=lambda x: (
                    0 if "intern" in x[2].get("text", "").lower() else 1,
                    0 if any(k in x[2].get("text", "").lower() for k in ("security", "software", "data", "engineer", "developer")) else 1,
                )
            )
            total_candidates = len(candidates)
            for slug, company_name, item, val in candidates[:limit]:
                title = item.get("text", "Engineering Role")
                desc = _strip_html(item.get("description", "") or item.get("descriptionPlain", ""))
                analyzed = await analyzer.analyze(title, desc)
                posted = None
                if item.get("createdAt"):
                    try:
                        posted = datetime.fromtimestamp(item["createdAt"] / 1000.0, tz=timezone.utc)
                    except Exception:
                        posted = None
                results.append(
                    NormalizedJob(
                        external_id=f"lever-{slug}-{item.get('id', '')}",
                        title=title,
                        company=company_name,
                        description=desc or title,
                        application_url=item.get("hostedUrl", f"https://jobs.lever.co/{slug}"),
                        source_name=self.name,
                        location=val.normalized_location,
                        country=val.country,
                        state=val.state,
                        city=val.city,
                        is_india_verified=True,
                        job_category=_infer_category(title),
                        work_mode=analyzed.get("work_mode", "onsite"),
                        opportunity_type=analyzed.get("opportunity_type", "full_time"),
                        required_experience=analyzed.get("required_experience", ""),
                        internship_duration=analyzed.get("internship_duration", ""),
                        required_skills=analyzed.get("required_skills", []),
                        preferred_skills=analyzed.get("preferred_skills", []),
                        minimum_qualification=analyzed.get("minimum_qualification", ""),
                        graduation_year_min=analyzed.get("graduation_year_min"),
                        graduation_year_max=analyzed.get("graduation_year_max"),
                        posted_at=posted,
                        verification_status="verified",
                        is_demo=False,
                    )
                )
        return FetchResult(
            items=results,
            pages_retrieved=len(self.BOARDS),
            has_more=total_candidates > limit,
            total_available=total_candidates,
            pagination_note=f"Queried {len(self.BOARDS)} Lever company boards",
        )


class AdzunaIndiaSource(BaseJobSource):
    """Official Adzuna India API (requires ADZUNA_APP_ID & ADZUNA_APP_KEY in .env)."""

    name = "adzuna_india"
    display_name = "Adzuna India API"
    source_type = "api"
    base_url = "https://api.adzuna.com/v1/api/jobs/in/search/1"
    is_auto_apply_permitted = False

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        settings = get_settings()
        if not settings.ADZUNA_APP_ID or not settings.ADZUNA_APP_KEY:
            raise PermissionError("Authentication required: set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env.")

        analyzer = JobDescriptionAnalyzer()
        queries = [query.strip()] if query.strip() else ["cybersecurity intern", "software developer intern", "security analyst fresher"]
        results: List[NormalizedJob] = []
        pages_retrieved = 0
        seen_ids = set()
        async with httpx.AsyncClient(timeout=12.0) as client:
            for q in queries:
                for page in (1, 2):
                    if len(results) >= limit:
                        break
                    resp = await client.get(
                        f"https://api.adzuna.com/v1/api/jobs/in/search/{page}",
                        params={
                            "app_id": settings.ADZUNA_APP_ID,
                            "app_key": settings.ADZUNA_APP_KEY,
                            "what": q,
                            "results_per_page": 50,
                        },
                    )
                    if resp.status_code in (401, 403):
                        raise PermissionError("Authentication failed: invalid ADZUNA_APP_ID or ADZUNA_APP_KEY.")
                    if resp.status_code == 429:
                        raise RuntimeError("Adzuna API rate limit exceeded (HTTP 429).")
                    resp.raise_for_status()
                    pages_retrieved += 1
                    page_items = resp.json().get("results", [])
                    if not page_items:
                        break
                    for item in page_items:
                        ext_id = str(item.get("id", ""))
                        if ext_id in seen_ids:
                            continue
                        seen_ids.add(ext_id)
                        title = item.get("title", "")
                        desc = _strip_html(item.get("description", ""))
                        raw_loc = (item.get("location") or {}).get("display_name", "India")
                        val = validate_india_location(raw_loc, title=title, description=desc)
                        if not val.is_india_verified:
                            continue
                        analyzed = await analyzer.analyze(title, desc)
                        results.append(
                            NormalizedJob(
                                external_id=ext_id,
                                title=title,
                                company=(item.get("company") or {}).get("display_name", "Unknown"),
                                description=desc,
                                application_url=item.get("redirect_url", "https://www.adzuna.in"),
                                source_name=self.name,
                                aggregator_provider=self.name,
                                original_board="Adzuna India",
                                location=val.normalized_location,
                                country=val.country,
                                state=val.state,
                                city=val.city,
                                is_india_verified=True,
                                job_category=_infer_category(title),
                                work_mode=analyzed.get("work_mode", "onsite"),
                                opportunity_type=analyzed.get("opportunity_type", "full_time"),
                                required_experience=analyzed.get("required_experience", ""),
                                required_skills=analyzed.get("required_skills", []),
                                preferred_skills=analyzed.get("preferred_skills", []),
                                verification_status="verified",
                                is_demo=False,
                            )
                        )
                    if len(page_items) < 50:
                        break
        return FetchResult(items=results[:limit], pages_retrieved=pages_retrieved, has_more=len(results) > limit)


class JSearchRapidAPISource(BaseJobSource):
    """JSearch RapidAPI aggregator for LinkedIn/Indeed/Glassdoor India (requires RAPIDAPI_KEY)."""

    name = "jsearch_india"
    display_name = "JSearch India (LinkedIn/Indeed/Glassdoor API)"
    source_type = "api"
    base_url = "https://jsearch.p.rapidapi.com/search"
    is_auto_apply_permitted = False

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        settings = get_settings()
        if not settings.RAPIDAPI_KEY:
            raise PermissionError("Authentication required: set RAPIDAPI_KEY in .env.")

        analyzer = JobDescriptionAnalyzer()
        queries = [f"{query.strip()} India"] if query.strip() else ["Cybersecurity Intern India", "Software Engineering Intern India"]
        results: List[NormalizedJob] = []
        pages_retrieved = 0
        seen_ids = set()
        async with httpx.AsyncClient(timeout=15.0) as client:
            for q in queries:
                if len(results) >= limit:
                    break
                resp = await client.get(
                    self.base_url,
                    headers={"X-RapidAPI-Key": settings.RAPIDAPI_KEY, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"},
                    params={"query": q, "page": "1", "num_pages": "3", "country": "in"},
                )
                if resp.status_code in (401, 403):
                    raise PermissionError("Authentication failed: invalid RAPIDAPI_KEY.")
                if resp.status_code == 429:
                    raise RuntimeError("JSearch RapidAPI rate limit exceeded (HTTP 429).")
                resp.raise_for_status()
                pages_retrieved += 3
                for item in resp.json().get("data", []):
                    jid = str(item.get("job_id", ""))
                    if jid in seen_ids:
                        continue
                    seen_ids.add(jid)
                    title = item.get("job_title", "")
                    desc = _strip_html(item.get("job_description", ""))
                    raw_loc = ", ".join(filter(None, [item.get("job_city"), item.get("job_state"), item.get("job_country") or "India"]))
                    val = validate_india_location(raw_loc, title=title, description=desc)
                    if not val.is_india_verified:
                        continue
                    analyzed = await analyzer.analyze(title, desc)
                    results.append(
                        NormalizedJob(
                            external_id=jid,
                            title=title,
                            company=item.get("employer_name", "Unknown"),
                            company_logo=item.get("employer_logo") or "",
                            description=desc,
                            application_url=item.get("job_apply_link", ""),
                            source_name=self.name,
                            aggregator_provider=self.name,
                            original_board=str(item.get("job_publisher") or "JSearch Aggregator"),
                            location=val.normalized_location,
                            country=val.country,
                            state=val.state,
                            city=val.city,
                            is_india_verified=True,
                            job_category=_infer_category(title),
                            work_mode="remote" if item.get("job_is_remote") else analyzed.get("work_mode", "onsite"),
                            opportunity_type=analyzed.get("opportunity_type", "full_time"),
                            required_skills=analyzed.get("required_skills", []),
                            preferred_skills=analyzed.get("preferred_skills", []),
                            verification_status="verified",
                            is_demo=False,
                        )
                    )
                    if len(results) >= limit:
                        break
        return FetchResult(items=results[:limit], pages_retrieved=pages_retrieved, has_more=len(results) >= limit)


class RemotiveSource(BaseJobSource):
    name = "remotive"
    display_name = "Remotive Public API (India Verified)"
    source_type = "api"
    base_url = "https://remotive.com/api/remote-jobs"
    is_auto_apply_permitted = False

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        params = {"limit": 100}
        if query:
            params["search"] = query
        analyzer = JobDescriptionAnalyzer()
        results: List[NormalizedJob] = []
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.get(self.base_url, params=params)
                resp.raise_for_status()
                jobs_data = resp.json().get("jobs", [])
        except Exception as exc:
            logger.warning("Remotive API fetch failed: %s", repr(exc))
            return []

        for item in jobs_data:
            desc = _strip_html(item.get("description", ""))
            title = item.get("title", "Software Role")
            if query and not matches_keywords(query, title, desc):
                continue
            raw_loc = item.get("candidate_required_location", "")
            val = validate_india_location(raw_loc, title=title, description=desc)
            if not val.is_india_verified:
                continue

            analyzed = await analyzer.analyze(title, desc)
            posted = None
            if item.get("publication_date"):
                try:
                    posted = datetime.fromisoformat(item["publication_date"].replace("Z", "+00:00"))
                except ValueError:
                    posted = None
            results.append(
                NormalizedJob(
                    external_id=str(item.get("id", "")),
                    title=title,
                    company=item.get("company_name", "Unknown"),
                    company_logo=item.get("company_logo") or "",
                    description=desc,
                    application_url=item.get("url", "https://remotive.com"),
                    source_name=self.name,
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode="remote",
                    opportunity_type=analyzed.get("opportunity_type", "full_time"),
                    required_experience=analyzed.get("required_experience", ""),
                    internship_duration=analyzed.get("internship_duration", ""),
                    compensation=item.get("salary", "") or "",
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    minimum_qualification=analyzed.get("minimum_qualification", ""),
                    graduation_year_min=analyzed.get("graduation_year_min"),
                    graduation_year_max=analyzed.get("graduation_year_max"),
                    posted_at=posted,
                    verification_status="verified",
                    is_demo=False,
                )
            )
            if len(results) >= limit:
                break
        return results


class ArbeitnowSource(BaseJobSource):
    name = "arbeitnow"
    display_name = "Arbeitnow Public API (India Verified)"
    source_type = "api"
    base_url = "https://www.arbeitnow.com/api/job-board-api"
    is_auto_apply_permitted = False

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        results: List[NormalizedJob] = []
        jobs_data: list = []
        pages_retrieved = 0
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                for page in (1, 2, 3):
                    resp = await client.get(self.base_url, params={"page": page})
                    resp.raise_for_status()
                    pages_retrieved += 1
                    page_items = resp.json().get("data", [])
                    if not page_items:
                        break
                    jobs_data.extend(page_items)
        except Exception as exc:
            logger.warning("Arbeitnow API fetch failed: %s", repr(exc))
            if not jobs_data:
                return FetchResult(items=[], pages_retrieved=pages_retrieved, has_more=False)

        q_low = query.lower().strip()
        for item in jobs_data:
            if q_low and not matches_keywords(q_low, item.get("title", ""), item.get("description", ""), " ".join(item.get("tags", []))):
                continue
            desc = _strip_html(item.get("description", ""))
            title = item.get("title", "Engineering Role")
            raw_loc = item.get("location", "")
            val = validate_india_location(raw_loc, title=title, description=desc)
            if not val.is_india_verified:
                continue

            analyzed = await analyzer.analyze(title, desc)
            results.append(
                NormalizedJob(
                    external_id=str(item.get("slug", "")),
                    title=title,
                    company=item.get("company_name", "Unknown"),
                    description=desc,
                    application_url=item.get("url", "https://www.arbeitnow.com"),
                    source_name=self.name,
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode="remote" if item.get("remote") else "onsite",
                    opportunity_type=analyzed.get("opportunity_type", "full_time"),
                    required_experience=analyzed.get("required_experience", ""),
                    internship_duration=analyzed.get("internship_duration", ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    minimum_qualification=analyzed.get("minimum_qualification", ""),
                    graduation_year_min=analyzed.get("graduation_year_min"),
                    graduation_year_max=analyzed.get("graduation_year_max"),
                    verification_status="verified",
                    is_demo=False,
                )
            )
            if len(results) >= limit:
                break
        return FetchResult(items=results, pages_retrieved=pages_retrieved, has_more=len(results) >= limit)


class JobicyIndiaSource(BaseJobSource):
    """Jobicy public remote jobs API filtered for India/APAC-eligible roles."""

    name = "jobicy_india"
    display_name = "Jobicy Remote India API"
    source_type = "api"
    base_url = "https://jobicy.com/api/v2/remote-jobs"
    is_auto_apply_permitted = False

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        raw_jobs: dict[str, dict] = {}
        pages_retrieved = 0
        timeout = get_settings().SEARCH_REQUEST_TIMEOUT_SECONDS

        async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}) as client:
            for geo in ("apac", "anywhere"):
                params = {"count": 50, "geo": geo}
                if query and query.strip():
                    params["tag"] = query.strip()
                try:
                    resp = await _get_with_retry(client, self.base_url, params=params)
                    if resp.status_code != 200:
                        continue
                    pages_retrieved += 1
                    for item in resp.json().get("jobs", []):
                        jid = str(item.get("id") or "")
                        if jid:
                            raw_jobs[jid] = item
                except Exception as exc:
                    logger.warning("Jobicy API fetch failed (%s): %s", geo, repr(exc))

        results: List[NormalizedJob] = []
        for jid, item in raw_jobs.items():
            title = str(item.get("jobTitle") or "Remote Role").strip()
            desc = _strip_html(item.get("jobDescription") or item.get("jobExcerpt") or "")
            raw_loc = str(item.get("jobGeo") or "").strip()
            if query and query.strip() and not matches_keywords(query, title, desc):
                continue
            val = validate_india_location(raw_loc, title=title, description=desc)
            if not val.is_india_verified:
                continue
            analyzed = await analyzer.analyze(title, desc)
            results.append(
                NormalizedJob(
                    external_id=f"jobicy-{jid}",
                    title=title,
                    company=str(item.get("companyName") or "Unknown").strip(),
                    company_logo=str(item.get("companyLogo") or ""),
                    description=desc or title,
                    application_url=str(item.get("url") or "https://jobicy.com"),
                    source_name=self.name,
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode="remote",
                    opportunity_type=analyzed.get("opportunity_type", "full_time"),
                    required_experience=analyzed.get("required_experience", ""),
                    internship_duration=analyzed.get("internship_duration", ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    minimum_qualification=analyzed.get("minimum_qualification", ""),
                    graduation_year_min=analyzed.get("graduation_year_min"),
                    graduation_year_max=analyzed.get("graduation_year_max"),
                    verification_status="verified",
                    is_demo=False,
                )
            )
            if len(results) >= limit:
                break

        return FetchResult(items=results, pages_retrieved=pages_retrieved, has_more=len(results) >= limit)


def parse_google_careers_payload(html_text: str) -> tuple[List[dict], Optional[int]]:
    """Extract (items, total_available) from Google Careers AF_initDataCallback ds:1 payload."""
    blocks = re.findall(
        r"AF_initDataCallback\(\{key:\s*'([^']+)',\s*hash:\s*'[^']*',\s*data:(.*?),\s*sideChannel:",
        html_text or "",
        re.S,
    )
    for key, data_str in blocks:
        if key != "ds:1":
            continue
        try:
            parsed = json.loads(data_str)
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], list):
                total = int(parsed[2]) if len(parsed) > 2 and isinstance(parsed[2], (int, float)) else None
                return parsed[0], total
        except Exception as exc:
            logger.warning("Failed to parse Google Careers ds:1 JSON: %s", repr(exc))
    return [], None


def parse_google_careers_html(html_text: str) -> List[dict]:
    """Extract structured job records from Google Careers AF_initDataCallback ds:1 payload."""
    items, _ = parse_google_careers_payload(html_text)
    return items


class GoogleCareersIndiaSource(BaseJobSource):
    """Official Google Careers public search results for India internships and full-time roles."""

    name = "google_careers_india"
    display_name = "Google Careers (India)"
    source_type = "api"
    base_url = "https://www.google.com/about/careers/applications/jobs/results/"
    is_auto_apply_permitted = False
    provider_priority = 1
    integration_category = "direct_official"
    refresh_interval_minutes = 60

    async def fetch_jobs(self, query: str = "", limit: int = 250) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 250) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        raw_items: dict[str, dict] = {}
        pages_retrieved = 0
        total_available: Optional[int] = None
        seen_param_keys = set()

        timeout = get_settings().SEARCH_REQUEST_TIMEOUT_SECONDS
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        ) as client:
            async def fetch_page(params: dict) -> tuple[List[dict], Optional[int]]:
                key = tuple(sorted(params.items()))
                if key in seen_param_keys:
                    return [], None
                seen_param_keys.add(key)
                try:
                    resp = await _get_with_retry(client, self.base_url, params=params)
                    if resp.status_code == 429:
                        logger.warning("Google Careers rate limited on %s", params)
                        return [], None
                    if resp.status_code != 200:
                        return [], None
                    return parse_google_careers_payload(resp.text)
                except Exception as exc:
                    logger.warning("Google Careers page fetch failed (%s): %s", params, repr(exc))
                    return [], None

            seed_queries = []
            if query and query.strip():
                q_str = query.strip()
                seed_queries.append({"location": "India", "q": q_str, "page": "1"})
                seed_queries.append({"location": "India", "q": q_str, "target_level": "INTERN_AND_APPRENTICE", "page": "1"})
            else:
                seed_queries.extend([
                    {"location": "India", "target_level": "INTERN_AND_APPRENTICE", "page": "1"},
                    {"location": "India", "q": "internship", "page": "1"},
                    {"location": "India", "q": "intern", "page": "1"},
                    {"location": "India", "q": "Software Engineering Intern", "page": "1"},
                    {"location": "India", "q": "Cybersecurity Intern", "page": "1"},
                    {"location": "India", "q": "Security Engineering Intern", "page": "1"},
                    {"location": "India", "q": "Cloud Intern", "page": "1"},
                    {"location": "India", "q": "Data Engineering Intern", "page": "1"},
                    {"location": "India", "q": "Graduate Software Engineer", "page": "1"},
                    {"location": "India", "q": "University Graduate", "page": "1"},
                    {"location": "India", "q": "Entry-Level Software Engineer", "page": "1"},
                    {"location": "India", "q": "Associate Software Engineer", "page": "1"},
                ])

            seed_batches = await asyncio.gather(*(fetch_page(p) for p in seed_queries))
            for items, total in seed_batches:
                if items or total is not None:
                    pages_retrieved += 1
                for item in items:
                    if isinstance(item, list) and len(item) > 1 and item[0]:
                        raw_items[str(item[0])] = item

            # Paginate main India listing pages in parallel batches so Render never times out
            max_pages = 12 if not (query and query.strip()) else 4
            page_params = []
            for page_num in range(1, max_pages + 1):
                p = {"location": "India", "page": str(page_num)}
                if query and query.strip():
                    p["q"] = query.strip()
                page_params.append(p)

            for idx in range(0, len(page_params), 6):
                if len(raw_items) >= limit:
                    break
                chunk = page_params[idx: idx + 6]
                chunk_results = await asyncio.gather(*(fetch_page(p) for p in chunk))
                got_any = False
                for items, total in chunk_results:
                    if total is not None and not (query and query.strip()):
                        total_available = total
                    if items:
                        got_any = True
                        pages_retrieved += 1
                        for item in items:
                            if isinstance(item, list) and len(item) > 1 and item[0]:
                                raw_items[str(item[0])] = item
                if not got_any:
                    break

        results: List[NormalizedJob] = []
        for job_id, item in raw_items.items():
            title = str(item[1] or "Engineering Role").strip()
            company = str((item[7] if len(item) > 7 and item[7] else "Google")).strip()

            locs = item[9] if len(item) > 9 and isinstance(item[9], list) else []
            loc_strings = [str(loc[0]) for loc in locs if isinstance(loc, list) and loc and loc[0]]
            raw_loc = loc_strings[0] if loc_strings else "India"

            resp_html = item[3][1] if len(item) > 3 and isinstance(item[3], list) and len(item[3]) > 1 else ""
            qual_html = item[4][1] if len(item) > 4 and isinstance(item[4], list) and len(item[4]) > 1 else ""
            about_html = item[10][1] if len(item) > 10 and isinstance(item[10], list) and len(item[10]) > 1 else ""
            desc = _strip_html("\n\n".join(filter(None, [about_html, resp_html, qual_html]))) or title

            val = validate_india_location(raw_loc, title=title, description=desc)
            if not val.is_india_verified:
                continue

            if query and query.strip() and not matches_keywords(query, title, company, desc, raw_loc):
                continue

            analyzed = await analyzer.analyze(title, desc)
            posted = None
            if len(item) > 12 and isinstance(item[12], list) and item[12]:
                try:
                    ts = float(item[12][0])
                    if ts > 0:
                        posted = datetime.fromtimestamp(ts, tz=timezone.utc)
                except Exception:
                    posted = None

            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80]
            app_url = f"https://www.google.com/about/careers/applications/jobs/results/{job_id}-{slug}?location=India"

            results.append(
                NormalizedJob(
                    external_id=f"google-{job_id}",
                    title=title,
                    company=company,
                    description=desc,
                    application_url=app_url,
                    source_name=self.name,
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode=analyzed.get("work_mode", "onsite"),
                    opportunity_type="internship" if "intern" in title.lower() else analyzed.get("opportunity_type", "full_time"),
                    required_experience=analyzed.get("required_experience", ""),
                    internship_duration=analyzed.get("internship_duration", ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    minimum_qualification=analyzed.get("minimum_qualification", ""),
                    graduation_year_min=analyzed.get("graduation_year_min"),
                    graduation_year_max=analyzed.get("graduation_year_max"),
                    posted_at=posted,
                    verification_status="verified",
                    is_demo=False,
                )
            )
            if len(results) >= limit:
                break

        results.sort(key=lambda j: (0 if j.opportunity_type == "internship" else 1, j.title))
        has_more = bool(total_available and len(raw_items) < total_available) or len(results) >= limit
        return FetchResult(
            items=results[:limit],
            pages_retrieved=pages_retrieved,
            has_more=has_more,
            total_available=total_available,
            pagination_note=f"Retrieved {pages_retrieved} Google Careers pages ({len(raw_items)} unique postings)",
        )


class AmazonJobsIndiaSource(BaseJobSource):
    """Official Amazon Jobs public JSON API for India internships and roles."""

    name = "amazon_jobs_india"
    display_name = "Amazon Jobs (India)"
    source_type = "api"
    base_url = "https://www.amazon.jobs/en/search.json"
    is_auto_apply_permitted = False
    provider_priority = 1
    integration_category = "direct_official"
    refresh_interval_minutes = 60

    async def fetch_jobs(self, query: str = "", limit: int = 250) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 250) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        queries = [query.strip()] if query and query.strip() else ["internship", "security", "software", "graduate"]
        raw_jobs: dict[str, dict] = {}
        pages_retrieved = 0
        max_hits: Optional[int] = None

        async with httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "Mozilla/5.0"},
        ) as client:
            async def fetch_amazon_page(q_term: str, offset: int):
                try:
                    resp = await client.get(
                        self.base_url,
                        params={
                            "base_query": q_term,
                            "country": "IND",
                            "result_limit": 100,
                            "offset": offset,
                        },
                    )
                    if resp.status_code != 200:
                        return None
                    return resp.json()
                except Exception as exc:
                    logger.warning("Amazon Jobs fetch failed (%s, offset=%s): %s", q_term, offset, repr(exc))
                    return None

            tasks = [fetch_amazon_page(q_term, 0) for q_term in queries]
            first_batches = await asyncio.gather(*tasks)
            second_tasks = []
            for q_term, data in zip(queries, first_batches):
                if not data:
                    continue
                pages_retrieved += 1
                hits = data.get("hits")
                if isinstance(hits, int):
                    max_hits = max(max_hits or 0, hits)
                batch = data.get("jobs", [])
                for item in batch:
                    jid = str(item.get("id_icims") or item.get("id") or "")
                    if jid:
                        raw_jobs[jid] = item
                if len(batch) >= 100 and len(raw_jobs) < limit:
                    second_tasks.append(fetch_amazon_page(q_term, 100))

            if second_tasks and len(raw_jobs) < limit:
                second_batches = await asyncio.gather(*second_tasks)
                for data in second_batches:
                    if not data:
                        continue
                    pages_retrieved += 1
                    for item in data.get("jobs", []):
                        jid = str(item.get("id_icims") or item.get("id") or "")
                        if jid:
                            raw_jobs[jid] = item

        results: List[NormalizedJob] = []
        for jid, item in raw_jobs.items():
            title = str(item.get("title") or "Engineering Role").strip()
            raw_loc = str(item.get("normalized_location") or item.get("location") or "India").strip()
            desc_parts = [
                item.get("description") or "",
                item.get("basic_qualifications") or "",
                item.get("preferred_qualifications") or "",
            ]
            desc = _strip_html("\n\n".join(filter(None, desc_parts))) or title
            val = validate_india_location(raw_loc, title=title, description=desc)
            if not val.is_india_verified:
                continue

            analyzed = await analyzer.analyze(title, desc)
            job_path = item.get("job_path") or f"/en/jobs/{jid}"
            app_url = f"https://www.amazon.jobs{job_path}" if str(job_path).startswith("/") else str(job_path)

            results.append(
                NormalizedJob(
                    external_id=f"amazon-{jid}",
                    title=title,
                    company="Amazon",
                    description=desc,
                    application_url=app_url,
                    source_name=self.name,
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode=analyzed.get("work_mode", "onsite"),
                    opportunity_type="internship" if "intern" in title.lower() else analyzed.get("opportunity_type", "full_time"),
                    required_experience=analyzed.get("required_experience", ""),
                    internship_duration=analyzed.get("internship_duration", ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    minimum_qualification=analyzed.get("minimum_qualification", ""),
                    graduation_year_min=analyzed.get("graduation_year_min"),
                    graduation_year_max=analyzed.get("graduation_year_max"),
                    verification_status="verified",
                    is_demo=False,
                )
            )
            if len(results) >= limit:
                break

        results.sort(key=lambda j: (0 if j.opportunity_type == "internship" else 1, j.title))
        has_more = bool(max_hits and len(raw_jobs) < max_hits) or len(results) >= limit
        return FetchResult(
            items=results[:limit],
            pages_retrieved=pages_retrieved,
            has_more=has_more,
            total_available=max_hits,
            pagination_note=f"Retrieved {pages_retrieved} Amazon Jobs India pages ({len(raw_jobs)} unique postings)",
        )


class SmartRecruitersIndiaSource(BaseJobSource):
    """Official SmartRecruiters public postings API for MNCs hiring in India (e.g. Bosch India)."""

    name = "smartrecruiters_india"
    display_name = "Official Company Boards (SmartRecruiters India)"
    source_type = "api"
    base_url = "https://api.smartrecruiters.com/v1/companies"
    is_auto_apply_permitted = False
    provider_priority = 1
    integration_category = "direct_official"
    refresh_interval_minutes = 60

    COMPANIES = [
        ("BoschGroup", "Bosch India"),
    ]

    async def fetch_jobs(self, query: str = "", limit: int = 250) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 250) -> FetchResult:
        analyzer = JobDescriptionAnalyzer()
        raw_postings: List[tuple[str, str, dict]] = []
        pages_retrieved = 0
        total_available: Optional[int] = None
        timeout = get_settings().SEARCH_REQUEST_TIMEOUT_SECONDS
        q_low = query.lower().strip()

        async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}) as client:
            for slug, comp_name in self.COMPANIES:
                for offset in (0, 100, 200):
                    if len(raw_postings) >= limit:
                        break
                    try:
                        resp = await _get_with_retry(
                            client,
                            f"{self.base_url}/{slug}/postings",
                            params={"country": "in", "limit": 100, "offset": offset},
                        )
                        if resp.status_code != 200:
                            break
                        data = resp.json()
                        pages_retrieved += 1
                        if isinstance(data.get("totalFound"), int):
                            total_available = (total_available or 0) + data["totalFound"] if offset == 0 else total_available
                        content = data.get("content", [])
                        if not content:
                            break
                        for item in content:
                            title = item.get("name", "")
                            loc = item.get("location") or {}
                            loc_str = ", ".join(filter(None, [loc.get("city"), loc.get("region"), "India"]))
                            if q_low and not matches_keywords(q_low, title, comp_name, loc_str):
                                continue
                            raw_postings.append((slug, comp_name, item))
                        if len(content) < 100:
                            break
                    except Exception as exc:
                        logger.warning("SmartRecruiters fetch failed (%s): %s", slug, repr(exc))
                        break

        raw_postings.sort(
            key=lambda x: (
                0 if "intern" in (x[2].get("name") or "").lower() else 1,
                0 if any(k in (x[2].get("name") or "").lower() for k in ("security", "software", "engineer", "developer", "graduate", "trainee")) else 1,
            )
        )

        results: List[NormalizedJob] = []
        for slug, comp_name, item in raw_postings[:limit]:
            jid = str(item.get("id") or item.get("uuid") or "")
            title = str(item.get("name") or "Engineering Role").strip()
            loc = item.get("location") or {}
            raw_loc = ", ".join(filter(None, [loc.get("city"), loc.get("region"), "India"]))
            val = validate_india_location(raw_loc, title=title)
            if not val.is_india_verified:
                continue
            dept = (item.get("department") or {}).get("label", "")
            exp = (item.get("experienceLevel") or {}).get("label", "")
            desc = f"{title} at {comp_name}. Department: {dept}. Experience Level: {exp}. Location: {raw_loc}."
            analyzed = await analyzer.analyze(title, desc)
            posted = None
            if item.get("releasedDate"):
                try:
                    posted = datetime.fromisoformat(str(item["releasedDate"]).replace("Z", "+00:00"))
                except ValueError:
                    posted = None
            results.append(
                NormalizedJob(
                    external_id=f"sr-{slug}-{jid}",
                    title=title,
                    company=comp_name,
                    description=desc,
                    application_url=f"https://jobs.smartrecruiters.com/{slug}/{jid}",
                    source_name=self.name,
                    original_board=f"SmartRecruiters ({comp_name})",
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode="remote" if loc.get("remote") else analyzed.get("work_mode", "onsite"),
                    opportunity_type="internship" if "intern" in title.lower() else analyzed.get("opportunity_type", "full_time"),
                    required_experience=exp or analyzed.get("required_experience", ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    posted_at=posted,
                    verification_status="verified",
                    is_demo=False,
                )
            )
        has_more = bool(total_available and len(results) < total_available and len(raw_postings) >= limit)
        return FetchResult(
            items=results,
            pages_retrieved=pages_retrieved,
            has_more=has_more,
            total_available=total_available,
            pagination_note=f"Queried SmartRecruiters India ({pages_retrieved} pages)",
        )


class SerpApiGoogleJobsSource(BaseJobSource):
    """Google Jobs aggregator via SerpApi (requires SERPAPI_API_KEY in .env)."""

    name = "serpapi_google_jobs"
    display_name = "Google Jobs via SerpApi"
    source_type = "api"
    base_url = "https://serpapi.com/search.json"
    is_auto_apply_permitted = False
    provider_priority = 2
    integration_category = "aggregator"
    refresh_interval_minutes = 180

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        settings = get_settings()
        if not settings.SERPAPI_API_KEY:
            raise PermissionError("Credentials required: set SERPAPI_API_KEY in .env.")

        analyzer = JobDescriptionAnalyzer()
        queries = [query.strip()] if query.strip() else ["Cybersecurity Intern India", "Software Engineering Intern India", "Graduate Engineer Trainee India"]
        results: List[NormalizedJob] = []
        pages_retrieved = 0
        seen_ids = set()
        timeout = settings.SEARCH_REQUEST_TIMEOUT_SECONDS

        async with httpx.AsyncClient(timeout=timeout) as client:
            for q_term in queries:
                if len(results) >= limit:
                    break
                next_token = None
                for _page in range(2):
                    if len(results) >= limit:
                        break
                    params = {
                        "engine": "google_jobs",
                        "q": q_term,
                        "location": "India",
                        "gl": "in",
                        "hl": "en",
                        "api_key": settings.SERPAPI_API_KEY,
                    }
                    if next_token:
                        params["next_page_token"] = next_token
                    resp = await _get_with_retry(client, self.base_url, params=params)
                    if resp.status_code in (401, 403):
                        raise PermissionError("Authentication failed: invalid SERPAPI_API_KEY.")
                    if resp.status_code == 429:
                        raise RuntimeError("SerpApi rate/quota limit exceeded (HTTP 429).")
                    resp.raise_for_status()
                    data = resp.json()
                    if data.get("error"):
                        raise RuntimeError(f"SerpApi error: {str(data['error'])[:200]}")
                    pages_retrieved += 1
                    for item in data.get("jobs_results", []):
                        jid = str(item.get("job_id") or "")
                        if not jid or jid in seen_ids:
                            continue
                        seen_ids.add(jid)
                        title = str(item.get("title") or "").strip()
                        desc = str(item.get("description") or title).strip()
                        raw_loc = str(item.get("location") or "India").strip()
                        val = validate_india_location(raw_loc, title=title, description=desc)
                        if not val.is_india_verified:
                            continue
                        apply_opts = item.get("apply_options") or []
                        apply_url = ""
                        if isinstance(apply_opts, list) and apply_opts:
                            apply_url = str(apply_opts[0].get("link") or "")
                        if not apply_url:
                            apply_url = str(item.get("share_link") or "https://www.google.com/search?q=" + q_term.replace(" ", "+"))
                        via = str(item.get("via") or "Google Jobs").replace("via ", "").strip()
                        analyzed = await analyzer.analyze(title, desc)
                        results.append(
                            NormalizedJob(
                                external_id=f"serpapi-{jid[:120]}",
                                title=title,
                                company=str(item.get("company_name") or "Unknown").strip(),
                                company_logo=str(item.get("thumbnail") or ""),
                                description=desc,
                                application_url=apply_url,
                                source_name=self.name,
                                aggregator_provider=self.name,
                                original_board=via or "Google Jobs",
                                location=val.normalized_location,
                                country=val.country,
                                state=val.state,
                                city=val.city,
                                is_india_verified=True,
                                job_category=_infer_category(title),
                                work_mode="remote" if "remote" in raw_loc.lower() else analyzed.get("work_mode", "onsite"),
                                opportunity_type="internship" if "intern" in title.lower() else analyzed.get("opportunity_type", "full_time"),
                                required_skills=analyzed.get("required_skills", []),
                                preferred_skills=analyzed.get("preferred_skills", []),
                                verification_status="verified",
                                is_demo=False,
                            )
                        )
                        if len(results) >= limit:
                            break
                    next_token = (data.get("serpapi_pagination") or {}).get("next_page_token")
                    if not next_token:
                        break
        return FetchResult(items=results[:limit], pages_retrieved=pages_retrieved, has_more=len(results) >= limit)


class ApifyIndiaJobsSource(BaseJobSource):
    """Apify India Jobs Feed covering Naukri, Internshala, Foundit, Shine, Instahyre, Cutshort, Unstop (requires APIFY_API_TOKEN)."""

    name = "apify_india_jobs"
    display_name = "Apify India Jobs Feed"
    source_type = "api"
    base_url = "https://api.apify.com/v2/acts"
    is_auto_apply_permitted = False
    provider_priority = 3
    integration_category = "aggregator"
    refresh_interval_minutes = 360

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        settings = get_settings()
        if not settings.APIFY_API_TOKEN:
            raise PermissionError("Credentials required: set APIFY_API_TOKEN in .env.")

        analyzer = JobDescriptionAnalyzer()
        actor_id = settings.APIFY_INDIA_ACTOR_ID.strip()
        url = f"{self.base_url}/{actor_id}/run-sync-get-dataset-items"
        q_term = query.strip() or "Cybersecurity OR Software Intern"
        max_items = min(limit, 100)

        async with httpx.AsyncClient(timeout=max(settings.SEARCH_REQUEST_TIMEOUT_SECONDS, 45.0)) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {settings.APIFY_API_TOKEN}"},
                params={
                    "maxTotalChargeUsd": settings.APIFY_MAX_USD_PER_RUN,
                    "limit": max_items,
                },
                json={
                    "keyword": q_term,
                    "search": q_term,
                    "location": "India",
                    "maxItems": max_items,
                },
            )
            if resp.status_code in (401, 403):
                raise PermissionError("Authentication failed: invalid APIFY_API_TOKEN.")
            if resp.status_code in (402, 429):
                raise RuntimeError(f"Apify usage/spend limit reached (HTTP {resp.status_code}).")
            resp.raise_for_status()
            items = resp.json()
            if not isinstance(items, list):
                items = []

        results: List[NormalizedJob] = []
        for idx, item in enumerate(items[:limit]):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or item.get("jobTitle") or "").strip()
            if not title:
                continue
            desc = _strip_html(str(item.get("description") or item.get("jobDescription") or title))
            raw_loc = str(item.get("location") or item.get("city") or "India").strip()
            val = validate_india_location(raw_loc, title=title, description=desc)
            if not val.is_india_verified:
                continue
            app_url = str(item.get("url") or item.get("applyUrl") or item.get("jobUrl") or "")
            if not app_url:
                continue
            ext_id = str(item.get("id") or item.get("jobId") or f"apify-{idx}-{abs(hash(app_url))}")
            board = str(item.get("source") or item.get("portal") or item.get("board") or "Apify India Feed").strip()
            analyzed = await analyzer.analyze(title, desc)
            results.append(
                NormalizedJob(
                    external_id=f"apify-{ext_id[:120]}",
                    title=title,
                    company=str(item.get("company") or item.get("companyName") or "Unknown").strip(),
                    description=desc,
                    application_url=app_url,
                    source_name=self.name,
                    aggregator_provider=self.name,
                    original_board=board,
                    location=val.normalized_location,
                    country=val.country,
                    state=val.state,
                    city=val.city,
                    is_india_verified=True,
                    job_category=_infer_category(title),
                    work_mode=analyzed.get("work_mode", "onsite"),
                    opportunity_type="internship" if "intern" in title.lower() else analyzed.get("opportunity_type", "full_time"),
                    compensation=str(item.get("salary") or ""),
                    required_skills=analyzed.get("required_skills", []),
                    preferred_skills=analyzed.get("preferred_skills", []),
                    verification_status="verified",
                    is_demo=False,
                )
            )
        return FetchResult(
            items=results,
            pages_retrieved=1,
            has_more=len(items) >= max_items,
            usage_info=f"Capped at ${settings.APIFY_MAX_USD_PER_RUN:.2f}/run",
        )


class JoobleIndiaSource(BaseJobSource):
    """Official Jooble REST API for India jobs (requires JOOBLE_API_KEY in .env)."""

    name = "jooble_india_api"
    display_name = "Jooble India API"
    source_type = "api"
    base_url = "https://jooble.org/api"
    is_auto_apply_permitted = False
    provider_priority = 2
    integration_category = "aggregator"
    refresh_interval_minutes = 180

    async def fetch_jobs(self, query: str = "", limit: int = 100) -> List[NormalizedJob]:
        return (await self.fetch_jobs_with_meta(query=query, limit=limit)).items

    async def fetch_jobs_with_meta(self, query: str = "", limit: int = 100) -> FetchResult:
        settings = get_settings()
        if not settings.JOOBLE_API_KEY:
            raise PermissionError("Credentials required: set JOOBLE_API_KEY in .env.")

        analyzer = JobDescriptionAnalyzer()
        q_term = query.strip() or "Cybersecurity OR Software Intern"
        results: List[NormalizedJob] = []
        pages_retrieved = 0
        seen_ids = set()

        async with httpx.AsyncClient(timeout=settings.SEARCH_REQUEST_TIMEOUT_SECONDS) as client:
            for page in (1, 2):
                if len(results) >= limit:
                    break
                resp = await client.post(
                    f"{self.base_url}/{settings.JOOBLE_API_KEY}",
                    json={"keywords": q_term, "location": "India", "page": page},
                )
                if resp.status_code in (401, 403):
                    raise PermissionError("Authentication failed: invalid JOOBLE_API_KEY.")
                if resp.status_code == 429:
                    raise RuntimeError("Jooble API rate limit exceeded (HTTP 429).")
                resp.raise_for_status()
                pages_retrieved += 1
                batch = resp.json().get("jobs", [])
                if not batch:
                    break
                for item in batch:
                    jid = str(item.get("id") or "")
                    if not jid or jid in seen_ids:
                        continue
                    seen_ids.add(jid)
                    title = str(item.get("title") or "").strip()
                    desc = _strip_html(str(item.get("snippet") or title))
                    raw_loc = str(item.get("location") or "India").strip()
                    val = validate_india_location(raw_loc, title=title, description=desc)
                    if not val.is_india_verified:
                        continue
                    analyzed = await analyzer.analyze(title, desc)
                    results.append(
                        NormalizedJob(
                            external_id=f"jooble-{jid}",
                            title=title,
                            company=str(item.get("company") or "Unknown").strip(),
                            description=desc,
                            application_url=str(item.get("link") or "https://in.jooble.org"),
                            source_name=self.name,
                            aggregator_provider=self.name,
                            original_board=str(item.get("source") or "Jooble").strip(),
                            location=val.normalized_location,
                            country=val.country,
                            state=val.state,
                            city=val.city,
                            is_india_verified=True,
                            job_category=_infer_category(title),
                            work_mode=analyzed.get("work_mode", "onsite"),
                            opportunity_type="internship" if "intern" in title.lower() else analyzed.get("opportunity_type", "full_time"),
                            compensation=str(item.get("salary") or ""),
                            required_skills=analyzed.get("required_skills", []),
                            preferred_skills=analyzed.get("preferred_skills", []),
                            verification_status="verified",
                            is_demo=False,
                        )
                    )
                    if len(results) >= limit:
                        break
        return FetchResult(items=results[:limit], pages_retrieved=pages_retrieved, has_more=len(results) >= limit)


class DemoJobSource(BaseJobSource):
    """Offline test-only India job fixtures (disabled in production when DEMO_MODE=false)."""

    name = "demo_board"
    display_name = "Test Fixtures (India)"
    source_type = "demo"
    base_url = "https://demo.careerpilot.local"
    is_auto_apply_permitted = True

    async def fetch_jobs(self, query: str = "", limit: int = 20) -> List[NormalizedJob]:
        now = datetime.now(timezone.utc)
        catalog = [
            NormalizedJob(
                external_id="demo-de-intern-01",
                title="Data Engineering Intern (Summer 2027)",
                company="DataFlow Systems India",
                description=(
                    "Join our Data Platform team in Bengaluru as a Data Engineering Intern. Build ETL/ELT pipelines "
                    "using Python, SQL, PySpark, Apache Airflow, and PostgreSQL on AWS. Open to B.Tech/B.E. Computer Science "
                    "students graduating in 2027 or 2028."
                ),
                application_url="https://demo.careerpilot.local/apply/demo-de-intern-01",
                source_name=self.name,
                location="Bengaluru, India",
                country="India",
                state="Karnataka",
                city="Bengaluru",
                is_india_verified=True,
                job_category="Data & AI",
                work_mode="hybrid",
                opportunity_type="internship",
                required_experience="Fresher / Student",
                internship_duration="6 months",
                compensation="INR 45,000 / month",
                stipend_numeric=45000,
                required_skills=["Python", "SQL", "PostgreSQL", "PySpark"],
                preferred_skills=["Airflow", "AWS", "Docker", "dbt"],
                minimum_qualification="B.Tech / B.E. in Computer Science",
                graduation_year_min=2027,
                graduation_year_max=2028,
                posted_at=now - timedelta(days=2),
                deadline_at=now + timedelta(days=21),
                verification_status="demo",
                is_demo=True,
            ),
            NormalizedJob(
                external_id="demo-ai-intern-02",
                title="AI / ML Engineering Intern",
                company="NeuralForge Labs India",
                description=(
                    "Work on LLM evaluation, RAG pipelines, and vector search using Python, FastAPI, PyTorch, and PostgreSQL. "
                    "Remote within India for 3rd-year B.Tech CSE students."
                ),
                application_url="https://demo.careerpilot.local/apply/demo-ai-intern-02",
                source_name=self.name,
                location="Remote, India",
                country="India",
                city="",
                is_india_verified=True,
                job_category="Data & AI",
                work_mode="remote",
                opportunity_type="internship",
                required_experience="Fresher / Student",
                internship_duration="3-6 months",
                compensation="INR 50,000 / month",
                stipend_numeric=50000,
                required_skills=["Python", "FastAPI", "Machine Learning", "SQL"],
                preferred_skills=["PyTorch", "Docker", "LLM", "RAG"],
                minimum_qualification="B.Tech in CS/AI/Data Science",
                graduation_year_min=2027,
                graduation_year_max=2028,
                posted_at=now - timedelta(days=1),
                deadline_at=now + timedelta(days=18),
                verification_status="demo",
                is_demo=True,
            ),
            NormalizedJob(
                external_id="demo-swe-intern-03",
                title="Software Engineering Intern (Backend)",
                company="CloudScale Technologies India",
                description=(
                    "Build high-throughput REST APIs and microservices in Hyderabad with Python (FastAPI), PostgreSQL, Redis, and Docker. "
                    "Open to 2027 graduates pursuing B.Tech in Computer Science."
                ),
                application_url="https://demo.careerpilot.local/apply/demo-swe-intern-03",
                source_name=self.name,
                location="Hyderabad, India",
                country="India",
                state="Telangana",
                city="Hyderabad",
                is_india_verified=True,
                job_category="Software Engineering",
                work_mode="onsite",
                opportunity_type="internship",
                required_experience="Fresher / Student",
                internship_duration="6 months",
                compensation="INR 40,000 / month",
                stipend_numeric=40000,
                required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
                preferred_skills=["Redis", "Kubernetes", "React", "TypeScript"],
                minimum_qualification="B.Tech / B.E. CSE",
                graduation_year_min=2027,
                graduation_year_max=2027,
                posted_at=now - timedelta(days=3),
                deadline_at=now + timedelta(days=14),
                verification_status="demo",
                is_demo=True,
            ),
            NormalizedJob(
                external_id="demo-get-2025-ineligible",
                title="Graduate Engineer Trainee (2025 Batch Only)",
                company="EnterpriseCore India",
                description=(
                    "Full-time Graduate Engineer Trainee role in Chennai strictly for 2025 graduated batch. Requires Java, Spring Boot, and Oracle."
                ),
                application_url="https://demo.careerpilot.local/apply/demo-get-2025-ineligible",
                source_name=self.name,
                location="Chennai, India",
                country="India",
                state="Tamil Nadu",
                city="Chennai",
                is_india_verified=True,
                job_category="Software Engineering",
                work_mode="onsite",
                opportunity_type="fresher",
                required_experience="0-1 years (2025 Batch)",
                compensation="INR 8,00,000 / year",
                stipend_numeric=66000,
                required_skills=["Java", "Spring Boot", "SQL", "Oracle"],
                preferred_skills=["Docker", "Microservices"],
                minimum_qualification="B.Tech 2025 Graduate",
                graduation_year_min=2025,
                graduation_year_max=2025,
                posted_at=now - timedelta(days=5),
                deadline_at=now + timedelta(days=10),
                verification_status="demo",
                is_demo=True,
            ),
        ]

        q = query.lower().strip()
        if q:
            catalog = [
                j for j in catalog
                if q in j.title.lower() or q in j.description.lower() or any(q in s.lower() for s in j.required_skills)
            ]
        return catalog[:limit]


def get_registered_sources(include_demo: bool = False) -> List[BaseJobSource]:
    sources: List[BaseJobSource] = [
        GoogleCareersIndiaSource(),
        AmazonJobsIndiaSource(),
        GreenhouseIndiaSource(),
        LeverIndiaSource(),
        SmartRecruitersIndiaSource(),
        SerpApiGoogleJobsSource(),
        JoobleIndiaSource(),
        AdzunaIndiaSource(),
        JSearchRapidAPISource(),
        ApifyIndiaJobsSource(),
        RemotiveSource(),
        ArbeitnowSource(),
        JobicyIndiaSource(),
    ]
    sources.sort(key=lambda s: getattr(s, "provider_priority", 2))
    if include_demo:
        sources.append(DemoJobSource())
    return sources

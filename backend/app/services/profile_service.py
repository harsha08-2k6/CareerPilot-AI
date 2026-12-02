from typing import Any, Dict, List

import httpx

from app.models.user import CandidateProfile

DEFAULT_SECTION_ORDER = [
    "summary",
    "education",
    "skills",
    "projects",
    "coding_profiles",
    "certifications",
    "experience",
    "achievements",
]


def calculate_profile_completion(profile: CandidateProfile) -> Dict[str, Any]:
    """Weighted completion score using important fields only (optional fields never penalize)."""
    checks = [
        ("Personal Information", 15, bool(profile.full_name and profile.email and profile.phone and (profile.current_city or profile.location))),
        ("Career Objective & Preferences", 15, bool((profile.career_objective or profile.summary) and profile.preferred_roles and profile.preferred_locations)),
        ("Education Details", 15, bool(profile.education_items or (profile.college and profile.current_degree))),
        ("Technical Skills", 15, len(profile.skills or []) >= 3),
        ("Projects", 15, len(profile.projects or []) >= 1),
        ("Coding & Cybersecurity Profiles", 10, len(profile.coding_profiles or []) >= 1 or bool(profile.github_url)),
        ("Certifications", 10, len(profile.certifications or []) >= 1),
        ("Achievements & Activities", 5, len(profile.achievement_items or []) >= 1 or len(profile.work_experience_items or []) >= 1),
    ]

    total_score = 0
    completed: List[str] = []
    missing: List[str] = []
    recommendations: List[str] = []

    rec_hints = {
        "Personal Information": "Add your phone number and current city/state in India.",
        "Career Objective & Preferences": "Add preferred job roles and preferred Indian cities.",
        "Education Details": "Add your degree, specialization, college, and expected graduation year.",
        "Technical Skills": "Add at least 3 verified technical or cybersecurity skills.",
        "Projects": "Add at least 1 technical or security project with technologies used.",
        "Coding & Cybersecurity Profiles": "Link your GitHub, LeetCode, TryHackMe, or Hack The Box profile.",
        "Certifications": "Add relevant technical or cybersecurity certifications if you have them.",
        "Achievements & Activities": "Add hackathons, CTFs, workshops, or internships if applicable.",
    }

    for name, weight, is_done in checks:
        if is_done:
            total_score += weight
            completed.append(name)
        else:
            missing.append(name)
            recommendations.append(rec_hints[name])

    return {
        "completion_percentage": total_score,
        "completed_sections": completed,
        "missing_sections": missing,
        "recommended_details": recommendations[:4],
        "last_updated": profile.updated_at,
    }


async def fetch_public_coding_profile(platform: str, username: str) -> Dict[str, Any]:
    """Retrieve public stats only from supported public APIs; never fabricate metrics."""
    plat = (platform or "").strip().lower()
    uname = (username or "").strip()
    if not uname:
        return {"fetched": False, "data_source": "user_provided", "message": "Username is required."}

    if plat == "github":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"https://api.github.com/users/{uname}", headers={"User-Agent": "CareerPilotAI"})
                if r.status_code == 200:
                    data = r.json()
                    return {
                        "fetched": True,
                        "data_source": "api_verified",
                        "profile_url": data.get("html_url", f"https://github.com/{uname}"),
                        "badges": [f"{data.get('public_repos', 0)} Public Repos", f"{data.get('followers', 0)} Followers"],
                        "message": "Public GitHub profile verified.",
                    }
        except Exception:
            pass

    if plat == "leetcode":
        try:
            query = {
                "query": """
                query userPublicProfile($username: String!) {
                  matchedUser(username: $username) {
                    profile { ranking }
                    submitStats { acSubmissionNum { difficulty count } }
                  }
                }
                """,
                "variables": {"username": uname},
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.post("https://leetcode.com/graphql", json=query)
                if r.status_code == 200:
                    mu = (r.json().get("data") or {}).get("matchedUser")
                    if mu:
                        ranking = (mu.get("profile") or {}).get("ranking")
                        subs = (mu.get("submitStats") or {}).get("acSubmissionNum") or []
                        total_solved = next((x["count"] for x in subs if x.get("difficulty") == "All"), None)
                        return {
                            "fetched": True,
                            "data_source": "api_verified",
                            "profile_url": f"https://leetcode.com/u/{uname}/",
                            "global_rank": str(ranking) if ranking else "",
                            "problems_solved": total_solved,
                            "message": "Public LeetCode stats retrieved.",
                        }
        except Exception:
            pass

    return {
        "fetched": False,
        "data_source": "user_provided",
        "message": f"Automatic retrieval unavailable for {platform}; manual user-provided entry enabled.",
    }


def build_master_resume_content(profile: CandidateProfile, config: Dict[str, Any] | None = None) -> Dict[str, Any]:
    cfg = config or profile.master_resume_config or {}
    hidden = set(cfg.get("hidden_sections") or [])
    order = cfg.get("section_order") or DEFAULT_SECTION_ORDER

    loc = ", ".join([x for x in [profile.current_city, profile.state, profile.country] if x]) or profile.location
    education = [
        {
            "institution": e.institution,
            "degree": f"{e.degree}{f' ({e.specialization})' if e.specialization else ''}",
            "field_of_study": e.field_of_study or e.specialization,
            "graduation_year": e.graduation_year,
            "gpa_or_percentage": f"{e.gpa_or_percentage} ({e.grading_scale})" if e.gpa_or_percentage else "",
        }
        for e in (profile.education_items or [])
    ]
    if not education and (profile.college or profile.current_degree):
        education = [{
            "institution": profile.college,
            "degree": f"{profile.current_degree}{f' ({profile.specialization})' if profile.specialization else ''}",
            "field_of_study": profile.specialization,
            "graduation_year": profile.graduation_year,
            "gpa_or_percentage": str(profile.cgpa) if profile.cgpa else "",
        }]

    projects = sorted(profile.projects or [], key=lambda p: (0 if p.is_featured else 1))
    proj_dicts = [
        {
            "title": p.title,
            "description": p.description or p.solution,
            "bullets": list(p.bullets or p.key_features or p.achievements or []),
            "tech_stack": list(p.tech_stack or []),
            "project_url": p.project_url,
        }
        for p in projects
    ]

    exp_dicts = [
        {
            "company": w.company_name,
            "role": f"{w.job_title} ({w.employment_type})",
            "duration": f"{w.start_date} - {'Present' if w.is_current else w.end_date}".strip(" -"),
            "bullets": list(w.responsibilities or []) + list(w.achievements or []),
        }
        for w in (profile.work_experience_items or [])
    ] or list(profile.work_experience or [])

    coding_lines = [
        f"{c.platform}: {c.username or c.profile_url}"
        + (f" ({c.problems_solved} solved)" if c.problems_solved is not None else "")
        + (f" ({c.labs_completed} labs)" if c.labs_completed is not None else "")
        for c in (profile.coding_profiles or [])
    ]

    achievements_lines = [
        f"{a.title} ({a.category} - {a.organization})" if a.organization else a.title
        for a in (profile.achievement_items or [])
    ] or list(profile.achievements or [])

    return {
        "full_name": profile.professional_name or profile.full_name,
        "email": profile.email,
        "phone": profile.phone,
        "location": loc,
        "linkedin_url": profile.linkedin_url,
        "github_url": profile.github_url,
        "portfolio_url": profile.portfolio_url or profile.website_url,
        "summary": "" if "summary" in hidden else (profile.summary or profile.career_objective),
        "skills": [] if "skills" in hidden else [s.name for s in (profile.skills or [])],
        "education": [] if "education" in hidden else education,
        "projects": [] if "projects" in hidden else proj_dicts,
        "work_experience": [] if "experience" in hidden else exp_dicts,
        "certifications": [] if "certifications" in hidden else [
            {"name": c.name, "issuer": c.issuer, "issue_date": c.issue_date}
            for c in (profile.certifications or [])
        ],
        "coding_profiles": [] if "coding_profiles" in hidden else coding_lines,
        "achievements": [] if "achievements" in hidden else achievements_lines,
        "section_order": order,
        "hidden_sections": list(hidden),
    }

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.ai.provider import AIProviderService
from app.models.job import Job
from app.models.resume import Resume
from app.models.user import CandidateProfile

DEFAULT_WEIGHTS = {
    "required_skills": 0.35,
    "preferred_skills": 0.15,
    "education_eligibility": 0.20,
    "projects_experience": 0.20,
    "location_preferences": 0.10,
}


class ResumeMatchingService:
    """Computes hybrid deterministic + semantic resume-to-job match scores and eligibility."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    @staticmethod
    def categorize(score: float) -> str:
        if score >= 90:
            return "Excellent Match"
        if score >= 75:
            return "Strong Match"
        if score >= 60:
            return "Moderate Match"
        return "Low Match"

    async def match_job(
        self,
        profile: CandidateProfile,
        job: Job,
        resume: Optional[Resume] = None,
        weights: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        w = {**DEFAULT_WEIGHTS, **(weights or {})}
        total_w = sum(w.values()) or 1.0
        w = {k: v / total_w for k, v in w.items()}

        if not (job.description or "").strip():
            return {
                "overall_score": 0.0,
                "category": "Description Unavailable",
                "eligibility_status": "Possibly eligible",
                "ineligibility_reasons": [],
                "score_breakdown": {},
                "matched_skills": [],
                "missing_skills": [],
                "why_matches": [],
                "why_not_matches": ["Job description is unavailable; match score not invented."],
                "resume_suggestions": [],
            }

        candidate_skills = [s.name.strip() for s in profile.skills] if profile.skills else []
        candidate_skills_low = {s.lower() for s in candidate_skills}

        # Also include skills from resume parsed_data if profile skills are sparse
        if resume and isinstance(resume.parsed_data, dict):
            sk_dict = resume.parsed_data.get("skills") or {}
            for group in sk_dict.values():
                if isinstance(group, list):
                    for item in group:
                        if str(item).strip().lower() not in candidate_skills_low:
                            candidate_skills.append(str(item).strip())
                            candidate_skills_low.add(str(item).strip().lower())

        req_skills = [str(s).strip() for s in (job.required_skills or []) if str(s).strip()]
        pref_skills = [str(s).strip() for s in (job.preferred_skills or []) if str(s).strip()]

        matched_req = [s for s in req_skills if s.lower() in candidate_skills_low]
        missing_req = [s for s in req_skills if s.lower() not in candidate_skills_low]
        matched_pref = [s for s in pref_skills if s.lower() in candidate_skills_low]
        missing_pref = [s for s in pref_skills if s.lower() not in candidate_skills_low]

        is_tech_role = any(
            kw in f"{job.title} {job.description[:500]}".lower()
            for kw in (
                "software", "data", "engineer", "developer", "python", "java", "ai", "ml",
                "cloud", "devops", "backend", "full stack", "sql", "analytics",
                "cybersecurity", "security", "soc", "infosec", "pentest", "appsec", "forensics",
            )
        )
        req_score = (len(matched_req) / len(req_skills) * 100.0) if req_skills else (45.0 if is_tech_role else 10.0)
        pref_score = (len(matched_pref) / len(pref_skills) * 100.0) if pref_skills else (40.0 if is_tech_role else 10.0)

        # Eligibility check (strictly separate from match score: Eligible | Possibly eligible | Not eligible)
        ineligibility_reasons: List[str] = []
        possible_reasons: List[str] = []
        now = datetime.now(timezone.utc)
        if job.is_expired or (job.deadline_at and job.deadline_at.replace(tzinfo=timezone.utc) < now):
            ineligibility_reasons.append("Job posting or application deadline has expired.")

        if not job.is_india_verified:
            ineligibility_reasons.append("Location is not verified as available in India.")

        cand_grad_year = profile.graduation_year
        if cand_grad_year:
            if job.graduation_year_min and cand_grad_year < job.graduation_year_min:
                ineligibility_reasons.append(
                    f"Graduation year {cand_grad_year} is earlier than required minimum {job.graduation_year_min}."
                )
            if job.graduation_year_max and cand_grad_year > job.graduation_year_max:
                ineligibility_reasons.append(
                    f"Graduation year {cand_grad_year} is later than required maximum {job.graduation_year_max}."
                )
        elif job.graduation_year_min or job.graduation_year_max:
            possible_reasons.append("Graduation year requirement present; verify your graduation year in Profile.")

        # Check explicit multi-year experience requirement for students/freshers
        req_exp_low = (job.required_experience or "").lower()
        exp_years_match = re.search(r"(\d+)\s*\+?\s*years?", req_exp_low)
        if exp_years_match and int(exp_years_match.group(1)) >= 2 and not profile.work_experience:
            ineligibility_reasons.append(
                f"Requires {job.required_experience} of professional experience."
            )
        elif "not specified" in req_exp_low:
            possible_reasons.append("Experience requirement not explicitly specified by employer.")

        if ineligibility_reasons:
            eligibility_status = "Not eligible"
        elif possible_reasons:
            eligibility_status = "Possibly eligible"
        else:
            eligibility_status = "Eligible"

        edu_score = 30.0 if ineligibility_reasons else (80.0 if possible_reasons else 95.0)
        if not profile.current_degree and not profile.education_items:
            edu_score = min(edu_score, 60.0)

        # Projects, certifications, coding profiles & experience semantic relevance
        proj_texts = []
        for p in (profile.projects or []):
            proj_texts.append(f"{p.title} {p.description} {p.solution} {' '.join(p.bullets or [])} {' '.join(p.tech_stack or [])}")
        for w_exp in (profile.work_experience_items or []):
            proj_texts.append(f"{w_exp.job_title} {w_exp.company_name} {' '.join(w_exp.responsibilities or [])} {' '.join(w_exp.technologies_used or [])}")
        for exp in (profile.work_experience or []):
            if isinstance(exp, dict):
                proj_texts.append(f"{exp.get('role', '')} {exp.get('company', '')} {' '.join(exp.get('bullets', []))}")
        for cert in (profile.certifications or []):
            proj_texts.append(f"{cert.name} {cert.issuer}")
        for cp in (profile.coding_profiles or []):
            proj_texts.append(f"{cp.platform} {' '.join(cp.badges or [])}")
        candidate_narrative = (
            f"{profile.headline} {profile.specialization} {profile.career_objective} "
            f"{profile.summary} {' '.join(profile.preferred_roles or [])} {' '.join(proj_texts)} {' '.join(candidate_skills)}"
        )
        if resume and resume.raw_text:
            candidate_narrative = f"{candidate_narrative} {resume.raw_text[:3000]}"

        job_narrative = f"{job.title} {job.company} {job.description} {' '.join(req_skills)} {' '.join(pref_skills)}"

        semantic_sim = 0.0
        if self.ai.active_provider != "local_fallback":
            vec_a = await self.ai.get_embedding(candidate_narrative)
            vec_b = await self.ai.get_embedding(job_narrative)
            if vec_a and vec_b:
                semantic_sim = self.ai.cosine_similarity(vec_a, vec_b)
        if semantic_sim == 0.0:
            semantic_sim = self.ai.lexical_cosine_similarity(candidate_narrative, job_narrative)

        proj_exp_score = min(100.0, max(35.0, semantic_sim * 135.0))
        if not profile.projects and not profile.work_experience:
            proj_exp_score = min(proj_exp_score, 60.0)

        # Location & preferences
        loc_score = 80.0
        if profile.work_mode_preference and profile.work_mode_preference != "any":
            if job.work_mode == profile.work_mode_preference or job.work_mode == "remote":
                loc_score = 100.0
            else:
                loc_score = 55.0
        if profile.preferred_locations:
            pref_locs_low = [l.lower() for l in profile.preferred_locations]
            if any(l in (job.location or "").lower() for l in pref_locs_low) or job.work_mode == "remote":
                loc_score = max(loc_score, 95.0)

        overall_score = round(
            req_score * w["required_skills"]
            + pref_score * w["preferred_skills"]
            + edu_score * w["education_eligibility"]
            + proj_exp_score * w["projects_experience"]
            + loc_score * w["location_preferences"],
            1,
        )
        # Never report 100% unless all required & preferred skills match and candidate is Eligible
        if overall_score >= 100.0 and (missing_req or missing_pref or eligibility_status != "Eligible"):
            overall_score = 98.0
        overall_score = max(0.0, min(100.0, overall_score))

        why_matches: List[str] = []
        why_not_matches: List[str] = []
        suggestions: List[str] = []

        if matched_req:
            why_matches.append(f"Matches {len(matched_req)}/{len(req_skills)} required skills: {', '.join(matched_req)}.")
        if matched_pref:
            why_matches.append(f"Matches preferred skills: {', '.join(matched_pref)}.")
        if eligibility_status == "Eligible":
            why_matches.append("Meets India location, graduation year, and academic eligibility criteria.")
        elif eligibility_status == "Possibly eligible":
            why_not_matches.extend(possible_reasons)
        if semantic_sim >= 0.25:
            why_matches.append("Projects and technical background align well with the job description.")

        if ineligibility_reasons:
            why_not_matches.extend(ineligibility_reasons)
        if missing_req:
            why_not_matches.append(f"Missing required skills: {', '.join(missing_req)}.")
            suggestions.append(
                f"If you have experience with {', '.join(missing_req[:3])}, add them explicitly to your verified skills and project bullets."
            )
        if missing_pref:
            suggestions.append(f"Consider highlighting any familiarity with preferred skills: {', '.join(missing_pref[:3])}.")
        if not profile.projects:
            suggestions.append("Add 2-3 technical projects with measurable outcomes to boost project relevance.")

        return {
            "overall_score": overall_score,
            "category": self.categorize(overall_score),
            "eligibility_status": eligibility_status,
            "ineligibility_reasons": ineligibility_reasons,
            "score_breakdown": {
                "required_skills": round(req_score, 1),
                "preferred_skills": round(pref_score, 1),
                "education_eligibility": round(edu_score, 1),
                "projects_experience": round(proj_exp_score, 1),
                "location_preferences": round(loc_score, 1),
                "semantic_similarity": round(semantic_sim * 100.0, 1),
            },
            "matched_skills": matched_req + matched_pref,
            "missing_skills": missing_req + missing_pref,
            "why_matches": why_matches,
            "why_not_matches": why_not_matches,
            "resume_suggestions": suggestions,
        }

import copy
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.ai.job_analyzer import JobDescriptionAnalyzer
from app.ai.provider import AIProviderService
from app.ai.resume_parser import (
    KNOWN_CLOUD,
    KNOWN_DATABASES,
    KNOWN_FRAMEWORKS,
    KNOWN_PROGRAMMING_LANGUAGES,
    ResumeParserService,
)
from app.core.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_ATS_EXTENSIONS = {".pdf", ".docx"}

ACTION_VERBS = {
    "built", "designed", "developed", "implemented", "architected", "engineered",
    "automated", "optimized", "reduced", "improved", "increased", "launched",
    "deployed", "led", "created", "secured", "analyzed", "tested", "integrated",
    "configured", "monitored", "resolved", "researched", "delivered", "streamlined",
}

WEAK_PHRASES = (
    "responsible for", "worked on", "helped with", "assisted in", "duties included",
    "tasked with", "participated in", "hardworking", "team player",
)

ATS_RECOMMENDATIONS_PROMPT = """You are a strict, truthful ATS Resume Coach.
Analyze the candidate's parsed resume summary and the target job description.
NEVER invent work experience, internships, certifications, projects, skills, dates, or metrics.
If a bullet lacks a measurable metric, use the exact placeholder "[add measurable result]" instead of inventing numbers.

Return valid JSON:
{
  "recommendations": [
    {
      "id": "rec-1",
      "section": "summary | skills | experience | projects | formatting",
      "problem": "string",
      "why_it_matters": "string",
      "suggested_improvement": "string",
      "example_bullet": "string"
    }
  ]
}"""

ATS_IMPROVE_PROMPT = """You are a strict, truthful Resume Editor.
Improve the candidate's resume summary and bullet phrasing for the target job description based ONLY on the selected instructions and verified facts in the resume.
STRICT RULES:
1. NEVER invent work experience, internships, certifications, projects, skills, dates, or metrics.
2. Preserve full_name, email, phone, location, education, certifications, and genuine dates exactly.
3. If a bullet lacks numbers/metrics, use "[add measurable result]" rather than inventing any number.

Return valid JSON:
{
  "summary": "string",
  "experience_bullets": [["string"]],
  "project_bullets": [["string"]],
  "changes": [
    {"section": "string", "before": "string", "after": "string", "reason": "string"}
  ]
}"""


def validate_and_extract_resume_text(file_bytes: bytes, filename: str) -> Tuple[str, str]:
    """Validate uploaded PDF/DOCX bytes safely, extract text via temp file, and always delete temp file."""
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(file_bytes) > max_bytes:
        raise ValueError(f"File size exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit.")

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_ATS_EXTENSIONS:
        raise ValueError("Unsupported file type. Please upload a PDF or DOCX resume.")

    if ext == ".pdf" and not file_bytes.lstrip().startswith(b"%PDF"):
        raise ValueError("Invalid PDF file signature. Please upload a valid PDF document.")
    if ext == ".docx" and not file_bytes.startswith(b"PK"):
        raise ValueError("Invalid DOCX file signature. Please upload a valid Word (.docx) document.")

    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name
        parser = ResumeParserService()
        raw_text = parser.extract_text(tmp_path, ext.lstrip("."))
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    cleaned = (raw_text or "").strip()
    if len(cleaned) < 40:
        raise ValueError(
            "No extractable text found in this file. If this is a scanned or image-based PDF, "
            "please upload a text-based PDF or DOCX file."
        )
    return cleaned, ext.lstrip(".")


def _flatten_parsed_skills(parsed: Dict[str, Any]) -> List[str]:
    skills_obj = parsed.get("skills") or {}
    flat: List[str] = []
    if isinstance(skills_obj, dict):
        for vals in skills_obj.values():
            if isinstance(vals, list):
                flat.extend(str(v).strip() for v in vals if str(v).strip())
    elif isinstance(skills_obj, list):
        flat.extend(str(v).strip() for v in skills_obj if str(v).strip())
    seen = set()
    out = []
    for s in flat:
        if s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def _extract_jd_keywords(job_description: str, required_skills: List[str], preferred_skills: List[str]) -> List[str]:
    jd_low = (job_description or "").lower()
    known = KNOWN_PROGRAMMING_LANGUAGES | KNOWN_FRAMEWORKS | KNOWN_DATABASES | KNOWN_CLOUD | {
        "cybersecurity", "security", "soc", "siem", "vulnerability", "penetration testing",
        "network security", "cloud security", "application security", "appsec", "devsecops",
        "owasp", "iam", "incident response", "threat intelligence", "linux", "networking",
        "tcp/ip", "rest api", "microservices", "machine learning", "data engineering",
        "git", "agile", "unit testing", "system design",
    }
    found: List[str] = []
    seen = {s.lower() for s in required_skills + preferred_skills}
    for term in sorted(known):
        if term in seen:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", jd_low):
            seen.add(term)
            found.append(term.title() if len(term) > 3 else term.upper())
    return found


def _normalize_weights() -> Dict[str, float]:
    s = get_settings()
    raw = {
        "skills_match": max(0.0, s.ATS_WEIGHT_SKILLS),
        "keyword_match": max(0.0, s.ATS_WEIGHT_KEYWORDS),
        "experience_match": max(0.0, s.ATS_WEIGHT_EXPERIENCE),
        "education_match": max(0.0, s.ATS_WEIGHT_EDUCATION),
        "resume_structure": max(0.0, s.ATS_WEIGHT_STRUCTURE),
        "formatting": max(0.0, s.ATS_WEIGHT_FORMATTING),
    }
    total = sum(raw.values()) or 1.0
    return {k: v / total for k, v in raw.items()}


def _to_generator_content(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Convert ResumeParserService output into ResumeGeneratorService-compatible structure."""
    return {
        "full_name": parsed.get("full_name") or "",
        "email": parsed.get("email") or "",
        "phone": parsed.get("phone") or "",
        "location": parsed.get("location") or "",
        "linkedin_url": parsed.get("linkedin_url") or "",
        "github_url": parsed.get("github_url") or "",
        "portfolio_url": parsed.get("portfolio_url") or "",
        "summary": parsed.get("summary") or "",
        "skills": _flatten_parsed_skills(parsed),
        "education": parsed.get("education") or [],
        "work_experience": parsed.get("work_experience") or [],
        "projects": parsed.get("projects") or [],
        "certifications": parsed.get("certifications") or [],
        "achievements": parsed.get("achievements") or [],
    }


class ATSCheckerService:
    """Truthful, weighted ATS compatibility analyzer and non-fabricating resume improver."""

    def __init__(self) -> None:
        self.parser = ResumeParserService()
        self.jd_analyzer = JobDescriptionAnalyzer()
        self.ai = AIProviderService()

    def _detect_issues(self, raw_text: str, parsed: Dict[str, Any]) -> List[Dict[str, str]]:
        issues: List[Dict[str, str]] = []
        low = raw_text.lower()

        if not parsed.get("email") or not parsed.get("phone"):
            issues.append({
                "issue": "Missing or incomplete contact information",
                "severity": "high",
                "why_it_matters": "Recruiters and ATS parsers require both an email address and phone number to index and contact you.",
                "how_to_fix": "Place your email, phone number, city, and LinkedIn/GitHub links in plain text at the top of the resume.",
            })

        if not parsed.get("summary") and "summary" not in low and "objective" not in low:
            issues.append({
                "issue": "Missing Professional Summary / Objective section",
                "severity": "medium",
                "why_it_matters": "A 2-3 line summary helps ATS and recruiters immediately understand your target role and core strengths.",
                "how_to_fix": "Add a concise Summary section tailored to the target role using your verified skills and degree.",
            })

        skills_flat = _flatten_parsed_skills(parsed)
        if not skills_flat or ("skills" not in low and "technical skills" not in low):
            issues.append({
                "issue": "Missing or hard-to-parse Technical Skills section",
                "severity": "high",
                "why_it_matters": "ATS systems rely on a dedicated Skills section to match required technical keywords.",
                "how_to_fix": "Add a clearly labeled 'Technical Skills' section with comma-separated skills grouped by category.",
            })

        if not parsed.get("education") and "education" not in low and "b.tech" not in low and "bachelor" not in low:
            issues.append({
                "issue": "Missing Education section",
                "severity": "high",
                "why_it_matters": "Most Indian internships and fresher roles screen for degree, specialization, and graduation year.",
                "how_to_fix": "Include an 'Education' section with your degree, specialization, institution, and expected graduation year.",
            })

        work = parsed.get("work_experience") or []
        projects = parsed.get("projects") or []
        if not work and not projects:
            issues.append({
                "issue": "Missing Experience or Projects details",
                "severity": "high",
                "why_it_matters": "Without projects or internships, ATS and hiring managers cannot verify practical application of your skills.",
                "how_to_fix": "Add 2-3 technical projects or internships with bullet points describing tools used and outcomes.",
            })

        bullets: List[str] = []
        for w in work:
            bullets.extend(w.get("bullets") or [])
        for p in projects:
            bullets.extend(p.get("bullets") or [])
        if not bullets:
            bullets = [ln.strip() for ln in raw_text.splitlines() if ln.strip().startswith(("-", "*", "•"))]

        if bullets:
            weak_count = sum(1 for b in bullets if any(wp in b.lower() for wp in WEAK_PHRASES))
            action_count = sum(1 for b in bullets if b.strip().lstrip("-•* ").split(" ")[0].lower().rstrip(".,:") in ACTION_VERBS)
            if weak_count > 0 or action_count < max(1, len(bullets) // 3):
                issues.append({
                    "issue": "Weak or generic bullet point phrasing",
                    "severity": "medium",
                    "why_it_matters": "Passive phrases like 'responsible for' or 'worked on' reduce impact compared to strong action verbs.",
                    "how_to_fix": "Start bullets with strong action verbs (Built, Designed, Implemented, Automated, Secured) followed by the tech used.",
                })

        has_metrics = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|x|k|users|requests|endpoints|projects)\b", low))
        if not has_metrics:
            issues.append({
                "issue": "Missing measurable achievements or metrics",
                "severity": "medium",
                "why_it_matters": "Quantified outcomes (latency reduced, users served, vulnerabilities fixed) significantly improve recruiter shortlisting.",
                "how_to_fix": "Add real metrics to your projects/experience where available (e.g., [add measurable result]).",
            })

        date_formats = {
            "slash": bool(re.search(r"\b\d{1,2}/\d{2,4}\b", raw_text)),
            "month_year": bool(re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}\b", low)),
            "year_range": bool(re.search(r"\b20\d{2}\s*[-–]\s*(?:20\d{2}|present)\b", low)),
        }
        if sum(date_formats.values()) > 2:
            issues.append({
                "issue": "Inconsistent date formats",
                "severity": "low",
                "why_it_matters": "Mixed date styles (e.g. MM/YYYY vs Month YYYY) can confuse ATS timeline parsers.",
                "how_to_fix": "Standardize all dates to one format such as 'Mon YYYY - Mon YYYY' (e.g. 'Aug 2023 - Present').",
            })

        special_symbols = len(re.findall(r"[│┃┆┇┌┐└┘├┤┬┴┼★☆♦▪▫►❖]", raw_text))
        if special_symbols > 4 or raw_text.count("|") > 12:
            issues.append({
                "issue": "Potential ATS-unfriendly formatting elements",
                "severity": "medium",
                "why_it_matters": "Heavy tables, box-drawing symbols, or multi-column layouts can scramble reading order in legacy ATS parsers.",
                "how_to_fix": "Use a clean single-column layout with standard section headings and simple bullet points.",
            })

        return issues

    def _build_fallback_recommendations(
        self,
        missing_important: List[str],
        issues: List[Dict[str, str]],
        parsed: Dict[str, Any],
        job_title: str,
    ) -> List[Dict[str, str]]:
        recs: List[Dict[str, str]] = []
        if missing_important:
            recs.append({
                "id": "rec-keywords",
                "section": "skills",
                "problem": f"Missing {len(missing_important)} important job keywords: {', '.join(missing_important[:5])}",
                "why_it_matters": "ATS filters rank resumes higher when required job terms appear in Skills and Project bullets.",
                "suggested_improvement": "If you genuinely have hands-on experience with any of these tools, list them in Technical Skills and reference them in the relevant project.",
                "example_bullet": f"Implemented {missing_important[0]} workflows in an academic/personal project to achieve [add measurable result].",
            })
        if not parsed.get("summary"):
            recs.append({
                "id": "rec-summary",
                "section": "summary",
                "problem": "Missing targeted professional summary",
                "why_it_matters": "Helps ATS and hiring managers immediately map your degree and core skills to the role.",
                "suggested_improvement": f"Add a concise 2-3 line summary tailored to {job_title or 'the target role'} using only verified skills.",
                "example_bullet": f"Computer Science undergraduate targeting {job_title or 'Software/Security'} roles with hands-on project experience in [your top verified skills].",
            })
        for idx, iss in enumerate(issues[:3], start=1):
            if any(r["problem"] == iss["issue"] for r in recs):
                continue
            recs.append({
                "id": f"rec-issue-{idx}",
                "section": "formatting" if "format" in iss["issue"].lower() or "date" in iss["issue"].lower() else "experience",
                "problem": iss["issue"],
                "why_it_matters": iss["why_it_matters"],
                "suggested_improvement": iss["how_to_fix"],
                "example_bullet": "Engineered [verified component] using [verified tech stack], resulting in [add measurable result].",
            })
        return recs[:6]

    async def analyze_resume(
        self,
        raw_text: str,
        filename: str,
        job_description: str,
        job_title: str = "",
        company: str = "",
    ) -> Dict[str, Any]:
        try:
            parsed = await self.parser.parse_resume_text(raw_text)
        except Exception as exc:
            logger.warning("ATS resume parser AI call failed, using deterministic fallback: %s", type(exc).__name__)
            parsed = self.parser._deterministic_parse(raw_text)

        try:
            jd_info = await self.jd_analyzer.analyze(job_title or "Target Role", job_description)
        except Exception as exc:
            logger.warning("ATS JD analyzer AI call failed, using deterministic fallback: %s", type(exc).__name__)
            jd_info = {"required_skills": _extract_jd_keywords(job_description, [], []), "preferred_skills": []}

        req_skills = jd_info.get("required_skills") or []
        pref_skills = jd_info.get("preferred_skills") or []
        jd_keywords = _extract_jd_keywords(job_description, req_skills, pref_skills)

        resume_low = raw_text.lower()
        resume_skills_low = {s.lower() for s in _flatten_parsed_skills(parsed)}

        def in_resume(term: str) -> bool:
            t = term.lower().strip()
            if not t:
                return False
            if t in resume_skills_low:
                return True
            return bool(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", resume_low))

        matched_keywords: List[str] = []
        missing_important: List[str] = []
        suggested_keywords: List[str] = []

        for sk in req_skills:
            if in_resume(sk):
                matched_keywords.append(sk)
            else:
                missing_important.append(sk)

        for kw in pref_skills + jd_keywords:
            if kw in matched_keywords or kw in missing_important:
                continue
            if in_resume(kw):
                matched_keywords.append(kw)
            else:
                suggested_keywords.append(kw)

        # Category scores (0 - 100)
        if req_skills:
            skills_score = round((sum(1 for s in req_skills if in_resume(s)) / len(req_skills)) * 100.0, 1)
        else:
            skills_score = 75.0 if resume_skills_low else 30.0

        all_kw = list(dict.fromkeys(req_skills + pref_skills + jd_keywords))
        if all_kw:
            keyword_score = round((sum(1 for k in all_kw if in_resume(k)) / len(all_kw)) * 100.0, 1)
        else:
            keyword_score = 65.0

        work = parsed.get("work_experience") or []
        projects = parsed.get("projects") or []
        has_metrics = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|x|k|users|requests|endpoints)\b", resume_low))
        exp_score = 25.0
        if work:
            exp_score += 35.0
        if projects:
            exp_score += min(30.0, len(projects) * 12.0)
        if has_metrics:
            exp_score += 10.0
        exp_score = min(100.0, round(exp_score, 1))

        edu = parsed.get("education") or []
        certs = parsed.get("certifications") or []
        edu_score = 30.0
        if edu or any(k in resume_low for k in ("b.tech", "btech", "b.e", "bachelor", "master", "computer science")):
            edu_score += 50.0
        if certs:
            edu_score += 20.0
        edu_score = min(100.0, round(edu_score, 1))

        structure_checks = [
            bool(parsed.get("email")),
            bool(parsed.get("phone")),
            bool(parsed.get("summary") or "summary" in resume_low or "objective" in resume_low),
            bool(resume_skills_low or "skills" in resume_low),
            bool(edu or "education" in resume_low),
            bool(work or projects),
        ]
        structure_score = round((sum(1 for c in structure_checks if c) / len(structure_checks)) * 100.0, 1)

        issues = self._detect_issues(raw_text, parsed)
        fmt_penalty = sum(15.0 if i["severity"] == "high" else (10.0 if i["severity"] == "medium" else 5.0) for i in issues if "format" in i["issue"].lower() or "date" in i["issue"].lower() or "bullet" in i["issue"].lower() or "achiev" in i["issue"].lower())
        formatting_score = max(30.0, round(100.0 - fmt_penalty, 1))

        category_scores = {
            "skills_match": skills_score,
            "keyword_match": keyword_score,
            "experience_match": exp_score,
            "education_match": edu_score,
            "resume_structure": structure_score,
            "formatting": formatting_score,
        }
        weights = _normalize_weights()
        ats_score = round(sum(category_scores[k] * weights[k] for k in category_scores), 1)

        if ats_score >= 75:
            status_label = "Strong"
        elif ats_score >= 55:
            status_label = "Good"
        else:
            status_label = "Needs Improvement"

        # AI recommendations with graceful deterministic fallback
        recommendations: List[Dict[str, str]] = []
        try:
            ai_resp = await self.ai.generate_json(
                system_prompt=ATS_RECOMMENDATIONS_PROMPT,
                user_prompt=(
                    f"Target Job: {job_title or 'Target Role'} at {company or 'Company'}\n"
                    f"Missing Important Keywords: {missing_important[:10]}\n"
                    f"Detected Issues: {[i['issue'] for i in issues]}\n"
                    f"Verified Skills: {_flatten_parsed_skills(parsed)[:20]}\n"
                    f"Experience Count: {len(work)}, Projects Count: {len(projects)}\n"
                    f"Job Description Excerpt: {job_description[:2500]}"
                ),
                service_name="ATSCheckerService",
            )
            if ai_resp and isinstance(ai_resp.parsed_json, dict):
                raw_recs = ai_resp.parsed_json.get("recommendations") or []
                if isinstance(raw_recs, list) and raw_recs:
                    recommendations = [
                        {
                            "id": str(r.get("id") or f"rec-{idx}"),
                            "section": str(r.get("section") or "experience"),
                            "problem": str(r.get("problem") or ""),
                            "why_it_matters": str(r.get("why_it_matters") or ""),
                            "suggested_improvement": str(r.get("suggested_improvement") or ""),
                            "example_bullet": str(r.get("example_bullet") or ""),
                        }
                        for idx, r in enumerate(raw_recs[:6], start=1)
                        if isinstance(r, dict) and r.get("problem")
                    ]
        except Exception as exc:
            logger.warning("AI ATS recommendations failed, using deterministic fallback: %s", type(exc).__name__)

        if not recommendations:
            recommendations = self._build_fallback_recommendations(missing_important, issues, parsed, job_title)

        summary_msg = (
            f"Estimated ATS Compatibility Score: {ats_score}/100 ({status_label}). "
            f"Matched {len(matched_keywords)} relevant keywords; {len(missing_important)} important job requirements are missing."
        )

        return {
            "ats_score": ats_score,
            "score_label": "Estimated ATS Compatibility Score",
            "status_label": status_label,
            "category_scores": category_scores,
            "weights": {k: round(v * 100, 1) for k, v in weights.items()},
            "matched_keywords": matched_keywords[:25],
            "missing_important_keywords": missing_important[:20],
            "suggested_keywords": suggested_keywords[:15],
            "issues": issues,
            "recommendations": recommendations,
            "analysis_summary": summary_msg,
            "resume_filename": filename,
            "parsed_resume": _to_generator_content(parsed),
            "ai_provider": self.ai.active_provider,
        }

    async def improve_resume(
        self,
        resume_content: Dict[str, Any],
        job_description: str,
        selected_instructions: List[str],
        job_title: str = "",
        company: str = "",
    ) -> Dict[str, Any]:
        original = copy.deepcopy(resume_content)
        improved = copy.deepcopy(resume_content)
        changes: List[Dict[str, str]] = []

        jd_info = await self.jd_analyzer.analyze(job_title or "Target Role", job_description)
        req_skills = jd_info.get("required_skills") or []
        verified_skills = [str(s).strip() for s in (improved.get("skills") or []) if str(s).strip()]

        # Reorder verified skills so JD-matched skills appear first (never inventing new skills)
        req_low = {s.lower() for s in req_skills}
        reordered = [s for s in verified_skills if s.lower() in req_low] + [
            s for s in verified_skills if s.lower() not in req_low
        ]
        if reordered != verified_skills:
            improved["skills"] = reordered
            changes.append({
                "section": "Technical Skills",
                "before": ", ".join(verified_skills[:8]),
                "after": ", ".join(reordered[:8]),
                "reason": "Prioritized verified skills that match the target job requirements.",
            })

        ai_applied = False
        try:
            ai_resp = await self.ai.generate_json(
                system_prompt=ATS_IMPROVE_PROMPT,
                user_prompt=(
                    f"Target Job: {job_title or 'Target Role'} at {company or 'Company'}\n"
                    f"Selected Instructions: {selected_instructions}\n"
                    f"Original Summary: {original.get('summary', '')}\n"
                    f"Verified Skills: {reordered}\n"
                    f"Work Experience Bullets: {[w.get('bullets', []) for w in (original.get('work_experience') or [])]}\n"
                    f"Project Bullets: {[p.get('bullets', []) for p in (original.get('projects') or [])]}\n"
                    f"Job Description Excerpt: {job_description[:2000]}"
                ),
                service_name="ATSResumeImprover",
            )
            if ai_resp and isinstance(ai_resp.parsed_json, dict):
                pj = ai_resp.parsed_json
                if pj.get("summary") and isinstance(pj["summary"], str):
                    improved["summary"] = pj["summary"].strip()
                    ai_applied = True
                exp_bullets = pj.get("experience_bullets")
                if isinstance(exp_bullets, list):
                    for idx, exp in enumerate(improved.get("work_experience") or []):
                        if idx < len(exp_bullets) and isinstance(exp_bullets[idx], list) and exp_bullets[idx]:
                            exp["bullets"] = [str(b) for b in exp_bullets[idx]]
                proj_bullets = pj.get("project_bullets")
                if isinstance(proj_bullets, list):
                    for idx, proj in enumerate(improved.get("projects") or []):
                        if idx < len(proj_bullets) and isinstance(proj_bullets[idx], list) and proj_bullets[idx]:
                            proj["bullets"] = [str(b) for b in proj_bullets[idx]]
                if isinstance(pj.get("changes"), list):
                    for ch in pj["changes"]:
                        if isinstance(ch, dict) and ch.get("reason"):
                            changes.append({
                                "section": str(ch.get("section") or "Resume"),
                                "before": str(ch.get("before") or ""),
                                "after": str(ch.get("after") or ""),
                                "reason": str(ch.get("reason") or ""),
                            })
        except Exception as exc:
            logger.warning("AI resume improvement failed, using deterministic enhancement: %s", type(exc).__name__)

        if not ai_applied:
            top_matched = [s for s in reordered if s.lower() in req_low] or reordered[:5]
            old_sum = (original.get("summary") or "").strip()
            target_label = job_title or "software & security engineering"
            new_sum = (
                f"Candidate targeting {target_label} roles with verified hands-on experience in "
                f"{', '.join(top_matched[:5]) or 'core engineering'}. "
                + (old_sum if old_sum else "Focused on building reliable, well-tested systems.")
            ).strip()
            if new_sum != old_sum:
                improved["summary"] = new_sum
                changes.append({
                    "section": "Summary",
                    "before": old_sum or "(No summary section)",
                    "after": new_sum,
                    "reason": "Added a role-aligned summary highlighting verified matching skills.",
                })

            for proj in improved.get("projects") or []:
                bullets = proj.get("bullets") or []
                updated_bullets = []
                for b in bullets:
                    b_clean = str(b).strip()
                    if not re.search(r"\d", b_clean) and "[add measurable result]" not in b_clean:
                        updated_bullets.append(f"{b_clean.rstrip('.')} — achieving [add measurable result].")
                    else:
                        updated_bullets.append(b_clean)
                if updated_bullets != bullets:
                    proj["bullets"] = updated_bullets
                    changes.append({
                        "section": f"Project: {proj.get('title') or 'Project'}",
                        "before": bullets[0] if bullets else "",
                        "after": updated_bullets[0] if updated_bullets else "",
                        "reason": "Added measurable-result placeholder so you can fill in real outcomes without fabricating numbers.",
                    })

        return {
            "original_content": original,
            "improved_content": improved,
            "changes": changes,
        }

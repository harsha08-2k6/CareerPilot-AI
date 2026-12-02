import copy
import re
from typing import Any, Dict, List

from app.ai.provider import AIProviderService
from app.models.job import Job
from app.models.resume import Resume
from app.models.user import CandidateProfile
from app.services.profile_service import build_master_resume_content

TAILOR_SYSTEM_PROMPT = """You are a truthful ATS Resume Tailoring Assistant.
Your job is to tailor a candidate's resume for a specific job description using ONLY facts, skills, education, projects, and experience from the candidate's verified profile.

STRICT RULES:
1. NEVER invent experience, skills, certifications, metrics, or projects.
2. NEVER alter degree, college, or graduation year.
3. NEVER claim professional experience if the candidate only has academic projects.
4. You MAY rewrite the professional summary to highlight relevant verified skills, reorder skills so matching ones come first, and refine existing project bullets with stronger action verbs.

Return valid JSON:
{
  "summary": "string",
  "skills": ["string"],
  "projects": [
    {"title": "string", "bullets": ["string"], "tech_stack": ["string"]}
  ],
  "modifications": [
    {"id": "mod_1", "section": "summary|skills|projects", "reason": "string", "before": "string", "after": "string"}
  ]
}"""


class ResumeTailoringService:
    """Tailors a verified candidate resume for a specific job without fabricating any facts."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    def build_original_content(self, profile: CandidateProfile, resume: Resume) -> Dict[str, Any]:
        master = build_master_resume_content(profile)
        skills = list(master.get("skills") or [])
        if not skills and isinstance(resume.parsed_data, dict):
            for grp in (resume.parsed_data.get("skills") or {}).values():
                if isinstance(grp, list):
                    skills.extend(str(x) for x in grp)
        master["skills"] = list(dict.fromkeys(skills))
        if not master.get("full_name"):
            master["full_name"] = resume.parsed_data.get("full_name", "")
        if not master.get("email"):
            master["email"] = resume.parsed_data.get("email", "")
        if not master.get("phone"):
            master["phone"] = resume.parsed_data.get("phone", "")
        if not master.get("summary"):
            master["summary"] = resume.parsed_data.get("summary", "")
        return master

    async def tailor(self, profile: CandidateProfile, resume: Resume, job: Job) -> Dict[str, Any]:
        original = self.build_original_content(profile, resume)
        tailored = copy.deepcopy(original)
        modifications: List[Dict[str, Any]] = []

        job_skills_low = {s.lower() for s in (job.required_skills or []) + (job.preferred_skills or [])}

        # Try LLM tailoring first if configured
        ai_resp = await self.ai.generate_json(
            system_prompt=TAILOR_SYSTEM_PROMPT,
            user_prompt=(
                f"Target Job: {job.title} at {job.company}\n"
                f"Required Skills: {job.required_skills}\n"
                f"Preferred Skills: {job.preferred_skills}\n"
                f"Description: {job.description[:3000]}\n\n"
                f"Verified Candidate Content:\n{original}"
            ),
            service_name="ResumeTailoringService",
        )
        if ai_resp and ai_resp.parsed_json:
            data = ai_resp.parsed_json
            if isinstance(data.get("summary"), str) and data["summary"].strip():
                tailored["summary"] = data["summary"].strip()
            # Only keep skills that actually exist in original verified skills (anti-hallucination guard)
            orig_skills_map = {s.lower(): s for s in original["skills"]}
            if isinstance(data.get("skills"), list):
                filtered_skills = [orig_skills_map[s.lower()] for s in data["skills"] if isinstance(s, str) and s.lower() in orig_skills_map]
                # Append any remaining original skills
                for s in original["skills"]:
                    if s not in filtered_skills:
                        filtered_skills.append(s)
                tailored["skills"] = filtered_skills
            if isinstance(data.get("modifications"), list):
                modifications = data["modifications"]
            return {
                "original_content": original,
                "tailored_content": tailored,
                "modifications": modifications,
            }

        # Deterministic ATS tailoring fallback
        # 1. Reorder skills so job-matching skills appear first
        prioritized = [s for s in original["skills"] if s.lower() in job_skills_low]
        remaining = [s for s in original["skills"] if s.lower() not in job_skills_low]
        reordered_skills = prioritized + remaining
        if reordered_skills != original["skills"] and prioritized:
            tailored["skills"] = reordered_skills
            modifications.append({
                "id": "mod_skills",
                "section": "skills",
                "reason": f"Prioritized {len(prioritized)} job-relevant skills at the top for ATS visibility.",
                "before": ", ".join(original["skills"]),
                "after": ", ".join(reordered_skills),
            })

        # 2. Tailor summary using only verified profile data
        deg = profile.current_degree or (original["education"][0]["degree"] if original["education"] else "Computer Science student")
        top_skills = ", ".join(reordered_skills[:6]) if reordered_skills else "software and data engineering"
        new_summary = (
            f"{deg} candidate targeting {job.title} at {job.company}. "
            f"Verified hands-on experience with {top_skills}."
        )
        if new_summary != original["summary"]:
            tailored["summary"] = new_summary
            modifications.append({
                "id": "mod_summary",
                "section": "summary",
                "reason": f"Aligned professional summary with {job.title} keywords using verified skills only.",
                "before": original["summary"] or "(No summary)",
                "after": new_summary,
            })

        # 3. Strengthen project action verbs without altering facts
        action_verbs = {"built": "Engineered", "made": "Developed", "created": "Architected", "used": "Leveraged", "worked on": "Implemented"}
        for idx, proj in enumerate(tailored["projects"]):
            new_bullets = []
            changed = False
            for b in proj.get("bullets", []):
                updated_b = b.strip()
                for weak, strong in action_verbs.items():
                    if re.match(rf"^{weak}\b", updated_b, re.I):
                        updated_b = re.sub(rf"^{weak}\b", strong, updated_b, flags=re.I)
                        changed = True
                        break
                new_bullets.append(updated_b)
            if changed:
                modifications.append({
                    "id": f"mod_proj_{idx}",
                    "section": "projects",
                    "reason": f"Strengthened action verbs for project '{proj['title']}' for ATS readability.",
                    "before": " | ".join(proj.get("bullets", [])),
                    "after": " | ".join(new_bullets),
                })
                proj["bullets"] = new_bullets

        return {
            "original_content": original,
            "tailored_content": tailored,
            "modifications": modifications,
        }

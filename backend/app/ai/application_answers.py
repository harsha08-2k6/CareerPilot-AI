from typing import Any, Dict, List

from app.ai.provider import AIProviderService
from app.models.job import Job
from app.models.user import CandidateProfile

SENSITIVE_KEYWORDS = [
    "visa", "work authorization", "authorized to work", "sponsorship",
    "disability", "gender", "ethnicity", "race", "veteran", "criminal",
    "conviction", "salary expectation", "expected ctc", "stipend", "notice period",
]

ANSWER_SYSTEM_PROMPT = """You are a truthful Career Application Assistant.
Answer the job application question using ONLY facts from the candidate's verified profile.
NEVER invent experience, skills, certifications, or sensitive personal/legal information.
If the question cannot be answered accurately from the profile, set "needs_user_input": true and "answer": "".
Return JSON: {"answer": "string", "needs_user_input": false}"""


class ApplicationAnswerService:
    """Prepares truthful application form fields and answers from verified profile data."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    def build_standard_fields(self, profile: CandidateProfile) -> Dict[str, Any]:
        fields = {
            "full_name": profile.full_name,
            "email": profile.email,
            "phone": profile.phone,
            "current_city": profile.current_city or profile.location,
            "state": profile.state,
            "country": profile.country or "India",
            "college": profile.college,
            "degree": profile.current_degree,
            "specialization": profile.specialization,
            "graduation_year": profile.graduation_year,
            "education_status": profile.education_status,
            "cgpa": profile.cgpa,
            "skills": [s.name for s in (profile.skills or [])],
            "linkedin_url": profile.linkedin_url,
            "github_url": profile.github_url,
            "portfolio_url": profile.portfolio_url,
            "work_authorization_india": profile.work_authorization_india,
            "willing_to_relocate_india": profile.willing_to_relocate_india,
            "work_mode_preference": profile.work_mode_preference,
            "expected_stipend_salary": profile.expected_stipend_salary,
            "availability": profile.availability,
        }
        required_keys = ["full_name", "email", "phone", "current_city", "college", "degree", "graduation_year"]
        fields["missing_required_fields"] = [k for k in required_keys if not fields.get(k)]
        return fields

    def is_sensitive_question(self, question: str) -> bool:
        q_low = (question or "").lower()
        return any(kw in q_low for kw in SENSITIVE_KEYWORDS)

    async def prepare_answers(
        self,
        profile: CandidateProfile,
        job: Job,
        questions: List[str] | None = None,
    ) -> List[Dict[str, Any]]:
        default_questions = questions or [
            f"Why are you interested in the {job.title} role at {job.company}?",
            "Describe a relevant technical project from your background.",
            "What is your current degree, specialization, college, and expected graduation year?",
            "Are you authorized to work in India, and what is your availability / expected stipend?",
        ]

        results: List[Dict[str, Any]] = []
        skills_str = ", ".join(s.name for s in (profile.skills or [])[:8]) or "software and data engineering"
        top_proj = profile.projects[0] if profile.projects else None

        for q in default_questions:
            q_low = q.lower()
            # Use saved preferences for authorization/stipend/availability ONLY if explicitly provided
            if "authorized" in q_low or "work authorization" in q_low or "visa" in q_low:
                if profile.work_authorization_india:
                    ans_parts = [profile.work_authorization_india]
                    if profile.availability:
                        ans_parts.append(f"Availability: {profile.availability}")
                    if profile.expected_stipend_salary:
                        ans_parts.append(f"Expected compensation: {profile.expected_stipend_salary}")
                    results.append({
                        "question": q,
                        "answer": ". ".join(ans_parts),
                        "needs_user_input": False,
                        "is_sensitive": True,
                        "is_verified": True,
                    })
                else:
                    results.append({
                        "question": q,
                        "answer": "",
                        "needs_user_input": True,
                        "is_sensitive": True,
                        "is_verified": False,
                    })
                continue

            if self.is_sensitive_question(q):
                results.append({
                    "question": q,
                    "answer": "",
                    "needs_user_input": True,
                    "is_sensitive": True,
                    "is_verified": False,
                })
                continue

            ai_resp = await self.ai.generate_json(
                system_prompt=ANSWER_SYSTEM_PROMPT,
                user_prompt=(
                    f"Job: {job.title} at {job.company}\n"
                    f"Question: {q}\n"
                    f"Profile: name={profile.full_name}, degree={profile.current_degree}, "
                    f"specialization={profile.specialization}, college={profile.college}, "
                    f"grad_year={profile.graduation_year}, skills={skills_str}, "
                    f"projects={[p.title for p in (profile.projects or [])]}"
                ),
                service_name="ApplicationAnswerService",
            )
            if ai_resp and ai_resp.parsed_json:
                ans = str(ai_resp.parsed_json.get("answer", "")).strip()
                needs_input = bool(ai_resp.parsed_json.get("needs_user_input", False)) or not ans
                results.append({
                    "question": q,
                    "answer": ans,
                    "needs_user_input": needs_input,
                    "is_sensitive": False,
                    "is_verified": not needs_input,
                })
                continue

            if "degree" in q_low or "college" in q_low or "graduation" in q_low:
                if profile.current_degree or profile.college:
                    spec = f" ({profile.specialization})" if profile.specialization else ""
                    ans = f"I am pursuing {profile.current_degree or 'B.Tech'}{spec} at {profile.college or 'my university'}"
                    if profile.graduation_year:
                        ans += f", graduating in {profile.graduation_year}."
                    results.append({"question": q, "answer": ans, "needs_user_input": False, "is_sensitive": False, "is_verified": True})
                else:
                    results.append({"question": q, "answer": "", "needs_user_input": True, "is_sensitive": False, "is_verified": False})
            elif "project" in q_low:
                if top_proj:
                    tech = f" using {', '.join(top_proj.tech_stack)}" if top_proj.tech_stack else ""
                    ans = f"In '{top_proj.title}'{tech}, I worked on: {top_proj.description or (top_proj.bullets[0] if top_proj.bullets else 'building the core system')}."
                    results.append({"question": q, "answer": ans, "needs_user_input": False, "is_sensitive": False, "is_verified": True})
                else:
                    results.append({"question": q, "answer": "", "needs_user_input": True, "is_sensitive": False, "is_verified": False})
            elif "why" in q_low and "interested" in q_low:
                ans = (
                    f"I am excited about the {job.title} opportunity at {job.company} in India because it aligns with my "
                    f"technical background in {skills_str} and my academic focus."
                )
                results.append({"question": q, "answer": ans, "needs_user_input": False, "is_sensitive": False, "is_verified": True})
            else:
                results.append({"question": q, "answer": "", "needs_user_input": True, "is_sensitive": False, "is_verified": False})

        return results

from typing import Any, Dict, List

from app.ai.provider import AIProviderService
from app.models.job import Job
from app.models.user import CandidateProfile

INTERVIEW_PREP_PROMPT = """Generate a tailored interview preparation workspace using ONLY the candidate's verified profile and the target job description.
NEVER invent fake work experiences or projects in STAR answers.
Return JSON:
{
  "company_questions": ["string"],
  "technical_questions": ["string"],
  "behavioral_questions": ["string"],
  "star_answers": [
    {"question": "string", "situation": "string", "task": "string", "action": "string", "result": "string"}
  ],
  "coding_practice": ["string"],
  "revision_notes": ["string"],
  "mock_interview_prompts": ["string"]
}"""


class InterviewPreparationService:
    """Generates role- and project-grounded interview preparation materials."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    async def generate_workspace(self, profile: CandidateProfile, job: Job) -> Dict[str, Any]:
        projects_summary = [
            {"title": p.title, "description": p.description, "tech_stack": p.tech_stack, "bullets": p.bullets}
            for p in (profile.projects or [])
        ]
        skills_list = [s.name for s in (profile.skills or [])]

        ai_resp = await self.ai.generate_json(
            system_prompt=INTERVIEW_PREP_PROMPT,
            user_prompt=(
                f"Company: {job.company}\nRole: {job.title}\n"
                f"Required Skills: {job.required_skills}\n"
                f"Description: {job.description[:3000]}\n"
                f"Candidate Skills: {skills_list}\n"
                f"Verified Projects: {projects_summary}"
            ),
            service_name="InterviewPreparationService",
        )
        if ai_resp and ai_resp.parsed_json:
            return ai_resp.parsed_json

        req_skills = job.required_skills or skills_list[:5] or ["Python", "SQL", "Data Structures"]
        star_answers: List[Dict[str, str]] = []
        for p in (profile.projects or [])[:3]:
            tech = ", ".join(p.tech_stack or []) or "core engineering tools"
            star_answers.append({
                "question": f"Tell me about a challenging technical project you built ({p.title}).",
                "situation": f"While working on {p.title}, there was a need to design and implement a reliable solution using {tech}.",
                "task": f"My responsibility was to architect and deliver the {p.title} system cleanly.",
                "action": (p.bullets[0] if p.bullets else p.description or f"Implemented modular components using {tech}."),
                "result": f"Successfully completed {p.title} with verified functionality using {tech}.",
            })

        return {
            "company_questions": [
                f"What attracts you to {job.company}'s engineering culture and product?",
                f"How would your background in {', '.join(req_skills[:3])} help you contribute as a {job.title}?",
            ],
            "technical_questions": [
                f"Explain core concepts and trade-offs in {sk}." for sk in req_skills[:5]
            ] + [
                f"How would you design a scalable pipeline or API for {job.company}'s {job.title} team?"
            ],
            "behavioral_questions": [
                "Describe a time you debugged a difficult issue under a deadline.",
                "Tell me about a project where you had to learn a new technology quickly.",
                "How do you handle conflicting priorities or feedback in a team?",
            ],
            "star_answers": star_answers,
            "coding_practice": [
                "Arrays, Hash Maps, and Sliding Window (LeetCode Medium)",
                "SQL Joins, Window Functions, and Query Optimization",
                "Trees, Graphs, BFS/DFS, and Dynamic Programming fundamentals",
                f"System design & data modeling basics relevant to {job.title}",
            ],
            "revision_notes": [
                f"Review fundamentals of: {', '.join(req_skills[:6])}",
                "Prepare 2-minute walkthroughs for each project on your resume.",
                f"Research {job.company}'s recent engineering blog posts and products.",
            ],
            "mock_interview_prompts": [
                f"Walk me through your most impactful project and how it relates to {job.title}.",
                f"If a production query or API endpoint slows down by 10x, how do you diagnose it?",
            ],
        }

import re
from typing import Any, Dict, List

from app.ai.provider import AIProviderService
from app.ai.resume_parser import (
    KNOWN_CLOUD,
    KNOWN_DATABASES,
    KNOWN_FRAMEWORKS,
    KNOWN_PROGRAMMING_LANGUAGES,
)

ALL_TECH_SKILLS = KNOWN_PROGRAMMING_LANGUAGES | KNOWN_FRAMEWORKS | KNOWN_DATABASES | KNOWN_CLOUD | {
    "machine learning", "deep learning", "nlp", "data engineering", "etl", "elt",
    "data warehouse", "data modeling", "rest api", "graphql", "microservices",
    "system design", "git", "github", "agile", "mlops", "llm", "rag",
    "cybersecurity", "network security", "information security", "cloud security",
    "application security", "appsec", "devsecops", "penetration testing",
    "vulnerability assessment", "ethical hacking", "digital forensics", "siem",
    "soc", "owasp", "burp suite", "nmap", "wireshark", "cryptography", "iam",
}

JD_ANALYZE_PROMPT = """Analyze the job description and extract structured requirements.
Return valid JSON:
{
  "required_skills": ["string"],
  "preferred_skills": ["string"],
  "minimum_qualification": "string",
  "graduation_year_min": null,
  "graduation_year_max": null,
  "work_mode": "remote|hybrid|onsite",
  "opportunity_type": "internship|full_time|trainee|research"
}"""


class JobDescriptionAnalyzer:
    """Analyzes job descriptions using AI or deterministic extraction."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    async def analyze(self, title: str, description: str) -> Dict[str, Any]:
        ai_resp = await self.ai.generate_json(
            system_prompt=JD_ANALYZE_PROMPT,
            user_prompt=f"Title: {title}\n\nDescription:\n{(description or '')[:8000]}",
            service_name="JobDescriptionAnalyzer",
        )
        if ai_resp and ai_resp.parsed_json:
            return ai_resp.parsed_json

        return self._deterministic_analyze(title, description)

    def _deterministic_analyze(self, title: str, description: str) -> Dict[str, Any]:
        combined = f"{title}\n{description}".lower()
        found_skills: List[str] = []
        for sk in sorted(ALL_TECH_SKILLS):
            pattern = r"(?<![a-z0-9])" + re.escape(sk) + r"(?![a-z0-9])"
            if re.search(pattern, combined):
                formatted = sk.upper() if sk in {"sql", "aws", "gcp", "etl", "elt", "nlp", "llm", "rag", "mlops"} else sk.title()
                found_skills.append(formatted)

        # Split heuristically between required and preferred
        req_skills = found_skills[:8]
        pref_skills = found_skills[8:14]

        work_mode = "remote" if "remote" in combined else ("hybrid" if "hybrid" in combined else "onsite")
        if "intern" in combined:
            opp_type = "internship"
        elif "part-time" in combined or "part time" in combined:
            opp_type = "part_time"
        elif "graduate" in combined or "trainee" in combined or "fresher" in combined or "entry level" in combined or "entry-level" in combined:
            opp_type = "fresher"
        elif "research" in combined:
            opp_type = "research"
        else:
            opp_type = "full_time"

        exp_match = re.search(r"(\d+\s*[-–to]+\s*\d+\s*years?|\d+\+\s*years?|fresher|0\s*years?)", combined)
        req_exp = exp_match.group(1).strip() if exp_match else ("Fresher / Student" if opp_type in {"internship", "fresher"} else "Not specified")

        dur_match = re.search(r"(\d+\s*[-–to]*\s*\d*\s*months?)", combined)
        duration = dur_match.group(1).strip() if (dur_match and opp_type == "internship") else ""

        years = [int(y) for y in re.findall(r"\b(202[4-9]|2030)\b", combined)]
        grad_min = min(years) if years else None
        grad_max = max(years) if years else None

        min_qual = ""
        if re.search(r"\b(b\.?tech|b\.?e\.?|bachelor|computer science|cse)\b", combined):
            min_qual = "B.Tech / B.E. / Bachelor's in CS or related field"

        return {
            "required_skills": req_skills,
            "preferred_skills": pref_skills,
            "minimum_qualification": min_qual,
            "graduation_year_min": grad_min,
            "graduation_year_max": grad_max,
            "work_mode": work_mode,
            "opportunity_type": opp_type,
            "required_experience": req_exp,
            "internship_duration": duration,
        }

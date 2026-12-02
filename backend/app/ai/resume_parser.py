import logging
import re
from pathlib import Path
from typing import Any, Dict, List

import pymupdf  # PyMuPDF
from docx import Document

from app.ai.provider import AIProviderService

logger = logging.getLogger(__name__)

KNOWN_PROGRAMMING_LANGUAGES = {
    "python", "java", "c++", "c", "c#", "javascript", "typescript", "go", "golang",
    "rust", "scala", "kotlin", "swift", "r", "sql", "bash", "shell", "php", "ruby",
}
KNOWN_FRAMEWORKS = {
    "react", "next.js", "nextjs", "vue", "angular", "fastapi", "django", "flask",
    "spring", "spring boot", "express", "node.js", "nodejs", "tailwind", "tailwindcss",
    "pytorch", "tensorflow", "keras", "scikit-learn", "langchain", "spark", "pyspark",
    "airflow", "dbt", "kafka", "hadoop", "pandas", "numpy", "streamlit",
}
KNOWN_DATABASES = {
    "postgresql", "postgres", "mysql", "sqlite", "mongodb", "redis", "cassandra",
    "dynamodb", "elasticsearch", "snowflake", "bigquery", "redshift", "clickhouse",
    "oracle", "pinecone", "chromadb", "pgvector",
}
KNOWN_CLOUD = {
    "aws", "gcp", "google cloud", "azure", "docker", "kubernetes", "k8s", "terraform",
    "github actions", "ci/cd", "linux", "vercel", "netlify", "cloudflare", "databricks",
}

RESUME_PARSE_SYSTEM_PROMPT = """You are a strict, truthful Resume Parser AI.
Extract ONLY information explicitly present in the resume text.
NEVER invent, guess, or extrapolate skills, certifications, achievements, employment history, GPA, or graduation years.
If a field is missing, return an empty string, null, or empty array.

Return valid JSON matching this schema:
{
  "full_name": "string",
  "email": "string",
  "phone": "string",
  "location": "string",
  "headline": "string",
  "summary": "string",
  "linkedin_url": "string",
  "github_url": "string",
  "portfolio_url": "string",
  "other_links": ["string"],
  "education": [
    {
      "institution": "string",
      "degree": "string",
      "field_of_study": "string",
      "start_year": 2022,
      "graduation_year": 2026,
      "gpa_or_percentage": "string",
      "is_current": true
    }
  ],
  "skills": {
    "programming_languages": ["string"],
    "frameworks": ["string"],
    "databases": ["string"],
    "cloud_platforms": ["string"],
    "technical_skills": ["string"]
  },
  "certifications": [
    {"name": "string", "issuer": "string", "issue_date": "string", "credential_url": "string"}
  ],
  "work_experience": [
    {"company": "string", "role": "string", "duration": "string", "is_internship": true, "bullets": ["string"]}
  ],
  "projects": [
    {"title": "string", "description": "string", "bullets": ["string"], "tech_stack": ["string"], "project_url": "string"}
  ],
  "achievements": ["string"]
}"""


class ResumeParserService:
    """Extracts text from PDF/DOCX and parses structured candidate profile data."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    def extract_text(self, file_path: str, file_type: str) -> str:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Resume file not found: {file_path}")

        ext = file_type.lower().lstrip(".")
        if ext == "pdf":
            chunks: List[str] = []
            with pymupdf.open(str(path)) as doc:
                for page in doc:
                    chunks.append(page.get_text("text"))
            return "\n".join(chunks).strip()
        elif ext == "docx":
            doc = Document(str(path))
            lines: List[str] = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        lines.append(row_text)
            return "\n".join(lines).strip()
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    async def parse_resume_text(self, raw_text: str) -> Dict[str, Any]:
        if not raw_text.strip():
            return self._empty_structure()

        ai_resp = await self.ai.generate_json(
            system_prompt=RESUME_PARSE_SYSTEM_PROMPT,
            user_prompt=f"Parse this resume text strictly without inventing any data:\n\n{raw_text[:15000]}",
            service_name="ResumeParserService",
        )
        if ai_resp and ai_resp.parsed_json:
            parsed = self._normalize_parsed(ai_resp.parsed_json)
            parsed["_parser_mode"] = f"{ai_resp.provider}:{ai_resp.model}"
            return parsed

        parsed = self._deterministic_parse(raw_text)
        parsed["_parser_mode"] = "deterministic_fallback"
        return parsed

    def _empty_structure(self) -> Dict[str, Any]:
        return {
            "full_name": "",
            "email": "",
            "phone": "",
            "location": "",
            "headline": "",
            "summary": "",
            "linkedin_url": "",
            "github_url": "",
            "portfolio_url": "",
            "other_links": [],
            "education": [],
            "skills": {
                "programming_languages": [],
                "frameworks": [],
                "databases": [],
                "cloud_platforms": [],
                "technical_skills": [],
            },
            "certifications": [],
            "work_experience": [],
            "projects": [],
            "achievements": [],
        }

    def _normalize_parsed(self, data: Dict[str, Any]) -> Dict[str, Any]:
        base = self._empty_structure()
        for key in ["full_name", "email", "phone", "location", "headline", "summary", "linkedin_url", "github_url", "portfolio_url"]:
            if isinstance(data.get(key), str):
                base[key] = data[key].strip()
        if isinstance(data.get("other_links"), list):
            base["other_links"] = [str(x).strip() for x in data["other_links"] if x]
        if isinstance(data.get("education"), list):
            base["education"] = data["education"]
        if isinstance(data.get("skills"), dict):
            for sk_key in base["skills"]:
                vals = data["skills"].get(sk_key, [])
                if isinstance(vals, list):
                    base["skills"][sk_key] = [str(s).strip() for s in vals if str(s).strip()]
        if isinstance(data.get("certifications"), list):
            base["certifications"] = data["certifications"]
        if isinstance(data.get("work_experience"), list):
            base["work_experience"] = data["work_experience"]
        if isinstance(data.get("projects"), list):
            base["projects"] = data["projects"]
        if isinstance(data.get("achievements"), list):
            base["achievements"] = [str(a).strip() for a in data["achievements"] if str(a).strip()]
        return base

    def _deterministic_parse(self, text: str) -> Dict[str, Any]:
        result = self._empty_structure()
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        if lines:
            first_line = lines[0]
            if len(first_line.split()) <= 5 and "@" not in first_line and "http" not in first_line.lower():
                result["full_name"] = first_line

        email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
        if email_match:
            result["email"] = email_match.group(0)

        phone_match = re.search(r"(\+?\d{1,3}[\s-]?)?(\(?\d{3,5}\)?[\s-]?\d{3,5}[\s-]?\d{3,5})", text)
        if phone_match and len(re.sub(r"\D", "", phone_match.group(0))) >= 10:
            result["phone"] = phone_match.group(0).strip()

        urls = re.findall(r"https?://[^\s,)>]+", text, flags=re.IGNORECASE)
        for url in urls:
            low = url.lower()
            if "linkedin.com" in low and not result["linkedin_url"]:
                result["linkedin_url"] = url
            elif "github.com" in low and not result["github_url"]:
                result["github_url"] = url
            elif not result["portfolio_url"] and ("vercel" in low or "netlify" in low or "portfolio" in low):
                result["portfolio_url"] = url
            else:
                result["other_links"].append(url)

        # Extract skills deterministically using boundary-aware matching
        low_text = text.lower()
        def match_vocab(vocab: set[str]) -> List[str]:
            found = []
            for item in sorted(vocab):
                pattern = r"(?<![a-z0-9])" + re.escape(item) + r"(?![a-z0-9])"
                if re.search(pattern, low_text):
                    found.append(item.title() if len(item) > 3 and item not in {"sql", "aws", "gcp"} else item.upper() if item in {"sql", "aws", "gcp", "c++", "c#"} else item.capitalize())
            return found

        result["skills"]["programming_languages"] = match_vocab(KNOWN_PROGRAMMING_LANGUAGES)
        result["skills"]["frameworks"] = match_vocab(KNOWN_FRAMEWORKS)
        result["skills"]["databases"] = match_vocab(KNOWN_DATABASES)
        result["skills"]["cloud_platforms"] = match_vocab(KNOWN_CLOUD)

        # Extract education hints
        edu_entries = []
        for idx, line in enumerate(lines):
            if re.search(r"\b(b\.?tech|b\.?e\.?|bachelor|m\.?tech|master|university|institute of technology|college)\b", line, re.I):
                grad_year = None
                yr_match = re.search(r"\b(202[0-9]|2030)\b", line)
                if yr_match:
                    grad_year = int(yr_match.group(1))
                gpa_match = re.search(r"(?:cgpa|gpa|percentage)\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?%?)", text[max(0, text.find(line)):text.find(line) + 250], re.I)
                edu_entries.append({
                    "institution": line[:120],
                    "degree": "B.Tech" if re.search(r"b\.?tech", line, re.I) else "Degree",
                    "field_of_study": "Computer Science and Engineering" if re.search(r"computer\s+science|cse", text, re.I) else "",
                    "start_year": None,
                    "graduation_year": grad_year,
                    "gpa_or_percentage": gpa_match.group(1) if gpa_match else "",
                    "is_current": True,
                })
                break
        result["education"] = edu_entries

        # Extract project sections if present
        proj_section = re.search(r"(?:^|\n)(?:projects|academic projects|key projects)\s*\n(.*?)(?:\n(?:experience|internships|education|certifications|achievements|skills)\b|\Z)", text, re.I | re.S)
        if proj_section:
            proj_lines = [l.strip() for l in proj_section.group(1).splitlines() if l.strip()]
            current_proj: Dict[str, Any] | None = None
            for pl in proj_lines[:20]:
                if pl.startswith(("•", "-", "*")):
                    if current_proj:
                        current_proj["bullets"].append(pl.lstrip("•-* ").strip())
                else:
                    if current_proj:
                        result["projects"].append(current_proj)
                    current_proj = {
                        "title": pl[:120],
                        "description": "",
                        "bullets": [],
                        "tech_stack": [],
                        "project_url": "",
                    }
            if current_proj:
                result["projects"].append(current_proj)

        return result

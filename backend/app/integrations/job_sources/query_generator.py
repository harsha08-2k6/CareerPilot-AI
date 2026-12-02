from typing import List, Optional


DEFAULT_INDIA_QUERIES: List[str] = [
    # Cybersecurity roles
    "Cybersecurity Intern",
    "Security Analyst Intern",
    "SOC Analyst Intern",
    "SOC Analyst Fresher",
    "Information Security Intern",
    "Ethical Hacking Intern",
    "Penetration Testing Intern",
    "Network Security Intern",
    "Cloud Security Intern",
    "Application Security Intern",
    "Vulnerability Assessment Intern",
    "Digital Forensics Intern",
    "Security Engineer Entry Level",
    # Software, Cloud & Graduate roles
    "Software Engineering Intern",
    "Software Developer Intern",
    "Java Developer Intern",
    "Python Developer Intern",
    "Backend Developer Intern",
    "Cloud Computing Intern",
    "Network Engineer Intern",
    "DevSecOps Intern",
    "Graduate Engineer Trainee",
    "Entry-Level Software Engineer",
    # Company-specific India queries
    "Google internship India",
    "Google software engineering intern India",
    "Google cybersecurity internship India",
    "Google university graduate jobs India",
    "Microsoft internship India",
    "Amazon internship India",
    "Flipkart internship India",
    "Razorpay internship India",
]


def generate_discovery_queries(
    user_query: str = "",
    profile=None,
    resume=None,
    max_queries: int = 32,
) -> List[str]:
    """Build broad, non-redundant India search queries from user input, profile, and resume."""
    queries: List[str] = []
    seen = set()

    def add(q: str) -> None:
        cleaned = " ".join((q or "").split()).strip()
        if not cleaned:
            return
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            queries.append(cleaned)

    if user_query and user_query.strip():
        q = user_query.strip()
        add(q)
        if "india" not in q.lower():
            add(f"{q} India")
        if "intern" not in q.lower():
            add(f"{q} Internship India")

    if profile is not None:
        spec = (getattr(profile, "specialization", "") or "").strip()
        if spec:
            add(f"{spec} Intern")
            add(f"{spec} Internship India")
            add(f"{spec} Fresher India")

        for role in (getattr(profile, "preferred_roles", None) or [])[:5]:
            if role:
                add(f"{role} India")

        for sk in (getattr(profile, "skills", None) or [])[:6]:
            name = getattr(sk, "name", "") or ""
            if name:
                add(f"{name} Intern")

        for cert in (getattr(profile, "certifications", None) or [])[:3]:
            cname = getattr(cert, "name", "") or ""
            if cname:
                add(f"{cname} India")

        for proj in (getattr(profile, "projects", None) or [])[:3]:
            techs = getattr(proj, "tech_stack", None) or []
            if techs:
                add(f"{techs[0]} Intern India")

    if resume is not None and isinstance(getattr(resume, "parsed_json", None), dict):
        for sk in (resume.parsed_json.get("skills") or [])[:5]:
            if isinstance(sk, str) and sk.strip():
                add(f"{sk.strip()} Intern India")

    for default_q in DEFAULT_INDIA_QUERIES:
        add(default_q)
        if len(queries) >= max_queries:
            break

    return queries[:max_queries]


def matches_keywords(query: str, *texts: str) -> bool:
    """Match a search query against text fields using flexible token matching."""
    q_low = (query or "").lower().strip()
    if not q_low:
        return True
    hay = " ".join(t or "" for t in texts).lower()
    if q_low in hay:
        return True
    stop = {"india", "in", "job", "jobs", "role", "roles", "entry", "level", "fresher", "summer"}
    tokens = [tok for tok in q_low.replace("/", " ").split() if len(tok) >= 2 and tok not in stop]
    if not tokens:
        return True
    return any(tok in hay for tok in tokens)

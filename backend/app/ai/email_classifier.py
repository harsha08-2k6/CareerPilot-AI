import re
from typing import Any, Dict

from app.ai.provider import AIProviderService

EMAIL_CLASSIFY_PROMPT = """Classify this job-related email and extract structured metadata.
Categories: confirmation, assessment, interview, rejection, offer, recruiter_message, other.
Return JSON:
{
  "category": "string",
  "confidence": 0.9,
  "company": "string",
  "job_title": "string",
  "suggested_status": "Applied|Assessment|Interview|Offer|Rejected|null",
  "summary": "string"
}"""


class EmailClassificationService:
    """Classifies application response emails and drafts truthful replies without auto-sending."""

    def __init__(self) -> None:
        self.ai = AIProviderService()

    async def classify_email(self, subject: str, sender: str, body: str) -> Dict[str, Any]:
        ai_resp = await self.ai.generate_json(
            system_prompt=EMAIL_CLASSIFY_PROMPT,
            user_prompt=f"From: {sender}\nSubject: {subject}\n\nBody:\n{body[:4000]}",
            service_name="EmailClassificationService",
        )
        if ai_resp and ai_resp.parsed_json:
            return ai_resp.parsed_json

        text = f"{subject} {body}".lower()
        if any(k in text for k in ["offer letter", "pleased to offer", "congratulations on your offer"]):
            return {"category": "offer", "confidence": 0.88, "suggested_status": "Offer", "summary": "Offer detected"}
        if any(k in text for k in ["interview", "schedule a call", "technical round", "meet the team"]):
            return {"category": "interview", "confidence": 0.86, "suggested_status": "Interview", "summary": "Interview invitation detected"}
        if any(k in text for k in ["assessment", "coding test", "hackerrank", "codility", "online test"]):
            return {"category": "assessment", "confidence": 0.85, "suggested_status": "Assessment", "summary": "Assessment invitation detected"}
        if any(k in text for k in ["unfortunately", "not moving forward", "regret to inform", "other candidates"]):
            return {"category": "rejection", "confidence": 0.85, "suggested_status": "Rejected", "summary": "Rejection notice detected"}
        if any(k in text for k in ["thank you for applying", "application received", "we received your application"]):
            return {"category": "confirmation", "confidence": 0.88, "suggested_status": "Applied", "summary": "Application confirmation detected"}
        return {"category": "recruiter_message", "confidence": 0.55, "suggested_status": None, "summary": "Requires user review"}

    async def draft_reply(
        self,
        draft_type: str,
        candidate_name: str,
        company: str,
        job_title: str,
        context: str = "",
    ) -> Dict[str, str]:
        templates = {
            "follow_up": {
                "subject": f"Following up on {job_title} application - {candidate_name}",
                "body": (
                    f"Dear Hiring Team at {company},\n\n"
                    f"I hope you are doing well. I recently applied for the {job_title} position and wanted to "
                    f"reiterate my strong interest in the role. Please let me know if any additional information from my side would be helpful.\n\n"
                    f"Best regards,\n{candidate_name}"
                ),
            },
            "thank_you": {
                "subject": f"Thank you - {job_title} Interview ({candidate_name})",
                "body": (
                    f"Dear {company} Team,\n\n"
                    f"Thank you for taking the time to speak with me regarding the {job_title} role. "
                    f"I enjoyed learning more about your engineering work and remain very excited about the opportunity.\n\n"
                    f"Best regards,\n{candidate_name}"
                ),
            },
            "interview_confirm": {
                "subject": f"Interview Confirmation: {job_title} - {candidate_name}",
                "body": (
                    f"Dear {company} Recruiting Team,\n\n"
                    f"Thank you for the interview invitation for the {job_title} position. "
                    f"I am pleased to confirm my availability for the scheduled slot.\n\n"
                    f"Best regards,\n{candidate_name}"
                ),
            },
            "status_inquiry": {
                "subject": f"Application Status Inquiry: {job_title} - {candidate_name}",
                "body": (
                    f"Hello {company} Recruiting Team,\n\n"
                    f"I am writing to kindly check on the status of my application for the {job_title} role. "
                    f"Thank you for your time and consideration.\n\n"
                    f"Best regards,\n{candidate_name}"
                ),
            },
        }
        return templates.get(draft_type, templates["follow_up"])

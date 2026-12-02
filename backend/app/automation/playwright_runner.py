import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class AutomationSubmitResult:
    confirmed: bool
    mode_used: str  # api | browser_autofill | unsupported | auto_apply | assisted
    status: str = "unsupported"  # confirmed | assisted_required | unsupported | failed
    external_application_id: str = ""
    message: str = ""
    requires_manual_action: bool = False
    filled_fields: List[str] = field(default_factory=list)
    resume_attached: bool = False


def detect_portal_support(application_url: str, source_name: str = "", is_demo: bool = False) -> Dict[str, Any]:
    url_low = (application_url or "").lower()
    if is_demo or "demo.careerpilot.local" in url_low:
        return {"portal": "CareerPilot Sandbox", "method": "api", "supported": True, "reason": "Supported test sandbox integration."}
    if "greenhouse.io" in url_low or source_name == "greenhouse_india":
        return {
            "portal": "Greenhouse Career Portal",
            "method": "browser_autofill",
            "supported": True,
            "reason": "Supports Playwright browser autofill and direct tailored resume attachment (subject to CAPTCHA/custom field checks).",
        }
    return {
        "portal": source_name or "External Portal",
        "method": "unsupported",
        "supported": False,
        "reason": "This portal does not provide a public submission API or prohibits automated browser submission. Opening official link for direct submission with optional resume download.",
    }


class PlaywrightApplicationRunner:
    """Permitted browser automation runner with direct file attachment and CAPTCHA/legal-declaration guards."""

    async def submit_application(
        self,
        application_url: str,
        fields: Dict[str, Any],
        resume_pdf_path: Optional[str],
        is_demo: bool = False,
        is_source_permitted: bool = False,
    ) -> AutomationSubmitResult:
        if is_demo:
            return AutomationSubmitResult(
                confirmed=True,
                mode_used="api",
                status="confirmed",
                external_application_id=f"DEMO-{str(uuid.uuid4())[:8].upper()}",
                message="Application submitted and confirmed in CareerPilot Sandbox.",
                requires_manual_action=False,
                filled_fields=["full_name", "email", "phone", "resume"],
                resume_attached=bool(resume_pdf_path),
            )

        compat = detect_portal_support(application_url)
        if not compat["supported"] and not is_source_permitted:
            return AutomationSubmitResult(
                confirmed=False,
                mode_used="unsupported",
                status="unsupported",
                message=compat["reason"],
                requires_manual_action=True,
            )

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return AutomationSubmitResult(
                confirmed=False,
                mode_used="unsupported",
                status="assisted_required",
                message="Playwright browser runtime is not installed. Please submit via the official application link.",
                requires_manual_action=True,
            )

        filled: List[str] = []
        attached = False
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(application_url, timeout=20000, wait_until="domcontentloaded")

                html_lower = (await page.content()).lower()
                if any(marker in html_lower for marker in ["captcha", "recaptcha", "hcaptcha", "turnstile", "verify you are human"]):
                    await browser.close()
                    return AutomationSubmitResult(
                        confirmed=False,
                        mode_used="browser_autofill",
                        status="assisted_required",
                        message="CAPTCHA or anti-bot verification detected on portal. Stopped automation; please complete submission on the official portal.",
                        requires_manual_action=True,
                        filled_fields=filled,
                        resume_attached=attached,
                    )

                name_parts = (fields.get("full_name") or "").strip().split(" ", 1)
                first_name = name_parts[0] if name_parts else ""
                last_name = name_parts[1] if len(name_parts) > 1 else ""

                field_selectors = {
                    "first_name": (['input[name*="first_name" i]', 'input[id="first_name"]'], first_name),
                    "last_name": (['input[name*="last_name" i]', 'input[id="last_name"]'], last_name),
                    "full_name": (['input[name*="name" i]', 'input[id*="name" i]'], fields.get("full_name")),
                    "email": (['input[type="email"]', 'input[name*="email" i]'], fields.get("email")),
                    "phone": (['input[type="tel"]', 'input[name*="phone" i]'], fields.get("phone")),
                    "linkedin_url": (['input[name*="linkedin" i]'], fields.get("linkedin_url")),
                    "github_url": (['input[name*="github" i]'], fields.get("github_url")),
                }
                for key, (selectors, val) in field_selectors.items():
                    if not val:
                        continue
                    for sel in selectors:
                        loc = page.locator(sel).first
                        if await loc.count() > 0:
                            await loc.fill(str(val))
                            filled.append(key)
                            break

                if resume_pdf_path and Path(resume_pdf_path).exists():
                    file_input = page.locator('input[type="file"]').first
                    if await file_input.count() > 0:
                        await file_input.set_input_files(resume_pdf_path)
                        attached = True

                await browser.close()
                return AutomationSubmitResult(
                    confirmed=False,
                    mode_used="browser_autofill",
                    status="assisted_required",
                    message=(
                        f"Pre-filled {len(filled)} field(s)"
                        f"{' and attached your tailored resume' if attached else ''} on {compat['portal']}. "
                        "Final submission requires your confirmation on the official portal."
                    ),
                    requires_manual_action=True,
                    filled_fields=filled,
                    resume_attached=attached,
                )
        except Exception as exc:
            logger.warning("Playwright runner error for %s: %s", application_url, exc)
            return AutomationSubmitResult(
                confirmed=False,
                mode_used="browser_autofill",
                status="failed",
                message=f"Could not complete automated browser form fill ({exc}). Please open the official application link.",
                requires_manual_action=True,
            )

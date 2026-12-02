from pathlib import Path
from typing import Any, Dict

from docx import Document
from docx.shared import Inches, Pt
from fpdf import FPDF, XPos, YPos

from app.core.config import get_settings


def _safe_latin1(text: str) -> str:
    return (text or "").encode("latin-1", errors="replace").decode("latin-1")


class ResumeGeneratorService:
    """Generates clean, ATS-friendly PDF and DOCX resumes from structured content."""

    def generate_pdf(self, content: Dict[str, Any], filename_stem: str, user_id: str) -> str:
        settings = get_settings()
        out_dir = Path(settings.GENERATED_DIR) / user_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{filename_stem}.pdf"

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_margins(15, 15, 15)
        pdf.add_page()

        def write_line(text: str, h: float = 5) -> None:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, h, _safe_latin1(text), wrapmode="CHAR")

        # Header
        pdf.set_font("Helvetica", "B", 16)
        pdf.set_x(pdf.l_margin)
        pdf.cell(pdf.epw, 8, _safe_latin1(content.get("full_name") or "Candidate Resume"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        contact_parts = [p for p in [content.get("email"), content.get("phone"), content.get("location")] if p]
        if contact_parts:
            pdf.set_font("Helvetica", "", 9.5)
            write_line(" | ".join(contact_parts), 5)

        links = [l for l in [content.get("linkedin_url"), content.get("github_url"), content.get("portfolio_url")] if l]
        if links:
            pdf.set_font("Helvetica", "", 9)
            write_line(" | ".join(links), 5)

        pdf.ln(3)

        def section_heading(title: str) -> None:
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(pdf.epw, 6, _safe_latin1(title.upper()), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.line(15, pdf.get_y(), 195, pdf.get_y())
            pdf.ln(2)

        if content.get("summary"):
            section_heading("Summary")
            pdf.set_font("Helvetica", "", 10)
            write_line(content["summary"], 5)
            pdf.ln(2)

        if content.get("skills"):
            section_heading("Technical Skills")
            pdf.set_font("Helvetica", "", 10)
            write_line(", ".join(content["skills"]), 5)
            pdf.ln(2)

        if content.get("education"):
            section_heading("Education")
            for edu in content["education"]:
                pdf.set_font("Helvetica", "B", 10)
                title_line = f"{edu.get('degree', '')} - {edu.get('institution', '')}".strip(" -")
                write_line(title_line, 5)
                pdf.set_font("Helvetica", "", 9.5)
                sub = []
                if edu.get("field_of_study"):
                    sub.append(edu["field_of_study"])
                if edu.get("graduation_year"):
                    sub.append(f"Graduation: {edu['graduation_year']}")
                if edu.get("gpa_or_percentage"):
                    sub.append(f"CGPA/Score: {edu['gpa_or_percentage']}")
                if sub:
                    write_line(" | ".join(sub), 5)
            pdf.ln(2)

        if content.get("work_experience"):
            section_heading("Experience")
            for exp in content["work_experience"]:
                pdf.set_font("Helvetica", "B", 10)
                write_line(f"{exp.get('role', '')} - {exp.get('company', '')} ({exp.get('duration', '')})", 5)
                pdf.set_font("Helvetica", "", 9.5)
                for b in exp.get("bullets", []):
                    write_line(f"- {b}", 5)
            pdf.ln(2)

        if content.get("projects"):
            section_heading("Projects")
            for proj in content["projects"]:
                pdf.set_font("Helvetica", "B", 10)
                tech = f" ({', '.join(proj.get('tech_stack', []))})" if proj.get("tech_stack") else ""
                write_line(f"{proj.get('title', '')}{tech}", 5)
                pdf.set_font("Helvetica", "", 9.5)
                if proj.get("description"):
                    write_line(proj["description"], 5)
                for b in proj.get("bullets", []):
                    write_line(f"- {b}", 5)
            pdf.ln(2)

        if content.get("certifications"):
            section_heading("Certifications")
            pdf.set_font("Helvetica", "", 9.5)
            for cert in content["certifications"]:
                write_line(f"- {cert.get('name', '')} ({cert.get('issuer', '')})", 5)
            pdf.ln(2)

        if content.get("coding_profiles"):
            section_heading("Coding & Security Profiles")
            pdf.set_font("Helvetica", "", 9.5)
            for cp in content["coding_profiles"]:
                write_line(f"- {cp}", 5)
            pdf.ln(2)

        if content.get("achievements"):
            section_heading("Achievements & Activities")
            pdf.set_font("Helvetica", "", 9.5)
            for ach in content["achievements"]:
                write_line(f"- {ach}", 5)

        pdf.output(str(out_path))
        return str(out_path)

    def generate_docx(self, content: Dict[str, Any], filename_stem: str, user_id: str) -> str:
        settings = get_settings()
        out_dir = Path(settings.GENERATED_DIR) / user_id
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{filename_stem}.docx"

        doc = Document()
        for section in doc.sections:
            section.top_margin = Inches(0.6)
            section.bottom_margin = Inches(0.6)
            section.left_margin = Inches(0.7)
            section.right_margin = Inches(0.7)

        h = doc.add_heading(content.get("full_name") or "Candidate Resume", level=0)
        h.runs[0].font.size = Pt(18)

        contact_parts = [p for p in [content.get("email"), content.get("phone"), content.get("location")] if p]
        if contact_parts:
            doc.add_paragraph(" | ".join(contact_parts))
        links = [l for l in [content.get("linkedin_url"), content.get("github_url"), content.get("portfolio_url")] if l]
        if links:
            doc.add_paragraph(" | ".join(links))

        if content.get("summary"):
            doc.add_heading("Summary", level=2)
            doc.add_paragraph(content["summary"])

        if content.get("skills"):
            doc.add_heading("Technical Skills", level=2)
            doc.add_paragraph(", ".join(content["skills"]))

        if content.get("education"):
            doc.add_heading("Education", level=2)
            for edu in content["education"]:
                p = doc.add_paragraph()
                run = p.add_run(f"{edu.get('degree', '')} - {edu.get('institution', '')}".strip(" -"))
                run.bold = True
                details = [
                    x for x in [
                        edu.get("field_of_study"),
                        f"Graduation: {edu['graduation_year']}" if edu.get("graduation_year") else None,
                        f"CGPA/Score: {edu['gpa_or_percentage']}" if edu.get("gpa_or_percentage") else None,
                    ] if x
                ]
                if details:
                    doc.add_paragraph(" | ".join(details))

        if content.get("work_experience"):
            doc.add_heading("Experience", level=2)
            for exp in content["work_experience"]:
                p = doc.add_paragraph()
                run = p.add_run(f"{exp.get('role', '')} - {exp.get('company', '')} ({exp.get('duration', '')})")
                run.bold = True
                for b in exp.get("bullets", []):
                    doc.add_paragraph(b, style="List Bullet")

        if content.get("projects"):
            doc.add_heading("Projects", level=2)
            for proj in content["projects"]:
                p = doc.add_paragraph()
                tech = f" ({', '.join(proj.get('tech_stack', []))})" if proj.get("tech_stack") else ""
                run = p.add_run(f"{proj.get('title', '')}{tech}")
                run.bold = True
                if proj.get("description"):
                    doc.add_paragraph(proj["description"])
                for b in proj.get("bullets", []):
                    doc.add_paragraph(b, style="List Bullet")

        if content.get("certifications"):
            doc.add_heading("Certifications", level=2)
            for cert in content["certifications"]:
                doc.add_paragraph(f"{cert.get('name', '')} ({cert.get('issuer', '')})", style="List Bullet")

        if content.get("coding_profiles"):
            doc.add_heading("Coding & Security Profiles", level=2)
            for cp in content["coding_profiles"]:
                doc.add_paragraph(str(cp), style="List Bullet")

        if content.get("achievements"):
            doc.add_heading("Achievements & Activities", level=2)
            for ach in content["achievements"]:
                doc.add_paragraph(str(ach), style="List Bullet")

        doc.save(str(out_path))
        return str(out_path)

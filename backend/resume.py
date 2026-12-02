"""Schéma typé et assemblage des données d'un CV MboaConnect.

Seules les données vérifiées alimentent le CV : diplômes validés par
l'administrateur et projets non marqués comme non vérifiés.
"""

from typing import List, Optional
from xml.sax.saxutils import escape

from pydantic import BaseModel
from sqlalchemy.orm import Session

from models import Talent


class SkillSchema(BaseModel):
    name: str
    level: int = 75
    verified: bool = False


class LanguageSchema(BaseModel):
    name: str
    level: int = 85


class SoftwareSchema(BaseModel):
    name: str
    level: int = 80


class SocialLinkSchema(BaseModel):
    label: str
    url: str
    icon: str = "link"


class ExperienceSchema(BaseModel):
    role: str
    company: str
    period: str = ""
    location: str = ""
    description: str = ""


class EducationSchema(BaseModel):
    title: str
    institution: str
    year: str = ""
    description: str = ""


class CertificationSchema(BaseModel):
    title: str
    issuer: str = ""
    year: str = ""
    credentialId: str = ""
    link: str = ""


class ProjectSchema(BaseModel):
    title: str
    description: str = ""
    image: str = ""
    technologies: List[str] = []
    link: str = ""
    year: str = ""


class PersonalSchema(BaseModel):
    birthDate: str = ""
    gender: str = ""
    maritalStatus: str = ""
    nationality: str = "Camerounaise"


class ResumeSchema(BaseModel):
    fullName: str
    title: str = ""
    photo: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    summary: str = ""
    personal: PersonalSchema = PersonalSchema()
    socials: List[SocialLinkSchema] = []
    skills: List[SkillSchema] = []
    languages: List[LanguageSchema] = []
    software: List[SoftwareSchema] = []
    experiences: List[ExperienceSchema] = []
    education: List[EducationSchema] = []
    certifications: List[CertificationSchema] = []
    projects: List[ProjectSchema] = []
    references: List[str] = []


def build_resume(talent: Talent, db: Session) -> ResumeSchema:
    portfolio = talent.portfolio if isinstance(talent.portfolio, dict) else {}
    verified_diplomas = [
        entry
        for entry in (talent.diplomas or [])
        if isinstance(entry, dict) and entry.get("verified")
    ]
    projects = [
        ProjectSchema(
            title=str(entry.get("title") or "Projet"),
            description=str(entry.get("description") or ""),
            image=str(entry.get("image") or ""),
            technologies=[
                str(item) for item in (entry.get("technologies") or []) if str(item).strip()
            ],
            link=str(entry.get("link") or ""),
            year=str(entry.get("year") or ""),
        )
        for entry in (portfolio.get("projects") or [])
        if isinstance(entry, dict) and entry.get("verified") is not False
    ]
    certifications = [
        CertificationSchema(
            title=str(entry.get("title") or "Certification"),
            issuer=str(entry.get("issuer") or ""),
            year=str(entry.get("year") or ""),
            credentialId=str(entry.get("credentialId") or ""),
            link=str(entry.get("link") or ""),
        )
        for entry in (portfolio.get("certifications") or [])
        if isinstance(entry, dict)
    ]
    experiences = [
        ExperienceSchema(
            role=str(entry.get("role") or ""),
            company=str(entry.get("company") or ""),
            period=str(entry.get("period") or ""),
            description=str(entry.get("description") or ""),
        )
        for entry in (talent.experiences or [])
        if isinstance(entry, dict)
    ]
    education = [
        EducationSchema(
            title=str(entry.get("title") or "Diplôme"),
            institution=str(entry.get("institution") or ""),
            year=str(entry.get("year") or ""),
            description=str(entry.get("source") or ""),
        )
        for entry in verified_diplomas
    ]
    skills = [
        SkillSchema(
            name=str(entry.get("name") or ""),
            level=int(entry.get("level") or 75),
            verified=bool(entry.get("verified")),
        )
        for entry in (talent.skills or [])
        if isinstance(entry, dict) and entry.get("name")
    ]
    languages = [
        LanguageSchema(name=str(item), level=85)
        for item in (talent.languages or [])
        if str(item).strip()
    ]

    return ResumeSchema(
        fullName=talent.name or "",
        title=talent.title or "",
        photo=talent.avatar or "",
        phone=talent.phone or "",
        email=talent.email or "",
        address=talent.location or "",
        summary=talent.bio or "",
        skills=skills,
        languages=languages,
        experiences=experiences,
        education=education,
        certifications=certifications,
        projects=projects,
    )


def build_resume_pdf(resume: ResumeSchema) -> bytes:
    """Génère un CV PDF texte, sans dépendre d'un navigateur côté serveur."""
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"CV - {resume.fullName}",
        author="MboaConnect",
    )
    base = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "TalentName",
        parent=base["Title"],
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=26,
        textColor=colors.HexColor("#0F172A"),
        alignment=TA_CENTER,
        spaceAfter=4 * mm,
    )
    title_style = ParagraphStyle(
        "TalentTitle",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=colors.HexColor("#2563EB"),
        alignment=TA_CENTER,
        spaceAfter=3 * mm,
    )
    section_style = ParagraphStyle(
        "ResumeSection",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#2563EB"),
        spaceBefore=5 * mm,
        spaceAfter=2 * mm,
        borderColor=colors.HexColor("#E2E8F0"),
        borderWidth=0,
        borderPadding=0,
    )
    body_style = ParagraphStyle(
        "ResumeBody",
        parent=base["BodyText"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#334155"),
        spaceAfter=2 * mm,
    )
    item_style = ParagraphStyle(
        "ResumeItem",
        parent=body_style,
        leftIndent=3 * mm,
        firstLineIndent=-3 * mm,
        spaceAfter=2.5 * mm,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=body_style,
        alignment=TA_CENTER,
        fontSize=9,
        textColor=colors.HexColor("#64748B"),
    )

    def text(value: object) -> str:
        return escape(str(value or "")).replace("\n", "<br/>")

    story = [
        Paragraph(text(resume.fullName).upper(), name_style),
        Paragraph(text(resume.title), title_style),
    ]
    contact = " | ".join(
        value
        for value in (resume.email, resume.phone, resume.address)
        if value
    )
    if contact:
        story.append(Paragraph(text(contact), contact_style))
    if resume.summary:
        story.extend(
            [
                Paragraph("PROFIL", section_style),
                Paragraph(text(resume.summary), body_style),
            ]
        )

    def add_section(title: str, entries: list[str]) -> None:
        if not entries:
            return
        story.append(Paragraph(text(title), section_style))
        story.extend(Paragraph(f"- {entry}", item_style) for entry in entries)

    add_section(
        "EXPERIENCE PROFESSIONNELLE",
        [
            "<br/>".join(
                part
                for part in (
                    f"<b>{text(item.role)}</b> - {text(item.company)}",
                    text(item.period),
                    text(item.description),
                )
                if part
            )
            for item in resume.experiences
        ],
    )
    add_section(
        "FORMATION",
        [
            "<br/>".join(
                part
                for part in (
                    f"<b>{text(item.title)}</b>",
                    " - ".join(
                        value for value in (text(item.institution), text(item.year)) if value
                    ),
                    text(item.description),
                )
                if part
            )
            for item in resume.education
        ],
    )
    add_section(
        "COMPETENCES",
        [
            f"{text(skill.name)} ({skill.level} %)"
            for skill in resume.skills
        ],
    )
    add_section(
        "PROJETS",
        [
            "<br/>".join(
                part
                for part in (
                    f"<b>{text(item.title)}</b>"
                    + (f" ({text(item.year)})" if item.year else ""),
                    text(item.description),
                    f"Technologies : {text(', '.join(item.technologies))}"
                    if item.technologies
                    else "",
                )
                if part
            )
            for item in resume.projects
        ],
    )
    add_section(
        "CERTIFICATIONS",
        [
            " - ".join(
                value
                for value in (text(item.title), text(item.issuer), text(item.year))
                if value
            )
            for item in resume.certifications
        ],
    )
    add_section(
        "LANGUES",
        [text(language.name) for language in resume.languages],
    )

    def add_footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(18 * mm, 9 * mm, "CV genere par MboaConnect")
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=add_footer, onLaterPages=add_footer)
    return buffer.getvalue()

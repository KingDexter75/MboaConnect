"""Schémas Pydantic et assemblage de la fiche talent vue par les entreprises."""

from urllib.parse import urlparse

from pydantic import BaseModel, Field

from models import Employer, Talent


class IdentitySchema(BaseModel):
    id: str
    fullName: str
    title: str
    location: str
    photo: str = ""
    bio: str = ""
    keywords: list[str] = Field(default_factory=list)
    availability: str = ""
    trustScore: int = 0
    verified: bool = False
    remote: bool = False
    experienceYears: int = 0
    rating: float = 0
    reviews: int = 0
    languages: list[str] = Field(default_factory=list)


class ContactSchema(BaseModel):
    email: str = ""
    phone: str = ""
    location: str = ""
    contactable: bool = False


class SocialLinkSchema(BaseModel):
    label: str
    url: str
    icon: str = "link"


class EducationSchema(BaseModel):
    id: str
    title: str
    institution: str
    year: str = ""
    verified: bool = False


class ExperienceSchema(BaseModel):
    id: str
    role: str
    company: str
    period: str = ""
    description: str = ""
    current: bool = False


class SkillSchema(BaseModel):
    name: str
    level: int = 75
    verified: bool = False


class SkillCategorySchema(BaseModel):
    name: str
    skills: list[SkillSchema] = Field(default_factory=list)


class ProjectSchema(BaseModel):
    id: str
    title: str
    role: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    link: str = ""
    year: str = ""
    status: str = "Terminé"
    image: str = ""


class RecruiterContextSchema(BaseModel):
    isEmployer: bool = False
    companyName: str = ""
    shortlisted: bool = False
    contactRequested: bool = False
    contactConversationId: str = ""
    canDownloadCv: bool = False


class TalentProfileSchema(BaseModel):
    identity: IdentitySchema
    contact: ContactSchema
    socials: list[SocialLinkSchema] = Field(default_factory=list)
    cvUrl: str = ""
    education: list[EducationSchema] = Field(default_factory=list)
    experiences: list[ExperienceSchema] = Field(default_factory=list)
    skillCategories: list[SkillCategorySchema] = Field(default_factory=list)
    projects: list[ProjectSchema] = Field(default_factory=list)
    portfolioId: str = ""
    recruiter: RecruiterContextSchema = Field(default_factory=RecruiterContextSchema)


class ContactRequestCreate(BaseModel):
    message: str = Field(min_length=10, max_length=2000)


_CATEGORY_RULES = [
    ("Frontend", {"react", "next", "vue", "angular", "typescript", "javascript", "tailwind", "css", "html", "ui"}),
    ("Backend", {"python", "fastapi", "django", "node", "java", "php", "go", "api", "sqlalchemy"}),
    ("Bases de données", {"sql", "postgres", "mysql", "mongo", "redis", "database"}),
    ("Outils", {"docker", "git", "figma", "linux", "aws", "ci", "test"}),
]


def _safe_url(value: object) -> str:
    url = str(value or "").strip()
    return url if urlparse(url).scheme in {"http", "https"} else ""


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _level(value: object) -> int:
    try:
        return max(0, min(100, int(value or 75)))
    except (TypeError, ValueError):
        return 75


def _categorize(skills: list[dict]) -> list[SkillCategorySchema]:
    categories = {name: [] for name, _ in _CATEGORY_RULES}
    categories["Autres"] = []
    for item in skills:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        lowered = name.lower()
        target = "Autres"
        for category, keywords in _CATEGORY_RULES:
            if any(keyword in lowered for keyword in keywords):
                target = category
                break
        categories[target].append(
            SkillSchema(
                name=name,
                level=_level(item.get("level")),
                verified=bool(item.get("verified")),
            )
        )
    return [
        SkillCategorySchema(name=name, skills=items)
        for name, items in categories.items()
        if items
    ]


def build_talent_profile(
    talent: Talent,
    employer: Employer | None = None,
    shortlisted: bool = False,
    contact_request=None,
) -> TalentProfileSchema:
    """Construit un DTO sans justificatifs et masque les coordonnées publiques."""
    portfolio = talent.portfolio if isinstance(talent.portfolio, dict) else {}
    education = [
        EducationSchema(
            id=str(entry.get("id") or f"edu-{index}"),
            title=str(entry.get("title") or "Diplôme"),
            institution=str(entry.get("institution") or ""),
            year=str(entry.get("year") or ""),
            verified=bool(entry.get("verified")),
        )
        for index, entry in enumerate(talent.diplomas or [])
        if isinstance(entry, dict)
    ]
    experiences = [
        ExperienceSchema(
            id=str(entry.get("id") or f"exp-{index}"),
            role=str(entry.get("role") or ""),
            company=str(entry.get("company") or ""),
            period=str(entry.get("period") or ""),
            description=str(entry.get("description") or ""),
            current=bool(entry.get("current")),
        )
        for index, entry in enumerate(talent.experiences or [])
        if isinstance(entry, dict)
    ]
    projects = [
        ProjectSchema(
            id=str(entry.get("id") or f"project-{index}"),
            title=str(entry.get("title") or "Projet"),
            role=str(entry.get("role") or "Contributeur"),
            description=str(entry.get("description") or ""),
            technologies=_string_list(entry.get("technologies")),
            link=_safe_url(entry.get("link")),
            year=str(entry.get("year") or ""),
            status=str(entry.get("status") or "Terminé"),
            image=str(entry.get("image") or ""),
        )
        for index, entry in enumerate(portfolio.get("projects") or [])
        if isinstance(entry, dict) and entry.get("verified") is not False
    ]
    social_entries = portfolio.get("socials") or portfolio.get("links") or []
    socials = [
        SocialLinkSchema(
            label=str(item.get("label") or "Lien"),
            url=_safe_url(item.get("url")),
            icon=str(item.get("icon") or "link"),
        )
        for item in social_entries
        if isinstance(item, dict) and _safe_url(item.get("url"))
    ]
    explicit_keywords = _string_list(portfolio.get("keywords"))
    skill_names = [
        str(item.get("name") or "").strip()
        for item in (talent.skills or [])
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    ]
    keywords = (explicit_keywords or skill_names)[:8]
    contactable = talent.contactable if talent.contactable is not None else True
    can_reveal_contact = bool(employer and contactable)

    return TalentProfileSchema(
        identity=IdentitySchema(
            id=talent.id,
            fullName=talent.name or "",
            title=talent.title or "",
            location=talent.location or "",
            photo=talent.avatar or "",
            bio=talent.bio or "",
            keywords=keywords,
            availability=talent.availability or "",
            trustScore=talent.trust_score or 0,
            verified=bool(talent.verified),
            remote=bool(talent.remote),
            experienceYears=talent.experience_years or 0,
            rating=talent.rating or 0,
            reviews=talent.reviews or 0,
            languages=_string_list(talent.languages),
        ),
        contact=ContactSchema(
            email=(talent.email or "") if can_reveal_contact else "",
            phone=(talent.phone or "") if can_reveal_contact else "",
            location=talent.location or "",
            contactable=bool(employer and contactable),
        ),
        socials=socials,
        cvUrl=f"/talents/{talent.id}/cv",
        education=education,
        experiences=experiences,
        skillCategories=_categorize(talent.skills or []),
        projects=projects,
        portfolioId=talent.id,
        recruiter=RecruiterContextSchema(
            isEmployer=bool(employer),
            companyName=employer.name if employer else "",
            shortlisted=bool(employer and shortlisted),
            contactRequested=bool(contact_request),
            contactConversationId=(
                contact_request.conversation_id if contact_request else ""
            ),
            canDownloadCv=bool(employer),
        ),
    )

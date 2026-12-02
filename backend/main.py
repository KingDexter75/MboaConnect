from urllib.parse import unquote

import asyncio
import logging
import math
import os
import re
import unicodedata
import uuid
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import (
    Body,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import BigInteger, String, cast, func, or_
from sqlalchemy.orm import Session, joinedload, load_only

from chat import (
    ALLOWED_EXTENSIONS,
    ALLOWED_MIME_TYPES,
    MAX_ATTACHMENT_SIZE,
    UPLOAD_DIR,
    MessageCreate,
    Identity,
    attachment_kind,
    chat_manager,
    presence_members,
    publish,
    rate_limit_ok,
    resolve_identity,
    safe_stored_name,
    set_presence,
    subscribe,
)
from database import get_db, init_database
from external import post_json
from jobs import job_queue
from resume import ResumeSchema, build_resume, build_resume_pdf
from talent_profile import ContactRequestCreate, build_talent_profile
from models import (
    Application,
    ContactMessage,
    ContentItem,
    Conversation,
    Draft,
    Employer,
    Job,
    Message,
    MessageAttachment,
    Notification,
    Report,
    PipelineCandidate,
    Talent,
    TeamMember,
    TalentContactRequest,
    TalentShortlist,
    User,
)
from security import hash_password, verify_password

logger = logging.getLogger("mboa.api")

MAX_PAGE_SIZE = 100


def _send_email(payload: dict) -> None:
    webhook = os.getenv("EXTERNAL_EMAIL_WEBHOOK")
    if webhook:
        post_json(webhook, payload)
    else:
        logger.info("Email simulé (aucun webhook configuré): %s", payload.get("to"))


def _send_notification(payload: dict) -> None:
    webhook = os.getenv("EXTERNAL_NOTIFICATION_WEBHOOK")
    if webhook:
        post_json(webhook, payload)
    else:
        logger.info("Notification simulée: %s", payload.get("title"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_database()
    job_queue.register("send_email", _send_email)
    job_queue.register("send_notification", _send_notification)
    job_queue.start(workers=int(os.getenv("JOB_WORKERS", "2")))
    try:
        yield
    finally:
        job_queue.stop()


app = FastAPI(title="MboaConnect API", version="1.0.0", lifespan=lifespan)

app.add_middleware(GZipMiddleware, minimum_size=500)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


JOB_LIST_FIELDS = (
    Job.id,
    Job.slug,
    Job.title,
    Job.employer_id,
    Job.location,
    Job.remote,
    Job.contract,
    Job.urgent,
    Job.salary,
    Job.published_days_ago,
    Job.applications,
    Job.match,
    Job.skills,
    Job.verified,
    Job.category,
    Job.status,
    Job.views,
)

TALENT_LIST_FIELDS = (
    Talent.id,
    Talent.name,
    Talent.title,
    Talent.location,
    Talent.remote,
    Talent.avatar,
    Talent.trust_score,
    Talent.rating,
    Talent.reviews,
    Talent.experience_years,
    Talent.availability,
    Talent.verified,
    Talent.match,
    Talent.skills,
    Talent.diplomas,
)


def _paginate(query, page: int, page_size: int):
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    total = query.order_by(None).count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return items, total


def _page_payload(items, total: int, page: int, page_size: int) -> dict:
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, math.ceil(total / page_size)),
    }


def _cache_for(response: Response, seconds: int) -> None:
    response.headers["Cache-Control"] = (
        f"public, max-age={seconds}, stale-while-revalidate={seconds * 2}"
    )


def _initials(name: str) -> str:
    return "".join(part[0].upper() for part in name.split()[:2]) or "MO"


def slugify(value: str) -> str:
    """Transforme un titre en slug ASCII lisible et sûr pour une URL."""
    normalized = (
        unicodedata.normalize("NFKD", value or "")
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    return re.sub(r"[^a-z0-9]+", "-", normalized).strip("-") or "offre"


def get_or_create_employer(db: Session, payload: dict) -> Employer:
    employer_id = payload.get("employerId") or payload.get("employer_id")
    if employer_id:
        employer = db.get(Employer, employer_id)
        if employer:
            return employer
    email = (payload.get("email") or "").strip().lower()
    if email:
        existing = db.query(Employer).filter(Employer.email == email).first()
        if existing:
            return existing
    company = payload.get("company") or payload.get("employerName") or payload.get("name")
    if company:
        existing = db.query(Employer).filter(Employer.name == company).first()
        if existing:
            if email and not existing.email:
                existing.email = email
                db.commit()
                db.refresh(existing)
            return existing
        employer = Employer(
            id=f"emp-{uuid.uuid4().hex[:10]}",
            name=company,
            email=email or None,
            initials=_initials(company),
            sector=payload.get("sector", "Autre"),
            size=payload.get("size", "11 - 50"),
            location=payload.get("location", "Cameroun"),
            description=payload.get("description", f"{company} recrute sur MboaConnect."),
            verified=False,
            trust_score=80,
            accent="blue",
        )
        db.add(employer)
        db.commit()
        db.refresh(employer)
        return employer
    employer = db.query(Employer).first()
    if not employer:
        employer = Employer(
            id="mboaconnect-default",
            name="MboaConnect",
            initials="MC",
            sector="Technologie",
            size="11 - 50",
            location="Yaoundé",
            description="Plateforme d'emploi et de vérification de diplômes au Cameroun.",
            verified=True,
            trust_score=95,
            accent="blue",
        )
        db.add(employer)
        db.commit()
        db.refresh(employer)
    return employer


def get_or_create_talent(db: Session, payload: dict) -> Talent:
    talent_id = payload.get("talentId") or payload.get("talent_id")
    if talent_id:
        talent = db.get(Talent, talent_id)
        if talent:
            return talent
    email = (payload.get("email") or "").strip().lower()
    name = payload.get("name") or payload.get("fullName")
    if email:
        existing = db.query(Talent).filter(Talent.email == email).first()
        if existing:
            return existing
    if name:
        existing = db.query(Talent).filter(Talent.name == name).first()
        if existing:
            if email and not existing.email:
                existing.email = email
                db.commit()
                db.refresh(existing)
            return existing
    talent = Talent(
        id=f"talent-{uuid.uuid4().hex[:10]}",
        name=name or "Talent MboaConnect",
        email=email or None,
        title=payload.get("title", "Profil en cours de complétion"),
        location=payload.get("location", "Cameroun"),
        remote=bool(payload.get("remote", False)),
        avatar=payload.get("avatar", ""),
        bio=payload.get("bio", "Profil créé depuis MboaConnect."),
        trust_score=70,
        rating=0,
        reviews=0,
        experience_years=0,
        availability="À définir",
        languages=["Français"],
        verified=False,
        match=0,
        skills=[],
        diplomas=[],
        experiences=[],
    )
    db.add(talent)
    db.commit()
    db.refresh(talent)
    return talent


def ensure_user_profile(
    db: Session, user: User, details: dict | None = None
) -> tuple[str, str]:
    """Garantit qu'un compte possède son propre profil talent ou entreprise."""
    email = (user.email or "").strip().lower()
    details = details or {}
    if user.role == "admin":
        # Un administrateur n'a pas de profil métier : il pilote la plateforme
        # depuis son espace dédié (/admin).
        return "admin", str(user.id)
    if user.role == "employer":
        name = (user.company or user.name or "Entreprise").strip()
        employer = (
            db.query(Employer).filter(Employer.email == email).first()
            if email
            else None
        )
        if not employer:
            employer = (
                db.query(Employer)
                .filter(func.lower(Employer.name) == name.lower())
                .first()
            )
        if not employer:
            employer = Employer(
                id=f"emp-{uuid.uuid4().hex[:10]}",
                name=name,
                email=email or None,
                phone=(details.get("phone") or "").strip() or None,
                rccm=(details.get("rccm") or "").strip() or None,
                initials=_initials(name),
                sector=details.get("sector") or "Recrutement",
                size=details.get("size") or "1 - 10",
                location=details.get("location") or "Cameroun",
                description=f"{name} recrute sur MboaConnect.",
                verified=False,
                trust_score=60,
                accent="blue",
            )
            db.add(employer)
            db.commit()
            db.refresh(employer)
        else:
            # Complète les informations de vérification saisies à l'inscription
            # sans écraser ce que l'entreprise a déjà renseigné.
            updated = False
            if email and not employer.email:
                employer.email = email
                updated = True
            if details.get("rccm") and not employer.rccm:
                employer.rccm = details["rccm"].strip()
                updated = True
            if details.get("phone") and not employer.phone:
                employer.phone = details["phone"].strip()
                updated = True
            if updated:
                db.commit()
                db.refresh(employer)
        return "employer", employer.id

    talent = (
        db.query(Talent).filter(Talent.email == email).first() if email else None
    )
    if not talent:
        talent = (
            db.query(Talent)
            .filter(func.lower(Talent.name) == (user.name or "").lower())
            .first()
        )
    if not talent:
        talent = Talent(
            id=f"talent-{uuid.uuid4().hex[:10]}",
            name=user.name or "Talent MboaConnect",
            email=email or None,
            title="Profil en cours de complétion",
            location="Cameroun",
            remote=False,
            avatar="",
            bio="",
            trust_score=60,
            rating=0,
            reviews=0,
            experience_years=0,
            availability="À définir",
            languages=["Français"],
            verified=False,
            match=0,
            skills=[],
            diplomas=[],
            experiences=[],
        )
        db.add(talent)
        db.commit()
        db.refresh(talent)
    elif email and not talent.email:
        talent.email = email
        db.commit()
        db.refresh(talent)
    return "talent", talent.id


def _auth_payload(db: Session, user: User, details: dict | None = None) -> dict:
    kind, profile_id = ensure_user_profile(db, user, details)
    payload = user.to_dict()
    payload["profileId"] = f"{kind}:{profile_id}"
    return payload


@app.get("/api/health")
def health(response: Response, db: Session = Depends(get_db)):
    db.query(Employer.id).first()
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok", "database": "connected"}


@app.get("/api/queue/stats")
def queue_stats(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return job_queue.stats()


@app.get("/api/bootstrap")
def bootstrap(db: Session = Depends(get_db)):
    content = {item.key: item.data for item in db.query(ContentItem).all()}
    # Les candidatures, le pipeline et les conversations ne sont pas exposés ici :
    # ils doivent toujours être demandés via leurs endpoints filtrés par
    # entreprise afin qu'un employeur ne voie jamais les données des autres.
    return {
        "employers": [
            item.to_dict()
            for item in db.query(Employer).filter(Employer.banned.isnot(True)).all()
        ],
        "talents": [
            item.to_dict()
            for item in db.query(Talent).filter(Talent.banned.isnot(True)).all()
        ],
        "jobs": [item.to_dict() for item in db.query(Job).all()],
        "notifications": [item.to_dict() for item in db.query(Notification).all()],
        "teamMembers": [item.to_dict() for item in db.query(TeamMember).all()],
        "content": content,
    }


@app.get("/api/employers")
def list_employers(
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    query = db.query(Employer).filter(Employer.banned.isnot(True)).order_by(Employer.name)
    if page is None:
        return [item.to_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload([item.to_dict() for item in items], total, page, page_size)


@app.post("/api/employers", status_code=201)
def create_employer(payload: dict = Body(...), db: Session = Depends(get_db)):
    employer = get_or_create_employer(db, payload)
    return employer.to_dict()


@app.get("/api/employers/{employer_id}")
def get_employer(employer_id: str, db: Session = Depends(get_db)):
    item = db.get(Employer, employer_id)
    if not item:
        raise HTTPException(status_code=404, detail="Entreprise introuvable")
    return item.to_dict()


@app.patch("/api/employers/{employer_id}")
def update_employer(
    employer_id: str, payload: dict = Body(...), db: Session = Depends(get_db)
):
    employer = db.get(Employer, employer_id)
    if not employer:
        raise HTTPException(status_code=404, detail="Entreprise introuvable")

    for field, column in {
        "name": "name",
        "sector": "sector",
        "size": "size",
        "location": "location",
        "description": "description",
        "logo": "logo",
    }.items():
        if field in payload:
            value = payload[field]
            if isinstance(value, str):
                value = value.strip()
            setattr(employer, column, value)
    if "name" in payload and payload.get("name"):
        employer.initials = _initials(employer.name)
    if not employer.name:
        raise HTTPException(status_code=422, detail="Le nom de l'entreprise est requis")

    db.commit()
    db.refresh(employer)
    return employer.to_dict()


@app.get("/api/talents")
def list_talents(
    q: str | None = Query(default=None),
    city: str | None = Query(default=None),
    availability: str | None = Query(default=None),
    sort: str = Query(default="relevance"),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=100, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Talent)
        .filter(Talent.banned.isnot(True))
        .options(load_only(*TALENT_LIST_FIELDS))
    )
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Talent.name.ilike(like),
                Talent.title.ilike(like),
                Talent.location.ilike(like),
            )
        )
    if city:
        query = query.filter(Talent.location.ilike(f"%{city.strip()}%"))
    if availability:
        query = query.filter(Talent.availability == availability)

    order = {
        "experience": Talent.experience_years.desc(),
        "rating": Talent.rating.desc(),
        "trust": Talent.trust_score.desc(),
    }.get(sort, Talent.match.desc())
    query = query.order_by(order, Talent.name)

    if page is None:
        return [item.to_summary_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload(
        [item.to_summary_dict() for item in items], total, page, page_size
    )


@app.post("/api/talents", status_code=201)
def create_talent(payload: dict = Body(...), db: Session = Depends(get_db)):
    talent = get_or_create_talent(db, payload)
    return talent.to_dict()


@app.get("/api/talents/{talent_id}")
def get_talent(talent_id: str, db: Session = Depends(get_db)):
    item = db.get(Talent, talent_id)
    if not item:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    return item.to_dict()


@app.get("/api/talents/{talent_id}/profile")
async def get_recruiter_talent_profile(
    talent_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    talent = db.get(Talent, talent_id)
    if (
        not talent
        or talent.banned
        or talent.public_profile is False
    ):
        raise HTTPException(status_code=404, detail="Talent introuvable")
    identity = await _identity_from_request(request)
    employer = _employer_for_identity(identity, db)
    shortlisted = False
    contact_request = None
    if employer:
        shortlisted = (
            db.query(TalentShortlist)
            .filter(
                TalentShortlist.employer_id == employer.id,
                TalentShortlist.talent_id == talent.id,
            )
            .first()
            is not None
        )
        contact_request = (
            db.query(TalentContactRequest)
            .filter(
                TalentContactRequest.employer_id == employer.id,
                TalentContactRequest.talent_id == talent.id,
            )
            .order_by(TalentContactRequest.created_at.desc())
            .first()
        )
    return build_talent_profile(
        talent,
        employer=employer,
        shortlisted=shortlisted,
        contact_request=contact_request,
    )


@app.put("/api/talents/{talent_id}/shortlist")
async def add_talent_to_shortlist(
    talent_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    employer = _employer_for_identity(identity, db)
    if not employer:
        raise HTTPException(status_code=403, detail="Accès entreprise requis")
    talent = db.get(Talent, talent_id)
    if not talent or talent.banned or talent.public_profile is False:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    exists = (
        db.query(TalentShortlist)
        .filter(
            TalentShortlist.employer_id == employer.id,
            TalentShortlist.talent_id == talent.id,
        )
        .first()
    )
    if not exists:
        db.add(TalentShortlist(employer_id=employer.id, talent_id=talent.id))
        db.commit()
    return {"talentId": talent.id, "shortlisted": True}


@app.delete("/api/talents/{talent_id}/shortlist")
async def remove_talent_from_shortlist(
    talent_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    employer = _employer_for_identity(identity, db)
    if not employer:
        raise HTTPException(status_code=403, detail="Accès entreprise requis")
    entry = (
        db.query(TalentShortlist)
        .filter(
            TalentShortlist.employer_id == employer.id,
            TalentShortlist.talent_id == talent_id,
        )
        .first()
    )
    if entry:
        db.delete(entry)
        db.commit()
    return {"talentId": talent_id, "shortlisted": False}


@app.post("/api/talents/{talent_id}/contact-request", status_code=201)
async def create_talent_contact_request(
    talent_id: str,
    request: Request,
    payload: ContactRequestCreate = Body(...),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    employer = _employer_for_identity(identity, db)
    if not employer:
        raise HTTPException(status_code=403, detail="Accès entreprise requis")
    talent = db.get(Talent, talent_id)
    if not talent or talent.banned or talent.public_profile is False:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    if talent.contactable is False:
        raise HTTPException(status_code=403, detail="Ce talent n'accepte pas de demande de contact")
    message = payload.message.strip()
    if len(message) < 10:
        raise HTTPException(status_code=422, detail="Votre message doit contenir au moins 10 caractères")
    existing = (
        db.query(TalentContactRequest)
        .filter(
            TalentContactRequest.employer_id == employer.id,
            TalentContactRequest.talent_id == talent.id,
        )
        .order_by(TalentContactRequest.created_at.desc())
        .first()
    )
    if existing:
        return {
            "id": existing.id,
            "status": existing.status,
            "conversationId": existing.conversation_id,
            "message": "Une demande de contact existe déjà pour ce talent.",
        }

    now = datetime.utcnow()
    conversation_id = f"conv-{uuid.uuid4().hex[:10]}"
    request_id = f"contact-{uuid.uuid4().hex[:10]}"
    participant_ids = list(
        dict.fromkeys(
            value
            for value in (
                employer.id,
                f"employer:{employer.id}",
                employer.email,
                talent.id,
                f"talent:{talent.id}",
                talent.email,
            )
            if value
        )
    )
    conversation = Conversation(
        id=conversation_id,
        name=talent.name,
        initials=_initials(talent.name),
        avatar=talent.avatar,
        accent="blue",
        online=False,
        subject=f"Prise de contact - {employer.name}",
        preview=message[:180],
        time=now.strftime("%H:%M"),
        unread=False,
        category="companies",
        participants=[employer.name, talent.name],
        talent_id=talent.id,
        employer_id=employer.id,
        talent_name=talent.name,
        employer_name=employer.name,
        participant_ids=participant_ids,
        last_message_at=now,
    )
    db.add(conversation)
    db.add(
        Message(
            id=f"msg-{uuid.uuid4().hex[:12]}",
            conversation_id=conversation_id,
            sender="me",
            sender_role="employer",
            content=message,
            time=now.strftime("%H:%M"),
            read=False,
            status="SENT",
            card_metadata={"contactRequestId": request_id},
            created_at=now,
        )
    )
    contact_request = TalentContactRequest(
        id=request_id,
        employer_id=employer.id,
        talent_id=talent.id,
        conversation_id=conversation_id,
        message=message,
        status="pending",
        created_at=now,
    )
    db.add(contact_request)
    db.commit()
    return {
        "id": contact_request.id,
        "status": contact_request.status,
        "conversationId": conversation_id,
        "message": "Votre demande de contact a été envoyée au talent.",
    }


@app.get("/api/talents/{talent_id}/cv")
async def download_talent_cv(
    talent_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    employer = _employer_for_identity(identity, db)
    if not employer:
        raise HTTPException(status_code=403, detail="Connectez-vous avec un compte entreprise pour télécharger ce CV")
    talent = db.get(Talent, talent_id)
    if not talent or talent.banned or talent.public_profile is False:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    resume = build_resume(talent, db)
    try:
        content = build_resume_pdf(resume)
    except ImportError:
        raise HTTPException(status_code=503, detail="Le service de génération PDF est momentanément indisponible")
    filename = f"CV-{slugify(talent.name)}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@app.post("/api/talents/{talent_id}/view")
def record_talent_view(talent_id: str, db: Session = Depends(get_db)):
    talent = db.get(Talent, talent_id)
    if not talent or talent.banned:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    talent.profile_views = (talent.profile_views or 0) + 1
    db.commit()
    return {"id": talent.id, "profileViews": talent.profile_views}


@app.patch("/api/talents/{talent_id}")
def update_talent(
    talent_id: str, payload: dict = Body(...), db: Session = Depends(get_db)
):
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")

    text_fields = {
        "name": "name",
        "title": "title",
        "location": "location",
        "avatar": "avatar",
        "bio": "bio",
        "availability": "availability",
    }
    for field, column in text_fields.items():
        if field in payload:
            value = payload[field]
            if isinstance(value, str):
                value = value.strip()
            setattr(talent, column, value)

    if "phone" in payload:
        phone = str(payload["phone"] or "")
        digits = re.sub(r"\D", "", phone)
        if len(digits) > 9 and digits.startswith("237"):
            digits = digits[3:]
        if not re.fullmatch(r"[62]\d{8}", digits):
            raise HTTPException(status_code=422, detail="Numéro de téléphone camerounais invalide")
        talent.phone = f"+237{digits}"

    for field, column in {
        "remote": "remote",
        "publicProfile": "public_profile",
        "contactable": "contactable",
    }.items():
        if field in payload:
            if not isinstance(payload[field], bool):
                raise HTTPException(status_code=422, detail=f"Le champ {field} doit être un booléen")
            setattr(talent, column, payload[field])

    if "experienceYears" in payload:
        try:
            talent.experience_years = max(0, int(payload["experienceYears"]))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="Années d'expérience invalides")

    for field, column in {
        "skills": "skills",
        "diplomas": "diplomas",
        "experiences": "experiences",
        "languages": "languages",
    }.items():
        if field in payload:
            value = payload[field]
            if not isinstance(value, list):
                raise HTTPException(status_code=422, detail=f"Le champ {field} doit être une liste")
            setattr(talent, column, value)

    if not talent.name:
        raise HTTPException(status_code=422, detail="Le nom est requis")
    if not talent.title:
        talent.title = "Profil en cours de complétion"
    if not talent.location:
        talent.location = "Cameroun"

    db.commit()
    db.refresh(talent)
    return talent.to_dict()


def _clean_portfolio_entry(entry: object, limits: dict[str, int]) -> dict:
    if not isinstance(entry, dict):
        raise HTTPException(status_code=422, detail="Élément de portfolio invalide")
    cleaned: dict = {}
    for key, max_length in limits.items():
        value = entry.get(key)
        if isinstance(value, list):
            cleaned[key] = [
                str(item).strip()[:120] for item in value[:30] if str(item).strip()
            ]
        elif value is not None:
            cleaned[key] = str(value).strip()[:max_length]
    return cleaned


PORTFOLIO_LIMITS = {
    "id": 120,
    "title": 200,
    "institution": 200,
    "issuer": 200,
    "year": 40,
    "description": 4000,
    "role": 200,
    "status": 80,
    "credentialId": 200,
    "link": 500,
    "image": 5_000_000,
    "technologies": 2000,
    "documentName": 250,
    "documentType": 120,
    "documentData": 7_000_000,
    "verified": 20,
}


@app.get("/api/talents/{talent_id}/portfolio")
def get_portfolio(
    talent_id: str,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    portfolio = talent.portfolio or {}
    return {
        "talentId": talent.id,
        "talentName": talent.name,
        "diplomas": portfolio.get("diplomas") or [],
        "certifications": portfolio.get("certifications") or [],
        "projects": portfolio.get("projects") or [],
    }


@app.patch("/api/talents/{talent_id}/portfolio")
def update_portfolio(
    talent_id: str,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    portfolio = {
        "diplomas": list(talent.portfolio.get("diplomas") or [])
        if isinstance(talent.portfolio, dict)
        else [],
        "certifications": list(talent.portfolio.get("certifications") or [])
        if isinstance(talent.portfolio, dict)
        else [],
        "projects": list(talent.portfolio.get("projects") or [])
        if isinstance(talent.portfolio, dict)
        else [],
        "socials": list(talent.portfolio.get("socials") or [])
        if isinstance(talent.portfolio, dict)
        else [],
    }
    for key in ("diplomas", "certifications", "projects"):
        if key not in payload:
            continue
        value = payload[key]
        if not isinstance(value, list):
            raise HTTPException(status_code=422, detail=f"Le champ {key} doit être une liste")
        portfolio[key] = [_clean_portfolio_entry(item, PORTFOLIO_LIMITS) for item in value[:50]]
    talent.portfolio = portfolio
    db.commit()
    return {
        "talentId": talent.id,
        "talentName": talent.name,
        **portfolio,
    }


@app.get("/api/jobs")
def list_jobs(
    q: str | None = Query(default=None),
    contract: str | None = Query(default=None),
    remote: bool | None = Query(default=None),
    location: str | None = Query(default=None),
    status: str | None = Query(default=None),
    employer_id: str | None = Query(default=None),
    min_match: int | None = Query(default=None, ge=0, le=100),
    sort: str = Query(default="recent"),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=100, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Job)
        .options(joinedload(Job.employer), load_only(*JOB_LIST_FIELDS))
    )
    if not status and not employer_id:
        query = query.filter(Job.status == "Active")
    if not employer_id:
        # Les offres d'une entreprise suspendue ne sont plus visibles.
        query = query.filter(Job.employer.has(Employer.banned.isnot(True)))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Job.title.ilike(like),
                Job.category.ilike(like),
                cast(Job.skills, String).ilike(like),
                Job.employer.has(Employer.name.ilike(like)),
            )
        )
    if contract:
        contracts = [value.strip() for value in contract.split(",") if value.strip()]
        if contracts:
            query = query.filter(Job.contract.in_(contracts))
    if remote is not None:
        query = query.filter(Job.remote.is_(remote))
    if location:
        query = query.filter(Job.location.ilike(f"%{location.strip()}%"))
    if status:
        query = query.filter(Job.status == status)
    if employer_id:
        query = query.filter(Job.employer_id == employer_id)
    if min_match is not None:
        query = query.filter(Job.match >= min_match)

    salary_amount = cast(func.substring(Job.salary, "[0-9]+"), BigInteger)
    order = {
        "match": Job.match.desc(),
        "applications": Job.applications.desc(),
        "salary": salary_amount.desc().nullslast(),
    }.get(sort, Job.published_days_ago.asc())
    query = query.order_by(order, Job.title)

    if page is None:
        return [
            item.to_summary_dict(include_private=bool(employer_id))
            for item in query.limit(page_size).all()
        ]
    items, total = _paginate(query, page, page_size)
    return _page_payload(
        [item.to_summary_dict(include_private=bool(employer_id)) for item in items],
        total,
        page,
        page_size,
    )


@app.get("/api/jobs/{slug}")
def get_job(
    slug: str,
    employer_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    item = db.query(Job).filter(Job.slug == slug).first()
    if not item:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    return item.to_dict(include_private=bool(employer_id))


@app.post("/api/jobs", status_code=201)
def create_job(payload: dict = Body(...), db: Session = Depends(get_db)):
    title = (payload.get("title") or "").strip()
    if len(title) < 3:
        raise HTTPException(status_code=422, detail="Le titre doit contenir au moins 3 caractères")
    location = (payload.get("location") or "").strip()
    if len(location) < 2:
        raise HTTPException(status_code=422, detail="Le lieu de l'offre est requis")

    employer = get_or_create_employer(db, payload)

    base_slug = slugify(title)
    slug = base_slug
    suffix = 2
    while db.query(Job.id).filter(Job.slug == slug).first() is not None:
        slug = f"{base_slug}-{suffix}"
        suffix += 1

    job = Job(
        id=f"job-{uuid.uuid4().hex[:10]}",
        slug=slug,
        title=title,
        employer_id=employer.id,
        location=location,
        remote=bool(payload.get("remote", False)),
        contract=payload.get("contract", "CDI"),
        urgent=bool(payload.get("urgent", False)),
        salary=payload.get("salary", "À négocier"),
        price_min=(payload.get("priceMin") or payload.get("price_min") or "").strip() or None,
        price_max=(payload.get("priceMax") or payload.get("price_max") or "").strip() or None,
        published_days_ago=0,
        applications=0,
        match=payload.get("match", 85),
        description=payload.get("description", "Nouvelle opportunité publiée sur MboaConnect."),
        responsibilities=payload.get("responsibilities", []),
        profile=payload.get("profile", []),
        benefits=payload.get("benefits", []),
        skills=payload.get("skills", []),
        verified=employer.verified,
        category=payload.get("category", employer.sector),
        status=payload.get("status", "Active"),
        views=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job.to_dict(include_private=True)


@app.patch("/api/jobs/{job_id}")
def update_job(job_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    for field, column in {
        "title": "title",
        "location": "location",
        "contract": "contract",
        "remote": "remote",
        "status": "status",
        "salary": "salary",
        "priceMin": "price_min",
        "priceMax": "price_max",
        "skills": "skills",
        "description": "description",
    }.items():
        if field in payload:
            setattr(job, column, payload[field])
    db.commit()
    db.refresh(job)
    return job.to_dict(include_private=True)


@app.delete("/api/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    db.delete(job)
    db.commit()
    return None


@app.get("/api/applications")
def list_applications(
    response: Response,
    status: str | None = Query(default=None),
    talent_id: str | None = Query(default=None),
    employer_id: str | None = Query(default=None),
    job_id: str | None = Query(default=None),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=100, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    # Sans filtre, un employeur pourrait lister toutes les candidatures de la
    # plateforme. On impose donc un périmètre explicite (entreprise, talent ou
    # offre).
    if not employer_id and not talent_id and not job_id:
        raise HTTPException(
            status_code=400,
            detail="Un filtre par entreprise, talent ou offre est requis.",
        )

    # Les candidatures changent à chaque action : jamais de cache partagé.
    response.headers["Cache-Control"] = "no-store"
    query = db.query(Application).order_by(Application.created_at.desc())
    if status:
        query = query.filter(Application.status == status)
    if talent_id:
        query = query.filter(Application.talent_id == talent_id)
    if employer_id:
        # Une entreprise ne doit voir que les candidatures déposées sur ses
        # propres offres. On combine la colonne dénormalisée et les offres
        # publiées pour couvrir aussi les anciennes lignes non migrées.
        query = query.filter(
            or_(
                Application.employer_id == employer_id,
                Application.job_id.in_(
                    db.query(Job.id).filter(Job.employer_id == employer_id)
                ),
            )
        )
    if job_id:
        query = query.filter(Application.job_id == job_id)
    if page is None:
        return [item.to_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload([item.to_dict() for item in items], total, page, page_size)


@app.post("/api/applications", status_code=201)
def create_application(payload: dict = Body(...), db: Session = Depends(get_db)):
    if (payload.get("role") or "").lower() == "employer" or payload.get("employerId"):
        raise HTTPException(
            status_code=403,
            detail="Une entreprise ne peut pas postuler à une offre d’emploi.",
        )
    job_id = payload.get("jobId")
    job = db.get(Job, job_id) if job_id else None
    if not job:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    if (job.status or "").lower() != "active":
        raise HTTPException(status_code=409, detail="Cette offre n'accepte plus de candidatures")

    existing = (
        db.query(Application)
        .filter(Application.job_id == job.id)
        .filter(Application.talent_id == payload.get("talentId"))
        .first()
    )
    if existing:
        return existing.to_dict()

    talent = get_or_create_talent(db, payload)
    application = Application(
        id=f"app-{uuid.uuid4().hex[:10]}",
        job_id=job.id,
        employer_id=job.employer_id,
        job_title=job.title,
        company=job.employer.name if job.employer else "",
        company_initials=job.employer.initials if job.employer else "",
        status=payload.get("status", "new"),
        applied_at=payload.get("appliedAt")
        or f"Candidature envoyée le {datetime.now().strftime('%d/%m/%Y')}",
        match=payload.get("match", job.match),
        accent=payload.get("accent", job.employer.accent if job.employer else "blue"),
        talent_id=payload.get("talentId") or talent.id,
    )
    job.applications = (job.applications or 0) + 1
    db.add(application)
    # Alimente le pipeline de recrutement de l'entreprise propriétaire de
    # l'offre : sans cette entrée, la candidature n'apparaîtrait que côté
    # talent et l'entreprise ne verrait jamais le candidat arriver.
    db.add(
        PipelineCandidate(
            id=f"pc-{uuid.uuid4().hex[:10]}",
            talent_id=application.talent_id,
            employer_id=job.employer_id,
            job_title=job.title,
            status="new",
            applied_at=application.applied_at,
            match=application.match,
        )
    )
    # Notification persistante pour l'entreprise propriétaire de l'offre : elle
    # apparaît immédiatement dans la cloche de son espace recruteur.
    db.add(
        Notification(
            id=f"notif-{uuid.uuid4().hex[:10]}",
            title=f"Nouvelle candidature pour {job.title}",
            description=f"{talent.name} a envoyé sa candidature.",
            time="À l’instant",
            type="application",
            unread=True,
            employer_id=job.employer_id,
            link="/entreprise/candidatures",
        )
    )
    db.commit()
    db.refresh(application)
    # Notification/email : tâche lente déléguée au worker, l'API répond aussitôt.
    job_queue.enqueue(
        "send_notification",
        {
            "type": "application",
            "title": f"Nouvelle candidature pour {job.title}",
            "application_id": application.id,
            "employer_id": job.employer_id,
            "talent_name": talent.name,
        },
    )
    return application.to_dict()


@app.patch("/api/applications/{application_id}")
def update_application(
    application_id: str, payload: dict = Body(...), db: Session = Depends(get_db)
):
    application = db.get(Application, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Candidature introuvable")
    if "status" in payload:
        application.status = payload["status"]
        # Symétrique du pipeline côté entreprise : la candidature et le
        # pipeline doivent rester alignés sur le même statut, sans toucher au
        # pipeline d'une autre entreprise qui aurait une offre homonyme.
        pipeline_query = db.query(PipelineCandidate).filter(
            PipelineCandidate.talent_id == application.talent_id,
            PipelineCandidate.job_title == application.job_title,
        )
        job = db.get(Job, application.job_id) if application.job_id else None
        employer_scope = application.employer_id or (job.employer_id if job else None)
        if employer_scope:
            pipeline_query = pipeline_query.filter(
                PipelineCandidate.employer_id == employer_scope
            )
        pipeline_query.update(
            {"status": application.status}, synchronize_session=False
        )
    db.commit()
    db.refresh(application)
    return application.to_dict()


@app.delete("/api/applications/{application_id}", status_code=204)
def delete_application(application_id: str, db: Session = Depends(get_db)):
    application = db.get(Application, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Candidature introuvable")

    # Supprimer une candidature côté talent doit aussi la retirer du pipeline
    # de l'entreprise et décrémenter le compteur de l'offre concernée.
    job = db.get(Job, application.job_id) if application.job_id else None
    if job and job.applications:
        job.applications = max(0, job.applications - 1)

    pipeline_query = db.query(PipelineCandidate).filter(
        PipelineCandidate.talent_id == application.talent_id,
        PipelineCandidate.job_title == application.job_title,
    )
    if job:
        pipeline_query = pipeline_query.filter(
            or_(
                PipelineCandidate.employer_id == job.employer_id,
                PipelineCandidate.employer_id.is_(None),
            )
        )
    pipeline_query.delete(synchronize_session=False)

    db.delete(application)
    db.commit()
    return None


@app.get("/api/pipeline")
def list_pipeline(
    employer_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=100, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    if not employer_id:
        raise HTTPException(
            status_code=400, detail="Le filtre employeur est requis."
        )

    query = (
        db.query(PipelineCandidate)
        .options(joinedload(PipelineCandidate.talent))
        .order_by(PipelineCandidate.created_at.desc())
    )
    # Seules les personnes ayant réellement postulé à une offre de cette
    # entreprise doivent apparaître dans son pipeline de candidatures.
    has_application = (
        db.query(Application.id)
        .join(Job, Job.id == Application.job_id)
        .filter(
            Job.employer_id == employer_id,
            Application.talent_id == PipelineCandidate.talent_id,
        )
        .exists()
    )
    query = query.filter(
        PipelineCandidate.employer_id == employer_id,
        has_application,
    )
    if status:
        query = query.filter(PipelineCandidate.status == status)
    if page is None:
        return [item.to_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload([item.to_dict() for item in items], total, page, page_size)


@app.post("/api/pipeline", status_code=201)
def create_pipeline(payload: dict = Body(...), db: Session = Depends(get_db)):
    talent = get_or_create_talent(db, payload)
    job_title = payload.get("jobTitle") or payload.get("job") or "Offre MboaConnect"
    # Rattache le candidat à l'entreprise qui consulte son pipeline : sans
    # employer_id, la candidature ne serait visible par personne.
    employer_id = payload.get("employerId")
    job = (
        db.query(Job).filter(Job.title == job_title, Job.employer_id == employer_id).first()
        if employer_id
        else None
    )
    candidate = PipelineCandidate(
        id=f"pc-{uuid.uuid4().hex[:10]}",
        talent_id=talent.id,
        employer_id=employer_id or (job.employer_id if job else None),
        job_title=job_title,
        status=payload.get("status", "new"),
        applied_at=payload.get("appliedAt") or f"Candidature reçue le {datetime.now().strftime('%d/%m/%Y')}",
        match=payload.get("match", talent.match or 80),
    )
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate.to_dict()


@app.patch("/api/pipeline/{candidate_id}")
def update_pipeline(
    candidate_id: str, payload: dict = Body(...), db: Session = Depends(get_db)
):
    candidate = db.get(PipelineCandidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidat introuvable")
    if "status" in payload:
        candidate.status = payload["status"]
        # Le talent doit voir sa candidature avancer quand l'entreprise
        # fait progresser le candidat dans son pipeline de recrutement.
        application_query = db.query(Application).filter(
            Application.talent_id == candidate.talent_id,
            Application.job_title == candidate.job_title,
        )
        if candidate.employer_id:
            job_ids = [
                job_id
                for (job_id,) in db.query(Job.id)
                .filter(
                    Job.employer_id == candidate.employer_id,
                    Job.title == candidate.job_title,
                )
                .all()
            ]
            if job_ids:
                application_query = application_query.filter(
                    Application.job_id.in_(job_ids)
                )
        application_query.update(
            {"status": candidate.status}, synchronize_session=False
        )
    db.commit()
    db.refresh(candidate)
    return candidate.to_dict()


@app.delete("/api/pipeline/{candidate_id}", status_code=204)
def delete_pipeline(candidate_id: str, db: Session = Depends(get_db)):
    candidate = db.get(PipelineCandidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidat introuvable")

    # Supprimer un candidat du pipeline entreprise retire également sa
    # candidature côté talent et met à jour le compteur de l'offre.
    application_query = db.query(Application).filter(
        Application.talent_id == candidate.talent_id,
        Application.job_title == candidate.job_title,
    )
    if candidate.employer_id:
        job_ids = [
            job_id
            for (job_id,) in db.query(Job.id)
            .filter(
                Job.employer_id == candidate.employer_id,
                Job.title == candidate.job_title,
            )
            .all()
        ]
        if job_ids:
            application_query = application_query.filter(
                Application.job_id.in_(job_ids)
            )
    for application in application_query.all():
        job = db.get(Job, application.job_id) if application.job_id else None
        if job and job.applications:
            job.applications = max(0, job.applications - 1)
        db.delete(application)

    db.delete(candidate)
    db.commit()
    return None


async def _identity_from_request(request: Request) -> Identity | None:
    authorization = request.headers.get("authorization", "")
    token = ""
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    else:
        token = request.query_params.get("token", "")
    return await resolve_identity(
        token,
        unquote(request.cookies.get("mboa_email", "")),
        unquote(request.cookies.get("mboa_profile_id", "")),
        unquote(request.cookies.get("mboa_role", "")),
    )


def _employer_for_identity(identity: Identity | None, db: Session) -> Employer | None:
    if not identity or identity.role != "employer":
        return None
    profile_id = identity.profile_id or ""
    employer_id = (
        profile_id.split(":", 1)[1]
        if profile_id.startswith("employer:")
        else profile_id
    )
    employer = db.get(Employer, employer_id) if employer_id else None
    if not employer and identity.email:
        employer = (
            db.query(Employer)
            .filter(func.lower(Employer.email) == identity.email.lower())
            .first()
        )
    return employer if employer and not employer.banned else None


def _identity_markers(identity: Identity) -> set[str]:
    values = [identity.user_id, identity.email, identity.profile_id]
    for value in list(values):
        if ":" in value:
            values.append(value.split(":", 1)[1])
    return {value.lower() for value in values if value}


def _conversation_allows(conversation: Conversation, identity: Identity) -> bool:
    markers = _identity_markers(identity)
    stored = list(conversation.participant_ids or []) + list(conversation.participants or [])
    stored += [
        value
        for value in (
            conversation.talent_id,
            conversation.employer_id,
            conversation.talent_name,
            conversation.employer_name,
        )
        if value
    ]
    normalized = {str(item).strip().lower() for item in stored}
    return bool(markers & normalized)


@app.post("/api/v1/chat/attachments/upload")
async def upload_chat_attachment(
    request: Request,
    file: UploadFile = File(...),
    conversation_id: str = Form(...),
    sender: str = Form("me"),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, conversation_id)
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès à cette conversation refusé")
    content = await file.read()
    if len(content) > MAX_ATTACHMENT_SIZE:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (15 Mo max)")
    file_name = file.filename or "fichier"
    extension = "." + file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    mime_type = (file.content_type or "").split(";")[0].strip().lower()
    if mime_type not in ALLOWED_MIME_TYPES or extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Type de fichier non autorisé (PDF, DOCX, XLSX, JPG, PNG, WEBP)",
        )
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    stored_name = safe_stored_name(file_name)
    path = os.path.join(UPLOAD_DIR, stored_name)
    with open(path, "wb") as handle:
        handle.write(content)

    attachment = MessageAttachment(
        id=f"att-{uuid.uuid4().hex[:12]}",
        message_id=None,
        conversation_id=conversation_id,
        sender=sender,
        file_name=file_name[:250],
        stored_name=stored_name,
        file_type=attachment_kind(mime_type, file_name),
        mime_type=mime_type,
        file_size=len(content),
    )
    db.add(attachment)
    db.commit()
    db.refresh(attachment)
    return attachment.to_dict()


@app.get("/api/v1/chat/attachments/{attachment_id}/download")
async def download_chat_attachment(
    attachment_id: str,
    request: Request,
    mode: str = Query(default="attachment", pattern="^(inline|attachment)$"),
    db: Session = Depends(get_db),
):
    attachment = db.get(MessageAttachment, attachment_id)
    if not attachment:
        raise HTTPException(status_code=404, detail="Pièce jointe introuvable")
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, attachment.conversation_id) if attachment.conversation_id else None
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès à ce fichier refusé")
    path = os.path.join(UPLOAD_DIR, attachment.stored_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Fichier indisponible")
    return FileResponse(
        path,
        media_type=attachment.mime_type,
        filename=attachment.file_name,
        content_disposition_type=mode,
    )


@app.get("/api/drafts")
async def list_drafts(request: Request, db: Session = Depends(get_db)):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    items = (
        db.query(Draft)
        .filter(
            or_(
                Draft.owner_id == identity.profile_id,
                Draft.owner_id == identity.email,
            )
        )
        .order_by(Draft.updated_at.desc())
        .all()
    )
    return [item.to_dict() for item in items]


@app.put("/api/drafts", status_code=201)
async def save_draft(
    request: Request,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    owner = identity.profile_id or identity.email
    conversation_id = str(payload.get("conversationId") or "").strip() or None
    draft = (
        db.query(Draft)
        .filter(Draft.owner_id == owner, Draft.conversation_id == conversation_id)
        .first()
    )
    if not draft:
        draft = Draft(
            id=f"draft-{uuid.uuid4().hex[:12]}",
            owner_id=owner,
            conversation_id=conversation_id,
        )
        db.add(draft)
    draft.content = str(payload.get("content") or "")[:4000]
    attachments = payload.get("attachmentIds") or []
    draft.attachment_ids = attachments[:10] if isinstance(attachments, list) else []
    draft.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(draft)
    return draft.to_dict()


@app.delete("/api/drafts/{draft_id}", status_code=204)
async def delete_draft(
    request: Request,
    draft_id: str,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    draft = db.get(Draft, draft_id)
    if not identity or not draft or draft.owner_id not in {
        identity.profile_id,
        identity.email,
    }:
        raise HTTPException(status_code=403, detail="Accès refusé")
    db.delete(draft)
    db.commit()
    return None


@app.get("/api/v1/chat/attachments/{attachment_id}/preview")
async def preview_chat_attachment(
    request: Request,
    attachment_id: str,
    db: Session = Depends(get_db),
):
    """Aperçu texte des documents Office (DOCX / XLSX)."""
    attachment = db.get(MessageAttachment, attachment_id)
    if not attachment:
        raise HTTPException(status_code=404, detail="Pièce jointe introuvable")
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, attachment.conversation_id) if attachment.conversation_id else None
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès refusé")
    path = os.path.join(UPLOAD_DIR, attachment.stored_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Fichier indisponible")
    mime = attachment.mime_type
    blocks: list[dict] = []
    if "wordprocessingml" in mime or attachment.file_name.lower().endswith(".docx"):
        try:
            import docx

            document = docx.Document(path)
            for paragraph in document.paragraphs[:60]:
                text = paragraph.text.strip()
                if text:
                    blocks.append({"type": "text", "value": text[:2000]})
            for table in document.tables[:5]:
                rows = [
                    [cell.text.strip()[:300] for cell in row.cells]
                    for row in table.rows[:20]
                ]
                blocks.append({"type": "table", "rows": rows})
        except Exception:
            raise HTTPException(status_code=422, detail="Aperçu DOCX indisponible")
    elif "spreadsheetml" in mime or attachment.file_name.lower().endswith(".xlsx"):
        try:
            import openpyxl

            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
            for sheet in workbook.worksheets[:8]:
                rows = []
                for row in sheet.iter_rows(min_row=1, max_row=25, values_only=True):
                    rows.append(["" if value is None else str(value)[:300] for value in row[:15]])
                blocks.append({"type": "table", "title": sheet.title, "rows": rows})
        except Exception:
            raise HTTPException(status_code=422, detail="Aperçu XLSX indisponible")
    else:
        raise HTTPException(status_code=415, detail="Aperçu non pris en charge pour ce format")
    return {
        "fileName": attachment.file_name,
        "mimeType": mime,
        "blocks": blocks,
        "downloadUrl": attachment.to_dict()["downloadUrl"],
    }


@app.websocket("/api/ws/chat/{conversation_id}")
async def chat_websocket(
    websocket: WebSocket,
    conversation_id: str,
    db: Session = Depends(get_db),
):
    token = websocket.query_params.get("token", "")
    identity = await resolve_identity(
        token,
        unquote(websocket.cookies.get("mboa_email", "") or websocket.query_params.get("email", "")),
        unquote(websocket.cookies.get("mboa_profile_id", "") or websocket.query_params.get("profile_id", "")),
        unquote(websocket.cookies.get("mboa_role", "")),
    )
    conversation = db.get(Conversation, conversation_id)
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        await websocket.close(code=4403)
        return

    client_id = identity.profile_id or identity.email or identity.user_id
    await chat_manager.connect(conversation_id, client_id, websocket)
    await set_presence(conversation_id, identity, True)

    async def forward_events() -> None:
        async for event in subscribe(conversation_id):
            sender = str(event.get("sender") or event.get("reader") or event.get("member") or "")
            if sender and sender.lower() == client_id.lower() and event.get("type") in ("typing", "presence"):
                continue
            await chat_manager.send_local(conversation_id, client_id, event)

    task = asyncio.create_task(forward_events())
    try:
        while True:
            data = await websocket.receive_json()
            event_type = data.get("type")
            if event_type == "typing":
                await publish(
                    conversation_id,
                    {
                        "type": "typing",
                        "sender": client_id,
                        "typing": bool(data.get("typing")),
                    },
                )
            elif event_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif event_type == "messages.read":
                await publish(
                    conversation_id,
                    {"type": "messages.read", "conversationId": conversation_id, "reader": client_id},
                )
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        await set_presence(conversation_id, identity, False)
        chat_manager.disconnect(conversation_id, client_id)


@app.post("/api/conversations/{conversation_id}/typing")
async def notify_typing(
    request: Request,
    conversation_id: str,
    payload: dict = Body(default={}),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    await publish(
        conversation_id,
        {
            "type": "typing",
            "sender": identity.profile_id or identity.email,
            "typing": bool(payload.get("typing")),
        },
    )
    return {"status": "ok"}


@app.get("/api/conversations")
async def list_conversations(
    request: Request,
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    favorites_only: bool = Query(default=False),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    markers = _identity_markers(identity)
    query = db.query(Conversation).filter(
        or_(
            *[Conversation.participant_ids.contains([marker]) for marker in markers],
            *[Conversation.talent_id == marker for marker in markers],
            *[Conversation.employer_id == marker for marker in markers],
        )
    )
    query = query.filter(Conversation.archived.isnot(True))
    if favorites_only:
        query = query.filter(Conversation.favorite.is_(True))
    if category:
        query = query.filter(Conversation.category == category)
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Conversation.name.ilike(like),
                Conversation.subject.ilike(like),
                Conversation.preview.ilike(like),
            )
        )
    query = query.order_by(
        Conversation.last_message_at.desc().nullslast(),
        Conversation.id,
    )
    if page is None:
        return [item.to_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload([item.to_dict() for item in items], total, page, page_size)


@app.get("/api/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    item = db.get(Conversation, conversation_id)
    if not item:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    if not identity or not _conversation_allows(item, identity):
        raise HTTPException(status_code=403, detail="Accès à cette conversation refusé")
    return item.to_dict()


@app.post("/api/conversations/{conversation_id}/messages", status_code=201)
async def send_message(
    request: Request,
    conversation_id: str,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    if not await rate_limit_ok(identity):
        raise HTTPException(status_code=429, detail="Trop de messages envoyés. Réessayez dans une minute.")
    try:
        data = MessageCreate(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        # Depuis une fiche talent, le frontend ouvre une conversation dont
        # l'identifiant est celui du talent (ou de l'entreprise). On la crée à
        # la volée pour que le premier message fonctionne réellement.
        talent = db.get(Talent, conversation_id)
        employer = db.get(Employer, conversation_id) if not talent else None
        if talent:
            conversation = Conversation(
                id=talent.id,
                name=talent.name,
                initials=_initials(talent.name),
                avatar=talent.avatar,
                accent="blue",
                online=False,
                subject=payload.get("subject") or "Nouvelle conversation",
                preview="",
                time="",
                unread=False,
                category=payload.get("category", "companies"),
                participants=payload.get("participants") or [],
                last_message_at=datetime.utcnow(),
            )
        elif employer:
            conversation = Conversation(
                id=employer.id,
                name=employer.name,
                initials=employer.initials,
                avatar=employer.logo,
                accent=employer.accent or "blue",
                online=False,
                subject=payload.get("subject") or "Nouvelle conversation",
                preview="",
                time="",
                unread=False,
                category=payload.get("category", "companies"),
                participants=payload.get("participants") or [],
                last_message_at=datetime.utcnow(),
            )
        else:
            raise HTTPException(status_code=404, detail="Conversation introuvable")
        db.add(conversation)
        db.flush()

    # Identités des deux côtés : le nom affiché dépend du rôle du lecteur.
    viewer_role = data.role or identity.role
    viewer_id = data.profileId or identity.profile_id or identity.email
    viewer_name = data.senderName or identity.email.split("@")[0] or "Utilisateur"
    participant_ids = list(dict.fromkeys(data.participants + [viewer_id]))
    conversation.participant_ids = participant_ids
    if viewer_role == "employer":
        conversation.employer_id = conversation.employer_id or str(viewer_id) or None
        conversation.employer_name = (
            conversation.employer_name
            or viewer_name
            or data.metadata.get("employerName", "")
            or conversation.name
        )
        other = db.get(Talent, conversation_id)
        conversation.talent_id = conversation.talent_id or (other.id if other else data.metadata.get("talentId"))
        conversation.talent_name = (
            conversation.talent_name
            or (other.name if other else data.metadata.get("talentName", ""))
        )
    elif viewer_role == "talent":
        conversation.talent_id = conversation.talent_id or str(viewer_id) or None
        conversation.talent_name = (
            conversation.talent_name
            or viewer_name
            or data.metadata.get("talentName", "")
            or conversation.name
        )
        other = db.get(Employer, conversation_id)
        conversation.employer_id = conversation.employer_id or (other.id if other else data.metadata.get("employerId"))
        conversation.employer_name = (
            conversation.employer_name
            or (other.name if other else data.metadata.get("employerName", ""))
        )

    if not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès à cette conversation refusé")

    content = data.content
    if not content and not data.attachmentIds:
        raise HTTPException(status_code=422, detail="Le message est vide")

    now = datetime.now().strftime("%H:%M")
    sent_at = datetime.utcnow()
    sender = payload.get("sender", "me")
    message = Message(
        id=f"m-{uuid.uuid4().hex[:10]}",
        conversation_id=conversation.id,
        sender=sender,
        sender_role=viewer_role or (data.metadata.get("senderRole") or "").strip().lower() or None,
        content=content,
        time=data.metadata.get("time", now),
        status="SENT",
        card_metadata=data.metadata,
        read=False,
        created_at=sent_at,
    )
    conversation.preview = content[:120]
    conversation.time = now
    conversation.last_message_at = sent_at
    # L'expéditeur vient de lire la conversation : les messages reçus sont
    # automatiquement marqués comme lus.
    conversation.unread = sender == "them"
    db.query(Message).filter(
        Message.conversation_id == conversation.id,
        Message.sender != sender,
    ).update({"read": True}, synchronize_session=False)
    db.add(message)
    db.flush()

    attachment_ids = data.attachmentIds
    attachments_payload: list[dict] = []
    if isinstance(attachment_ids, list):
        for attachment_id in attachment_ids:
            attachment = db.get(MessageAttachment, str(attachment_id))
            if not attachment:
                continue
            attachment.message_id = message.id
            attachments_payload.append(attachment.to_dict())
    if attachments_payload:
        message.attachment = attachments_payload

    db.commit()
    db.refresh(message)
    result = message.to_dict()
    await publish(
        conversation.id,
        {"type": "message.created", "conversationId": conversation.id, "message": result},
    )
    return result


@app.post("/api/conversations/read-all")
def mark_all_conversations_read(db: Session = Depends(get_db)):
    db.query(Conversation).update({Conversation.unread: False})
    # Ouvre toutes les conversations : les messages reçus deviennent lus.
    db.query(Message).filter(Message.sender != "me").update(
        {"read": True}, synchronize_session=False
    )
    db.commit()
    return {"status": "ok"}


@app.post("/api/conversations/{conversation_id}/read")
async def mark_conversation_read(
    request: Request,
    conversation_id: str,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    if not identity or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès refusé")
    conversation.unread = False
    now = datetime.utcnow()
    db.query(Message).filter(
        Message.conversation_id == conversation.id,
        Message.read.is_(False),
    ).update({"read": True, "read_at": now, "status": "READ"}, synchronize_session=False)
    db.commit()
    db.refresh(conversation)
    await publish(
        conversation_id,
        {
            "type": "messages.read",
            "conversationId": conversation_id,
            "readAt": now.isoformat(),
            "reader": identity.profile_id or identity.email,
        },
    )
    return conversation.to_dict()


@app.post("/api/conversations/{conversation_id}/favorite")
async def toggle_favorite(
    request: Request,
    conversation_id: str,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, conversation_id)
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès refusé")
    conversation.favorite = not bool(conversation.favorite)
    db.commit()
    db.refresh(conversation)
    return conversation.to_dict()


@app.post("/api/conversations/{conversation_id}/archive")
async def toggle_archive(
    request: Request,
    conversation_id: str,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, conversation_id)
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès refusé")
    conversation.archived = not bool(conversation.archived)
    db.commit()
    db.refresh(conversation)
    return conversation.to_dict()


@app.get("/api/conversations/{conversation_id}/presence")
async def conversation_presence(
    request: Request,
    conversation_id: str,
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    conversation = db.get(Conversation, conversation_id)
    if not identity or not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès refusé")
    members = await presence_members(conversation_id)
    return {"online": bool(members), "members": members}


@app.post("/api/conversations", status_code=201)
async def create_conversation(
    request: Request,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    other_id = str(payload.get("participantId") or "").strip()
    if not other_id:
        raise HTTPException(status_code=422, detail="Participant requis")
    markers = _identity_markers(identity)
    existing = (
        db.query(Conversation)
        .filter(Conversation.participant_ids.contains([other_id]))
        .first()
    )
    if existing and any(
        str(item).strip().lower() in {m.lower() for m in markers}
        for item in (existing.participant_ids or [])
    ):
        return existing.to_dict()
    other_talent = db.get(Talent, other_id)
    other_employer = db.get(Employer, other_id) if not other_talent else None
    if not other_talent and not other_employer:
        raise HTTPException(status_code=404, detail="Participant introuvable")
    other_name = other_talent.name if other_talent else other_employer.name
    role = identity.role or ("talent" if other_employer else "employer")
    conversation = Conversation(
        id=f"conv-{uuid.uuid4().hex[:10]}",
        name=other_name,
        initials=_initials(other_name),
        avatar=other_talent.avatar if other_talent else other_employer.logo,
        accent="blue",
        online=False,
        subject=payload.get("subject") or "Nouvelle conversation",
        preview="",
        time="",
        unread=False,
        category="companies",
        participant_ids=list(dict.fromkeys([other_id] + [identity.profile_id or identity.email])),
        talent_id=other_talent.id if other_talent else (identity.profile_id if role == "talent" else ""),
        employer_id=other_employer.id if other_employer else (identity.profile_id if role == "employer" else ""),
        talent_name=other_talent.name if other_talent else (identity.email if role == "talent" else ""),
        employer_name=other_employer.name if other_employer else (identity.email if role == "employer" else ""),
        last_message_at=datetime.utcnow(),
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation.to_dict()


@app.post("/api/messages/{message_id}/react")
async def react_to_message(
    request: Request,
    message_id: str,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    message = db.query(Message).filter(Message.id == message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message introuvable")
    conversation = db.get(Conversation, message.conversation_id)
    if not conversation or not _conversation_allows(conversation, identity):
        raise HTTPException(status_code=403, detail="Accès refusé")
    emoji = str(payload.get("emoji") or "").strip()[:8]
    if not emoji:
        raise HTTPException(status_code=422, detail="Emoji requis")
    reactions = dict(message.reactions or {})
    users = set(reactions.get(emoji, []))
    marker = identity.profile_id or identity.email
    if marker in users:
        users.remove(marker)
    else:
        users.add(marker)
    reactions[emoji] = list(users)
    message.reactions = reactions
    db.commit()
    await publish(
        message.conversation_id,
        {
            "type": "message.reaction",
            "messageId": message.id,
            "reactions": reactions,
        },
    )
    return message.to_dict()


@app.post("/api/messages/{message_id}/report")
async def report_message(
    request: Request,
    message_id: str,
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    identity = await _identity_from_request(request)
    if not identity:
        raise HTTPException(status_code=401, detail="Authentification requise")
    message = db.query(Message).filter(Message.id == message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message introuvable")
    reason = str(payload.get("reason") or "Signalement sans précision").strip()[:500]
    report = Report(
        id=f"report-{uuid.uuid4().hex[:12]}",
        message_id=message_id,
        reporter_id=identity.profile_id or identity.email,
        reason=reason,
    )
    db.add(report)
    db.commit()
    logger.warning("Signalement message %s par %s: %s", message_id, report.reporter_id, reason)
    return report.to_dict()


@app.post("/api/conversations/{conversation_id}/receipts")
def mark_conversation_receipts(conversation_id: str, db: Session = Depends(get_db)):
    """Simule l'accusé de lecture du destinataire pour les messages envoyés."""
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    db.query(Message).filter(
        Message.conversation_id == conversation.id,
        Message.sender == "me",
    ).update({"read": True}, synchronize_session=False)
    db.commit()
    db.refresh(conversation)
    return conversation.to_dict()


@app.get("/api/notifications")
def list_notifications(
    unread: bool | None = Query(default=None),
    scope: str | None = Query(default=None),
    employer_id: str | None = Query(default=None),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    query = db.query(Notification)
    if scope == "talent":
        query = query.filter(Notification.employer_id.is_(None))
    elif employer_id:
        query = query.filter(
            or_(
                Notification.employer_id == employer_id,
                Notification.employer_id.is_(None),
            )
        )
    if unread is not None:
        query = query.filter(Notification.unread.is_(unread))
    if page is None:
        return [item.to_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload([item.to_dict() for item in items], total, page, page_size)


@app.post("/api/notifications/read-all")
def mark_all_notifications_read(
    employer_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Notification)
    if employer_id:
        query = query.filter(
            or_(
                Notification.employer_id == employer_id,
                Notification.employer_id.is_(None),
            )
        )
    query.update({Notification.unread: False}, synchronize_session=False)
    db.commit()
    return {"status": "ok"}


@app.post("/api/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, db: Session = Depends(get_db)):
    notification = db.get(Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=404, detail="Notification introuvable")
    notification.unread = False
    db.commit()
    return notification.to_dict()


@app.get("/api/team")
def list_team(
    employer_id: str | None = Query(default=None),
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    query = db.query(TeamMember).order_by(TeamMember.name)
    if employer_id:
        query = query.filter(TeamMember.employer_id == employer_id)
    if page is None:
        return [item.to_dict() for item in query.limit(page_size).all()]
    items, total = _paginate(query, page, page_size)
    return _page_payload([item.to_dict() for item in items], total, page, page_size)


@app.post("/api/team", status_code=201)
def create_team_member(payload: dict = Body(...), db: Session = Depends(get_db)):
    email = (payload.get("email") or "").strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Adresse email invalide")
    name = payload.get("name") or email.split("@")[0].replace(".", " ").replace("_", " ").title()
    member = TeamMember(
        id=f"tm-{uuid.uuid4().hex[:8]}",
        name=name,
        email=email,
        employer_id=payload.get("employerId"),
        role=payload.get("role", "Recruteur"),
        status=payload.get("status", "Invité"),
        avatar=payload.get("avatar", ""),
    )
    db.add(member)
    db.commit()
    db.refresh(member)
    job_queue.enqueue(
        "send_email",
        {
            "to": email,
            "subject": "Invitation à rejoindre une équipe MboaConnect",
            "name": name,
        },
    )
    return member.to_dict()


@app.patch("/api/team/{member_id}")
def update_team_member(member_id: str, payload: dict = Body(...), db: Session = Depends(get_db)):
    member = db.get(TeamMember, member_id)
    if not member:
        raise HTTPException(status_code=404, detail="Membre introuvable")
    for field in ("name", "email", "role", "status", "avatar"):
        if field in payload:
            setattr(member, field, payload[field])
    db.commit()
    db.refresh(member)
    return member.to_dict()


@app.delete("/api/team/{member_id}", status_code=204)
def delete_team_member(member_id: str, db: Session = Depends(get_db)):
    member = db.get(TeamMember, member_id)
    if not member:
        raise HTTPException(status_code=404, detail="Membre introuvable")
    db.delete(member)
    db.commit()
    return None


@app.get("/api/content/{key}")
def get_content(key: str, response: Response, db: Session = Depends(get_db)):
    item = db.get(ContentItem, key)
    if not item:
        raise HTTPException(status_code=404, detail="Contenu introuvable")
    _cache_for(response, 300)
    return item.data


@app.get("/api/auth/check-email")
def check_email(email: str = Query(...), db: Session = Depends(get_db)):
    normalized = (email or "").strip().lower()
    if "@" not in normalized:
        raise HTTPException(status_code=422, detail="Adresse e-mail invalide")
    exists = db.query(User.id).filter(User.email == normalized).first() is not None
    return {"email": normalized, "available": not exists}


@app.get("/api/verify/{certificate_id}")
def verify_certificate(
    certificate_id: str,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    normalized = (certificate_id or "").strip()
    if not normalized:
        raise HTTPException(status_code=422, detail="Identifiant de certificat manquant")
    # QR de certificat : MBOA-<identifiant talent>:<identifiant diplôme>.
    # Ce format lève l'ambiguïté des identifiants de diplômes partagés
    # entre plusieurs profils (ex. "master-genie-logiciel").
    qr_diploma_match = re.fullmatch(
        r"MBOA-([A-Za-z0-9_-]+):([A-Za-z0-9_.:-]+)",
        normalized,
        re.IGNORECASE,
    )
    if qr_diploma_match:
        talent = db.get(Talent, qr_diploma_match.group(1).lower())
        if talent:
            diploma_id = qr_diploma_match.group(2)
            diploma = next(
                (
                    entry
                    for entry in talent.diplomas or []
                    if str(entry.get("id", "")).lower() == diploma_id.lower()
                    or str(entry.get("documentHash", "")).lower() == diploma_id.lower()
                ),
                None,
            )
            if diploma:
                if not diploma.get("verified"):
                    return {
                        "valid": False,
                        "reason": "Ce diplôme est identifié, mais sa validation est encore en attente.",
                    }
                return {
                    "valid": True,
                    "source": "qr-certificat",
                    "talent": talent.to_dict(),
                    "diploma": diploma,
                }

    candidates = {normalized, normalized.lower(), normalized.upper()}
    talent = None
    diploma = None
    # Requête JSONB indexable au lieu de charger toute la table et boucler en
    # Python (supprime un N+1 / scan complet).
    for candidate in candidates:
        talent = (
            db.query(Talent)
            .filter(
                or_(
                    Talent.diplomas.contains([{"id": candidate}]),
                    Talent.diplomas.contains([{"documentHash": candidate}]),
                )
            )
            .first()
        )
        if talent:
            break
    if talent:
        diploma = next(
            (
                entry
                for entry in talent.diplomas or []
                if str(entry.get("id", "")).lower() == normalized.lower()
                or str(entry.get("documentHash", "")).lower() == normalized.lower()
            ),
            None,
        )
        if not diploma or not diploma.get("verified"):
            return {
                "valid": False,
                "reason": "Ce diplôme est identifié, mais sa validation est encore en attente.",
            }
        return {"valid": True, "talent": talent.to_dict(), "diploma": diploma}

    # QR codes de profil : MBOA-<identifiant talent>.
    qr_match = re.fullmatch(r"MBOA-([A-Za-z0-9_-]+)", normalized, re.IGNORECASE)
    if qr_match:
        talent = db.get(Talent, qr_match.group(1).lower())
        if talent:
            diploma = next(
                (entry for entry in talent.diplomas or [] if entry.get("verified")),
                None,
            )
            if not talent.verified or not diploma:
                return {
                    "valid": False,
                    "reason": "Ce profil ne possède pas encore de diplôme validé par MboaConnect.",
                }
            return {
                "valid": True,
                "source": "qr-profil",
                "talent": talent.to_dict(),
                "diploma": diploma,
            }

    return {
        "valid": False,
        "reason": "Aucun certificat ne correspond à cet identifiant.",
    }


@app.get("/api/v1/resumes/{talent_id}/data", response_model=ResumeSchema)
def get_resume_data(
    talent_id: str,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    return build_resume(talent, db)


# --- Administration -------------------------------------------------------
# Ces endpoints alimentent l'espace /admin : validation des diplômes soumis
# par les talents et des comptes entreprise (RCCM). Le contrôle d'accès est
# appliqué par le proxy Next.js, qui réserve /admin au rôle « admin ».


def _diploma_payload(talent: Talent, entry: dict, index: int) -> dict:
    return {
        "talentId": talent.id,
        "talentName": talent.name,
        "talentEmail": talent.email or "",
        "diplomaId": str(entry.get("id") or f"index-{index}"),
        "index": index,
        "title": entry.get("title") or "Diplôme",
        "institution": entry.get("institution") or "",
        "year": entry.get("year") or "",
        "verified": bool(entry.get("verified")),
        "source": entry.get("source") or "",
        "documentName": entry.get("documentName") or "",
        "documentType": entry.get("documentType") or "",
        "documentHash": entry.get("documentHash") or "",
        "documentAvailable": bool(entry.get("documentData")),
        "verifiedAt": entry.get("verifiedAt"),
    }


def _all_diplomas(db: Session) -> list[dict]:
    items: list[dict] = []
    for talent in db.query(Talent).all():
        for index, entry in enumerate(talent.diplomas or []):
            if isinstance(entry, dict):
                items.append(_diploma_payload(talent, entry, index))
    return items


def _find_diploma(talent_id: str, diploma_id: str, db: Session):
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    for index, entry in enumerate(talent.diplomas or []):
        if isinstance(entry, dict) and str(entry.get("id") or f"index-{index}") == diploma_id:
            return talent, entry
    raise HTTPException(status_code=404, detail="Diplôme introuvable")


def _delete_talent_data(db: Session, talent_id: str) -> None:
    """Supprime un profil talent et ses dépendances avant sa suppression."""
    db.query(PipelineCandidate).filter(
        PipelineCandidate.talent_id == talent_id
    ).delete(synchronize_session=False)
    db.query(Application).filter(Application.talent_id == talent_id).delete(
        synchronize_session=False
    )
    db.query(Talent).filter(Talent.id == talent_id).delete(synchronize_session=False)


def _delete_employer_data(db: Session, employer_id: str) -> None:
    """Supprime une entreprise, ses offres et toutes leurs dépendances."""
    job_ids = [
        row.id
        for row in db.query(Job.id).filter(Job.employer_id == employer_id).all()
    ]
    if job_ids:
        db.query(Application).filter(Application.job_id.in_(job_ids)).delete(
            synchronize_session=False
        )
        db.query(Job).filter(Job.id.in_(job_ids)).delete(synchronize_session=False)
    db.query(Application).filter(Application.employer_id == employer_id).delete(
        synchronize_session=False
    )
    db.query(PipelineCandidate).filter(
        PipelineCandidate.employer_id == employer_id
    ).delete(synchronize_session=False)
    db.query(TeamMember).filter(TeamMember.employer_id == employer_id).delete(
        synchronize_session=False
    )
    db.query(Employer).filter(Employer.id == employer_id).delete(
        synchronize_session=False
    )


def _user_profile(db: Session, user: User):
    email = (user.email or "").strip().lower()
    if user.role == "employer":
        return db.query(Employer).filter(Employer.email == email).first()
    if user.role == "talent":
        return db.query(Talent).filter(Talent.email == email).first()
    return None


@app.get("/api/admin/overview")
def admin_overview(response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    diplomas = _all_diplomas(db)
    employers = db.query(Employer).all()
    pending_diplomas = [item for item in diplomas if not item["verified"]]
    pending_employers = [
        item.to_dict() for item in employers if not item.verified and not item.banned
    ]
    return {
        "counts": {
            "users": db.query(User).count(),
            "talents": db.query(Talent).count(),
            "employers": len(employers),
            "pendingEmployers": len(pending_employers),
            "pendingDiplomas": len(pending_diplomas),
            "verifiedDiplomas": sum(1 for item in diplomas if item["verified"]),
            "bannedUsers": db.query(User).filter(User.banned.is_(True)).count(),
            "bannedTalents": db.query(Talent).filter(Talent.banned.is_(True)).count(),
            "bannedEmployers": db.query(Employer).filter(Employer.banned.is_(True)).count(),
            "jobs": db.query(Job).count(),
            "applications": db.query(Application).count(),
        },
        "pendingDiplomas": pending_diplomas[:8],
        "pendingEmployers": pending_employers[:8],
    }


@app.get("/api/admin/diplomas")
def admin_diplomas(
    status: str = Query(default="pending"),
    db: Session = Depends(get_db),
):
    items = _all_diplomas(db)
    if status == "pending":
        items = [item for item in items if not item["verified"]]
    elif status == "verified":
        items = [item for item in items if item["verified"]]
    items.sort(key=lambda item: (item["verified"], item["talentName"].lower()))
    return items


@app.get("/api/admin/diplomas/{talent_id}/{diploma_id}/document")
def admin_diploma_document(
    talent_id: str,
    diploma_id: str,
    response: Response,
    db: Session = Depends(get_db),
):
    """Renvoie le justificatif téléversé par le talent, pour consultation admin."""
    response.headers["Cache-Control"] = "no-store"
    _, entry = _find_diploma(talent_id, diploma_id, db)
    data_url = str(entry.get("documentData") or "")
    if not data_url.startswith("data:"):
        raise HTTPException(
            status_code=404,
            detail="Aucun justificatif téléversé pour ce diplôme (empreinte uniquement)",
        )
    return {
        "name": entry.get("documentName") or "justificatif",
        "type": entry.get("documentType") or "application/octet-stream",
        "hash": entry.get("documentHash") or "",
        "dataUrl": data_url,
    }


@app.post("/api/admin/diplomas/{talent_id}/{diploma_id}")
def admin_verify_diploma(
    talent_id: str,
    diploma_id: str,
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    entries = [
        dict(entry) for entry in (talent.diplomas or []) if isinstance(entry, dict)
    ]
    target = None
    for index, entry in enumerate(entries):
        if str(entry.get("id") or f"index-{index}") == diploma_id:
            target = entry
            break
    if target is None:
        raise HTTPException(status_code=404, detail="Diplôme introuvable")

    verified = bool(payload.get("verified", True))
    target["verified"] = verified
    target["verifiedAt"] = datetime.utcnow().isoformat() if verified else None
    target["verifiedBy"] = "admin" if verified else None

    talent.diplomas = entries
    talent.verified = any(bool(entry.get("verified")) for entry in entries)
    if talent.verified:
        talent.trust_score = max(talent.trust_score or 0, 75)
    db.commit()
    db.refresh(talent)
    return {
        "talentId": talent.id,
        "diplomaId": diploma_id,
        "verified": verified,
    }


@app.get("/api/admin/employers")
def admin_employers(
    status: str = Query(default="pending"),
    db: Session = Depends(get_db),
):
    employers = db.query(Employer).order_by(Employer.name).all()
    items = [item.to_dict() for item in employers]
    if status == "pending":
        items = [item for item in items if not item["verified"] and not item["banned"]]
    elif status == "verified":
        items = [item for item in items if item["verified"] and not item["banned"]]
    elif status == "banned":
        items = [item for item in items if item["banned"]]
    return items


@app.post("/api/admin/employers/{employer_id}")
def admin_verify_employer(
    employer_id: str,
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    employer = db.get(Employer, employer_id)
    if not employer:
        raise HTTPException(status_code=404, detail="Entreprise introuvable")
    employer.verified = bool(payload.get("verified", True))
    if employer.verified:
        employer.trust_score = max(employer.trust_score or 0, 80)
    db.commit()
    db.refresh(employer)
    return employer.to_dict()


@app.get("/api/admin/users")
def admin_users(
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return [user.to_dict() for user in db.query(User).order_by(User.id).all()]


@app.post("/api/admin/users/{user_id}/role")
def admin_set_user_role(
    user_id: int,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Compte introuvable")
    role = (payload.get("role") or "").strip().lower()
    if role not in ("talent", "employer", "admin"):
        raise HTTPException(status_code=422, detail="Rôle invalide")
    user.role = role
    db.commit()
    db.refresh(user)
    return user.to_dict()


@app.post("/api/admin/users/{user_id}/ban")
def admin_ban_user(
    user_id: int,
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Compte introuvable")
    if user.role == "admin":
        raise HTTPException(status_code=422, detail="Un compte administrateur ne peut pas être suspendu")
    banned = bool(payload.get("banned", True))
    reason = (payload.get("reason") or "").strip() or None
    user.banned = banned
    user.ban_reason = reason if banned else None
    profile = _user_profile(db, user)
    if profile is not None:
        profile.banned = banned
        profile.ban_reason = user.ban_reason
    db.commit()
    db.refresh(user)
    return user.to_dict()


@app.delete("/api/admin/users/{user_id}", status_code=204)
def admin_delete_user(user_id: int, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Compte introuvable")
    if user.role == "admin":
        raise HTTPException(status_code=422, detail="Un compte administrateur ne peut pas être supprimé")
    profile = _user_profile(db, user)
    if isinstance(profile, Employer):
        _delete_employer_data(db, profile.id)
    elif isinstance(profile, Talent):
        _delete_talent_data(db, profile.id)
    db.query(User).filter(User.id == user_id).delete(synchronize_session=False)
    db.commit()
    return None


@app.get("/api/admin/talents")
def admin_talents(
    status: str = Query(default="all"),
    db: Session = Depends(get_db),
):
    query = db.query(Talent)
    if status == "banned":
        query = query.filter(Talent.banned.is_(True))
    elif status == "active":
        query = query.filter(Talent.banned.isnot(True))
    return [item.to_dict() for item in query.order_by(Talent.name).all()]


@app.post("/api/admin/talents/{talent_id}/ban")
def admin_ban_talent(
    talent_id: str,
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    talent = db.get(Talent, talent_id)
    if not talent:
        raise HTTPException(status_code=404, detail="Talent introuvable")
    banned = bool(payload.get("banned", True))
    reason = (payload.get("reason") or "").strip() or None
    talent.banned = banned
    talent.ban_reason = reason if banned else None
    user = (
        db.query(User).filter(User.email == (talent.email or "").lower()).first()
        if talent.email
        else None
    )
    if user and user.role != "admin":
        user.banned = banned
        user.ban_reason = talent.ban_reason
    db.commit()
    db.refresh(talent)
    return talent.to_dict()


@app.post("/api/admin/employers/{employer_id}/ban")
def admin_ban_employer(
    employer_id: str,
    payload: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    employer = db.get(Employer, employer_id)
    if not employer:
        raise HTTPException(status_code=404, detail="Entreprise introuvable")
    banned = bool(payload.get("banned", True))
    reason = (payload.get("reason") or "").strip() or None
    employer.banned = banned
    employer.ban_reason = reason if banned else None
    user = (
        db.query(User).filter(User.email == (employer.email or "").lower()).first()
        if employer.email
        else None
    )
    if user and user.role != "admin":
        user.banned = banned
        user.ban_reason = employer.ban_reason
    db.commit()
    db.refresh(employer)
    return employer.to_dict()


@app.delete("/api/admin/employers/{employer_id}", status_code=204)
def admin_delete_employer(employer_id: str, db: Session = Depends(get_db)):
    employer = db.get(Employer, employer_id)
    if not employer:
        raise HTTPException(status_code=404, detail="Entreprise introuvable")
    user = (
        db.query(User).filter(User.email == (employer.email or "").lower()).first()
        if employer.email
        else None
    )
    _delete_employer_data(db, employer_id)
    if user and user.role == "employer":
        db.query(User).filter(User.id == user.id).delete(synchronize_session=False)
    db.commit()
    return None


@app.get("/api/admin/reports")
def admin_reports(
    status: str = Query(default="pending"),
    db: Session = Depends(get_db),
):
    query = db.query(Report)
    if status != "all":
        query = query.filter(Report.status == status)
    items = []
    for report in query.order_by(Report.created_at.desc()).all():
        payload = report.to_dict()
        message = db.query(Message).filter(Message.id == report.message_id).first()
        payload["message"] = message.to_dict() if message else None
        items.append(payload)
    return items


@app.patch("/api/admin/reports/{report_id}")
def admin_update_report(
    report_id: str,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    report = db.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Signalement introuvable")
    status = str(payload.get("status") or "resolved").strip().lower()
    if status not in ("pending", "resolved", "rejected"):
        raise HTTPException(status_code=422, detail="Statut invalide")
    report.status = status
    db.commit()
    db.refresh(report)
    return report.to_dict()


@app.post("/api/admin/admins", status_code=201)
def admin_create_admin(payload: dict = Body(...), db: Session = Depends(get_db)):
    """Crée un nouveau compte administrateur (réservé à l'espace /admin)."""
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    name = (payload.get("name") or "").strip()
    if (
        not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email)
        or not name
        or len(password) < 8
        or not re.search(r"[A-Z]", password)
        or not re.search(r"[0-9]", password)
        or not re.search(r"[^A-Za-z0-9]", password)
    ):
        raise HTTPException(
            status_code=422,
            detail="Informations invalides : nom, e-mail et mot de passe fort (8 caractères, majuscule, chiffre, caractère spécial) requis",
        )
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet email")
    user = User(
        email=email,
        password_hash=hash_password(password),
        name=name,
        role="admin",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user.to_dict()


@app.get("/api/admin/me")
def admin_get_me(db: Session = Depends(get_db)):
    user = db.query(User).filter(User.role == "admin").order_by(User.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Administrateur introuvable")
    return user.to_dict()


@app.patch("/api/admin/me")
def admin_update_me(payload: dict = Body(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.role == "admin").order_by(User.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Administrateur introuvable")
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    if name:
        user.name = name
    if email:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email):
            raise HTTPException(status_code=422, detail="Adresse e-mail invalide")
        existing = db.query(User).filter(User.email == email, User.id != user.id).first()
        if existing:
            raise HTTPException(status_code=409, detail="Cette adresse e-mail est déjà utilisée")
        user.email = email
    if password:
        if (
            len(password) < 8
            or not re.search(r"[A-Z]", password)
            or not re.search(r"[0-9]", password)
            or not re.search(r"[^A-Za-z0-9]", password)
        ):
            raise HTTPException(
                status_code=422,
                detail="Mot de passe : 8 caractères minimum, une majuscule, un chiffre et un caractère spécial",
            )
        user.password_hash = hash_password(password)
    db.commit()
    db.refresh(user)
    return user.to_dict()


@app.post("/api/auth/clerk")
def clerk_session(payload: dict = Body(...), db: Session = Depends(get_db)):
    """Récupère ou crée le compte MboaConnect lié à une identité Clerk.

    Clerk gère l'authentification ; cette endpoint ne fait que faire
    correspondre l'e-mail vérifié à un utilisateur applicatif afin que les
    cookies de session existants (et donc tous les dashboards) fonctionnent.
    """
    email = (payload.get("email") or "").strip().lower()
    name = (payload.get("name") or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email) or not name:
        raise HTTPException(status_code=422, detail="Identité Clerk invalide")
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            password_hash=hash_password(uuid.uuid4().hex + uuid.uuid4().hex),
            name=name,
            role="talent",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    if user.banned:
        raise HTTPException(
            status_code=403,
            detail="Ce compte a été suspendu par l’administration.",
        )
    return _auth_payload(db, user)


@app.post("/api/auth/register", status_code=201)
def register(payload: dict = Body(...), db: Session = Depends(get_db)):
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    name = (payload.get("name") or "").strip()
    if (
        not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email)
        or len(password) < 8
        or not re.search(r"[A-Z]", password)
        or not re.search(r"[0-9]", password)
        or not re.search(r"[^A-Za-z0-9]", password)
        or not name
    ):
        raise HTTPException(status_code=422, detail="Données d'inscription invalides")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Un compte existe déjà avec cet email")
    role = payload.get("role", "talent")
    if role not in ("talent", "employer"):
        raise HTTPException(status_code=422, detail="Type de compte invalide")
    rccm = (payload.get("rccm") or "").strip()
    if role == "employer" and len(rccm) < 4:
        raise HTTPException(
            status_code=422,
            detail="Numéro RCCM requis pour créer un compte entreprise",
        )
    user = User(
        email=email,
        password_hash=hash_password(password),
        name=name,
        role=role,
        company=payload.get("company"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _auth_payload(
        db,
        user,
        {**payload, "rccm": rccm} if role == "employer" else None,
    )


@app.post("/api/auth/login")
def login(payload: dict = Body(...), db: Session = Depends(get_db)):
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    if user.banned:
        raise HTTPException(
            status_code=403,
            detail="Ce compte a été suspendu par l’administration. Contactez le support.",
        )
    if user.role == "employer":
        employer = _user_profile(db, user)
        if employer is not None and not employer.verified:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Votre compte entreprise est en attente de validation. "
                    "Un administrateur doit vérifier votre numéro RCCM avant votre première connexion."
                ),
            )
    return _auth_payload(db, user)


@app.patch("/api/auth/profile")
def update_auth_profile(payload: dict = Body(...), db: Session = Depends(get_db)):
    email = (payload.get("email") or "").strip().lower()
    if not email:
        raise HTTPException(status_code=422, detail="Adresse e-mail manquante")
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Compte introuvable")

    new_email = (payload.get("newEmail") or "").strip().lower()
    if new_email and new_email != user.email:
        if "@" not in new_email:
            raise HTTPException(status_code=422, detail="Nouvelle adresse e-mail invalide")
        if db.query(User).filter(User.email == new_email).first():
            raise HTTPException(status_code=409, detail="Un compte utilise déjà cet email")
        user.email = new_email

    name = payload.get("name")
    if isinstance(name, str) and name.strip():
        user.name = name.strip()
    if "company" in payload:
        company = payload.get("company")
        user.company = company.strip() if isinstance(company, str) and company.strip() else None

    new_password = payload.get("newPassword")
    if new_password:
        if len(new_password) < 8:
            raise HTTPException(
                status_code=422, detail="Le nouveau mot de passe doit contenir au moins 8 caractères"
            )
        if not verify_password(payload.get("currentPassword") or "", user.password_hash):
            raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect")
        user.password_hash = hash_password(new_password)

    db.commit()
    db.refresh(user)
    return _auth_payload(db, user)


@app.post("/api/contact", status_code=201)
def contact(payload: dict = Body(...), db: Session = Depends(get_db)):
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip()
    message = (payload.get("message") or "").strip()
    if not name or "@" not in email or not message:
        raise HTTPException(status_code=422, detail="Champs de contact invalides")
    entry = ContactMessage(
        name=name,
        email=email,
        subject=payload.get("subject", ""),
        message=message,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    job_queue.enqueue(
        "send_email",
        {
            "to": email,
            "subject": "Nous avons bien reçu votre message",
            "name": name,
            "contact_id": entry.id,
        },
    )
    return {"id": entry.id, "status": "received"}

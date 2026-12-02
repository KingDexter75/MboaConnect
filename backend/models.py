from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from database import Base


class Employer(Base):
    __tablename__ = "employers"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False, index=True)
    email = Column(String, nullable=True, index=True)
    phone = Column(String, nullable=True)
    rccm = Column(String, nullable=True)
    initials = Column(String, nullable=False)
    logo = Column(String, nullable=True)
    sector = Column(String, nullable=False)
    size = Column(String, nullable=False)
    location = Column(String, nullable=False)
    description = Column(Text, nullable=False, default="")
    verified = Column(Boolean, default=False)
    banned = Column(Boolean, default=False)
    ban_reason = Column(Text, nullable=True)
    trust_score = Column(Integer, default=0)
    top_employer = Column(Boolean, default=False)
    accent = Column(String, default="slate")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email or "",
            "phone": self.phone or "",
            "rccm": self.rccm or "",
            "initials": self.initials,
            "logo": self.logo,
            "sector": self.sector,
            "size": self.size,
            "location": self.location,
            "description": self.description,
            "verified": self.verified,
            "banned": bool(self.banned),
            "banReason": self.ban_reason or "",
            "trustScore": self.trust_score,
            "topEmployer": self.top_employer,
            "accent": self.accent,
        }


class Talent(Base):
    __tablename__ = "talents"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False, index=True)
    email = Column(String, nullable=True, index=True)
    phone = Column(String, nullable=True)
    title = Column(String, nullable=False)
    location = Column(String, nullable=False, index=True)
    remote = Column(Boolean, default=False)
    public_profile = Column(Boolean, default=True)
    contactable = Column(Boolean, default=True)
    avatar = Column(String, default="")
    bio = Column(Text, default="")
    trust_score = Column(Integer, default=0)
    rating = Column(Float, default=0)
    reviews = Column(Integer, default=0)
    profile_views = Column(Integer, default=0)
    experience_years = Column(Integer, default=0)
    availability = Column(String, default="", index=True)
    languages = Column(JSONB, default=list)
    verified = Column(Boolean, default=False)
    banned = Column(Boolean, default=False)
    ban_reason = Column(Text, nullable=True)
    match = Column(Integer, default=0, index=True)
    skills = Column(JSONB, default=list)
    diplomas = Column(JSONB, default=list)
    experiences = Column(JSONB, default=list)
    portfolio = Column(JSONB, default=dict)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone or "",
            "title": self.title,
            "location": self.location,
            "remote": self.remote,
            "publicProfile": self.public_profile if self.public_profile is not None else True,
            "contactable": self.contactable if self.contactable is not None else True,
            "avatar": self.avatar or "",
            "bio": self.bio,
            "trustScore": self.trust_score,
            "rating": self.rating,
            "reviews": self.reviews,
            "profileViews": self.profile_views or 0,
            "experienceYears": self.experience_years,
            "availability": self.availability,
            "languages": self.languages or [],
            "verified": self.verified,
            "banned": bool(self.banned),
            "banReason": self.ban_reason or "",
            "match": self.match,
            "skills": self.skills or [],
            "diplomas": self.diplomas or [],
            "experiences": self.experiences or [],
        }

    def to_summary_dict(self):
        # Les listes n'ont pas besoin de la biographie, des langues ni des
        # expériences détaillées : on évite de charger/transférer ces colonnes.
        return {
            "id": self.id,
            "name": self.name,
            "title": self.title,
            "location": self.location,
            "remote": self.remote,
            "avatar": self.avatar or "",
            "trustScore": self.trust_score,
            "rating": self.rating,
            "reviews": self.reviews,
            "profileViews": self.profile_views or 0,
            "experienceYears": self.experience_years,
            "availability": self.availability,
            "verified": self.verified,
            "banned": bool(self.banned),
            "match": self.match,
            "skills": self.skills or [],
            "diplomas": self.diplomas or [],
        }


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_status_contract", "status", "contract"),
    )

    id = Column(String, primary_key=True)
    slug = Column(String, unique=True, nullable=False)
    title = Column(String, nullable=False)
    employer_id = Column(String, ForeignKey("employers.id"), nullable=False, index=True)
    location = Column(String, nullable=False)
    remote = Column(Boolean, default=False, index=True)
    contract = Column(String, default="CDI", index=True)
    urgent = Column(Boolean, default=False)
    salary = Column(String, default="")
    price_min = Column(String, nullable=True)
    price_max = Column(String, nullable=True)
    submitted_at = Column(DateTime, default=datetime.utcnow, index=True)
    published_days_ago = Column(Integer, default=0, index=True)
    applications = Column(Integer, default=0)
    match = Column(Integer, default=0)
    description = Column(Text, default="")
    responsibilities = Column(JSONB, default=list)
    profile = Column(JSONB, default=list)
    benefits = Column(JSONB, default=list)
    skills = Column(JSONB, default=list)
    verified = Column(Boolean, default=False)
    category = Column(String, default="", index=True)
    status = Column(String, default="Active", index=True)
    views = Column(Integer, default=0)

    employer = relationship("Employer", lazy="joined")

    def to_dict(self, include_private: bool = False):
        payload = {
            "id": self.id,
            "slug": self.slug,
            "title": self.title,
            "employer": self.employer.to_dict() if self.employer else None,
            "location": self.location,
            "remote": self.remote,
            "contract": self.contract,
            "urgent": self.urgent,
            "salary": self.salary,
            "priceMin": self.price_min or "",
            "priceMax": self.price_max or "",
            "submittedAt": self.submitted_at.isoformat() if self.submitted_at else None,
            "publishedDaysAgo": self.published_days_ago,
            "match": self.match,
            "description": self.description,
            "responsibilities": self.responsibilities or [],
            "profile": self.profile or [],
            "benefits": self.benefits or [],
            "skills": self.skills or [],
            "verified": self.verified,
            "category": self.category,
            "status": self.status,
            "views": self.views,
        }
        payload["applications"] = (self.applications or 0) if include_private else 0
        return payload

    def to_summary_dict(self, include_private: bool = False):
        # Les cartes d'offres n'utilisent pas le contenu long (description,
        # responsabilités, profil, avantages). On l'omet pour alléger la réponse.
        payload = {
            "id": self.id,
            "slug": self.slug,
            "title": self.title,
            "employer": self.employer.to_dict() if self.employer else None,
            "location": self.location,
            "remote": self.remote,
            "contract": self.contract,
            "urgent": self.urgent,
            "salary": self.salary,
            "priceMin": self.price_min or "",
            "priceMax": self.price_max or "",
            "submittedAt": self.submitted_at.isoformat() if self.submitted_at else None,
            "publishedDaysAgo": self.published_days_ago,
            "match": self.match,
            "skills": self.skills or [],
            "verified": self.verified,
            "category": self.category,
            "status": self.status,
            "views": self.views,
        }
        payload["applications"] = (self.applications or 0) if include_private else 0
        return payload


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (Index("ix_applications_job_talent", "job_id", "talent_id"),)

    id = Column(String, primary_key=True)
    job_id = Column(String, nullable=True, index=True)
    employer_id = Column(String, ForeignKey("employers.id"), nullable=True, index=True)
    job_title = Column(String, nullable=False)
    company = Column(String, nullable=False)
    company_initials = Column(String, default="")
    status = Column(String, default="new")
    applied_at = Column(String, default="")
    match = Column(Integer, default=0)
    accent = Column(String, default="blue")
    talent_id = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "jobId": self.job_id,
            "employerId": self.employer_id,
            "jobTitle": self.job_title,
            "company": self.company,
            "companyInitials": self.company_initials,
            "status": self.status,
            "appliedAt": self.applied_at,
            "match": self.match,
            "accent": self.accent,
            "talentId": self.talent_id,
            "createdAt": self.created_at.isoformat() if self.created_at else None,
        }


class PipelineCandidate(Base):
    __tablename__ = "pipeline_candidates"
    __table_args__ = (
        Index("ix_pipeline_employer_status", "employer_id", "status"),
    )

    id = Column(String, primary_key=True)
    talent_id = Column(String, ForeignKey("talents.id"), nullable=False, index=True)
    employer_id = Column(String, ForeignKey("employers.id"), nullable=True, index=True)
    job_title = Column(String, nullable=False)
    status = Column(String, default="new", index=True)
    applied_at = Column(String, default="")
    match = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    talent = relationship("Talent", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "talentId": self.talent_id,
            "employerId": self.employer_id,
            "jobTitle": self.job_title,
            "status": self.status,
            "appliedAt": self.applied_at,
            "match": self.match,
        }


class TalentShortlist(Base):
    __tablename__ = "talent_shortlists"
    __table_args__ = (
        UniqueConstraint("employer_id", "talent_id", name="uq_shortlist_employer_talent"),
        Index("ix_shortlist_employer_created", "employer_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    employer_id = Column(String, ForeignKey("employers.id"), nullable=False, index=True)
    talent_id = Column(String, ForeignKey("talents.id"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class TalentContactRequest(Base):
    __tablename__ = "talent_contact_requests"
    __table_args__ = (
        Index("ix_contact_request_employer_talent", "employer_id", "talent_id"),
    )

    id = Column(String, primary_key=True)
    employer_id = Column(String, ForeignKey("employers.id"), nullable=False, index=True)
    talent_id = Column(String, ForeignKey("talents.id"), nullable=False, index=True)
    conversation_id = Column(String, ForeignKey("conversations.id"), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String, default="pending", index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    initials = Column(String, default="")
    avatar = Column(String, nullable=True)
    accent = Column(String, default="blue")
    online = Column(Boolean, default=False)
    subject = Column(String, default="")
    preview = Column(String, default="")
    time = Column(String, default="")
    unread = Column(Boolean, default=False, index=True)
    category = Column(String, default="system", index=True)
    participants = Column(JSONB, default=list)
    talent_id = Column(String, nullable=True, index=True)
    employer_id = Column(String, nullable=True, index=True)
    talent_name = Column(String, nullable=True)
    employer_name = Column(String, nullable=True)
    participant_ids = Column(JSONB, default=list)
    favorite = Column(Boolean, default=False)
    archived = Column(Boolean, default=False)
    last_message_at = Column(DateTime, default=datetime.utcnow, index=True)

    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.pk",
        lazy="selectin",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "initials": self.initials,
            "avatar": self.avatar,
            "accent": self.accent,
            "online": self.online,
            "subject": self.subject,
            "preview": self.preview,
            "time": self.time,
            "unread": self.unread,
            "category": self.category,
            "participants": self.participants or [],
            "talentId": self.talent_id or "",
            "employerId": self.employer_id or "",
            "talentName": self.talent_name or "",
            "employerName": self.employer_name or "",
            "participantIds": self.participant_ids or [],
            "favorite": bool(self.favorite),
            "archived": bool(self.archived),
            "lastMessageAt": (
                self.last_message_at.isoformat() if self.last_message_at else None
            ),
            "messages": [message.to_dict() for message in self.messages],
        }


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_pk", "conversation_id", "pk"),)

    pk = Column(Integer, primary_key=True, autoincrement=True)
    id = Column(String, nullable=False)
    conversation_id = Column(
        String, ForeignKey("conversations.id"), nullable=False, index=True
    )
    sender = Column(String, default="them")
    sender_role = Column(String, nullable=True)
    content = Column(Text, default="")
    time = Column(String, default="")
    read = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime, nullable=True)
    status = Column(String, default="SENT", index=True)
    card_metadata = Column(JSONB, default=dict)
    reactions = Column(JSONB, default=dict)
    attachment = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("Conversation", back_populates="messages")

    def to_dict(self):
        payload = {
            "id": self.id,
            "sender": self.sender,
            "senderRole": self.sender_role or "",
            "content": self.content,
            "time": self.time,
            "read": bool(self.read),
            "readAt": self.read_at.isoformat() if self.read_at else None,
            "status": self.status or "SENT",
            "metadata": self.card_metadata or {},
            "reactions": self.reactions or {},
            "createdAt": self.created_at.isoformat() if self.created_at else None,
        }
        if self.attachment:
            payload["attachment"] = self.attachment
        return payload


class MessageAttachment(Base):
    __tablename__ = "message_attachments"
    __table_args__ = (
        Index("ix_message_attachments_conversation", "conversation_id"),
        Index("ix_message_attachments_message", "message_id"),
    )

    id = Column(String, primary_key=True)
    message_id = Column(String, nullable=True, index=True)
    conversation_id = Column(String, nullable=True, index=True)
    sender = Column(String, default="me")
    file_name = Column(String, nullable=False)
    stored_name = Column(String, nullable=False)
    file_type = Column(String, default="document")
    mime_type = Column(String, default="application/octet-stream")
    file_size = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "messageId": self.message_id or "",
            "conversationId": self.conversation_id or "",
            "fileName": self.file_name,
            "fileType": self.file_type,
            "mimeType": self.mime_type,
            "fileSize": self.file_size,
            "url": f"/backend-api/v1/chat/attachments/{self.id}/download?mode=inline",
            "downloadUrl": f"/backend-api/v1/chat/attachments/{self.id}/download",
        }


class Draft(Base):
    __tablename__ = "drafts"
    __table_args__ = (Index("ix_drafts_owner", "owner_id"),)

    id = Column(String, primary_key=True)
    owner_id = Column(String, nullable=False, index=True)
    conversation_id = Column(String, nullable=True, index=True)
    content = Column(Text, default="")
    attachment_ids = Column(JSONB, default=list)
    updated_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "ownerId": self.owner_id,
            "conversationId": self.conversation_id or "",
            "content": self.content or "",
            "attachmentIds": self.attachment_ids or [],
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
        }


class Report(Base):
    __tablename__ = "reports"

    id = Column(String, primary_key=True)
    message_id = Column(String, nullable=False, index=True)
    reporter_id = Column(String, default="")
    reason = Column(Text, default="")
    status = Column(String, default="pending", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "messageId": self.message_id,
            "reporterId": self.reporter_id or "",
            "reason": self.reason or "",
            "status": self.status or "pending",
            "createdAt": self.created_at.isoformat() if self.created_at else None,
        }


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    time = Column(String, default="")
    type = Column(String, default="message")
    unread = Column(Boolean, default=False, index=True)
    employer_id = Column(String, nullable=True, index=True)
    link = Column(String, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "time": self.time,
            "type": self.type,
            "unread": self.unread,
            "employerId": self.employer_id or "",
            "link": self.link or "",
        }


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (
        Index("ix_team_employer", "employer_id"),
    )

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, index=True)
    employer_id = Column(String, ForeignKey("employers.id"), nullable=True, index=True)
    role = Column(String, default="Recruteur")
    status = Column(String, default="Invité")
    avatar = Column(String, default="")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "employerId": self.employer_id,
            "role": self.role,
            "status": self.status,
            "avatar": self.avatar,
        }


class ContentItem(Base):
    __tablename__ = "content_items"

    key = Column(String, primary_key=True)
    data = Column(JSONB, nullable=False)

    def to_dict(self):
        return self.data


class ContactMessage(Base):
    __tablename__ = "contact_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    subject = Column(String, default="")
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    name = Column(String, nullable=False)
    role = Column(String, default="talent")
    company = Column(String, nullable=True)
    banned = Column(Boolean, default=False)
    ban_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "role": self.role,
            "company": self.company,
            "banned": bool(self.banned),
            "banReason": self.ban_reason or "",
            "createdAt": self.created_at.isoformat() if self.created_at else None,
        }

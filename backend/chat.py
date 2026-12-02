"""Temps réel, présence, sécurité et limitation pour la messagerie MboaConnect.

Redis est utilisé pour :
- la présence (SET par conversation avec TTL) ;
- le Pub/Sub des événements (messages, lecture, frappe, présence) ;
- le rate-limiting de l'envoi de messages.
"""

import asyncio
import html
import json
import os
import re
import time
from typing import Any, AsyncIterator, Dict, Optional

from urllib.parse import unquote

import jwt
import redis.asyncio as aioredis
from fastapi import WebSocket
from jwt import PyJWKClient
from pydantic import BaseModel, Field, field_validator

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
CLERK_SECRET_KEY = os.getenv("CLERK_SECRET_KEY", "")
CLERK_PUBLISHABLE_KEY = os.getenv("NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY", "")
MAX_MESSAGE_LENGTH = 2000
RATE_LIMIT = 20
RATE_WINDOW = 60

_redis: Optional[aioredis.Redis] = None
_jwks_client: Optional[PyJWKClient] = None


class MessageCreate(BaseModel):
    content: str = Field(default="", max_length=MAX_MESSAGE_LENGTH)
    attachmentIds: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    role: str = ""
    profileId: str = ""
    senderName: str = ""
    participants: list[str] = Field(default_factory=list)

    @field_validator("content")
    @classmethod
    def sanitize(cls, value: str) -> str:
        clean = re.sub(r"<[^>]+>", "", value or "").strip()
        return html.escape(clean)[:MAX_MESSAGE_LENGTH]

    @field_validator("attachmentIds")
    @classmethod
    def limit_attachments(cls, value: list[str]) -> list[str]:
        return value[:10]


class Identity(BaseModel):
    user_id: str
    email: str = ""
    profile_id: str = ""
    role: str = ""
    source: str = "cookie"


def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    return _redis


def _clerk_jwks_url() -> str:
    override = os.getenv("CLERK_JWKS_URL", "")
    if override:
        return override
    if CLERK_PUBLISHABLE_KEY.startswith("pk_test_") or CLERK_PUBLISHABLE_KEY.startswith("pk_live_"):
        try:
            import base64

            raw = CLERK_PUBLISHABLE_KEY.split("_", 2)[2]
            raw += "=" * (-len(raw) % 4)
            domain = base64.b64decode(raw).decode().rstrip("$").split("$")[-1]
            return f"https://{domain}/.well-known/jwks.json"
        except Exception:
            pass
    return "https://clerk.mboaconnect.cm/.well-known/jwks.json"


async def verify_clerk_token(token: str) -> Optional[Identity]:
    """Vérifie un JWT Clerk (signature + expiration) via JWKS."""
    global _jwks_client
    if not token:
        return None
    try:
        if _jwks_client is None:
            _jwks_client = PyJWKClient(_clerk_jwks_url())
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            options={"verify_aud": False},
        )
        return Identity(
            user_id=str(claims.get("sub") or ""),
            email=str(claims.get("email") or claims.get("primary_email") or "").lower(),
            profile_id=str(claims.get("profile_id") or ""),
            role=str(claims.get("role") or ""),
            source="clerk",
        )
    except Exception:
        return None


async def resolve_identity(
    token: str = "",
    cookie_email: str = "",
    cookie_profile_id: str = "",
    cookie_role: str = "",
) -> Optional[Identity]:
    if token:
        identity = await verify_clerk_token(token)
        if identity:
            return identity
        return None  # un token fourni mais invalide doit être rejeté
    if cookie_email or cookie_profile_id:
        return Identity(
            user_id=cookie_profile_id or cookie_email,
            email=(cookie_email or "").lower(),
            profile_id=cookie_profile_id or "",
            role=cookie_role or "",
            source="cookie",
        )
    return None


async def rate_limit_ok(identity: Identity) -> bool:
    key = f"chat:rate:{identity.user_id}:{int(time.time()) // RATE_WINDOW}"
    redis = get_redis()
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, RATE_WINDOW)
    return count <= RATE_LIMIT


async def set_presence(conversation_id: str, identity: Identity, online: bool) -> None:
    redis = get_redis()
    key = f"chat:presence:{conversation_id}"
    member = identity.profile_id or identity.email or identity.user_id
    if online:
        await redis.sadd(key, member)
        await redis.expire(key, 300)
    else:
        await redis.srem(key, member)
    await publish(
        conversation_id,
        {
            "type": "presence",
            "userId": identity.user_id,
            "online": online,
            "member": member,
        },
    )


async def presence_members(conversation_id: str) -> list[str]:
    redis = get_redis()
    return list(await redis.smembers(f"chat:presence:{conversation_id}"))


async def publish(conversation_id: str, event: dict) -> None:
    await get_redis().publish(
        f"chat:conversation:{conversation_id}", json.dumps(event, default=str)
    )


async def subscribe(conversation_id: str) -> AsyncIterator[dict]:
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(f"chat:conversation:{conversation_id}")
    try:
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if not message:
                await asyncio.sleep(0.01)
                continue
            try:
                yield json.loads(message["data"])
            except Exception:
                continue
    finally:
        await pubsub.unsubscribe(f"chat:conversation:{conversation_id}")
        await pubsub.close()


class ChatConnectionManager:
    """Garde les websockets locales ; Redis Pub/Sub assure la diffusion inter-workers."""

    def __init__(self) -> None:
        self.connections: Dict[str, Dict[str, WebSocket]] = {}

    async def connect(self, conversation_id: str, client_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.connections.setdefault(conversation_id, {})[client_id] = ws

    def disconnect(self, conversation_id: str, client_id: str) -> None:
        clients = self.connections.get(conversation_id)
        if clients:
            clients.pop(client_id, None)
            if not clients:
                self.connections.pop(conversation_id, None)

    async def send_local(self, conversation_id: str, client_id: str, event: dict) -> None:
        ws = self.connections.get(conversation_id, {}).get(client_id)
        if ws:
            try:
                await ws.send_json(event)
            except Exception:
                self.disconnect(conversation_id, client_id)


chat_manager = ChatConnectionManager()


def attachment_kind(mime_type: str, file_name: str) -> str:
    return "image" if mime_type.startswith("image/") else "document"


def safe_stored_name(file_name: str) -> str:
    import uuid

    extension = os.path.splitext(file_name)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        extension = ""
    return f"{uuid.uuid4().hex}{extension}"


MAX_ATTACHMENT_SIZE = 15 * 1024 * 1024
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf", ".docx", ".xlsx"}
UPLOAD_DIR = os.getenv("CHAT_UPLOAD_DIR", "/usr/src/app/uploads/chat")

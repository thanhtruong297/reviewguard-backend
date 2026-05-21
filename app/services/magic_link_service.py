import uuid
import logging
from datetime import datetime, timezone, timedelta
from app.database import get_db

logger = logging.getLogger(__name__)

TTL_HOURS = 48


async def create_magic_link(
    review_id: str,
    location_id: str,
    user_id: str,
    suggestions: list[str],
) -> str:
    link_uuid = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    doc = {
        "uuid": link_uuid,
        "review_id": review_id,
        "location_id": location_id,
        "user_id": user_id,
        "created_at": now,
        "expires_at": now + timedelta(hours=TTL_HOURS),
        "used": False,
        "suggestions": suggestions,
    }
    db = get_db()
    await db.collection("magic_links").document(link_uuid).set(doc)
    logger.info("Created magic link %s for review %s", link_uuid, review_id)
    return link_uuid


async def validate_magic_link(link_uuid: str) -> dict | None:
    db = get_db()
    doc_ref = db.collection("magic_links").document(link_uuid)
    doc = await doc_ref.get()
    if not doc.exists:
        return None

    data = doc.to_dict()
    now = datetime.now(timezone.utc)

    # Firestore returns datetime with tzinfo; normalise just in case
    expires_at = data["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if data.get("used"):
        logger.warning("Magic link %s already used", link_uuid)
        return None
    if now > expires_at:
        logger.warning("Magic link %s expired", link_uuid)
        return None

    return data


async def mark_used(link_uuid: str) -> None:
    db = get_db()
    await db.collection("magic_links").document(link_uuid).update({"used": True})

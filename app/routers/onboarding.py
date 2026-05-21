import logging
from fastapi import APIRouter, HTTPException, Header

from app.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


def _extract_user_id(authorization: str | None) -> str:
    """Extract user_id from 'Bearer <user_id>' Authorization header."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    user_id = authorization.removeprefix("Bearer ").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Empty user_id in token")
    return user_id


@router.post("/verify-telegram")
async def verify_telegram(authorization: str = Header(None)):
    """
    Check whether the authenticated user has already linked their Telegram account.

    Returns:
        {"connected": true,  "chat_id": "<id>"}  -- if telegram_chat_id is set in Firestore
        {"connected": false}                       -- if not yet linked
    """
    user_id = _extract_user_id(authorization)

    db = get_db()
    doc = await db.collection("users").document(user_id).get()

    if not doc.exists:
        raise HTTPException(status_code=404, detail="User not found")

    data = doc.to_dict()
    chat_id = data.get("telegram_chat_id")

    if chat_id:
        return {"connected": True, "chat_id": str(chat_id)}
    return {"connected": False}

import httpx
import logging
from datetime import datetime, timezone
from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from app.config import get_settings
from app.database import get_db

logger = logging.getLogger(__name__)

GBP_BASE = "https://mybusiness.googleapis.com/v4"
REVIEWS_SCOPE = "https://www.googleapis.com/auth/business.manage"


def _fernet() -> Fernet:
    return Fernet(get_settings().fernet_key.encode())


async def _load_credentials(user_id: str) -> Credentials:
    db = get_db()
    doc = await db.collection("users").document(user_id).get()
    if not doc.exists:
        raise ValueError(f"User {user_id} not found")
    data = doc.to_dict()

    refresh_token = _fernet().decrypt(data["encrypted_refresh_token"].encode()).decode()

    creds = Credentials(
        token=data.get("access_token"),
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=get_settings().google_client_id,
        client_secret=get_settings().google_client_secret,
        scopes=[REVIEWS_SCOPE],
    )

    # Restore expiry so the library knows whether a refresh is needed
    if data.get("token_expiry"):
        creds.expiry = datetime.fromisoformat(data["token_expiry"])

    return creds


async def _refresh_if_needed(creds: Credentials, user_id: str) -> Credentials:
    if creds.expired or not creds.token:
        # google-auth uses a sync Request; run it in a threadpool implicitly
        creds.refresh(Request())
        db = get_db()
        await db.collection("users").document(user_id).update({
            "access_token": creds.token,
            "token_expiry": creds.expiry.isoformat() if creds.expiry else None,
        })
        logger.info("Refreshed OAuth token for user %s", user_id)
    return creds


async def get_reviews(user_id: str, location_name: str) -> list[dict]:
    """Fetch reviews for a GBP location. Returns raw review dicts."""
    creds = await _load_credentials(user_id)
    creds = await _refresh_if_needed(creds, user_id)

    url = f"{GBP_BASE}/{location_name}/reviews"
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            url,
            headers={"Authorization": f"Bearer {creds.token}"},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json().get("reviews", [])


async def post_reply(user_id: str, location_name: str, review_id: str, reply_text: str) -> None:
    """Post a reply to a review. reply_text must already be sanitised (no URLs)."""
    creds = await _load_credentials(user_id)
    creds = await _refresh_if_needed(creds, user_id)

    url = f"{GBP_BASE}/{location_name}/reviews/{review_id}/reply"
    async with httpx.AsyncClient() as client:
        resp = await client.put(
            url,
            headers={"Authorization": f"Bearer {creds.token}"},
            json={"comment": reply_text},
            timeout=15,
        )
        resp.raise_for_status()


def encrypt_refresh_token(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()

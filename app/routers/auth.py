import logging
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
from app.config import get_settings, Settings
from app.database import get_db
from app.services.gbp_service import encrypt_refresh_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

SCOPES = ["https://www.googleapis.com/auth/business.manage", "openid", "email", "profile"]


def _build_flow(settings: Settings) -> Flow:
    return Flow.from_client_config(
        {
            "web": {
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uris": [settings.google_redirect_uri],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=SCOPES,
        redirect_uri=settings.google_redirect_uri,
    )


@router.get("/google/login")
async def google_login():
    settings = get_settings()
    flow = _build_flow(settings)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        prompt="consent",  # force refresh_token on every auth
        include_granted_scopes="true",
    )
    return RedirectResponse(auth_url)


@router.get("/google/callback")
async def google_callback(
    code: str = Query(...),
    state: str = Query(None),
    error: str = Query(None),
):
    if error:
        raise HTTPException(status_code=400, detail=f"OAuth error: {error}")

    settings = get_settings()
    flow = _build_flow(settings)
    try:
        flow.fetch_token(code=code)
    except Exception as exc:
        logger.error("OAuth token exchange failed: %s", exc)
        raise HTTPException(status_code=400, detail="Token exchange failed")

    creds = flow.credentials
    if not creds.refresh_token:
        raise HTTPException(
            status_code=400,
            detail="No refresh_token received — user may need to re-authorise with prompt=consent",
        )

    import httpx
    async with httpx.AsyncClient() as client:
        userinfo = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {creds.token}"},
        )
        userinfo.raise_for_status()
        profile = userinfo.json()

    user_id = profile["sub"]
    db = get_db()
    await db.collection("users").document(user_id).set(
        {
            "user_id": user_id,
            "email": profile.get("email"),
            "name": profile.get("name"),
            "access_token": creds.token,
            "encrypted_refresh_token": encrypt_refresh_token(creds.refresh_token),
            "token_expiry": creds.expiry.isoformat() if creds.expiry else None,
            "updated_at": datetime.now(timezone.utc),
        },
        merge=True,
    )
    logger.info("User %s authenticated", user_id)
    # Redirect to frontend dashboard after successful OAuth
    return RedirectResponse(f"{settings.magic_link_base_url.replace('/resolve', '')}/dashboard")


@router.post("/logout")
async def logout(user_id: str = Query(...)):
    db = get_db()
    await db.collection("users").document(user_id).update(
        {"access_token": None, "token_expiry": None}
    )
    return {"status": "logged_out"}


@router.delete("/delete")
async def delete_account(user_id: str = Query(...)):
    """Gate 4: delete ALL user data from Firestore."""
    db = get_db()

    # Delete sub-collections first (locations, then root doc)
    locs_ref = db.collection("users").document(user_id).collection("locations")
    async for loc in locs_ref.stream():
        await loc.reference.delete()

    # Reviews owned by user
    reviews_query = db.collection("reviews").where("user_id", "==", user_id)
    async for rev in reviews_query.stream():
        await rev.reference.delete()

    # Magic links owned by user
    ml_query = db.collection("magic_links").where("user_id", "==", user_id)
    async for ml in ml_query.stream():
        await ml.reference.delete()

    # Daily digest entries
    dd_query = db.collection("daily_digest").where("user_id", "==", user_id)
    async for dd in dd_query.stream():
        await dd.reference.delete()

    await db.collection("users").document(user_id).delete()
    logger.info("Deleted all data for user %s", user_id)
    return {"status": "deleted"}

import asyncio
import logging
import random
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request
from app.config import get_settings
from app.database import get_db
from app.models.schemas import CronPollResponse
from app.services import gbp_service, gemini_service, telegram_service, magic_link_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/cron", tags=["cron"])

# Gate 2: Cloud Scheduler sends this header to authenticate cron requests
CRON_SECRET_HEADER = "X-CloudScheduler-Secret"


@router.post("/poll", response_model=CronPollResponse)
async def poll_reviews(request: Request):
    settings = get_settings()
    # Basic auth: Cloud Scheduler includes OIDC token; for MVP we use a shared secret header
    secret = request.headers.get(CRON_SECRET_HEADER)
    if secret != settings.secret_key:
        raise HTTPException(status_code=403, detail="Forbidden")

    db = get_db()
    errors: list[str] = []
    new_reviews_count = 0
    alerts_sent = 0
    locations_polled = 0

    # Fetch all registered locations across all users (indexed field: active == True)
    locations_query = db.collection_group("locations").where("active", "==", True)
    locations = [doc.to_dict() async for doc in locations_query.stream()]

    for loc in locations:
        location_name: str = loc.get("location_name", "")
        location_id: str = loc.get("location_id", "")
        user_id: str = loc.get("user_id", "")
        telegram_chat_id = loc.get("telegram_chat_id")

        if not all([location_name, location_id, user_id, telegram_chat_id]):
            errors.append(f"Incomplete location record: {location_id}")
            continue

        try:
            reviews = await gbp_service.get_reviews(user_id, location_name)
            locations_polled += 1

            for review in reviews:
                review_id: str = review.get("reviewId", "")
                if not review_id:
                    continue

                # Check if already stored (indexed: review_id)
                existing = await db.collection("reviews").document(review_id).get()
                if existing.exists:
                    continue

                rating_str = review.get("starRating", "FIVE")
                rating = _star_to_int(rating_str)
                author = review.get("reviewer", {}).get("displayName", "Anonymous")
                review_text = review.get("comment", "")
                created_at = review.get("createTime", datetime.now(timezone.utc).isoformat())

                # Persist new review
                await db.collection("reviews").document(review_id).set({
                    "review_id": review_id,
                    "location_id": location_id,
                    "location_name": location_name,
                    "user_id": user_id,
                    "rating": rating,
                    "author": author,
                    "review_text": review_text,
                    "created_at": created_at,
                    "replied": False,
                    "reply_text": None,
                })
                new_reviews_count += 1

                if 1 <= rating <= 3:
                    await _handle_low_rating(
                        review_id, location_id, user_id, author, rating,
                        review_text, telegram_chat_id, errors
                    )
                    alerts_sent += 1
                else:
                    # 4-5 stars: queue into daily digest (no immediate alert)
                    await db.collection("daily_digest").add({
                        "review_id": review_id,
                        "location_id": location_id,
                        "user_id": user_id,
                        "rating": rating,
                        "author": author,
                        "review_text": review_text,
                        "queued_at": datetime.now(timezone.utc),
                        "sent": False,
                    })

        except Exception as exc:
            # Gate 1: explicit error logging, not silent
            logger.error("Poll failed for location %s (user %s): %s", location_id, user_id, exc)
            errors.append(f"location={location_id}: {exc}")

        # Gate 3: stagger 2-3s between locations to avoid rate limits
        await asyncio.sleep(random.uniform(2.0, 3.0))

    return CronPollResponse(
        locations_polled=locations_polled,
        new_reviews=new_reviews_count,
        alerts_sent=alerts_sent,
        errors=errors,
    )


async def _handle_low_rating(
    review_id: str,
    location_id: str,
    user_id: str,
    author: str,
    rating: int,
    review_text: str,
    telegram_chat_id,
    errors: list[str],
) -> None:
    try:
        suggestions = await gemini_service.get_reply_suggestions(review_text, rating, author)
    except Exception as exc:
        logger.error("Gemini failed for review %s: %s", review_id, exc)
        errors.append(f"gemini review={review_id}: {exc}")
        suggestions = []

    try:
        link_uuid = await magic_link_service.create_magic_link(
            review_id=review_id,
            location_id=location_id,
            user_id=user_id,
            suggestions=suggestions,
        )
    except Exception as exc:
        logger.error("Magic link creation failed for review %s: %s", review_id, exc)
        errors.append(f"magic_link review={review_id}: {exc}")
        return

    try:
        await telegram_service.send_low_rating_alert(
            chat_id=telegram_chat_id,
            author=author,
            rating=rating,
            review_text=review_text,
            magic_link_uuid=link_uuid,
        )
    except Exception as exc:
        logger.error("Telegram alert failed for review %s: %s", review_id, exc)
        errors.append(f"telegram review={review_id}: {exc}")


def _star_to_int(star_rating: str) -> int:
    mapping = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}
    return mapping.get(star_rating.upper(), 5)

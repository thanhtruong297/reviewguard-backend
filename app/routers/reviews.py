import logging
from fastapi import APIRouter, HTTPException, Query
from app.database import get_db
from app.models.schemas import ReviewReplyRequest
from app.services.gbp_service import post_reply

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/reviews", tags=["reviews"])


@router.get("/")
async def list_reviews(
    user_id: str = Query(...),
    location_id: str = Query(...),
    limit: int = Query(20, ge=1, le=100),
):
    db = get_db()
    # Firestore index required: reviews (user_id ASC, location_id ASC, created_at DESC)
    query = (
        db.collection("reviews")
        .where("user_id", "==", user_id)
        .where("location_id", "==", location_id)
        .order_by("created_at", direction="DESCENDING")
        .limit(limit)
    )
    docs = [doc.to_dict() async for doc in query.stream()]
    return {"reviews": docs}


@router.post("/reply")
async def reply_review(body: ReviewReplyRequest, user_id: str = Query(...)):
    """Gate 4: NEVER auto-reply — this endpoint requires explicit human call (frontend button)."""
    db = get_db()
    # Confirm review belongs to this user
    rev_doc = await db.collection("reviews").document(body.review_id).get()
    if not rev_doc.exists or rev_doc.to_dict().get("user_id") != user_id:
        raise HTTPException(status_code=404, detail="Review not found")

    data = rev_doc.to_dict()
    location_name = data.get("location_name")
    if not location_name:
        raise HTTPException(status_code=400, detail="location_name missing from review record")

    try:
        await post_reply(
            user_id=user_id,
            location_name=location_name,
            review_id=body.review_id,
            reply_text=body.reply_text,  # already URL-stripped by Pydantic validator
        )
    except Exception as exc:
        logger.error("GBP post_reply failed for review %s: %s", body.review_id, exc)
        raise HTTPException(status_code=502, detail="Failed to post reply to Google")

    await db.collection("reviews").document(body.review_id).update(
        {"replied": True, "reply_text": body.reply_text}
    )
    return {"status": "replied"}

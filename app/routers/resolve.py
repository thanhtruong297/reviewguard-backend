import logging
from fastapi import APIRouter, HTTPException, Path
from app.database import get_db
from app.models.schemas import ResolveAction
from app.services.magic_link_service import validate_magic_link, mark_used
from app.services.gbp_service import post_reply

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/resolve", tags=["resolve"])


@router.get("/{uuid}")
async def get_resolve(uuid: str = Path(..., min_length=36, max_length=36)):
    data = await validate_magic_link(uuid)
    if not data:
        raise HTTPException(status_code=410, detail="Link expired or already used")

    db = get_db()
    rev_doc = await db.collection("reviews").document(data["review_id"]).get()
    if not rev_doc.exists:
        raise HTTPException(status_code=404, detail="Review not found")

    return {
        "review": rev_doc.to_dict(),
        "suggestions": data.get("suggestions", []),
        "uuid": uuid,
    }


@router.post("/{uuid}")
async def post_resolve(
    body: ResolveAction,
    uuid: str = Path(..., min_length=36, max_length=36),
):
    data = await validate_magic_link(uuid)
    if not data:
        raise HTTPException(status_code=410, detail="Link expired or already used")

    if body.action == "ignore":
        await mark_used(uuid)
        return {"status": "ignored"}

    if body.action in ("send", "edit"):
        reply_text = body.reply_text
        if not reply_text:
            # Fall back to first AI suggestion
            suggestions = data.get("suggestions", [])
            reply_text = suggestions[0] if suggestions else None
        if not reply_text:
            raise HTTPException(status_code=400, detail="reply_text required")

        db = get_db()
        rev_doc = await db.collection("reviews").document(data["review_id"]).get()
        if not rev_doc.exists:
            raise HTTPException(status_code=404, detail="Review not found")

        rev_data = rev_doc.to_dict()
        try:
            await post_reply(
                user_id=data["user_id"],
                location_name=rev_data["location_name"],
                review_id=data["review_id"],
                reply_text=reply_text,
            )
        except Exception as exc:
            logger.error("GBP post_reply via magic link %s failed: %s", uuid, exc)
            raise HTTPException(status_code=502, detail="Failed to post reply to Google")

        await db.collection("reviews").document(data["review_id"]).update(
            {"replied": True, "reply_text": reply_text}
        )
        await mark_used(uuid)
        return {"status": "sent"}

    raise HTTPException(status_code=400, detail="Invalid action")

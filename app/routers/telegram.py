import logging
from fastapi import APIRouter, Request, HTTPException, Header
from app.config import get_settings
from app.database import get_db
from app.services import telegram_service, magic_link_service, gbp_service
import re

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/telegram", tags=["telegram"])


@router.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(None),
):
    # Validate Telegram webhook secret to reject spoofed requests
    settings = get_settings()
    if x_telegram_bot_api_secret_token != settings.telegram_webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    body = await request.json()

    callback_query = body.get("callback_query")
    message = body.get("message")

    if callback_query:
        await _handle_callback(callback_query)
    elif message:
        await _handle_message(message)

    # Always return 200 to Telegram to prevent retries
    return {"ok": True}


async def _handle_callback(cq: dict) -> None:
    cq_id = cq.get("id")
    data = cq.get("data", "")
    chat_id = cq["message"]["chat"]["id"]

    try:
        if data.startswith("ignore:"):
            uuid = data.split(":", 1)[1]
            link_data = await magic_link_service.validate_magic_link(uuid)
            if link_data:
                await magic_link_service.mark_used(uuid)
                await telegram_service.answer_callback_query(cq_id, "Đã bỏ qua review.")
                await telegram_service.send_text(chat_id, "Review đã được đánh dấu bỏ qua.")
            else:
                await telegram_service.answer_callback_query(cq_id, "Link đã hết hạn.")

        elif data.startswith("edit:"):
            uuid = data.split(":", 1)[1]
            settings = get_settings()
            resolve_url = f"{settings.magic_link_base_url}/{uuid}"
            await telegram_service.answer_callback_query(cq_id, "Mở trang chỉnh sửa")
            await telegram_service.send_text(chat_id, f"Chỉnh sửa reply tại: {resolve_url}")
        else:
            await telegram_service.answer_callback_query(cq_id)
    except Exception as exc:
        # Gate 1: no silent failures
        logger.error("Telegram callback handler error (cq_id=%s): %s", cq_id, exc)
        await telegram_service.answer_callback_query(cq_id, "Có lỗi xảy ra.")


async def _handle_message(msg: dict) -> None:
    text = msg.get("text", "").strip()
    chat_id = msg["chat"]["id"]

    if text == "/start":
        await telegram_service.send_text(
            chat_id,
            "Chào mừng đến với ReviewGuard!\n"
            "Bot sẽ tự động gửi cảnh báo khi có review 1-3 sao.\n"
            "Vui lòng kết nối tài khoản tại app để bắt đầu.",
        )
    else:
        await telegram_service.send_text(chat_id, "Tôi chỉ xử lý cảnh báo review tự động.")

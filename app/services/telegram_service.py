import logging
import httpx
from app.config import get_settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


def _url(method: str) -> str:
    return TELEGRAM_API.format(token=get_settings().telegram_bot_token, method=method)


def _stars(rating: int) -> str:
    return "⭐" * rating + "☆" * (5 - rating)


async def send_low_rating_alert(
    chat_id: str | int,
    author: str,
    rating: int,
    review_text: str,
    magic_link_uuid: str,
) -> None:
    """Send Telegram alert with inline keyboard for 1-3 star reviews."""
    settings = get_settings()
    resolve_url = f"{settings.magic_link_base_url}/{magic_link_uuid}"
    short_text = review_text[:120] + ("…" if len(review_text) > 120 else "")

    text = (
        f"{_stars(rating)}  *{_escape(author)}*  —  {rating}/5 sao\n\n"
        f"_{_escape(short_text)}_"
    )

    keyboard = {
        "inline_keyboard": [
            [
                {"text": "🔍 Xem 3 gợi ý AI", "url": resolve_url},
                {"text": "✏️ Chỉnh sửa", "callback_data": f"edit:{magic_link_uuid}"},
                {"text": "🚫 Bỏ qua", "callback_data": f"ignore:{magic_link_uuid}"},
            ]
        ]
    }

    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "MarkdownV2",
        "reply_markup": keyboard,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(_url("sendMessage"), json=payload, timeout=10)
        if not resp.is_success:
            logger.error(
                "Telegram sendMessage failed: %s %s", resp.status_code, resp.text
            )
            resp.raise_for_status()


async def send_text(chat_id: str | int, text: str) -> None:
    payload = {"chat_id": chat_id, "text": text}
    async with httpx.AsyncClient() as client:
        resp = await client.post(_url("sendMessage"), json=payload, timeout=10)
        if not resp.is_success:
            logger.error("Telegram sendMessage failed: %s", resp.status_code)


async def answer_callback_query(callback_query_id: str, text: str = "") -> None:
    async with httpx.AsyncClient() as client:
        await client.post(
            _url("answerCallbackQuery"),
            json={"callback_query_id": callback_query_id, "text": text},
            timeout=10,
        )


def _escape(text: str) -> str:
    """Escape special chars for Telegram MarkdownV2."""
    special = r"\_*[]()~`>#+-=|{}.!"
    return "".join(f"\\{c}" if c in special else c for c in text)

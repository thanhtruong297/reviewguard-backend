import logging
import hashlib
import google.generativeai as genai
from app.config import get_settings

logger = logging.getLogger(__name__)

# Gate 3: in-memory cache keyed by SHA256(review_text) — good enough for MVP
_cache: dict[str, list[str]] = {}

_SYSTEM_PROMPT = """
Bạn là chuyên gia chăm sóc khách hàng cho nhà hàng/quán F&B tại Việt Nam.
Tạo ĐÚNG 3 kịch bản reply cho review Google Maps bên dưới.
Yêu cầu bắt buộc:
- Lịch sự, chân thành, không phòng thủ
- Không chứa bất kỳ URL hay đường link nào
- Mỗi kịch bản tối đa 150 từ
- Trả về JSON array: ["kịch bản 1", "kịch bản 2", "kịch bản 3"]
"""


def _cache_key(review_text: str, rating: int) -> str:
    return hashlib.sha256(f"{rating}:{review_text}".encode()).hexdigest()


async def get_reply_suggestions(review_text: str, rating: int, author: str) -> list[str]:
    key = _cache_key(review_text, rating)
    if key in _cache:
        logger.debug("Gemini cache hit for review hash %s", key[:8])
        return _cache[key]

    genai.configure(api_key=get_settings().gemini_api_key)
    model = genai.GenerativeModel("gemini-1.5-flash")

    prompt = (
        f"{_SYSTEM_PROMPT}\n\n"
        f"Review từ {author} ({rating} sao):\n{review_text}"
    )

    try:
        response = await model.generate_content_async(prompt)
        import json, re
        # Extract JSON array from response (Gemini sometimes wraps in markdown)
        raw = response.text
        match = re.search(r"\[.*?\]", raw, re.DOTALL)
        if not match:
            raise ValueError("Gemini did not return a JSON array")
        suggestions: list[str] = json.loads(match.group())
        if len(suggestions) != 3:
            raise ValueError(f"Expected 3 suggestions, got {len(suggestions)}")
        _cache[key] = suggestions
        return suggestions
    except Exception as exc:
        logger.error("Gemini call failed: %s", exc)
        # Fallback: return generic suggestions so the flow doesn't break
        return [
            "Cảm ơn bạn đã phản hồi. Chúng tôi rất tiếc về trải nghiệm lần này và sẽ cải thiện ngay.",
            "Xin lỗi vì sự bất tiện. Chúng tôi đã ghi nhận và sẽ liên hệ bạn để giải quyết.",
            "Cảm ơn góp ý chân thành. Đây là động lực để chúng tôi nâng cao chất lượng dịch vụ.",
        ]

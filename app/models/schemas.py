from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
import re


class GoogleCallbackQuery(BaseModel):
    code: str
    state: Optional[str] = None


class ReviewReplyRequest(BaseModel):
    review_id: str = Field(..., min_length=1, max_length=256)
    location_id: str = Field(..., min_length=1, max_length=256)
    reply_text: str = Field(..., min_length=1, max_length=4096)

    @field_validator("reply_text")
    @classmethod
    def no_external_links(cls, v: str) -> str:
        # Gate 4: strip URLs before they reach the GBP API
        cleaned = re.sub(r"https?://\S+", "", v).strip()
        if not cleaned:
            raise ValueError("reply_text is empty after stripping URLs")
        return cleaned


class TelegramWebhookPayload(BaseModel):
    # Telegram sends arbitrary JSON; we accept it as-is and parse internally
    update_id: int
    message: Optional[dict] = None
    callback_query: Optional[dict] = None


class ResolveAction(BaseModel):
    action: str = Field(..., pattern="^(send|edit|ignore)$")
    reply_text: Optional[str] = Field(None, max_length=4096)

    @field_validator("reply_text")
    @classmethod
    def no_external_links(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        cleaned = re.sub(r"https?://\S+", "", v).strip()
        return cleaned or None


class CronPollResponse(BaseModel):
    locations_polled: int
    new_reviews: int
    alerts_sent: int
    errors: list[str]


class MagicLink(BaseModel):
    uuid: str
    review_id: str
    location_id: str
    user_id: str
    created_at: datetime
    expires_at: datetime
    used: bool = False
    suggestions: list[str] = Field(default_factory=list)

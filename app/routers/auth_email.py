import random
import logging
from datetime import datetime, timezone, timedelta
import jwt
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
from app.config import get_settings
from app.database import get_db
from app.services.email_service import send_otp_email

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth/email", tags=["auth-email"])


class OTPRequest(BaseModel):
    email: EmailStr


class OTPVerify(BaseModel):
    email: EmailStr
    otp: str


@router.post("/request-otp")
async def request_otp(body: OTPRequest):
    otp = str(random.randint(100000, 999999))
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    db = get_db()
    db.collection("email_otps").document(body.email).set({
        "otp": otp,
        "expires_at": expires_at,
        "attempts": 0,
    })

    sent = send_otp_email(body.email, otp)
    if not sent:
        raise HTTPException(status_code=500, detail="Không thể gửi email. Thử lại sau.")

    return {"message": "Mã OTP đã gửi vào email của bạn."}


@router.post("/verify-otp")
async def verify_otp(body: OTPVerify):
    settings = get_settings()
    db = get_db()

    doc = db.collection("email_otps").document(body.email).get()
    if not doc.exists:
        raise HTTPException(status_code=401, detail="Mã không hợp lệ hoặc đã hết hạn.")

    data = doc.to_dict()

    if data["attempts"] >= 5:
        raise HTTPException(status_code=429, detail="Quá nhiều lần thử. Yêu cầu mã mới.")

    expires_at = data["expires_at"]
    if datetime.now(timezone.utc) > expires_at:
        db.collection("email_otps").document(body.email).delete()
        raise HTTPException(status_code=401, detail="Mã đã hết hạn. Yêu cầu mã mới.")

    if data["otp"] != body.otp:
        db.collection("email_otps").document(body.email).update({"attempts": data["attempts"] + 1})
        raise HTTPException(status_code=401, detail="Mã không đúng.")

    db.collection("email_otps").document(body.email).delete()

    # Tạo hoặc lấy user
    user_ref = db.collection("users").where("email", "==", body.email).limit(1).get()
    if user_ref:
        user_id = user_ref[0].id
    else:
        new_user = db.collection("users").add({
            "email": body.email,
            "plan": "free",
            "created_at": datetime.now(timezone.utc),
        })
        user_id = new_user[1].id

    token = jwt.encode(
        {"user_id": user_id, "email": body.email, "exp": datetime.now(timezone.utc) + timedelta(days=7)},
        settings.secret_key,
        algorithm="HS256",
    )

    return {"token": token, "user_id": user_id}

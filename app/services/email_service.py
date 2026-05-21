import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.config import get_settings

logger = logging.getLogger(__name__)


def send_otp_email(to_email: str, otp_code: str) -> bool:
    settings = get_settings()
    try:
        msg = MIMEMultipart()
        msg["From"] = settings.zoho_email
        msg["To"] = to_email
        msg["Subject"] = f"Mã xác nhận Map5Sao: {otp_code}"

        body = f"""
Xin chào,

Mã xác nhận đăng nhập Map5Sao của bạn là:

    {otp_code}

Mã có hiệu lực trong 10 phút. Không chia sẻ mã này với ai.

Nếu bạn không yêu cầu mã này, hãy bỏ qua email này.

Trân trọng,
Đội ngũ Map5Sao
        """
        msg.attach(MIMEText(body, "plain", "utf-8"))

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(settings.zoho_email, settings.zoho_password)
            server.sendmail(settings.zoho_email, to_email, msg.as_string())

        return True
    except Exception as e:
        logger.error(f"Failed to send OTP email to {to_email}: {e}")
        return False

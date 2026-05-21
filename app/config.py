from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    secret_key: str
    allowed_origins: str = "http://localhost:3000"

    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str

    firebase_service_account_path: str = "./firebase-service-account.json"

    # Fernet key for encrypting OAuth refresh tokens at rest
    fernet_key: str

    telegram_bot_token: str
    telegram_webhook_secret: str

    gemini_api_key: str

    magic_link_base_url: str = "https://map5sao.vn/resolve"

    zoho_email: str = ""
    zoho_password: str = ""

    env: str = "production"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()

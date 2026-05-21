import firebase_admin
from firebase_admin import credentials, firestore_async
from app.config import get_settings

_db = None


def init_firestore() -> None:
    settings = get_settings()
    if not firebase_admin._apps:
        cred = credentials.Certificate(settings.firebase_service_account_path)
        firebase_admin.initialize_app(cred)
    global _db
    _db = firestore_async.client()


def get_db():
    if _db is None:
        raise RuntimeError("Firestore not initialised — call init_firestore() in lifespan")
    return _db

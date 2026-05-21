import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import os
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.database import init_firestore
from app.routers import auth, reviews, resolve, telegram, cron, onboarding, auth_email

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting ReviewGuard backend…")
    init_firestore()
    logger.info("Firestore client ready")
    yield
    # Shutdown
    logger.info("Shutting down ReviewGuard backend")


app = FastAPI(
    title="ReviewGuard API",
    version="1.0.0",
    lifespan=lifespan,
    # Disable auto-generated docs in production
    docs_url=None if get_settings().env == "production" else "/docs",
    redoc_url=None if get_settings().env == "production" else "/redoc",
)

# Gate 2: CORS origins read from env, never hardcoded
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Serve static files (privacy.html etc.) — used for OAuth Consent Screen URLs
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth.router)
app.include_router(reviews.router)
app.include_router(resolve.router)
app.include_router(telegram.router)
app.include_router(cron.router)
app.include_router(onboarding.router)
app.include_router(auth_email.router)


@app.get("/health")
async def health():
    return {"status": "ok"}



from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
import logging

from .core.config import settings
from .db.base import init_db
from .api.v1 import auth, stamps, meetings, validator


# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler (replaces deprecated on_event)"""
    logger.info("Starting STAMP Protocol API")
    init_db()
    logger.info("Database initialized")
    yield
    logger.info("Shutting down STAMP Protocol API")


# Create FastAPI app
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    docs_url=f"{settings.API_V1_PREFIX}/docs",
    redoc_url=f"{settings.API_V1_PREFIX}/redoc",
    lifespan=lifespan,
)

# Configure CORS
if settings.ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.ALLOWED_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Add trusted host middleware
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["*"],  # In production, specify actual hosts
)


# Health check endpoint
@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "stamp-protocol"}


# Include routers
app.include_router(
    auth.router, prefix=f"{settings.API_V1_PREFIX}/auth", tags=["auth"]
)

app.include_router(
    stamps.router, prefix=f"{settings.API_V1_PREFIX}/stamps", tags=["stamps"]
)

app.include_router(
    meetings.router, prefix=f"{settings.API_V1_PREFIX}/meetings", tags=["meetings"]
)

app.include_router(
    validator.router, prefix=f"{settings.API_V1_PREFIX}/validator", tags=["validator"]
)


@app.get("/")
async def root():
    return {
        "message": "Welcome to STAMP Protocol API",
        "version": settings.VERSION,
        "docs": f"{settings.API_V1_PREFIX}/docs",
    }

"""
Main FastAPI application for Edge TTS API.
"""

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    logger.info("Starting Edge TTS API...")

    from api.config import get_settings, ensure_directories
    from api.database.connection import initialize_db
    from api.services.tts_service import EdgeTTSService

    settings = get_settings()
    ensure_directories()

    logger.info(f"Initializing database: {settings.database_url}")
    initialize_db(settings.database_url)

    # Pre-warm voice list cache
    logger.info("Pre-loading available voices from Edge TTS...")
    service = EdgeTTSService.get_instance()
    await service.initialize()
    voice_count = len(await service.list_voices())
    logger.info(f"Edge TTS ready — {voice_count} voices available")

    if settings.master_api_key:
        logger.info("Master API key configured from environment")

    logger.info(f"API ready on http://{settings.api_host}:{settings.api_port}")

    yield

    logger.info("Shutting down Edge TTS API...")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    from api.config import get_settings

    settings = get_settings()

    app = FastAPI(
        title=settings.api_title,
        description=settings.api_description,
        version=settings.api_version,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id", "X-Processing-Time-Ms", "X-Audio-Duration-Ms"],
    )

    from api.middleware.logging_middleware import RequestLoggingMiddleware
    app.add_middleware(RequestLoggingMiddleware)

    from api.routes.health import router as health_router
    from api.routes.tts import router as tts_router
    from api.routes.admin import router as admin_router
    from api.routes.dashboard import router as dashboard_router

    app.include_router(health_router)
    app.include_router(tts_router)
    app.include_router(admin_router)
    app.include_router(dashboard_router)

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error", "detail": str(exc)},
        )

    return app


app = create_app()

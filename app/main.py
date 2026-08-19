"""FastAPI application factory.

Wires configuration, logging, middleware, centralized exception handlers, and
the versioned router. Contains no business logic of any kind (Section 1.1).
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import register_middleware
from app.core.redis_client import close_redis
from app.database.session import dispose_engine
from app.schemas.common import ok


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    # Refuse to boot production on a development secret (Section 30 / 35).
    settings.validate_for_production()
    yield
    await close_redis()
    await dispose_engine()


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "Mr.Sales — multi-tenant AI commerce platform API. "
            "All responses use the envelope "
            '`{"success": bool, "data": ..., "error": ...}`.'
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    configure_logging()
    register_middleware(application)
    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    @application.get("/health", tags=["system"], summary="Liveness probe")
    async def health() -> dict:
        return ok({"status": "ok", "environment": settings.app_env})

    return application


app = create_app()

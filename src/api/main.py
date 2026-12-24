"""FastAPI application entrypoint with restricted CORS, logging, and error handling."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routers.analytics import router as analytics_router
from src.api.routers.analyst import router as analyst_router
from src.api.routers.decisions import router as decisions_router
from src.api.routers.evaluation import router as evaluation_router
from src.api.routers.health import router as health_router
from src.api.routers.intelligence import router as intelligence_router
from src.api.routers.overview import router as overview_router
from src.api.schemas import ErrorResponse
from src.config import get_settings, public_demo
from src.db.connection import DatabaseSecurityError, QueryExecutionError
from src.llm.client import GroqClientError, GroqNotConfiguredError, GroqRateLimitError
from src.security.prompt_guard import PromptSecurityError
from src.security.sql_validator import SQLValidationError


def _configure_logging() -> logging.Logger:
    logger = logging.getLogger("olist_analyst_api")
    if not logger.handlers:
        handler = logging.StreamHandler()
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


logger = _configure_logging()


def private_service():
    if public_demo():
        raise HTTPException(403, detail="Service disabled in public demos")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    app = FastAPI(
        title="AI-Powered E-commerce Intelligence Analyst API",
        version="0.2.0",
        description="Read-only SQLite analytics and Text-to-SQL intelligence backend for the Olist dataset.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.exception_handler(FileNotFoundError)
    async def handle_missing_db(_request: Request, exc: FileNotFoundError) -> JSONResponse:
        logger.warning(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "database_unavailable",
                    "detail": str(exc),
                }
            )
        )
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                error_code="DATABASE_UNAVAILABLE",
                message="SQLite database is not initialized. Run ETL build before querying.",
            ).model_dump(),
        )

    @app.exception_handler(SQLValidationError)
    @app.exception_handler(DatabaseSecurityError)
    @app.exception_handler(QueryExecutionError)
    async def handle_query_security_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.warning(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "query_rejected_or_failed",
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            status_code=400,
            content=ErrorResponse(
                error_code="QUERY_EXECUTION_ERROR",
                message=str(exc),
            ).model_dump(),
        )

    @app.exception_handler(PromptSecurityError)
    async def handle_prompt_rejected(_request: Request, exc: PromptSecurityError) -> JSONResponse:
        logger.warning(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "prompt_rejected",
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            status_code=400,
            content=ErrorResponse(
                error_code="PROMPT_REJECTED",
                message=str(exc),
            ).model_dump(),
        )

    @app.exception_handler(GroqNotConfiguredError)
    async def handle_groq_not_configured(_request: Request, exc: GroqNotConfiguredError) -> JSONResponse:
        logger.warning(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "groq_not_configured",
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                error_code="GROQ_NOT_CONFIGURED",
                message=str(exc),
            ).model_dump(),
        )

    @app.exception_handler(GroqRateLimitError)
    async def handle_groq_rate_limited(_request: Request, exc: GroqRateLimitError) -> JSONResponse:
        logger.warning(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "groq_rate_limited",
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            status_code=429,
            content=ErrorResponse(
                error_code="GROQ_RATE_LIMITED",
                message=str(exc),
            ).model_dump(),
        )

    @app.exception_handler(GroqClientError)
    async def handle_groq_error(_request: Request, exc: GroqClientError) -> JSONResponse:
        logger.warning(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "groq_service_error",
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error_code="GROQ_SERVICE_ERROR",
                message=str(exc),
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "unhandled_api_error",
                    "error_type": type(exc).__name__,
                }
            )
        )
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error_code="INTERNAL_SERVER_ERROR",
                message="An unexpected error occurred while processing the request.",
            ).model_dump(),
        )

    app.include_router(health_router)
    app.include_router(overview_router)
    app.include_router(analytics_router)
    app.include_router(analyst_router, dependencies=[Depends(private_service)])
    app.include_router(evaluation_router, dependencies=[Depends(private_service)])
    app.include_router(intelligence_router)
    app.include_router(decisions_router)

    return app


app = create_app()

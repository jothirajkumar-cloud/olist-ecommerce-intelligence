"""Health and Groq model catalog endpoints."""

from __future__ import annotations

import os
from fastapi import APIRouter

from src.api.schemas import GroqModelInfo, HealthResponse, ModelsResponse
from src.config import get_settings, public_demo
from src.db.schema_info import get_table_row_counts
from src.llm.client import GroqServiceClient

router = APIRouter(prefix="/api/v1", tags=["Health & Models"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Report read-only SQLite database readiness, table row counts, and engine config."""
    settings = get_settings()
    db_path = settings.db_path
    db_ready = db_path.exists() and db_path.is_file()
    db_size_mb = round(db_path.stat().st_size / (1024 * 1024), 2) if db_ready else 0.0

    table_counts = {}
    if db_ready:
        try:
            table_counts = get_table_row_counts(db_path)
        except Exception:
            db_ready = False

    api_key = "" if public_demo() else os.getenv("GROQ_API_KEY", "").strip()
    groq_configured = bool(api_key and not api_key.startswith("your_groq_"))

    return HealthResponse(
        status="ok" if db_ready else "degraded",
        db_ready=db_ready,
        db_size_mb=db_size_mb,
        table_counts=table_counts,
        default_model=settings.groq_model,
        groq_configured=groq_configured,
    )


@router.get("/models", response_model=ModelsResponse)
def list_models() -> ModelsResponse:
    """Verify curated Groq models against the account via GroqServiceClient.

    Verification is cached for 300s inside the client. When no API key is
    configured this degrades gracefully to the curated catalog with
    ``account_verified=False`` (no network call, no secret exposure).
    """
    settings = get_settings()
    if public_demo():
        return ModelsResponse(default_model=settings.groq_model, models=[], account_verified=False,
                              verification_status="Model verification disabled in public demos")
    success, status_message, records = GroqServiceClient().verify_available_models()
    models = [
        GroqModelInfo(
            id=record.id,
            label=record.label,
            context_window=record.context_window,
            recommended_for=record.recommended_for,
            account_verified=record.account_verified,
            availability_note=record.availability_note,
        )
        for record in records
    ]
    return ModelsResponse(
        default_model=settings.groq_model,
        account_verified=success,
        verification_status=status_message,
        models=models,
    )

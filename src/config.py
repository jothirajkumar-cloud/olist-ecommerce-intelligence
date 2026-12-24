"""Core configuration and path constants for AI-Powered E-commerce Intelligence Analyst."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
DEFAULT_DB_PATH: Path = PROCESSED_DATA_DIR / "olist.db"

MAX_QUERY_ROWS: int = 500
QUERY_TIMEOUT_SECONDS: float = 5.0
MAX_SQL_LENGTH: int = 4000
DEFAULT_CACHE_TTL_SECONDS: int = 300


def public_demo() -> bool:
    """An unrecognized deployment flag must not enable private features."""
    return os.getenv("COMMERCEIQ_PUBLIC_DEMO", "0").strip().lower() not in {"0", "false", "off"}

DEFAULT_ALLOWED_ORIGINS: Tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)

# Verified Groq production models (console.groq.com/docs/models)
CURATED_GROQ_MODELS: Dict[str, Dict[str, object]] = {
    "llama-3.3-70b-versatile": {
        "label": "Llama 3.3 70B Versatile",
        "context_window": 131072,
        "recommended_for": "Complex multi-join Text-to-SQL and insight synthesis",
    },
    "llama-3.1-8b-instant": {
        "label": "Llama 3.1 8B Instant",
        "context_window": 131072,
        "recommended_for": "Low-latency baseline and simple single-table queries",
    },
    "openai/gpt-oss-120b": {
        "label": "OpenAI GPT-OSS 120B",
        "context_window": 131072,
        "recommended_for": "High-capacity analytical reasoning and Text-to-SQL",
    },
    "openai/gpt-oss-20b": {
        "label": "OpenAI GPT-OSS 20B",
        "context_window": 131072,
        "recommended_for": "Ultra-fast inference and latency benchmarking",
    },
}


def load_environment() -> None:
    """Load environment variables from .env if python-dotenv is available."""
    if load_dotenv is not None and not public_demo():
        env_path = PROJECT_ROOT / ".env"
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)


def _parse_allowed_origins(raw_origins: str) -> Tuple[str, ...]:
    origins = tuple(origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip())
    return origins if origins else DEFAULT_ALLOWED_ORIGINS


@dataclass(frozen=True)
class AppSettings:
    """Non-secret runtime settings resolved from environment or defaults."""

    raw_data_dir: Path
    db_path: Path
    max_query_rows: int
    query_timeout_seconds: float
    groq_model: str
    allowed_origins: Tuple[str, ...]
    cache_ttl_seconds: int


def get_settings() -> AppSettings:
    """Return runtime settings without accessing, logging, or exposing API secrets."""
    load_environment()
    raw_dir = Path(os.getenv("RAW_DATA_DIR", str(RAW_DATA_DIR)))
    if not raw_dir.is_absolute():
        raw_dir = (PROJECT_ROOT / raw_dir).resolve()

    db_path = Path(os.getenv("DB_PATH", str(DEFAULT_DB_PATH)))
    if not db_path.is_absolute():
        db_path = (PROJECT_ROOT / db_path).resolve()

    max_rows = min(int(os.getenv("MAX_QUERY_ROWS", str(MAX_QUERY_ROWS))), MAX_QUERY_ROWS)
    timeout = float(os.getenv("QUERY_TIMEOUT_SECONDS", str(QUERY_TIMEOUT_SECONDS)))
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    if model not in CURATED_GROQ_MODELS:
        model = "llama-3.3-70b-versatile"

    origins_env = os.getenv("ALLOWED_ORIGINS", "")
    allowed_origins = _parse_allowed_origins(origins_env)
    cache_ttl = max(0, int(os.getenv("CACHE_TTL_SECONDS", str(DEFAULT_CACHE_TTL_SECONDS))))

    return AppSettings(
        raw_data_dir=raw_dir,
        db_path=db_path,
        max_query_rows=max(1, max_rows),
        query_timeout_seconds=max(0.5, timeout),
        groq_model=model,
        allowed_origins=allowed_origins,
        cache_ttl_seconds=cache_ttl,
    )

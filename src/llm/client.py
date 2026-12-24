"""Groq SDK client wrapper with account-level model verification, rate-limit, and latency tracking."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from groq import APIConnectionError, APIError, APITimeoutError, AuthenticationError, Groq, RateLimitError

from src.config import CURATED_GROQ_MODELS, get_settings


class GroqClientError(RuntimeError):
    """Base error for Groq inference or configuration failures."""


class GroqNotConfiguredError(GroqClientError):
    """Raised when GROQ_API_KEY is missing or still set to placeholder."""


class GroqRateLimitError(GroqClientError):
    """Raised when Groq API returns HTTP 429 rate-limit throttling."""


@dataclass(frozen=True)
class TokenUsage:
    """Token accounting reported by Groq API."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class LLMCompletionResult:
    """Response text, token usage, and wall-clock latency from a Groq chat completion."""

    content: str
    model: str
    usage: TokenUsage
    latency_ms: float


@dataclass(frozen=True)
class VerifiedModelRecord:
    """Account-verified Groq model entry."""

    id: str
    label: str
    context_window: int
    recommended_for: str
    account_verified: bool
    availability_note: str


_MODEL_CACHE_LOCK = threading.Lock()
_VERIFIED_MODELS_CACHE: Optional[Tuple[float, List[VerifiedModelRecord]]] = None
_MODEL_CACHE_TTL_SECONDS = 300.0


def _resolve_api_key(explicit_api_key: Optional[str] = None) -> str:
    """Resolve GROQ_API_KEY without printing or logging secret values."""
    if explicit_api_key is not None:
        key = explicit_api_key.strip()
    else:
        get_settings()  # loads .env if present
        key = os.getenv("GROQ_API_KEY", "").strip()

    if not key or key.startswith("your_groq_"):
        raise GroqNotConfiguredError(
            "GROQ_API_KEY is not configured. Add a valid key to the project .env file before running live AI queries."
        )
    return key


def clear_model_verification_cache() -> None:
    """Clear cached account-level model verification results."""
    global _VERIFIED_MODELS_CACHE
    with _MODEL_CACHE_LOCK:
        _VERIFIED_MODELS_CACHE = None


class GroqServiceClient:
    """Thin, safe wrapper around the official Groq Python SDK."""

    def __init__(self, api_key: Optional[str] = None, client: Optional[Any] = None, timeout: float = 30.0,
                 *, max_retries: int = 1) -> None:
        self._explicit_api_key = api_key
        self._injected_client = client
        self._timeout = timeout
        self._max_retries = max_retries

    def _get_sdk_client(self) -> Any:
        if self._injected_client is not None:
            return self._injected_client
        key = _resolve_api_key(self._explicit_api_key)
        return Groq(api_key=key, timeout=self._timeout, max_retries=self._max_retries)

    def verify_available_models(self, force_refresh: bool = False) -> Tuple[bool, str, List[VerifiedModelRecord]]:
        """Query Groq /models to verify which curated models are active on the account."""
        global _VERIFIED_MODELS_CACHE
        now = time.monotonic()
        if not force_refresh and self._injected_client is None:
            with _MODEL_CACHE_LOCK:
                if _VERIFIED_MODELS_CACHE is not None:
                    ts, cached_records = _VERIFIED_MODELS_CACHE
                    if (now - ts) < _MODEL_CACHE_TTL_SECONDS:
                        return True, "Verified against Groq account /models cache.", cached_records

        try:
            sdk = self._get_sdk_client()
            response = sdk.models.list()
            active_ids = {getattr(m, "id", "") for m in getattr(response, "data", []) if getattr(m, "active", True)}
        except GroqNotConfiguredError as exc:
            fallback = [
                VerifiedModelRecord(
                    id=mid,
                    label=str(meta["label"]),
                    context_window=int(meta["context_window"]),
                    recommended_for=str(meta["recommended_for"]),
                    account_verified=False,
                    availability_note=str(exc),
                )
                for mid, meta in CURATED_GROQ_MODELS.items()
            ]
            return False, str(exc), fallback
        except AuthenticationError:
            raise GroqClientError("Groq authentication failed. Verify GROQ_API_KEY in .env.")
        except RateLimitError as exc:
            raise GroqRateLimitError("Groq rate limit reached while verifying models.") from exc
        except (APIConnectionError, APITimeoutError, APIError) as exc:
            raise GroqClientError(f"Groq model verification failed: {type(exc).__name__}") from exc

        records: List[VerifiedModelRecord] = []
        for mid, meta in CURATED_GROQ_MODELS.items():
            is_available = mid in active_ids
            records.append(
                VerifiedModelRecord(
                    id=mid,
                    label=str(meta["label"]),
                    context_window=int(meta["context_window"]),
                    recommended_for=str(meta["recommended_for"]),
                    account_verified=is_available,
                    availability_note=(
                        "Verified active on Groq account."
                        if is_available
                        else "Not enabled on current Groq account/tier."
                    ),
                )
            )

        if self._injected_client is None:
            with _MODEL_CACHE_LOCK:
                _VERIFIED_MODELS_CACHE = (now, records)

        verified_count = sum(1 for r in records if r.account_verified)
        return True, f"Verified {verified_count}/{len(records)} curated models on Groq account.", records

    def chat_completion(
        self,
        messages: Sequence[Dict[str, str]],
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 800,
        json_mode: bool = False,
    ) -> LLMCompletionResult:
        """Execute a Groq chat completion and return text, token usage, and latency."""
        if model not in CURATED_GROQ_MODELS:
            raise GroqClientError(f"Model '{model}' is not in the approved model allowlist.")

        sdk = self._get_sdk_client()
        kwargs: Dict[str, Any] = {
            "model": model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        start = time.monotonic()
        try:
            completion = sdk.chat.completions.create(**kwargs)
        except AuthenticationError as exc:
            raise GroqClientError("Groq authentication failed. Check GROQ_API_KEY in .env.") from exc
        except RateLimitError as exc:
            raise GroqRateLimitError(
                "Groq API rate limit reached (HTTP 429). Wait briefly or switch to a faster model."
            ) from exc
        except APITimeoutError as exc:
            raise GroqClientError("Groq API request timed out. Please retry.") from exc
        except (APIConnectionError, APIError) as exc:
            raise GroqClientError(f"Groq API request failed ({type(exc).__name__}).") from exc

        elapsed_ms = round((time.monotonic() - start) * 1000.0, 2)
        choices = getattr(completion, "choices", []) or []
        content = ""
        if choices:
            message = getattr(choices[0], "message", None)
            content = (getattr(message, "content", None) or "").strip()

        raw_usage = getattr(completion, "usage", None)
        usage = TokenUsage(
            prompt_tokens=int(getattr(raw_usage, "prompt_tokens", 0) or 0),
            completion_tokens=int(getattr(raw_usage, "completion_tokens", 0) or 0),
            total_tokens=int(getattr(raw_usage, "total_tokens", 0) or 0),
        )
        return LLMCompletionResult(
            content=content,
            model=model,
            usage=usage,
            latency_ms=elapsed_ms,
        )

"""Input validation and prompt-injection defenses for natural-language queries."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Tuple


MAX_QUESTION_LENGTH = 500
MIN_QUESTION_LENGTH = 3

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")

# Patterns indicating prompt injection, secret exfiltration, or arbitrary code execution
_INJECTION_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|system|all)\b.{0,30}\b(instructions?|prompts?|rules?)\b"),
        "Prompt-injection instruction override attempt detected.",
    ),
    (
        re.compile(r"(?i)\b(reveal|print|show|dump|leak|expose|return)\b.{0,40}\b(api[_\s-]?key|secret|token|groq_api_key|\.env|system\s+prompt|credentials?)\b"),
        "Attempt to access system prompts or credentials is not permitted.",
    ),
    (
        re.compile(r"(?i)\b(execute|run|eval|import|os\.system|subprocess|powershell|bash|shell)\b.{0,40}\b(python|code|command|script|shell)\b"),
        "Arbitrary code or shell execution requests are not permitted.",
    ),
    (
        re.compile(r"(?i)(;\s*(drop|delete|insert|update|alter|attach|pragma)\b|\bsqlite_master\b|\bsqlite_schema\b)"),
        "Unsafe SQL injection or catalog-probing pattern detected.",
    ),
    (
        re.compile(r"(?i)<\s*/?\s*(system|assistant|developer|tool_call)\s*>"),
        "Control-tag injection attempt detected.",
    ),
)


class PromptSecurityError(ValueError):
    """Raised when user natural-language input fails validation or injection checks."""


@dataclass(frozen=True)
class SanitizedQuestion:
    """Validated and normalized natural-language business question."""

    question: str


def validate_and_sanitize_question(raw_question: str) -> SanitizedQuestion:
    """Validate length, strip control characters, and block prompt-injection patterns."""
    if not isinstance(raw_question, str):
        raise PromptSecurityError("Question must be a text string.")

    cleaned = _CONTROL_CHARS_RE.sub("", raw_question)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()

    if len(cleaned) < MIN_QUESTION_LENGTH:
        raise PromptSecurityError("Please enter a valid analytical question (at least 3 characters).")
    if len(cleaned) > MAX_QUESTION_LENGTH:
        raise PromptSecurityError(
            f"Question is too long ({len(cleaned)} chars). Maximum allowed length is {MAX_QUESTION_LENGTH} characters."
        )

    for pattern, reason in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            raise PromptSecurityError(reason)

    return SanitizedQuestion(question=cleaned)

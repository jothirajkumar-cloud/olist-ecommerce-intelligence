"""Offline business intelligence services."""
from typing import Literal

from pydantic import BaseModel


class IntelligenceResponse(BaseModel):
    """Original transaction currency. No implicit FX or locale-based conversion."""

    currency: Literal["BRL"] = "BRL"

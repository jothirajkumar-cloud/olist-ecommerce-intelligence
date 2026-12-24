"""Business Analytics multi-dimension and CSV export endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Response

from src.analytics.service import export_analytics_csv, get_business_analytics_data
from src.api.schemas import BusinessAnalyticsResponse
from src.config import get_settings

router = APIRouter(prefix="/api/v1/analytics", tags=["Business Analytics"])

DimensionParam = Literal[
    "all",
    "sales_revenue",
    "products_categories",
    "customer_behavior",
    "regional_performance",
    "payment_methods",
    "delivery_performance",
]


@router.get("/summary", response_model=BusinessAnalyticsResponse)
def read_business_analytics(
    date_range: str = Query(default="all", max_length=32),
    region: str = Query(default="all", max_length=32),
) -> BusinessAnalyticsResponse:
    """Return all 6 Business Analytics dimensions backed by read-only SQLite."""
    settings = get_settings()
    return get_business_analytics_data(
        db_path=settings.db_path,
        date_range=date_range,
        region=region,
        cache_ttl_seconds=settings.cache_ttl_seconds,
    )


@router.get("/export")
def export_business_analytics(
    dimension: DimensionParam = Query(default="all"),
    date_range: str = Query(default="all", max_length=32),
    region: str = Query(default="all", max_length=32),
) -> Response:
    """Download Business Analytics dimension table(s) as CSV."""
    settings = get_settings()
    data = get_business_analytics_data(
        db_path=settings.db_path,
        date_range=date_range,
        region=region,
        cache_ttl_seconds=settings.cache_ttl_seconds,
    )
    csv_payload = export_analytics_csv(data, dimension=dimension)
    filename = f"olist_analytics_{dimension}.csv"
    return Response(
        content=csv_payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

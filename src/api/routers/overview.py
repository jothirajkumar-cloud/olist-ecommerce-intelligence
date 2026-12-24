"""Overview Dashboard KPI, trend, geographic, and CSV export endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query, Response

from src.analytics.service import export_overview_csv, get_overview_data
from src.api.schemas import OverviewResponse
from src.config import get_settings

router = APIRouter(prefix="/api/v1/overview", tags=["Overview Dashboard"])


@router.get("", response_model=OverviewResponse)
def read_overview(
    date_range: str = Query(default="all", max_length=32),
    region: str = Query(default="all", max_length=32),
    category: str = Query(default="all", max_length=120),
) -> OverviewResponse:
    """Return filtered Overview Dashboard KPIs, charts, and deterministic highlights."""
    settings = get_settings()
    return get_overview_data(
        db_path=settings.db_path,
        date_range=date_range,
        region=region,
        category=category,
        cache_ttl_seconds=settings.cache_ttl_seconds,
    )


@router.get("/export")
def export_overview(
    date_range: str = Query(default="all", max_length=32),
    region: str = Query(default="all", max_length=32),
    category: str = Query(default="all", max_length=120),
) -> Response:
    """Download filtered Overview summary metrics as CSV."""
    settings = get_settings()
    overview = get_overview_data(
        db_path=settings.db_path,
        date_range=date_range,
        region=region,
        category=category,
        cache_ttl_seconds=settings.cache_ttl_seconds,
    )
    csv_payload = export_overview_csv(overview)
    return Response(
        content=csv_payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="olist_overview_summary.csv"'},
    )

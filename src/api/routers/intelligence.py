"""Offline intelligence and scenario comparison."""
from fastapi import APIRouter, Query

from src.analytics.service import _TTLCache
from src.config import get_settings
from src.db import connection
from src.intelligence.center import Center, center
from src.intelligence.history import history
from src.intelligence.prediction import Delivery, Forecast, delivery, forecast
from src.intelligence.profiles import Customers, Sellers, customers, sellers
from src.intelligence.simulation import Comparison, Scenario, simulate

router = APIRouter(prefix="/api/v1/intelligence", tags=["Intelligence"])
_results = _TTLCache(max_entries=32)


def _report(service, limit=None):
    """Cache only aggregate responses. Revalidate the configured path before every hit."""
    settings = get_settings()
    ttl = settings.cache_ttl_seconds
    try:
        if ttl > 0:
            path = connection._validate_db_path(settings.db_path, connection.PROJECT_ROOT)
            stat = path.stat()
            wal = path.with_name(path.name + "-wal")
            key = (service, limit, path, stat.st_mtime_ns, stat.st_size,
                   wal.stat().st_mtime_ns if wal.exists() else None)
            cached = _results.get(key, ttl)
            if cached is not None:
                return cached
        data = history(items=limit is not None, settings=settings)
    except connection.DatabaseSecurityError:
        raise connection.QueryExecutionError("Intelligence database access denied") from None
    result = service(data) if limit is None else service(data, limit)
    if ttl > 0:
        _results.set(key, result, ttl)
    return result


@router.get("/center")
def read_center(limit: int = Query(10, ge=1, le=100)) -> Center:
    return _report(center, limit)


@router.get("/forecast")
def read_forecast() -> Forecast:
    return _report(forecast)


@router.get("/customers")
def read_customers() -> Customers:
    return _report(customers)


@router.get("/sellers")
def read_sellers(limit: int = Query(10, ge=1, le=100)) -> Sellers:
    return _report(sellers, limit)


@router.get("/delivery-risk")
def read_delivery_risk() -> Delivery:
    return _report(delivery)


@router.post("/simulate")
def compare_scenarios(request: Scenario) -> Comparison:
    return simulate(request)

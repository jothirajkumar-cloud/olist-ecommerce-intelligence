"""Typed Pydantic v2 request and response contracts for FastAPI endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Structured error envelope returned by API exception handlers."""

    error_code: str
    message: str


class HealthResponse(BaseModel):
    """Database readiness, basic schema counts, and runtime status."""

    status: Literal["ok", "degraded"]
    db_ready: bool
    db_size_mb: float
    table_counts: Dict[str, int]
    default_model: str
    groq_configured: bool


class GroqModelInfo(BaseModel):
    """Metadata for a Groq model exposed to the frontend."""

    id: str
    label: str
    context_window: int
    recommended_for: str
    account_verified: bool
    availability_note: str


class ModelsResponse(BaseModel):
    """Available model catalog and account-verification status."""

    default_model: str
    account_verified: bool
    verification_status: str
    models: List[GroqModelInfo]


class OverviewKpis(BaseModel):
    """Core Overview Dashboard KPIs derived from Olist SQLite."""

    total_revenue_brl: float
    product_revenue_brl: float
    freight_revenue_brl: float
    total_orders: int
    delivered_orders: int
    delivered_rate_pct: float
    on_time_delivery_pct: float
    unique_customers: int
    average_order_value_brl: float
    revenue_delta_pct: Optional[float] = None
    orders_delta_pct: Optional[float] = None


class RevenueTrendPoint(BaseModel):
    """Monthly revenue and order volume point."""

    month: str
    revenue_brl: float
    orders: int


class CategoryMetric(BaseModel):
    """Top product category revenue and order summary."""

    category_key: str
    category_label: str
    revenue_brl: float
    orders: int
    share_pct: float


class StateSalesMetric(BaseModel):
    """State-level revenue and customer distribution for Brazil map."""

    state: str
    macro_region: str
    orders: int
    unique_customers: int
    revenue_brl: float
    revenue_share_pct: float


class RegionShareMetric(BaseModel):
    """Macro-region summary."""

    macro_region: str
    revenue_brl: float
    revenue_share_pct: float
    orders: int


class OrderStatusMetric(BaseModel):
    """Order count and percentage per order_status."""

    order_status: str
    orders: int
    share_pct: float


class DataHighlightItem(BaseModel):
    """Deterministic SQL-backed highlight item for Overview Insights card."""

    title: str
    detail: str


class FilterOptions(BaseModel):
    """Available filter values derived from the database."""

    date_ranges: List[Dict[str, str]]
    regions: List[Dict[str, str]]
    categories: List[Dict[str, str]]


class OverviewResponse(BaseModel):
    """Complete typed response for the Overview Dashboard view."""

    filters_applied: Dict[str, str]
    filter_options: FilterOptions
    kpis: OverviewKpis
    revenue_trends: List[RevenueTrendPoint]
    top_categories: List[CategoryMetric]
    state_sales: List[StateSalesMetric]
    region_shares: List[RegionShareMetric]
    order_statuses: List[OrderStatusMetric]
    data_highlights: List[DataHighlightItem]


class SalesQuarterPoint(BaseModel):
    """Quarterly product revenue vs freight revenue."""

    quarter: str
    product_revenue_brl: float
    freight_revenue_brl: float
    orders: int


class SalesRevenueDimension(BaseModel):
    """Dimension 1: Sales & Revenue."""

    net_product_sales_brl: float
    freight_revenue_brl: float
    total_payment_brl: float
    avg_items_per_order: float
    yoy_growth_pct: Optional[float] = None
    quarterly_series: List[SalesQuarterPoint]


class CategoryPerfRow(BaseModel):
    """Product category price, volume, and satisfaction row."""

    category: str
    orders: int
    revenue_brl: float
    avg_price_brl: float
    avg_review_score: Optional[float] = None


class ProductsCategoriesDimension(BaseModel):
    """Dimension 2: Products & Categories."""

    total_categories: int
    categories: List[CategoryPerfRow]


class ReviewDistBucket(BaseModel):
    """Share of reviews for score 1..5."""

    review_score: int
    count: int
    share_pct: float


class CustomerBehaviorDimension(BaseModel):
    """Dimension 3: Customer Behavior."""

    unique_customers: int
    single_order_customers: int
    repeat_customers: int
    repeat_rate_pct: float
    single_order_share_pct: float
    mean_review_score: float
    five_star_share_pct: float
    review_distribution: List[ReviewDistBucket]


class RegionalPerfRow(BaseModel):
    """State-level customer and revenue breakdown."""

    state: str
    macro_region: str
    unique_customers: int
    orders: int
    revenue_brl: float
    revenue_share_pct: float


class RegionalPerformanceDimension(BaseModel):
    """Dimension 4: Regional Performance."""

    total_states: int
    states: List[RegionalPerfRow]


class PaymentMethodMetric(BaseModel):
    """Payment method usage share and installment statistics."""

    payment_type: str
    transactions: int
    total_value_brl: float
    share_pct: float
    avg_installments: float


class PaymentMethodsDimension(BaseModel):
    """Dimension 5: Payment Methods."""

    avg_installments_overall: float
    methods: List[PaymentMethodMetric]


class DeliveryRegionRow(BaseModel):
    """Delivery lead time and late SLA % per macro-region."""

    macro_region: str
    delivered_orders: int
    avg_delivery_days: float
    late_sla_pct: float


class DeliveryPerformanceDimension(BaseModel):
    """Dimension 6: Delivery Performance."""

    overall_avg_delivery_days: float
    overall_late_sla_pct: float
    regions: List[DeliveryRegionRow]


class AnalystQueryRequest(BaseModel):
    """Natural-language question for the Text-to-SQL analyst pipeline."""

    question: str = Field(min_length=3, max_length=500)
    model: Optional[str] = None


class TokenUsageResponse(BaseModel):
    """Groq token accounting for one analyst query."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChartRecommendationResponse(BaseModel):
    """Recharts-ready chart recommendation derived from query result shape."""

    chart_type: str
    x_key: Optional[str] = None
    y_keys: List[str] = Field(default_factory=list)
    title: str
    reason: str


class AnalystQueryResponse(BaseModel):
    """Structured result of one Text-to-SQL + grounded-insight query."""

    status: Literal["ok", "cannot_answer", "empty"]
    question: str
    answer: str
    sql: Optional[str] = None
    reasoning: Optional[str] = None
    columns: List[str] = Field(default_factory=list)
    rows: List[List[Any]] = Field(default_factory=list)
    row_count: int
    truncated: bool
    chart: Optional[ChartRecommendationResponse] = None
    model_used: str
    token_usage: TokenUsageResponse
    llm_latency_ms: float
    sql_latency_ms: float
    total_latency_ms: float
    repaired: bool = False


class BenchmarkRunRequest(BaseModel):
    """Request to execute the curated Text-to-SQL evaluation benchmark."""

    models: Optional[List[str]] = None
    limit_questions: Optional[int] = Field(default=None, ge=1, le=15)


class EvaluationSummaryResponse(BaseModel):
    """Aggregate execution/correctness/latency summary over evaluation history."""

    has_results: bool
    total_runs: int
    reference_failed_runs: int = 0
    models_evaluated: int
    execution_success_pct: float
    correctness_pct: float
    avg_latency_ms: float
    model_summaries: List[Dict[str, Any]] = Field(default_factory=list)
    results: List[Dict[str, Any]] = Field(default_factory=list)


class BusinessAnalyticsResponse(BaseModel):
    """Combined typed response for all 6 Business Analytics dimensions."""

    filters_applied: Dict[str, str]
    sales_revenue: SalesRevenueDimension
    products_categories: ProductsCategoriesDimension
    customer_behavior: CustomerBehaviorDimension
    regional_performance: RegionalPerformanceDimension
    payment_methods: PaymentMethodsDimension
    delivery_performance: DeliveryPerformanceDimension

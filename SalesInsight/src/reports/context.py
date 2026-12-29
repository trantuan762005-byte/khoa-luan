"""ReportContext builder unifying real dataset, ETL, analytics, forecast, and insights data (Phase 8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.analytics import (
    KPISummary,
    aggregate_revenue_by_period,
    analyze_categories,
    analyze_products,
    apply_filters,
    calculate_kpis,
    normalize_processed_dataframe,
)
from src.data.models import DatasetRecord, ETLRunRecord
from src.forecasting.pipeline import ForecastRunResult
from src.insights import BusinessInsight, generate_business_insights


@dataclass
class ReportContext:
    """Single source of truth consumed identically by UI preview, CSV, Excel, and PDF."""

    dataset_record: Optional[DatasetRecord]
    generated_at: str
    author_name: str
    management_note: str
    date_start: Optional[str]
    date_end: Optional[str]
    raw_df: Optional[Any] = None
    processed_df: Optional[Any] = None
    etl_history: List[ETLRunRecord] = field(default_factory=list)
    kpis: KPISummary = field(default_factory=KPISummary)
    monthly_df: Optional[Any] = None
    product_summary_df: Optional[Any] = None
    category_summary_df: Optional[Any] = None
    has_category: bool = False
    forecast_run: Optional[ForecastRunResult] = None
    insights: List[BusinessInsight] = field(default_factory=list)

    @property
    def dataset_name(self) -> str:
        return self.dataset_record.dataset_name if self.dataset_record else "Chưa chọn dataset"

    @property
    def has_data(self) -> bool:
        return self.processed_df is not None and len(self.processed_df) > 0


def build_report_context(
    *,
    dataset_record: DatasetRecord,
    processed_df: Any,
    raw_df: Optional[Any] = None,
    etl_history: Optional[List[ETLRunRecord]] = None,
    forecast_run: Optional[ForecastRunResult] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    author_name: str = "",
    management_note: str = "",
) -> ReportContext:
    """Build filtered, strictly reconciled ReportContext from actual stored records."""
    norm_df = normalize_processed_dataframe(processed_df)
    filt = {"date_start": date_start, "date_end": date_end} if (date_start or date_end) else None
    scoped_df = apply_filters(norm_df, filt) if filt else norm_df

    kpis = calculate_kpis(scoped_df, full_df=norm_df, filters=filt)
    monthly_df = aggregate_revenue_by_period(scoped_df, granularity="monthly")
    prod_res = analyze_products(scoped_df, top_n=25)
    cat_res = analyze_categories(scoped_df)
    insights = generate_business_insights(scoped_df, forecast_run=forecast_run)

    return ReportContext(
        dataset_record=dataset_record,
        generated_at=datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%d %H:%M UTC"),
        author_name=author_name.strip(),
        management_note=management_note.strip(),
        date_start=date_start or kpis.date_start,
        date_end=date_end or kpis.date_end,
        raw_df=raw_df,
        processed_df=scoped_df,
        etl_history=list(etl_history or []),
        kpis=kpis,
        monthly_df=monthly_df,
        product_summary_df=prod_res["summary"] if prod_res["available"] else None,
        category_summary_df=cat_res["summary"] if cat_res["available"] else None,
        has_category=bool(cat_res["available"]),
        forecast_run=forecast_run,
        insights=insights,
    )

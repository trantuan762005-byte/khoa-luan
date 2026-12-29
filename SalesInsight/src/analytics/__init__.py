"""Sales Analytics business rules, KPI calculations, and period growth engine (Phase 4)."""

from src.analytics.data_access import (
    apply_filters,
    get_region_column,
    inspect_analytics_capabilities,
    normalize_processed_dataframe,
    split_revenue_masks,
)
from src.analytics.dimension_analysis import (
    analyze_categories,
    analyze_customers,
    analyze_products,
    analyze_regions,
)
from src.analytics.kpi import KPISummary, calculate_kpis, compute_growth_pct
from src.analytics.revenue_analysis import (
    GRANULARITY_OPTIONS,
    aggregate_revenue_by_period,
    build_year_month_heatmap_pivot,
    compute_period_comparisons,
)

__all__ = [
    "GRANULARITY_OPTIONS",
    "KPISummary",
    "aggregate_revenue_by_period",
    "analyze_categories",
    "analyze_customers",
    "analyze_products",
    "analyze_regions",
    "apply_filters",
    "build_year_month_heatmap_pivot",
    "calculate_kpis",
    "compute_growth_pct",
    "compute_period_comparisons",
    "get_region_column",
    "inspect_analytics_capabilities",
    "normalize_processed_dataframe",
    "split_revenue_masks",
]

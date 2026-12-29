"""Real-data KPI computation engine for SalesInsight (Phase 4).

Explicit accounting definitions:
    - Cancelled invoices (IsCancelled or InvoiceNo prefix 'C') are EXCLUDED from
      Gross Revenue, Net Revenue, Total Orders, and AOV. They are reported separately
      in cancelled_rows / cancelled_value for transparency.
    - Gross Revenue = SUM(LineRevenue) over valid positive non-cancelled sales.
    - Return Value = SUM(ABS(LineRevenue)) over non-cancelled returns/negative lines.
    - Net Revenue = Gross Revenue - Return Value (primary revenue metric).
    - Total Orders = unique non-null InvoiceNo among valid sales (or line count if
      InvoiceNo column is absent, clearly disclosed in orders_definition).
    - Average Order Value (AOV) = Net Revenue / Total Orders (when Total Orders > 0).
    - Average Daily Revenue = Net Revenue / calendar_days_in_period.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from src.analytics.data_access import (
    _non_empty_mask,
    apply_filters,
    split_revenue_masks,
)


@dataclass
class KPISummary:
    """Strongly-typed KPI snapshot computed strictly from filtered Processed Data."""

    row_count: int = 0
    gross_revenue: float = 0.0
    return_value: float = 0.0
    net_revenue: float = 0.0
    return_rate_pct: Optional[float] = None
    total_orders: int = 0
    orders_definition: str = "UNIQUE_INVOICES"  # UNIQUE_INVOICES | LINE_ITEMS
    total_products_sold: float = 0.0
    gross_units_sold: float = 0.0
    returned_units: float = 0.0
    average_order_value: Optional[float] = None
    average_daily_revenue: Optional[float] = None
    active_trading_days: int = 0
    calendar_days: int = 0
    revenue_growth_pct: Optional[float] = None
    previous_period_revenue: Optional[float] = None
    growth_basis: str = "UNAVAILABLE"  # PREVIOUS_PERIOD | MOM | UNAVAILABLE
    growth_label: str = "Chưa đủ dữ liệu kỳ trước"
    cancelled_rows: int = 0
    cancelled_value: float = 0.0
    return_rows: int = 0
    date_start: Optional[str] = None
    date_end: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_growth_pct(current: float, previous: float) -> Optional[float]:
    """Safe percentage growth avoiding division-by-zero or misleading signs."""
    if previous <= 0:
        return None
    return round(((current - previous) / previous) * 100.0, 2)


def _compute_net_revenue(df: Any) -> float:
    if df is None or len(df) == 0:
        return 0.0
    sale_mask, return_mask, _ = split_revenue_masks(df)
    gross = float(df.loc[sale_mask, "LineRevenue"].clip(lower=0.0).sum())
    returns = float(df.loc[return_mask, "LineRevenue"].abs().sum())
    return gross - returns


def calculate_kpis(
    filtered_df: Any,
    full_df: Optional[Any] = None,
    filters: Optional[Dict[str, Any]] = None,
) -> KPISummary:
    """Calculate all Phase 4 KPIs with zero hardcoded values and strict reconciliation."""
    import pandas as pd

    if filtered_df is None or len(filtered_df) == 0:
        return KPISummary()

    sale_mask, return_mask, cancelled_mask = split_revenue_masks(filtered_df)
    sales_df = filtered_df.loc[sale_mask]
    returns_df = filtered_df.loc[return_mask]
    cancelled_df = filtered_df.loc[cancelled_mask]

    gross_revenue = round(float(sales_df["LineRevenue"].clip(lower=0.0).sum()), 2)
    return_value = round(float(returns_df["LineRevenue"].abs().sum()), 2)
    net_revenue = round(gross_revenue - return_value, 2)
    return_rate_pct = (
        round((return_value / gross_revenue) * 100.0, 2) if gross_revenue > 0 else None
    )

    cancelled_rows = int(len(cancelled_df))
    cancelled_value = round(float(cancelled_df["LineRevenue"].abs().sum()), 2)
    return_rows = int(len(returns_df))

    # Total Orders definition
    if "InvoiceNo" in filtered_df.columns and bool(_non_empty_mask(sales_df, "InvoiceNo").any()):
        valid_inv = sales_df.loc[_non_empty_mask(sales_df, "InvoiceNo"), "InvoiceNo"]
        total_orders = int(valid_inv.nunique())
        orders_definition = "UNIQUE_INVOICES"
    else:
        total_orders = int(len(sales_df))
        orders_definition = "LINE_ITEMS"

    # Units sold (net = gross positive units - returned units)
    gross_units = float(sales_df["Quantity"].clip(lower=0.0).sum()) if "Quantity" in sales_df.columns else 0.0
    returned_units = float(returns_df["Quantity"].abs().sum()) if "Quantity" in returns_df.columns else 0.0
    net_units = round(gross_units - returned_units, 2)

    aov = round(net_revenue / total_orders, 2) if total_orders > 0 else None

    # Date span & Average Daily Revenue
    active_trading_days = 0
    calendar_days = 0
    avg_daily_rev: Optional[float] = None
    date_start_str: Optional[str] = None
    date_end_str: Optional[str] = None

    if "InvoiceDate" in filtered_df.columns:
        valid_dates = pd.to_datetime(filtered_df["InvoiceDate"], errors="coerce").dropna()
        if not valid_dates.empty:
            min_day = valid_dates.min().floor("D")
            max_day = valid_dates.max().floor("D")
            date_start_str = min_day.strftime("%Y-%m-%d")
            date_end_str = max_day.strftime("%Y-%m-%d")
            calendar_days = max(1, int((max_day - min_day).days) + 1)
            active_trading_days = int(valid_dates.dt.floor("D").nunique())
            avg_daily_rev = round(net_revenue / calendar_days, 2)

    # Revenue Growth:
    # 1) If user narrowed a date range and full_df has prior window of same duration -> Previous Period
    # 2) Otherwise compare latest complete/active month vs previous month (MoM)
    growth_pct: Optional[float] = None
    prev_period_rev: Optional[float] = None
    growth_basis = "UNAVAILABLE"
    growth_label = "Chưa đủ dữ liệu kỳ trước"

    if (
        full_df is not None
        and len(full_df) > 0
        and date_start_str
        and date_end_str
        and filters
        and (filters.get("date_start") or filters.get("date_end"))
    ):
        cur_start = pd.to_datetime(date_start_str)
        cur_end = pd.to_datetime(date_end_str)
        prev_end = cur_start - pd.Timedelta(days=1)
        prev_start = prev_end - pd.Timedelta(days=calendar_days - 1)
        non_date_df = apply_filters(full_df, filters, include_date=False)
        if "InvoiceDate" in non_date_df.columns:
            prev_df = non_date_df[
                (non_date_df["InvoiceDate"] >= prev_start)
                & (non_date_df["InvoiceDate"] < prev_end + pd.Timedelta(days=1))
            ]
            if len(prev_df) > 0:
                prev_period_rev = round(_compute_net_revenue(prev_df), 2)
                growth_pct = compute_growth_pct(net_revenue, prev_period_rev)
                growth_basis = "PREVIOUS_PERIOD"
                growth_label = (
                    f"So với {prev_start.strftime('%Y-%m-%d')} → {prev_end.strftime('%Y-%m-%d')}"
                )

    if growth_basis == "UNAVAILABLE" and "InvoiceDate" in filtered_df.columns:
        non_cancelled = filtered_df.loc[~cancelled_mask].copy()
        valid_nc = non_cancelled[non_cancelled["InvoiceDate"].notna()]
        if not valid_nc.empty:
            valid_nc["__ym"] = valid_nc["InvoiceDate"].dt.to_period("M")
            monthly = valid_nc.groupby("__ym", sort=True)["LineRevenue"].sum()
            if len(monthly) >= 2:
                cur_m = float(monthly.iloc[-1])
                prev_m = float(monthly.iloc[-2])
                prev_period_rev = round(prev_m, 2)
                growth_pct = compute_growth_pct(cur_m, prev_m)
                growth_basis = "MOM"
                growth_label = f"MoM ({monthly.index[-1]} vs {monthly.index[-2]})"

    return KPISummary(
        row_count=int(len(filtered_df)),
        gross_revenue=gross_revenue,
        return_value=return_value,
        net_revenue=net_revenue,
        return_rate_pct=return_rate_pct,
        total_orders=total_orders,
        orders_definition=orders_definition,
        total_products_sold=net_units,
        gross_units_sold=round(gross_units, 2),
        returned_units=round(returned_units, 2),
        average_order_value=aov,
        average_daily_revenue=avg_daily_rev,
        active_trading_days=active_trading_days,
        calendar_days=calendar_days,
        revenue_growth_pct=growth_pct,
        previous_period_revenue=prev_period_rev,
        growth_basis=growth_basis,
        growth_label=growth_label,
        cancelled_rows=cancelled_rows,
        cancelled_value=cancelled_value,
        return_rows=return_rows,
        date_start=date_start_str,
        date_end=date_end_str,
    )

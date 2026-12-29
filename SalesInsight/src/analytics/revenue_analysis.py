"""Time-based Revenue Analysis & Period Comparisons (Phase 4).

Supports aggregation by Day, Week, Month, Quarter, and Year plus:
    - Month-over-Month (MoM)
    - Quarter-over-Quarter (QoQ)
    - Year-over-Year (YoY) when overlapping prior-year periods exist
    - Current Period vs Previous Period comparison table
    - Year x Month revenue heatmap pivot
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from src.analytics.data_access import _non_empty_mask, split_revenue_masks
from src.analytics.kpi import compute_growth_pct

GRANULARITY_OPTIONS: Dict[str, str] = {
    "daily": "Theo ngày (Daily)",
    "weekly": "Theo tuần (Weekly)",
    "monthly": "Theo tháng (Monthly)",
    "quarterly": "Theo quý (Quarterly)",
    "yearly": "Theo năm (Yearly)",
}


def aggregate_revenue_by_period(df: Any, granularity: str = "monthly") -> Any:
    """Aggregate Gross, Return, Net Revenue, Orders, Quantity, AOV, and Growth by period.

    Excludes cancelled invoices cleanly to prevent double counting or revenue inflation.
    """
    import pandas as pd

    empty_cols = [
        "Period",
        "PeriodStart",
        "GrossRevenue",
        "ReturnValue",
        "NetRevenue",
        "Orders",
        "Quantity",
        "AOV",
        "PrevNetRevenue",
        "GrowthPct",
    ]
    if df is None or len(df) == 0 or "InvoiceDate" not in df.columns:
        return pd.DataFrame(columns=empty_cols)

    gran = granularity.lower().strip()
    if gran not in GRANULARITY_OPTIONS:
        raise ValueError(f"Unsupported granularity: {granularity}")

    work = df[df["InvoiceDate"].notna()].copy()
    if len(work) == 0:
        return pd.DataFrame(columns=empty_cols)

    sale_mask, return_mask, cancelled_mask = split_revenue_masks(work)
    work = work.assign(
        __is_sale=sale_mask,
        __is_return=return_mask,
        __is_cancelled=cancelled_mask,
    )
    work = work.loc[~work["__is_cancelled"]].copy()
    if len(work) == 0:
        return pd.DataFrame(columns=empty_cols)

    dt = work["InvoiceDate"]
    if gran == "daily":
        work["PeriodStart"] = dt.dt.floor("D")
        work["Period"] = work["PeriodStart"].dt.strftime("%Y-%m-%d")
    elif gran == "weekly":
        work["PeriodStart"] = dt.dt.to_period("W").apply(lambda p: p.start_time)
        work["Period"] = work["PeriodStart"].dt.strftime("%Y-%m-%d")
    elif gran == "monthly":
        work["PeriodStart"] = dt.dt.to_period("M").dt.to_timestamp()
        work["Period"] = work["PeriodStart"].dt.strftime("%Y-%m")
    elif gran == "quarterly":
        p = dt.dt.to_period("Q")
        work["PeriodStart"] = p.dt.to_timestamp()
        work["Period"] = p.astype(str)
    else:  # yearly
        work["PeriodStart"] = dt.dt.to_period("Y").dt.to_timestamp()
        work["Period"] = dt.dt.year.astype(str)

    work["__gross"] = work["LineRevenue"].where(work["__is_sale"], 0.0).clip(lower=0.0)
    work["__return"] = work["LineRevenue"].where(work["__is_return"], 0.0).abs()
    work["__net"] = work["__gross"] - work["__return"]
    work["__qty"] = work["Quantity"].where(work["__is_sale"], 0.0).clip(lower=0.0) - work["Quantity"].where(work["__is_return"], 0.0).abs()

    has_inv = "InvoiceNo" in work.columns and bool(_non_empty_mask(work.loc[work["__is_sale"]], "InvoiceNo").any())
    if has_inv:
        work["__order_key"] = work["InvoiceNo"].where(work["__is_sale"], pd.NA)
        agg = (
            work.groupby(["PeriodStart", "Period"], as_index=False, sort=True)
            .agg(
                GrossRevenue=("__gross", "sum"),
                ReturnValue=("__return", "sum"),
                NetRevenue=("__net", "sum"),
                Orders=("__order_key", "nunique"),
                Quantity=("__qty", "sum"),
            )
        )
    else:
        work["__order_flag"] = work["__is_sale"].astype(int)
        agg = (
            work.groupby(["PeriodStart", "Period"], as_index=False, sort=True)
            .agg(
                GrossRevenue=("__gross", "sum"),
                ReturnValue=("__return", "sum"),
                NetRevenue=("__net", "sum"),
                Orders=("__order_flag", "sum"),
                Quantity=("__qty", "sum"),
            )
        )

    agg = agg.sort_values("PeriodStart").reset_index(drop=True)
    agg["GrossRevenue"] = agg["GrossRevenue"].round(2)
    agg["ReturnValue"] = agg["ReturnValue"].round(2)
    agg["NetRevenue"] = agg["NetRevenue"].round(2)
    agg["Quantity"] = agg["Quantity"].round(2)
    agg["AOV"] = [
        round(net / orders, 2) if orders > 0 else None
        for net, orders in zip(agg["NetRevenue"], agg["Orders"])
    ]
    agg["PrevNetRevenue"] = agg["NetRevenue"].shift(1)
    agg["GrowthPct"] = [
        compute_growth_pct(cur, prev) if pd.notna(prev) else None
        for cur, prev in zip(agg["NetRevenue"], agg["PrevNetRevenue"])
    ]
    return agg


def compute_period_comparisons(df: Any) -> Dict[str, Any]:
    """Compute MoM, QoQ, and YoY summary metrics from actual aggregated periods."""
    import pandas as pd

    monthly = aggregate_revenue_by_period(df, "monthly")
    quarterly = aggregate_revenue_by_period(df, "quarterly")
    yearly = aggregate_revenue_by_period(df, "yearly")

    def _latest_delta(agg_df: Any, label: str) -> Dict[str, Any]:
        if len(agg_df) < 2:
            return {
                "available": False,
                "label": label,
                "current_period": str(agg_df.iloc[-1]["Period"]) if len(agg_df) == 1 else None,
                "previous_period": None,
                "current_revenue": float(agg_df.iloc[-1]["NetRevenue"]) if len(agg_df) == 1 else None,
                "previous_revenue": None,
                "delta_abs": None,
                "growth_pct": None,
            }
        cur = agg_df.iloc[-1]
        prev = agg_df.iloc[-2]
        cur_val = float(cur["NetRevenue"])
        prev_val = float(prev["NetRevenue"])
        return {
            "available": True,
            "label": label,
            "current_period": str(cur["Period"]),
            "previous_period": str(prev["Period"]),
            "current_revenue": round(cur_val, 2),
            "previous_revenue": round(prev_val, 2),
            "delta_abs": round(cur_val - prev_val, 2),
            "growth_pct": compute_growth_pct(cur_val, prev_val),
        }

    # Exact same-month YoY when >= 13 months covering same calendar month in previous year
    yoy_same_month: Optional[Dict[str, Any]] = None
    if len(monthly) >= 2:
        last_row = monthly.iloc[-1]
        target_start = pd.to_datetime(last_row["PeriodStart"]) - pd.DateOffset(years=1)
        prev_match = monthly[pd.to_datetime(monthly["PeriodStart"]) == target_start]
        if not prev_match.empty:
            prev_row = prev_match.iloc[-1]
            cur_val = float(last_row["NetRevenue"])
            prev_val = float(prev_row["NetRevenue"])
            yoy_same_month = {
                "available": True,
                "label": "YoY (Cùng tháng năm trước)",
                "current_period": str(last_row["Period"]),
                "previous_period": str(prev_row["Period"]),
                "current_revenue": round(cur_val, 2),
                "previous_revenue": round(prev_val, 2),
                "delta_abs": round(cur_val - prev_val, 2),
                "growth_pct": compute_growth_pct(cur_val, prev_val),
            }

    return {
        "mom": _latest_delta(monthly, "MoM (Tháng gần nhất vs tháng trước)"),
        "qoq": _latest_delta(quarterly, "QoQ (Quý gần nhất vs quý trước)"),
        "yoy_annual": _latest_delta(yearly, "YoY (Năm gần nhất vs năm trước)"),
        "yoy_same_month": yoy_same_month,
    }


def build_year_month_heatmap_pivot(df: Any) -> Any:
    """Create Year x Month Net Revenue matrix for Plotly Heatmap (excludes cancelled)."""
    import pandas as pd

    if df is None or len(df) == 0 or "InvoiceDate" not in df.columns:
        return pd.DataFrame()

    work = df[df["InvoiceDate"].notna()].copy()
    sale_mask, return_mask, cancelled_mask = split_revenue_masks(work)
    work = work.assign(__is_sale=sale_mask, __is_return=return_mask, __is_cancelled=cancelled_mask)
    work = work.loc[~work["__is_cancelled"]].copy()
    if len(work) == 0:
        return pd.DataFrame()

    work["__net"] = (
        work["LineRevenue"].where(work["__is_sale"], 0.0).clip(lower=0.0)
        - work["LineRevenue"].where(work["__is_return"], 0.0).abs()
    )
    work["__year"] = work["InvoiceDate"].dt.year
    work["__month"] = work["InvoiceDate"].dt.month
    pivot = work.pivot_table(
        index="__year",
        columns="__month",
        values="__net",
        aggfunc="sum",
        fill_value=0.0,
    ).round(2)
    pivot = pivot.reindex(columns=sorted(pivot.columns))
    pivot.index.name = "Year"
    pivot.columns.name = "Month"
    return pivot

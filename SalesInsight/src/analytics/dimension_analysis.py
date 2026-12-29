"""Product, Category, Regional, and Customer Analytics engines (Phase 4).

Strictly computes Net Revenue (excluding cancelled orders and avoiding double
counting) and gracefully returns None/empty metadata when optional columns
(Category, Country/Region, CustomerID) are missing.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from src.analytics.data_access import (
    _non_empty_mask,
    get_region_column,
    split_revenue_masks,
)
from src.analytics.kpi import compute_growth_pct


def _prepare_non_cancelled(df: Any) -> Any:
    """Attach clean __net, __gross, __return, __qty, __order_key columns excluding cancelled."""
    import pandas as pd

    if df is None or len(df) == 0:
        return pd.DataFrame()

    sale_mask, return_mask, cancelled_mask = split_revenue_masks(df)
    work = df.copy()
    work["__is_sale"] = sale_mask
    work["__is_return"] = return_mask
    work["__is_cancelled"] = cancelled_mask
    work = work.loc[~work["__is_cancelled"]].copy()
    if len(work) == 0:
        return work

    work["__gross"] = work["LineRevenue"].where(work["__is_sale"], 0.0).clip(lower=0.0)
    work["__return"] = work["LineRevenue"].where(work["__is_return"], 0.0).abs()
    work["__net"] = work["__gross"] - work["__return"]
    work["__qty"] = (
        work["Quantity"].where(work["__is_sale"], 0.0).clip(lower=0.0)
        - work["Quantity"].where(work["__is_return"], 0.0).abs()
    )
    has_inv = "InvoiceNo" in work.columns and bool(_non_empty_mask(work.loc[work["__is_sale"]], "InvoiceNo").any())
    if has_inv:
        work["__order_key"] = work["InvoiceNo"].where(work["__is_sale"], pd.NA)
        work["__order_agg"] = "nunique"
    else:
        work["__order_key"] = work["__is_sale"].astype(int)
        work["__order_agg"] = "sum"
    return work


def _attach_period_growth(work: Any, group_col: str, summary_df: Any) -> Any:
    """Compare each group's latest half (or latest month) vs preceding period safely."""
    import pandas as pd

    if len(summary_df) == 0 or "InvoiceDate" not in work.columns:
        summary_df["PreviousPeriodRevenue"] = None
        summary_df["RevenueDelta"] = None
        summary_df["GrowthPct"] = None
        return summary_df

    dated = work[work["InvoiceDate"].notna()].copy()
    if dated.empty:
        summary_df["PreviousPeriodRevenue"] = None
        summary_df["RevenueDelta"] = None
        summary_df["GrowthPct"] = None
        return summary_df

    months = sorted(dated["InvoiceDate"].dt.to_period("M").unique())
    if len(months) >= 2:
        midpoint = months[len(months) // 2]
        cur_mask = dated["InvoiceDate"].dt.to_period("M") >= midpoint
        prev_mask = ~cur_mask
        cur_rev = dated.loc[cur_mask].groupby(group_col)["__net"].sum()
        prev_rev = dated.loc[prev_mask].groupby(group_col)["__net"].sum()
    else:
        min_d = dated["InvoiceDate"].min().floor("D")
        max_d = dated["InvoiceDate"].max().floor("D")
        span_days = int((max_d - min_d).days)
        if span_days < 1:
            summary_df["PreviousPeriodRevenue"] = None
            summary_df["RevenueDelta"] = None
            summary_df["GrowthPct"] = None
            return summary_df
        mid_date = min_d + pd.Timedelta(days=max(1, span_days // 2))
        cur_rev = dated.loc[dated["InvoiceDate"] >= mid_date].groupby(group_col)["__net"].sum()
        prev_rev = dated.loc[dated["InvoiceDate"] < mid_date].groupby(group_col)["__net"].sum()

    prev_vals = []
    deltas = []
    growths = []
    for key in summary_df[group_col]:
        c = float(cur_rev.get(key, 0.0))
        p = float(prev_rev.get(key, 0.0))
        prev_vals.append(round(p, 2))
        deltas.append(round(c - p, 2))
        growths.append(compute_growth_pct(c, p))

    summary_df["PreviousPeriodRevenue"] = prev_vals
    summary_df["RevenueDelta"] = deltas
    summary_df["GrowthPct"] = growths
    return summary_df


def _group_dimension(work: Any, group_col: str, extra_category: bool = False) -> Any:
    import pandas as pd

    if len(work) == 0 or group_col not in work.columns:
        return pd.DataFrame()

    valid = work[_non_empty_mask(work, group_col)].copy()
    if len(valid) == 0:
        return pd.DataFrame()

    order_agg = "nunique" if "InvoiceNo" in valid.columns and bool(_non_empty_mask(valid.loc[valid["__is_sale"]], "InvoiceNo").any()) else "sum"

    agg_dict: Dict[str, Tuple[str, str]] = {
        "GrossRevenue": ("__gross", "sum"),
        "ReturnValue": ("__return", "sum"),
        "NetRevenue": ("__net", "sum"),
        "Quantity": ("__qty", "sum"),
        "Orders": ("__order_key", order_agg),
    }
    if extra_category and "Category" in valid.columns and bool(_non_empty_mask(valid, "Category").any()):
        # Mode/primary category per product for display & hierarchy
        primary_cat = (
            valid[_non_empty_mask(valid, "Category")]
            .groupby(group_col)["Category"]
            .agg(lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0])
        )
    else:
        primary_cat = None

    summary = valid.groupby(group_col, as_index=False).agg(**agg_dict)
    if primary_cat is not None:
        summary["Category"] = summary[group_col].map(primary_cat).fillna("Uncategorized")

    summary["GrossRevenue"] = summary["GrossRevenue"].round(2)
    summary["ReturnValue"] = summary["ReturnValue"].round(2)
    summary["NetRevenue"] = summary["NetRevenue"].round(2)
    summary["Quantity"] = summary["Quantity"].round(2)

    total_net = float(summary["NetRevenue"].sum())
    if total_net > 0:
        summary["ContributionPct"] = ((summary["NetRevenue"] / total_net) * 100.0).round(2)
    else:
        summary["ContributionPct"] = 0.0

    summary = summary.sort_values("NetRevenue", ascending=False).reset_index(drop=True)
    summary["Rank"] = summary.index + 1
    summary["CumulativeSharePct"] = summary["ContributionPct"].cumsum().round(2).clip(upper=100.0)
    summary = _attach_period_growth(valid, group_col, summary)
    return summary


def analyze_products(df: Any, top_n: int = 10) -> Dict[str, Any]:
    """Compute Product Performance: Top by Revenue/Qty, Increasing, Declining, Contribution."""
    import pandas as pd

    work = _prepare_non_cancelled(df)
    if len(work) == 0 or "Product" not in work.columns or not bool(_non_empty_mask(work, "Product").any()):
        empty = pd.DataFrame()
        return {
            "available": False,
            "summary": empty,
            "top_by_revenue": empty,
            "top_by_quantity": empty,
            "increasing": empty,
            "declining": empty,
        }

    summary = _group_dimension(work, "Product", extra_category=True)
    top_rev = summary.head(top_n).reset_index(drop=True)
    top_qty = summary.sort_values("Quantity", ascending=False).head(top_n).reset_index(drop=True)

    with_delta = summary[summary["RevenueDelta"].notna()].copy()
    increasing = (
        with_delta[with_delta["RevenueDelta"] > 0]
        .sort_values("RevenueDelta", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )
    declining = (
        with_delta[with_delta["RevenueDelta"] < 0]
        .sort_values("RevenueDelta", ascending=True)
        .head(top_n)
        .reset_index(drop=True)
    )

    return {
        "available": True,
        "summary": summary,
        "top_by_revenue": top_rev,
        "top_by_quantity": top_qty,
        "increasing": increasing,
        "declining": declining,
    }


def analyze_categories(df: Any) -> Dict[str, Any]:
    """Compute Category Performance (honestly unavailable when Category column is missing)."""
    import pandas as pd

    work = _prepare_non_cancelled(df)
    if len(work) == 0 or "Category" not in work.columns or not bool(_non_empty_mask(work, "Category").any()):
        return {
            "available": False,
            "reason": "Bộ dữ liệu hiện tại không có cột Category (danh mục sản phẩm).",
            "summary": pd.DataFrame(),
            "hierarchy": pd.DataFrame(),
        }

    summary = _group_dimension(work, "Category")
    # Build Category -> Product hierarchy for Plotly Treemap (positive net revenue only)
    hier = pd.DataFrame()
    if "Product" in work.columns and bool(_non_empty_mask(work, "Product").any()):
        valid_h = work[_non_empty_mask(work, "Category") & _non_empty_mask(work, "Product")]
        if len(valid_h) > 0:
            hier = (
                valid_h.groupby(["Category", "Product"], as_index=False)
                .agg(NetRevenue=("__net", "sum"), Quantity=("__qty", "sum"))
            )
            hier["NetRevenue"] = hier["NetRevenue"].round(2)
            hier = hier[hier["NetRevenue"] > 0].sort_values("NetRevenue", ascending=False).reset_index(drop=True)

    return {
        "available": True,
        "reason": "",
        "summary": summary,
        "hierarchy": hier,
    }


def analyze_regions(df: Any) -> Dict[str, Any]:
    """Compute Regional Performance using Country/Region (gracefully hidden if absent)."""
    import pandas as pd

    reg_col = get_region_column(df)
    work = _prepare_non_cancelled(df)
    if reg_col is None or len(work) == 0 or reg_col not in work.columns:
        return {
            "available": False,
            "region_column": None,
            "reason": "Bộ dữ liệu hiện tại không có cột Country hoặc Region.",
            "summary": pd.DataFrame(),
        }

    summary = _group_dimension(work, reg_col)
    if reg_col != "Region":
        summary = summary.rename(columns={reg_col: "Region"})
    return {
        "available": True,
        "region_column": reg_col,
        "reason": "",
        "summary": summary,
    }


def analyze_customers(df: Any, top_n: int = 10) -> Dict[str, Any]:
    """Compute Customer Analysis strictly from CustomerID (no inferred demographics)."""
    import pandas as pd

    work = _prepare_non_cancelled(df)
    if len(work) == 0 or "CustomerID" not in work.columns or not bool(_non_empty_mask(work, "CustomerID").any()):
        return {
            "available": False,
            "reason": "Bộ dữ liệu hiện tại không có cột CustomerID để phân tích khách hàng.",
            "unique_customers": 0,
            "revenue_per_customer": None,
            "avg_frequency": None,
            "repeat_customer_rate_pct": None,
            "top_customers": pd.DataFrame(),
            "summary": pd.DataFrame(),
        }

    valid = work[_non_empty_mask(work, "CustomerID")].copy()
    has_inv = "InvoiceNo" in valid.columns and bool(_non_empty_mask(valid.loc[valid["__is_sale"]], "InvoiceNo").any())
    order_agg = "nunique" if has_inv else "sum"

    summary = valid.groupby("CustomerID", as_index=False).agg(
        GrossRevenue=("__gross", "sum"),
        ReturnValue=("__return", "sum"),
        NetRevenue=("__net", "sum"),
        Orders=("__order_key", order_agg),
        Quantity=("__qty", "sum"),
    )
    summary["GrossRevenue"] = summary["GrossRevenue"].round(2)
    summary["ReturnValue"] = summary["ReturnValue"].round(2)
    summary["NetRevenue"] = summary["NetRevenue"].round(2)
    summary["Quantity"] = summary["Quantity"].round(2)

    total_net = float(summary["NetRevenue"].sum())
    summary["ContributionPct"] = (
        ((summary["NetRevenue"] / total_net) * 100.0).round(2) if total_net > 0 else 0.0
    )
    summary["AvgOrderValue"] = [
        round(net / orders, 2) if orders > 0 else None
        for net, orders in zip(summary["NetRevenue"], summary["Orders"])
    ]
    summary = summary.sort_values("NetRevenue", ascending=False).reset_index(drop=True)
    summary["Rank"] = summary.index + 1

    unique_customers = int(len(summary))
    rev_per_customer = round(total_net / unique_customers, 2) if unique_customers > 0 else None
    avg_freq = round(float(summary["Orders"].mean()), 2) if unique_customers > 0 else None
    repeat_count = int((summary["Orders"] >= 2).sum())
    repeat_rate = round((repeat_count / unique_customers) * 100.0, 2) if unique_customers > 0 else None

    return {
        "available": True,
        "reason": "",
        "unique_customers": unique_customers,
        "revenue_per_customer": rev_per_customer,
        "avg_frequency": avg_freq,
        "repeat_customer_rate_pct": repeat_rate,
        "top_customers": summary.head(top_n).reset_index(drop=True),
        "summary": summary,
    }

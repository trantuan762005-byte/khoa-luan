"""Processed Data normalization, capability inspection, and unified filtering (Phase 4).

All analytics modules consume normalized DataFrames from this helper so date
parsing, boolean classification, cancellation exclusion, and filter logic stay
100% consistent across Overview Dashboard and Sales Analytics.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


def _to_bool_series(series: Any, length: int) -> Any:
    """Safely convert CSV-reloaded bool/str/int columns into clean boolean Series."""
    import pandas as pd

    if series is None:
        return pd.Series(False, index=range(length), dtype=bool)
    if str(series.dtype) == "bool":
        return series.fillna(False).astype(bool)
    lowered = series.astype(str).str.strip().str.lower()
    return lowered.isin({"true", "1", "yes", "y", "t"})


def _non_empty_mask(df: Any, col: str) -> Any:
    import pandas as pd

    if col not in df.columns:
        return pd.Series(False, index=df.index, dtype=bool)
    s = df[col]
    cleaned = s.astype(str).str.strip()
    return s.notna() & (cleaned != "") & (~cleaned.str.lower().isin({"nan", "none", "nat"}))


def normalize_processed_dataframe(raw_processed_df: Any) -> Any:
    """Return a clean analysis-ready copy of Processed Data with normalized columns.

    Standardizes:
        - InvoiceDate (datetime64[ns])
        - Quantity, UnitPrice, LineRevenue (numeric float)
        - IsCancelled, IsReturn, IsOutlier (bool)
        - Year, Month, Quarter, YearMonth, WeekStart, DateDay
    """
    import pandas as pd

    if raw_processed_df is None or len(raw_processed_df) == 0:
        return pd.DataFrame() if raw_processed_df is None else raw_processed_df.copy(deep=True)

    df = raw_processed_df.copy(deep=True).reset_index(drop=True)

    # Numeric coercion
    for num_col in ("Quantity", "UnitPrice"):
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce").fillna(0.0)
        else:
            df[num_col] = 0.0

    # LineRevenue always reconciles to Quantity * UnitPrice if missing/invalid
    if "LineRevenue" in df.columns:
        df["LineRevenue"] = pd.to_numeric(df["LineRevenue"], errors="coerce")
        missing_rev = df["LineRevenue"].isna()
        if bool(missing_rev.any()):
            df.loc[missing_rev, "LineRevenue"] = (
                df.loc[missing_rev, "Quantity"] * df.loc[missing_rev, "UnitPrice"]
            )
    else:
        df["LineRevenue"] = df["Quantity"] * df["UnitPrice"]
    df["LineRevenue"] = df["LineRevenue"].fillna(0.0).astype(float)

    # Unified datetime normalization (timezone-naive consistent calendar)
    if "InvoiceDate" in df.columns:
        dt = pd.to_datetime(df["InvoiceDate"], errors="coerce")
        if getattr(dt.dt, "tz", None) is not None:
            dt = dt.dt.tz_convert(None)
        df["InvoiceDate"] = dt
        df["Year"] = dt.dt.year
        df["Month"] = dt.dt.month
        df["Quarter"] = dt.dt.quarter
        df["YearMonth"] = dt.dt.strftime("%Y-%m")
        df["MonthStart"] = dt.dt.to_period("M").dt.to_timestamp()
        df["QuarterLabel"] = dt.dt.year.astype("Int64").astype(str) + "-Q" + dt.dt.quarter.astype("Int64").astype(str)
        df.loc[dt.isna(), "QuarterLabel"] = pd.NA
        df["DateDay"] = dt.dt.floor("D")
        df["WeekStart"] = dt.dt.to_period("W").apply(lambda p: p.start_time if pd.notna(p) else pd.NaT)
    else:
        df["InvoiceDate"] = pd.NaT

    # Classification flags (handle CSV round-trip safely)
    n = len(df)
    if "IsCancelled" in df.columns:
        is_cancelled = _to_bool_series(df["IsCancelled"], n)
    else:
        is_cancelled = pd.Series(False, index=df.index, dtype=bool)

    # Re-verify InvoiceNo prefix 'C' to guarantee cancelled invoices never enter revenue
    if "InvoiceNo" in df.columns:
        inv_str = df["InvoiceNo"].fillna("").astype(str).str.strip().str.upper()
        is_cancelled = is_cancelled | inv_str.str.startswith("C")
    df["IsCancelled"] = is_cancelled.astype(bool)

    if "IsReturn" in df.columns:
        is_return = _to_bool_series(df["IsReturn"], n)
    else:
        is_return = pd.Series(False, index=df.index, dtype=bool)

    # Non-cancelled negative quantities or negative line revenues count as returns
    df["IsReturn"] = (is_return | df["IsCancelled"] | (df["Quantity"] < 0) | (df["LineRevenue"] < 0)).astype(bool)

    if "IsOutlier" in df.columns:
        df["IsOutlier"] = _to_bool_series(df["IsOutlier"], n).astype(bool)
    else:
        df["IsOutlier"] = False

    # Normalize key text columns without mutating missing values into "nan"
    for text_col in ("Product", "Category", "Country", "CustomerID", "InvoiceNo"):
        if text_col in df.columns:
            mask = _non_empty_mask(df, text_col)
            df[text_col] = df[text_col].where(mask, pd.NA)
            df.loc[mask, text_col] = df.loc[mask, text_col].astype(str).str.strip()

    return df


def inspect_analytics_capabilities(df: Any) -> Dict[str, bool]:
    """Detect which analytical dimensions actually exist in the dataset."""
    if df is None or len(df) == 0:
        return {
            "has_data": False,
            "has_dates": False,
            "has_product": False,
            "has_category": False,
            "has_region": False,
            "has_customer": False,
            "has_invoice_no": False,
        }

    # Check both Category/Country and Region alias safely
    has_region = bool(_non_empty_mask(df, "Country").any()) or bool(_non_empty_mask(df, "Region").any())
    return {
        "has_data": True,
        "has_dates": "InvoiceDate" in df.columns and bool(df["InvoiceDate"].notna().any()),
        "has_product": bool(_non_empty_mask(df, "Product").any()),
        "has_category": bool(_non_empty_mask(df, "Category").any()),
        "has_region": has_region,
        "has_customer": bool(_non_empty_mask(df, "CustomerID").any()),
        "has_invoice_no": bool(_non_empty_mask(df, "InvoiceNo").any()),
    }


def get_region_column(df: Any) -> Optional[str]:
    """Return the active geographic column name ('Country' or 'Region'), if present."""
    if df is None or len(df) == 0:
        return None
    if "Country" in df.columns and bool(_non_empty_mask(df, "Country").any()):
        return "Country"
    if "Region" in df.columns and bool(_non_empty_mask(df, "Region").any()):
        return "Region"
    return None


def split_revenue_masks(df: Any) -> Tuple[Any, Any, Any]:
    """Partition DataFrame rows into mutually exclusive masks to prevent double counting.

    Returns:
        (sale_mask, return_mask, cancelled_mask)
        - cancelled_mask: Cancelled invoices (excluded from Gross & Net Revenue)
        - return_mask: Non-cancelled returns / credit notes (deducted from Gross to yield Net)
        - sale_mask: Valid positive non-cancelled sales lines
    """
    import pandas as pd

    if df is None or len(df) == 0:
        empty = pd.Series([], dtype=bool)
        return empty, empty, empty

    cancelled_mask = _to_bool_series(df.get("IsCancelled"), len(df))
    cancelled_mask.index = df.index

    if "InvoiceNo" in df.columns:
        inv_upper = df["InvoiceNo"].fillna("").astype(str).str.strip().str.upper()
        cancelled_mask = cancelled_mask | inv_upper.str.startswith("C")

    is_return = _to_bool_series(df.get("IsReturn"), len(df))
    is_return.index = df.index
    qty_neg = pd.to_numeric(df.get("Quantity", 0), errors="coerce").fillna(0.0) < 0
    rev_neg = pd.to_numeric(df.get("LineRevenue", 0), errors="coerce").fillna(0.0) < 0

    return_mask = (~cancelled_mask) & (is_return | qty_neg | rev_neg)
    sale_mask = (~cancelled_mask) & (~return_mask)
    return sale_mask, return_mask, cancelled_mask


def apply_filters(
    df: Any,
    filters: Optional[Dict[str, Any]] = None,
    *,
    drilldown_category: Optional[str] = None,
    drilldown_product: Optional[str] = None,
    include_date: bool = True,
) -> Any:
    """Apply synchronized cross-page filters and optional drill-down consistently."""
    import pandas as pd

    if df is None or len(df) == 0:
        return df.copy() if df is not None else pd.DataFrame()

    filtered = df.copy()
    f = filters or {}

    if include_date and "InvoiceDate" in filtered.columns:
        date_start = f.get("date_start")
        date_end = f.get("date_end")
        if date_start:
            start_ts = pd.to_datetime(date_start, errors="coerce")
            if pd.notna(start_ts):
                filtered = filtered[filtered["InvoiceDate"] >= start_ts.floor("D")]
        if date_end:
            end_ts = pd.to_datetime(date_end, errors="coerce")
            if pd.notna(end_ts):
                # Inclusive through end of selected date
                filtered = filtered[filtered["InvoiceDate"] < end_ts.floor("D") + pd.Timedelta(days=1)]

    categories: List[str] = list(f.get("categories") or [])
    if categories and "Category" in filtered.columns:
        filtered = filtered[filtered["Category"].isin(categories)]

    regions: List[str] = list(f.get("regions") or [])
    reg_col = get_region_column(filtered)
    if regions and reg_col is not None:
        filtered = filtered[filtered[reg_col].isin(regions)]

    products: List[str] = list(f.get("products") or [])
    if products and "Product" in filtered.columns:
        filtered = filtered[filtered["Product"].isin(products)]

    if drilldown_category and "Category" in filtered.columns:
        filtered = filtered[filtered["Category"] == drilldown_category]
    if drilldown_product and "Product" in filtered.columns:
        filtered = filtered[filtered["Product"] == drilldown_product]

    return filtered.reset_index(drop=True)

"""Data Transformer creating analytical dimensions and revenue metrics (Phase 3)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


def transform_processed_dataframe(cleaned_df: Any) -> Tuple[Any, Dict[str, Any]]:
    """Transform a cleaned canonical DataFrame into analysis-ready Processed Data.

    Adds:
        - LineRevenue (= Quantity * UnitPrice)
        - Calendar dimensions (Year, Month, Quarter, YearMonth, MonthStart, DayOfWeek, IsWeekend)
    Returns:
        (processed_df, metadata_summary)
    """
    import pandas as pd

    df = cleaned_df.copy(deep=True)

    # Core revenue metric
    if "Quantity" in df.columns and "UnitPrice" in df.columns:
        df["LineRevenue"] = (df["Quantity"].fillna(0) * df["UnitPrice"].fillna(0)).round(4)
    else:
        df["LineRevenue"] = 0.0

    # Time dimensions
    date_start: Optional[str] = None
    date_end: Optional[str] = None
    month_count = 0

    if "InvoiceDate" in df.columns:
        dt = pd.to_datetime(df["InvoiceDate"], errors="coerce")
        df["InvoiceDate"] = dt
        df["Year"] = dt.dt.year
        df["Month"] = dt.dt.month
        df["Quarter"] = dt.dt.quarter
        df["YearMonth"] = dt.dt.strftime("%Y-%m")
        df["MonthStart"] = dt.dt.to_period("M").dt.to_timestamp()
        df["DayOfWeek"] = dt.dt.day_name()
        df["IsWeekend"] = dt.dt.dayofweek.isin([5, 6])

        valid_dt = dt.dropna()
        if not valid_dt.empty:
            date_start = valid_dt.min().strftime("%Y-%m-%d")
            date_end = valid_dt.max().strftime("%Y-%m-%d")
            month_count = int(valid_dt.dt.to_period("M").nunique())

    def _sorted_unique(col: str, limit: int = 200) -> List[str]:
        if col not in df.columns:
            return []
        vals = (
            df[col]
            .dropna()
            .astype(str)
            .str.strip()
        )
        vals = vals[(vals != "") & (vals.str.lower() != "nan")]
        return sorted(vals.unique().tolist())[:limit]

    has_category = "Category" in df.columns and bool(df["Category"].notna().any())
    has_region = "Country" in df.columns and bool(df["Country"].notna().any())
    has_customer = "CustomerID" in df.columns and bool(df["CustomerID"].notna().any())
    has_invoice_no = "InvoiceNo" in df.columns and bool(df["InvoiceNo"].notna().any())
    has_stock_code = "StockCode" in df.columns and bool(df["StockCode"].notna().any())

    meta_summary: Dict[str, Any] = {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "date_start": date_start,
        "date_end": date_end,
        "month_count": month_count,
        "has_category": has_category,
        "has_region": has_region,
        "has_customer": has_customer,
        "has_invoice_no": has_invoice_no,
        "has_stock_code": has_stock_code,
        "categories": _sorted_unique("Category"),
        "regions": _sorted_unique("Country"),
        "products": _sorted_unique("Product"),
        "total_line_revenue": round(float(df["LineRevenue"].sum()), 2) if "LineRevenue" in df.columns else 0.0,
    }

    return df, meta_summary

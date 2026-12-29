"""Phase 4 pytest suite covering KPI reconciliation, aggregations, growth, drill-down, and missing optional fields."""

from __future__ import annotations

import pandas as pd
import pytest

from src.analytics import (
    aggregate_revenue_by_period,
    analyze_categories,
    analyze_customers,
    analyze_products,
    analyze_regions,
    apply_filters,
    build_year_month_heatmap_pivot,
    calculate_kpis,
    compute_growth_pct,
    compute_period_comparisons,
    inspect_analytics_capabilities,
    normalize_processed_dataframe,
)


def _sample_processed_df() -> pd.DataFrame:
    return normalize_processed_dataframe(
        pd.DataFrame(
            [
                # Month 1 (2024-01): 2 valid sales + 1 return + 1 cancelled invoice (MUST be excluded!)
                {"InvoiceNo": "INV-01", "InvoiceDate": "2024-01-05", "Product": "Alpha", "Category": "Electronics", "Country": "Vietnam", "CustomerID": "C1", "Quantity": 2, "UnitPrice": 50.0, "IsCancelled": False, "IsReturn": False},
                {"InvoiceNo": "INV-01", "InvoiceDate": "2024-01-05", "Product": "Beta", "Category": "Home", "Country": "Vietnam", "CustomerID": "C1", "Quantity": 1, "UnitPrice": 100.0, "IsCancelled": False, "IsReturn": False},
                {"InvoiceNo": "RET-01", "InvoiceDate": "2024-01-10", "Product": "Alpha", "Category": "Electronics", "Country": "Vietnam", "CustomerID": "C1", "Quantity": -1, "UnitPrice": 50.0, "IsCancelled": False, "IsReturn": True},
                {"InvoiceNo": "C999", "InvoiceDate": "2024-01-12", "Product": "Alpha", "Category": "Electronics", "Country": "Vietnam", "CustomerID": "C9", "Quantity": -5, "UnitPrice": 50.0, "IsCancelled": True, "IsReturn": True},
                # Month 2 (2024-02): higher sales
                {"InvoiceNo": "INV-02", "InvoiceDate": "2024-02-02", "Product": "Alpha", "Category": "Electronics", "Country": "Thailand", "CustomerID": "C2", "Quantity": 5, "UnitPrice": 50.0, "IsCancelled": False, "IsReturn": False},
                {"InvoiceNo": "INV-03", "InvoiceDate": "2024-02-15", "Product": "Gamma", "Category": "Home", "Country": "Vietnam", "CustomerID": "C1", "Quantity": 2, "UnitPrice": 40.0, "IsCancelled": False, "IsReturn": False},
                # Year 2 (2025-01): enables YoY same-month comparison
                {"InvoiceNo": "INV-04", "InvoiceDate": "2025-01-08", "Product": "Alpha", "Category": "Electronics", "Country": "Vietnam", "CustomerID": "C2", "Quantity": 6, "UnitPrice": 50.0, "IsCancelled": False, "IsReturn": False},
            ]
        )
    )


def test_kpi_reconciliation_and_cancelled_exclusion() -> None:
    df = _sample_processed_df()
    kpis = calculate_kpis(df)

    # Gross = (100 + 100) + (250 + 80) + 300 = 830
    assert kpis.gross_revenue == pytest.approx(830.0)
    # Return = 50 (RET-01 only; C999 is cancelled!)
    assert kpis.return_value == pytest.approx(50.0)
    assert kpis.net_revenue == pytest.approx(780.0)
    assert kpis.gross_revenue - kpis.return_value == pytest.approx(kpis.net_revenue)
    assert kpis.cancelled_rows == 1
    assert kpis.cancelled_value == pytest.approx(250.0)
    # Total valid orders = INV-01, INV-02, INV-03, INV-04 (NOT RET-01, NOT C999)
    assert kpis.total_orders == 4
    assert kpis.orders_definition == "UNIQUE_INVOICES"
    assert kpis.average_order_value == pytest.approx(780.0 / 4.0)
    # Units: gross = 2+1+5+2+6 = 16, returned = 1 -> net = 15
    assert kpis.total_products_sold == pytest.approx(15.0)
    assert kpis.average_daily_revenue is not None and kpis.average_daily_revenue > 0


def test_period_aggregations_and_mom_yoy() -> None:
    df = _sample_processed_df()
    for gran in ("daily", "weekly", "monthly", "quarterly", "yearly"):
        agg = aggregate_revenue_by_period(df, gran)
        assert agg["NetRevenue"].sum() == pytest.approx(780.0)

    comps = compute_period_comparisons(df)
    assert comps["mom"]["available"] is True
    assert comps["qoq"]["available"] is True
    assert comps["yoy_annual"]["available"] is True
    assert comps["yoy_same_month"] is not None
    # 2025-01 (300) vs 2024-01 (150) => +100%
    assert comps["yoy_same_month"]["growth_pct"] == pytest.approx(100.0)

    assert compute_growth_pct(100.0, 0.0) is None
    assert compute_growth_pct(150.0, 100.0) == pytest.approx(50.0)


def test_filters_and_drilldown_synchronize() -> None:
    df = _sample_processed_df()
    filtered = apply_filters(
        df,
        filters={"date_start": "2024-01-01", "date_end": "2024-12-31", "categories": ["Electronics"]},
        drilldown_product="Alpha",
    )
    kpis = calculate_kpis(filtered, full_df=df, filters={"date_start": "2024-01-01", "date_end": "2024-12-31", "categories": ["Electronics"]})
    # 2024 Alpha net = (100 - 50) + 250 = 300
    assert kpis.net_revenue == pytest.approx(300.0)


def test_product_category_region_customer_and_heatmap() -> None:
    df = _sample_processed_df()
    prod = analyze_products(df, top_n=10)
    assert prod["available"] is True
    assert prod["top_by_revenue"].iloc[0]["Product"] == "Alpha"
    assert prod["summary"]["ContributionPct"].sum() == pytest.approx(100.0, abs=0.1)
    assert len(prod["increasing"]) >= 1

    cat = analyze_categories(df)
    assert cat["available"] is True
    assert cat["summary"]["NetRevenue"].sum() == pytest.approx(780.0)
    assert len(cat["hierarchy"]) > 0

    reg = analyze_regions(df)
    assert reg["available"] is True
    assert reg["summary"]["NetRevenue"].sum() == pytest.approx(780.0)

    cust = analyze_customers(df)
    assert cust["available"] is True
    assert cust["unique_customers"] == 2  # C9 cancelled only, excluded!
    assert cust["repeat_customer_rate_pct"] == pytest.approx(50.0)

    pivot = build_year_month_heatmap_pivot(df)
    assert not pivot.empty
    assert float(pivot.values.sum()) == pytest.approx(780.0)


def test_missing_optional_columns_graceful() -> None:
    minimal = normalize_processed_dataframe(
        pd.DataFrame(
            [
                {"InvoiceDate": "2025-01-01", "Product": "Pen", "Quantity": 10, "UnitPrice": 2.0},
                {"InvoiceDate": "2025-01-02", "Product": "Book", "Quantity": 3, "UnitPrice": 15.0},
            ]
        )
    )
    caps = inspect_analytics_capabilities(minimal)
    assert caps["has_category"] is False
    assert caps["has_region"] is False
    assert caps["has_customer"] is False
    assert caps["has_invoice_no"] is False

    kpis = calculate_kpis(minimal)
    assert kpis.orders_definition == "LINE_ITEMS"
    assert kpis.total_orders == 2
    assert kpis.net_revenue == pytest.approx(65.0)
    assert analyze_categories(minimal)["available"] is False
    assert analyze_regions(minimal)["available"] is False
    assert analyze_customers(minimal)["available"] is False

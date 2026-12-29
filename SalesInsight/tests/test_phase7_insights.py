"""Unit tests for Phase 7 — Evidence-based Business Insights Engine."""

from __future__ import annotations

from src.insights.generator import (
    INSIGHT_CATEGORIES,
    INSIGHT_SEVERITIES,
    generate_insights_from_summaries,
)


def _base_months(values: list[tuple[str, float]]) -> list[dict]:
    return [{"Period": p, "NetRevenue": v, "Orders": 100} for p, v in values]


def test_zero_rows_returns_neutral_no_fake_insight() -> None:
    ins = generate_insights_from_summaries(total_rows=0)
    assert len(ins) == 1
    assert ins[0].severity == "NEUTRAL"
    assert ins[0].category == "REVENUE"
    assert "0" in ins[0].evidence_text


def test_single_month_reports_insufficient_period() -> None:
    ins = generate_insights_from_summaries(
        total_rows=50,
        monthly_records=_base_months([("2025-01", 1000.0)]),
    )
    rev_ins = [i for i in ins if i.category == "REVENUE"]
    assert rev_ins
    assert rev_ins[0].severity == "NEUTRAL"


def test_revenue_growth_positive_and_decline_critical_warning() -> None:
    # Strong growth (+25%)
    up = generate_insights_from_summaries(
        total_rows=200,
        monthly_records=_base_months([("2025-01", 1000.0), ("2025-02", 1250.0)]),
    )
    assert any(i.category == "REVENUE" and i.severity == "POSITIVE" for i in up)

    # Steep decline (-20%) -> CRITICAL
    down_crit = generate_insights_from_summaries(
        total_rows=200,
        monthly_records=_base_months([("2025-01", 1000.0), ("2025-02", 800.0)]),
    )
    assert any(i.category == "REVENUE" and i.severity == "CRITICAL" for i in down_crit)

    # Moderate decline (-8%) -> WARNING
    down_warn = generate_insights_from_summaries(
        total_rows=200,
        monthly_records=_base_months([("2025-01", 1000.0), ("2025-02", 920.0)]),
    )
    assert any(i.category == "REVENUE" and i.severity == "WARNING" for i in down_warn)


def test_epistemic_separation_and_missing_dimensions() -> None:
    # Missing products, categories, and forecast should emit only honest NEUTRAL notices (no fabricated insights)
    ins = generate_insights_from_summaries(
        total_rows=150,
        monthly_records=_base_months([("2025-01", 1000.0), ("2025-02", 1150.0)]),
        has_products=False,
        has_categories=False,
        forecast_run_summary=None,
    )
    for item in ins:
        assert item.category in INSIGHT_CATEGORIES
        assert item.severity in INSIGHT_SEVERITIES
        assert item.evidence_text.strip() != ""
        assert isinstance(item.possible_causes, list)
        assert isinstance(item.recommended_actions, list)
    for dim in ("PRODUCT", "CATEGORY", "FORECAST"):
        dim_items = [i for i in ins if i.category == dim]
        assert dim_items and all(i.severity == "NEUTRAL" for i in dim_items)


def test_forecast_warnings_decline_negative_and_high_wape() -> None:
    ins = generate_insights_from_summaries(
        total_rows=500,
        monthly_records=_base_months([
            ("2025-01", 1000.0),
            ("2025-02", 1100.0),
            ("2025-03", 1200.0),
        ]),
        forecast_run_summary={
            "best_model_name": "Holt Linear",
            "best_wape": 32.5,
            "future_forecasts": [
                {"target_period": "2025-04", "predicted_revenue": 900.0},
                {"target_period": "2025-05", "predicted_revenue": -50.0},
                {"target_period": "2025-06", "predicted_revenue": 800.0},
            ],
        },
    )
    fc_ins = [i for i in ins if i.category == "FORECAST"]
    assert any(i.severity == "CRITICAL" and "âm" in i.title.lower() for i in fc_ins)
    assert any(i.severity == "WARNING" and "wape" in i.title.lower() for i in fc_ins)

"""Phase 5 pytest suite covering monthly series gaps, EDA, 7 models, validation, metrics, and ForecastStore."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.analytics import normalize_processed_dataframe
from src.database.forecast_store import ForecastStore
from src.forecasting import (
    analyze_time_series_eda,
    build_monthly_revenue_series,
    build_validation_splits,
    compute_error_metrics,
    fit_and_forecast_model,
    rank_evaluated_models,
    run_forecasting_pipeline,
)


def _make_monthly_transactions(values: list[float], start: str = "2024-01-01") -> pd.DataFrame:
    dates = pd.date_range(start=start, periods=len(values), freq="MS")
    rows = [
        {
            "InvoiceNo": f"INV-{i}",
            "InvoiceDate": d.strftime("%Y-%m-%d"),
            "Product": "Widget",
            "Quantity": 1,
            "UnitPrice": float(v),
            "IsCancelled": False,
            "IsReturn": v < 0,
        }
        for i, (d, v) in enumerate(zip(dates, values))
    ]
    return normalize_processed_dataframe(pd.DataFrame(rows))


def test_missing_month_not_silently_zero_filled() -> None:
    df = normalize_processed_dataframe(
        pd.DataFrame(
            [
                {"InvoiceNo": "1", "InvoiceDate": "2025-01-05", "Product": "A", "Quantity": 1, "UnitPrice": 100.0},
                # 2025-02 missing entirely
                {"InvoiceNo": "2", "InvoiceDate": "2025-03-05", "Product": "A", "Quantity": 1, "UnitPrice": 140.0},
                {"InvoiceNo": "3", "InvoiceDate": "2025-04-05", "Product": "A", "Quantity": 1, "UnitPrice": 160.0},
                {"InvoiceNo": "4", "InvoiceDate": "2025-05-05", "Product": "A", "Quantity": 1, "UnitPrice": 180.0},
                {"InvoiceNo": "5", "InvoiceDate": "2025-06-05", "Product": "A", "Quantity": 1, "UnitPrice": 200.0},
                {"InvoiceNo": "6", "InvoiceDate": "2025-07-05", "Product": "A", "Quantity": 1, "UnitPrice": 220.0},
            ]
        )
    )
    res_keep = build_monthly_revenue_series(df, gap_strategy="keep_missing")
    assert res_keep.missing_months == ["2025-02"]
    assert res_keep.ready_for_forecasting is False
    assert pd.isna(res_keep.series_df.loc[res_keep.series_df["Period"] == "2025-02", "NetRevenue"].iloc[0])

    res_interp = build_monthly_revenue_series(df, gap_strategy="linear_interp")
    assert res_interp.ready_for_forecasting is True
    assert res_interp.series_df.loc[res_interp.series_df["Period"] == "2025-02", "NetRevenue"].iloc[0] == pytest.approx(120.0)


def test_short_series_and_zero_mape_guard() -> None:
    short_df = _make_monthly_transactions([100.0, 120.0, 130.0, 125.0])
    res_short = build_monthly_revenue_series(short_df)
    assert res_short.ready_for_forecasting is False

    metrics_zero = compute_error_metrics([100.0, 0.0, 200.0], [90.0, 10.0, 190.0])
    assert metrics_zero["mape"] is None
    assert metrics_zero["wape"] is not None
    assert metrics_zero["mae"] == pytest.approx(10.0)


def test_validation_splits_strictly_chronological_no_leakage() -> None:
    for method in ("time_series_split", "expanding_window", "rolling_origin"):
        splits = build_validation_splits(n_obs=24, method=method, horizon=3, min_train_size=12)
        assert len(splits) >= 1
        for train_end, test_end in splits:
            assert 12 <= train_end < test_end <= 24


def test_seasonal_series_eda_and_all_7_models() -> None:
    t = np.arange(30, dtype=float)
    seasonal = 1000.0 + 25.0 * t + 220.0 * np.sin(2.0 * np.pi * t / 12.0)
    df = _make_monthly_transactions([round(float(v), 2) for v in seasonal], start="2023-01-01")
    series_res = build_monthly_revenue_series(df)
    assert series_res.ready_for_forecasting is True

    eda = analyze_time_series_eda(series_res.series_df)
    assert eda.trend_direction == "TĂNG"
    assert eda.decomposition_available is True
    assert eda.seasonal_strength is not None and eda.seasonal_strength > 0.4

    run = run_forecasting_pipeline(
        series_res,
        dataset_id="ds_seasonal_test",
        dataset_name="Seasonal 30M",
        horizon=3,
        validation_method="rolling_origin",
        confidence_level=0.95,
    )
    assert run.best_model_id is not None
    assert len(run.future_forecasts) >= 3
    ranked = [e for e in run.evaluations if e.get("rank_order") == 1]
    assert len(ranked) == 1

    # Ineligible model failure test on short input
    too_short = fit_and_forecast_model("sarima", [100.0, 110.0, 120.0, 130.0, 140.0, 150.0], horizon=3)
    assert too_short.success is False
    assert too_short.eligible is False


def test_constant_series_and_nan_input_fail_safely() -> None:
    const_res = fit_and_forecast_model("naive", [50.0] * 10, horizon=3)
    assert const_res.success is True
    assert const_res.point_forecasts == [50.0, 50.0, 50.0]

    nan_res = fit_and_forecast_model("ses", [50.0, float("nan"), 60.0, 70.0, 80.0, 90.0], horizon=3)
    assert nan_res.success is False
    assert nan_res.eligible is False


def test_forecast_store_reproducibility_roundtrip(tmp_path: Path) -> None:
    store = ForecastStore(db_path=tmp_path / "fc.db")
    df = _make_monthly_transactions([100, 110, 120, 130, 140, 150, 160, 170])
    series_res = build_monthly_revenue_series(df)
    run = run_forecasting_pipeline(
        series_res,
        dataset_id="ds_repro",
        dataset_name="Repro 8M",
        selected_models=["naive", "moving_average", "ses"],
        horizon=3,
        validation_method="expanding_window",
    )
    store.save_run(run)
    loaded = store.load_run(run.run_id)
    assert loaded is not None
    assert loaded.run_id == run.run_id
    assert loaded.best_model_id == run.best_model_id
    assert len(loaded.future_forecasts) == len(run.future_forecasts)
    assert len(store.list_runs("ds_repro")) == 1


def test_composite_ranking_prefers_accurate_stable_model() -> None:
    evals = [
        {"model_id": "a", "model_name": "A", "status": "SUCCESS", "rmse": 10.0, "wape": 5.0, "stability_score": 1.0},
        {"model_id": "b", "model_name": "B", "status": "SUCCESS", "rmse": 50.0, "wape": 20.0, "stability_score": 10.0},
        {"model_id": "c", "model_name": "C", "status": "SKIPPED", "rmse": None, "wape": None, "stability_score": None},
    ]
    ranked = rank_evaluated_models(evals)
    assert ranked[0]["model_id"] == "a"
    assert ranked[0]["rank_order"] == 1
    assert ranked[0]["is_recommended"] is True
    assert ranked[-1]["rank_order"] is None

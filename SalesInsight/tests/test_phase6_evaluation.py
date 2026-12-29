"""Unit & integration tests for Phase 6 — Model Evaluation & 5-Dimension Selection."""

from __future__ import annotations

import math
import sqlite3
from pathlib import Path

import pytest

from src.database.forecast_store import ForecastStore
from src.forecasting.evaluation import (
    METRIC_DEFINITIONS,
    SELECTION_WEIGHTS,
    check_comparability,
    compute_consistency_score,
    compute_data_suitability_score,
    compute_error_metrics,
    rank_evaluated_models,
)
from src.forecasting.pipeline import ForecastRunResult


def test_exact_metrics_hand_calculated() -> None:
    actual = [100.0, 200.0, 300.0]
    predicted = [110.0, 180.0, 330.0]
    # errors = [-10, +20, -30], abs = [10, 20, 30]
    m = compute_error_metrics(actual, predicted, include_extended=True)

    assert m["mae"] == 20.0
    assert m["rmse"] == round(math.sqrt((100 + 400 + 900) / 3.0), 2)
    assert m["wape"] == round((60.0 / 600.0) * 100.0, 2)
    expected_mape = ((10 / 100 + 20 / 200 + 30 / 300) / 3.0) * 100.0
    assert m["mape"] == round(expected_mape, 2)
    expected_smape = (
        (2 * 10 / 210 + 2 * 20 / 380 + 2 * 30 / 630) / 3.0
    ) * 100.0
    assert m["smape"] == round(expected_smape, 2)
    assert m["bias"] == round((-10 + 20 - 30) / 3.0, 2)
    assert m["mape_disabled_reason"] == ""
    assert m["wape_disabled_reason"] == ""
    assert m["has_negative_prediction"] is False


def test_edge_cases_zero_negative_and_zero_pair() -> None:
    # Actual contains 0 -> MAPE must be disabled
    m_zero = compute_error_metrics([0.0, 100.0], [10.0, 90.0], include_extended=True)
    assert m_zero["mape"] is None
    assert m_zero["mape_disabled_reason"] != ""
    assert m_zero["wape"] is not None

    # Total |actual| == 0 -> both WAPE and MAPE must be disabled
    m_all_zero = compute_error_metrics([0.0, 0.0], [0.0, 0.0], include_extended=True)
    assert m_all_zero["wape"] is None
    assert m_all_zero["mape"] is None
    assert m_all_zero["smape"] == 0.0

    # Negative actual (returns exceed gross) -> MAPE disabled
    m_neg_act = compute_error_metrics([-50.0, 150.0], [0.0, 140.0], include_extended=True)
    assert m_neg_act["mape"] is None
    assert m_neg_act["has_negative_actual"] is True
    assert m_neg_act["wape"] is not None

    # Negative prediction warning flag
    m_neg_pred = compute_error_metrics([100.0, 120.0], [-10.0, 110.0], include_extended=True)
    assert m_neg_pred["has_negative_prediction"] is True


def test_consistency_and_suitability_scores() -> None:
    # Negative forecast against non-negative history should reduce score & warn
    score_neg, warns_neg = compute_consistency_score([-10.0, 100.0, 120.0], [90.0, 100.0, 110.0])
    assert score_neg < 100.0
    assert any("âm" in w for w in warns_neg)

    # Spike > 2.5x historical peak should warn
    score_spike, warns_spike = compute_consistency_score([500.0, 100.0, 100.0], [90.0, 100.0, 110.0])
    assert score_spike < 100.0
    assert warns_spike

    # Suitability reflects series length
    assert compute_data_suitability_score("sarima", 36, has_strong_seasonality=True) > compute_data_suitability_score("sarima", 12)
    assert math.isclose(sum(SELECTION_WEIGHTS.values()), 1.0, rel_tol=1e-9)
    assert len(METRIC_DEFINITIONS) >= 5


def test_comparability_and_5d_ranking_with_rationale() -> None:
    evals = [
        {
            "model_id": "ses",
            "model_name": "SES",
            "status": "SUCCESS",
            "mae": 10.0,
            "rmse": 12.0,
            "wape": 5.0,
            "mape": 5.2,
            "smape": 5.0,
            "stability_score": 1.1,
            "folds": 3,
            "train_months": 18,
            "warnings": [],
        },
        {
            "model_id": "naive",
            "model_name": "Naive",
            "status": "SUCCESS",
            "mae": 25.0,
            "rmse": 30.0,
            "wape": 12.5,
            "mape": 13.0,
            "smape": 12.0,
            "stability_score": 4.2,
            "folds": 3,
            "train_months": 18,
            "warnings": [],
        },
        {
            "model_id": "sarima",
            "model_name": "SARIMA",
            "status": "SKIPPED",
            "skip_reason": "Cần >= 24 tháng",
            "mae": None,
            "rmse": None,
            "wape": None,
            "mape": None,
            "smape": None,
            "stability_score": None,
            "folds": 0,
            "train_months": 18,
            "warnings": [],
        },
    ]

    comp = check_comparability(evals)
    assert comp["all_comparable"] is True
    assert comp["reference_folds"] == 3

    ranked = rank_evaluated_models(
        evals,
        future_by_model={"ses": [210.0, 215.0, 220.0], "naive": [200.0, 200.0, 200.0]},
        historical_values=[180.0, 190.0, 200.0, 205.0],
    )
    assert ranked[0]["model_id"] == "ses"
    assert ranked[0]["is_recommended"] is True
    assert ranked[0]["rank_order"] == 1
    assert set(ranked[0]["selection_scores"].keys()) == set(SELECTION_WEIGHTS.keys())
    assert "SES" in ranked[0]["selection_rationale"]
    assert ranked[-1]["rank_order"] is None

    # Non-comparable fold counts trigger warning
    evals_mismatch = [dict(evals[0], folds=3), dict(evals[1], folds=1)]
    comp_bad = check_comparability(evals_mismatch)
    assert comp_bad["all_comparable"] is False
    assert "Naive" in comp_bad["non_comparable_models"]


def test_forecast_store_migrates_legacy_phase5_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    # Create legacy Phase 5 table WITHOUT smape/bias/selection columns
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE forecast_runs (
                run_id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                dataset_name TEXT NOT NULL,
                validation_method TEXT NOT NULL,
                horizon INTEGER NOT NULL,
                confidence_level REAL NOT NULL,
                gap_strategy TEXT NOT NULL,
                training_period_start TEXT NOT NULL,
                training_period_end TEXT NOT NULL,
                total_months INTEGER NOT NULL,
                best_model_id TEXT,
                best_model_name TEXT,
                warnings_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE TABLE model_evaluations (
                eval_id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                model_id TEXT NOT NULL,
                model_name TEXT NOT NULL,
                status TEXT NOT NULL,
                skip_reason TEXT,
                mae REAL,
                rmse REAL,
                wape REAL,
                mape REAL,
                stability_score REAL,
                composite_score REAL,
                rank_order INTEGER,
                is_recommended INTEGER NOT NULL DEFAULT 0,
                folds INTEGER NOT NULL DEFAULT 0,
                train_months INTEGER NOT NULL DEFAULT 0,
                parameters_json TEXT NOT NULL DEFAULT '{}',
                warnings_json TEXT NOT NULL DEFAULT '[]'
            );
            """
        )

    store = ForecastStore(db_path=db_path)
    run = ForecastRunResult(
        run_id="run_test_p6",
        dataset_id="ds_1",
        dataset_name="Retail Test",
        validation_method="rolling_origin",
        horizon=3,
        confidence_level=0.95,
        gap_strategy="missing_review",
        training_period_start="2024-01",
        training_period_end="2025-06",
        total_months=18,
        best_model_id="ses",
        best_model_name="SES",
        created_at="2026-01-01T00:00:00+00:00",
        evaluations=[
            {
                "model_id": "ses",
                "model_name": "SES",
                "status": "SUCCESS",
                "mae": 10.0,
                "rmse": 12.0,
                "wape": 5.0,
                "mape": 5.2,
                "smape": 5.1,
                "bias": -1.5,
                "validation_period_start": "2025-03",
                "validation_period_end": "2025-06",
                "metric_flags": {"mape_disabled_reason": None},
                "selection_scores": {"accuracy": 90.0, "stability": 85.0, "complexity": 90.0, "data_suitability": 72.0, "forecast_consistency": 100.0},
                "selection_rationale": "SES được khuyến nghị.",
                "stability_score": 1.1,
                "composite_score": 0.12,
                "rank_order": 1,
                "is_recommended": True,
                "folds": 3,
                "train_months": 15,
                "parameters": {"alpha": 0.4},
                "warnings": [],
            }
        ],
        holdout_forecasts=[
            {
                "model_id": "ses",
                "model_name": "SES",
                "target_period": "2025-06",
                "actual_revenue": 200.0,
                "predicted_revenue": 195.0,
                "lower_bound": 170.0,
                "upper_bound": 220.0,
                "residual": 5.0,
            }
        ],
        future_forecasts=[
            {
                "model_id": "ses",
                "model_name": "SES",
                "step": 1,
                "target_period": "2025-07",
                "predicted_revenue": 205.0,
                "lower_bound": 180.0,
                "upper_bound": 230.0,
                "confidence_level": 0.95,
            }
        ],
    )
    store.save_run(run)
    loaded = store.load_run("run_test_p6")
    assert loaded is not None
    assert loaded.evaluations[0]["smape"] == 5.1
    assert loaded.evaluations[0]["bias"] == -1.5
    assert loaded.evaluations[0]["selection_scores"]["accuracy"] == 90.0
    assert loaded.evaluations[0]["selection_rationale"] == "SES được khuyến nghị."

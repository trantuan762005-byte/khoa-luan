"""Time Series Revenue Forecasting & Model Evaluation engine (Phase 5 & Phase 6)."""

from src.forecasting.eda import EDAReport, analyze_time_series_eda
from src.forecasting.evaluation import (
    METRIC_DEFINITIONS,
    MODEL_SIMPLICITY_SCORE,
    SELECTION_WEIGHTS,
    check_comparability,
    compute_consistency_score,
    compute_data_suitability_score,
    compute_error_metrics,
    rank_evaluated_models,
)
from src.forecasting.models import (
    MODEL_REGISTRY,
    ModelForecastResult,
    check_model_eligibility,
    fit_and_forecast_model,
)
from src.forecasting.pipeline import (
    ForecastRunResult,
    build_validation_splits,
    run_forecasting_pipeline,
)
from src.forecasting.series import (
    GAP_STRATEGIES,
    MonthlySeriesResult,
    build_monthly_revenue_series,
)

__all__ = [
    "EDAReport",
    "ForecastRunResult",
    "GAP_STRATEGIES",
    "METRIC_DEFINITIONS",
    "MODEL_REGISTRY",
    "MODEL_SIMPLICITY_SCORE",
    "ModelForecastResult",
    "MonthlySeriesResult",
    "SELECTION_WEIGHTS",
    "analyze_time_series_eda",
    "build_monthly_revenue_series",
    "build_validation_splits",
    "check_comparability",
    "check_model_eligibility",
    "compute_consistency_score",
    "compute_data_suitability_score",
    "compute_error_metrics",
    "fit_and_forecast_model",
    "rank_evaluated_models",
    "run_forecasting_pipeline",
]

"""Reproducible, leakage-free Revenue Forecasting Pipeline (Phase 5).

Validation methods (NO random split!):
    - time_series_split : Single chronological holdout of the last `k` months.
    - expanding_window  : Multiple expanding-origin training windows evaluated on
                          `test_step` future months each.
    - rolling_origin    : Rolling forecast origin across fixed/sliding windows when
                          series length permits (falls back cleanly to expanding when
                          window would shrink below minimum training length).
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.forecasting.evaluation import compute_error_metrics, rank_evaluated_models
from src.forecasting.models import (
    MODEL_REGISTRY,
    check_model_eligibility,
    fit_and_forecast_model,
)
from src.forecasting.series import MonthlySeriesResult


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def build_validation_splits(
    n_obs: int,
    method: str,
    horizon: int,
    min_train_size: int,
) -> List[Tuple[int, int]]:
    """Generate chronological `(train_end_exclusive, test_end_exclusive)` splits.

    Strictly guarantees train indices `< test indices` (zero future leakage).
    """
    h = max(1, int(horizon))
    if n_obs <= min_train_size:
        return []

    max_test = min(h, max(1, int(n_obs * 0.25)), n_obs - min_train_size)

    if method == "time_series_split":
        return [(n_obs - max_test, n_obs)]

    splits: List[Tuple[int, int]] = []
    if method == "expanding_window":
        # Up to 4 chronological expanding origins evaluating 1..max_test steps ahead
        first_origin = max(min_train_size, n_obs - max_test - 3)
        for origin in range(first_origin, n_obs):
            end = min(n_obs, origin + max_test)
            if end > origin:
                splits.append((origin, end))
        return splits[-4:] if len(splits) > 4 else splits

    # rolling_origin: multi-origin rolling windows moving forward step by step
    first_origin = max(min_train_size, n_obs - max(max_test + 2, 4))
    for origin in range(first_origin, n_obs):
        end = min(n_obs, origin + max_test)
        if end > origin:
            splits.append((origin, end))
    return splits[-5:] if len(splits) > 5 else splits


@dataclass
class ForecastRunResult:
    """Complete immutable snapshot of one forecasting & evaluation run."""

    run_id: str
    dataset_id: str
    dataset_name: str
    created_at: str
    validation_method: str
    horizon: int
    confidence_level: float
    gap_strategy: str
    training_period_start: str
    training_period_end: str
    total_months: int
    best_model_id: Optional[str] = None
    best_model_name: Optional[str] = None
    evaluations: List[Dict[str, Any]] = field(default_factory=list)
    holdout_forecasts: List[Dict[str, Any]] = field(default_factory=list)
    future_forecasts: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def run_forecasting_pipeline(
    series_result: MonthlySeriesResult,
    *,
    dataset_id: str,
    dataset_name: str,
    selected_models: Optional[Sequence[str]] = None,
    horizon: int = 3,
    validation_method: str = "rolling_origin",
    confidence_level: float = 0.95,
) -> ForecastRunResult:
    """Validate, rank, and refit selected forecasting models reproducibly."""
    import numpy as np
    import pandas as pd

    run_id = f"fc_{uuid.uuid4().hex[:10]}"
    now_iso = _utc_now_iso()
    models_to_run = list(selected_models or MODEL_REGISTRY.keys())
    warnings_out: List[str] = list(series_result.readiness_warnings)

    if not series_result.ready_for_forecasting:
        return ForecastRunResult(
            run_id=run_id,
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            created_at=now_iso,
            validation_method=validation_method,
            horizon=int(horizon),
            confidence_level=float(confidence_level),
            gap_strategy=series_result.gap_strategy,
            training_period_start=series_result.date_start or "",
            training_period_end=series_result.date_end or "",
            total_months=series_result.total_calendar_months,
            warnings=warnings_out + ["Dữ liệu chưa sẵn sàng để huấn luyện. Hãy xử lý tháng thiếu hoặc bổ sung dữ liệu."],
        )

    df = series_result.series_df.sort_values("MonthStart").reset_index(drop=True)
    y_all = df["NetRevenue"].astype(float).to_numpy()
    dates_all = pd.to_datetime(df["MonthStart"])
    periods_all = df["Period"].astype(str).tolist()
    n_obs = len(y_all)

    # Future forecast month labels (guaranteed strictly after last observed month)
    future_dates = pd.date_range(
        start=dates_all.iloc[-1] + pd.DateOffset(months=1),
        periods=int(horizon),
        freq="MS",
    )
    future_periods = [d.strftime("%Y-%m") for d in future_dates]

    evaluations: List[Dict[str, Any]] = []
    holdout_rows: List[Dict[str, Any]] = []
    future_rows: List[Dict[str, Any]] = []

    for model_id in models_to_run:
        spec = MODEL_REGISTRY.get(model_id)
        if spec is None:
            continue
        model_name = str(spec["name"])
        min_m = int(spec["min_months"])

        # Check eligibility on FULL series first
        full_eligible, full_reason = check_model_eligibility(model_id, n_obs)
        if not full_eligible:
            evaluations.append(
                {
                    "model_id": model_id,
                    "model_name": model_name,
                    "status": "SKIPPED",
                    "skip_reason": full_reason,
                    "mae": None,
                    "rmse": None,
                    "wape": None,
                    "mape": None,
                    "stability_score": None,
                    "folds": 0,
                    "train_months": n_obs,
                    "parameters": {},
                    "warnings": [],
                }
            )
            continue

        # Generate chronological validation splits strictly respecting model's min train size
        splits = build_validation_splits(
            n_obs=n_obs,
            method=validation_method,
            horizon=int(horizon),
            min_train_size=min_m,
        )
        if not splits:
            # If series exactly equals min_months, allow refit with a clear validation warning
            eval_warnings = [
                f"Độ dài chuỗi ({n_obs} tháng) bằng đúng ngưỡng tối thiểu nên chưa thể tách tập kiểm định độc lập."
            ]
            fold_actuals: List[float] = []
            fold_preds: List[float] = []
            fold_wapes: List[float] = []
            folds_used = 0
        else:
            eval_warnings = []
            fold_actuals = []
            fold_preds = []
            fold_wapes = []
            folds_used = 0
            window_width = max(min_m, n_obs - max(1, int(horizon)))

            for train_end, test_end in splits:
                # For rolling_origin, slide start when train length exceeds fixed window
                if validation_method == "rolling_origin" and train_end > window_width:
                    train_start = train_end - window_width
                    if train_end - train_start < min_m:
                        train_start = 0
                else:
                    train_start = 0

                train_slice = y_all[train_start:train_end]
                test_slice = y_all[train_end:test_end]
                step_h = len(test_slice)

                res_fold = fit_and_forecast_model(
                    model_id,
                    train_slice,
                    horizon=step_h,
                    confidence_level=confidence_level,
                )
                if not res_fold.success:
                    if res_fold.error_message:
                        eval_warnings.append(res_fold.error_message)
                    continue

                folds_used += 1
                actual_list = [float(v) for v in test_slice]
                pred_list = [float(v) for v in res_fold.point_forecasts[:step_h]]
                fold_actuals.extend(actual_list)
                fold_preds.extend(pred_list)

                fold_metrics = compute_error_metrics(actual_list, pred_list)
                if fold_metrics["wape"] is not None:
                    fold_wapes.append(float(fold_metrics["wape"]))

                # Store latest validation origin points for Actual vs Backtest visualization
                if train_end == splits[-1][0]:
                    for idx_h in range(step_h):
                        target_idx = train_end + idx_h
                        holdout_rows.append(
                            {
                                "model_id": model_id,
                                "model_name": model_name,
                                "target_period": periods_all[target_idx],
                                "actual_revenue": round(actual_list[idx_h], 2),
                                "predicted_revenue": round(pred_list[idx_h], 2),
                                "lower_bound": res_fold.lower_bounds[idx_h],
                                "upper_bound": res_fold.upper_bounds[idx_h],
                                "residual": round(actual_list[idx_h] - pred_list[idx_h], 2),
                                "is_holdout": True,
                            }
                        )

        # Final refit on 100% of historical series for future h-month forecast
        final_fit = fit_and_forecast_model(
            model_id,
            y_all,
            horizon=int(horizon),
            confidence_level=confidence_level,
        )
        if not final_fit.success:
            evaluations.append(
                {
                    "model_id": model_id,
                    "model_name": model_name,
                    "status": "FAILED",
                    "skip_reason": final_fit.error_message or final_fit.eligibility_reason,
                    "mae": None,
                    "rmse": None,
                    "wape": None,
                    "mape": None,
                    "stability_score": None,
                    "folds": folds_used,
                    "train_months": n_obs,
                    "parameters": {},
                    "warnings": eval_warnings + final_fit.warnings,
                }
            )
            continue

        metrics = compute_error_metrics(fold_actuals, fold_preds, include_extended=True) if fold_actuals else {
            "mae": None,
            "rmse": None,
            "wape": None,
            "mape": None,
            "smape": None,
            "bias": None,
            "metric_warnings": [],
            "mape_disabled_reason": "",
            "wape_disabled_reason": "",
        }
        stability = round(float(np.std(fold_wapes, ddof=1)), 2) if len(fold_wapes) >= 2 else None
        val_periods = [r["target_period"] for r in holdout_rows if r["model_id"] == model_id]

        evaluations.append(
            {
                "model_id": model_id,
                "model_name": model_name,
                "status": "SUCCESS",
                "skip_reason": "",
                "mae": metrics["mae"],
                "rmse": metrics["rmse"],
                "wape": metrics["wape"],
                "mape": metrics["mape"],
                "smape": metrics.get("smape"),
                "bias": metrics.get("bias"),
                "validation_period_start": min(val_periods) if val_periods else "",
                "validation_period_end": max(val_periods) if val_periods else "",
                "metric_flags": {
                    "has_zero_actual": metrics.get("has_zero_actual", False),
                    "has_zero_total_actual": metrics.get("has_zero_total_actual", False),
                    "has_negative_actual": metrics.get("has_negative_actual", False),
                    "has_negative_prediction": metrics.get("has_negative_prediction", False),
                    "mape_disabled_reason": metrics.get("mape_disabled_reason", ""),
                    "wape_disabled_reason": metrics.get("wape_disabled_reason", ""),
                },
                "stability_score": stability,
                "folds": folds_used,
                "train_months": n_obs,
                "parameters": final_fit.parameters,
                "warnings": list(dict.fromkeys(eval_warnings + final_fit.warnings + list(metrics.get("metric_warnings") or []))),
            }
        )

        for idx_h, target_period in enumerate(future_periods):
            future_rows.append(
                {
                    "model_id": model_id,
                    "model_name": model_name,
                    "step": idx_h + 1,
                    "target_period": target_period,
                    "predicted_revenue": final_fit.point_forecasts[idx_h],
                    "lower_bound": final_fit.lower_bounds[idx_h],
                    "upper_bound": final_fit.upper_bounds[idx_h],
                    "confidence_level": float(confidence_level),
                    "is_holdout": False,
                }
            )

    future_by_model: Dict[str, List[float]] = {}
    for row in future_rows:
        future_by_model.setdefault(row["model_id"], []).append(float(row["predicted_revenue"]))

    ranked_evals = rank_evaluated_models(
        evaluations,
        future_by_model=future_by_model,
        historical_values=y_all.tolist(),
        has_negatives=series_result.has_negatives,
    )
    best = next((e for e in ranked_evals if e.get("is_recommended")), None)
    if best is None:
        best = next((e for e in ranked_evals if e.get("status") == "SUCCESS"), None)

    return ForecastRunResult(
        run_id=run_id,
        dataset_id=dataset_id,
        dataset_name=dataset_name,
        created_at=now_iso,
        validation_method=validation_method,
        horizon=int(horizon),
        confidence_level=float(confidence_level),
        gap_strategy=series_result.gap_strategy,
        training_period_start=series_result.date_start or "",
        training_period_end=series_result.date_end or "",
        total_months=n_obs,
        best_model_id=best["model_id"] if best else None,
        best_model_name=best["model_name"] if best else None,
        evaluations=ranked_evals,
        holdout_forecasts=holdout_rows,
        future_forecasts=future_rows,
        warnings=warnings_out,
    )

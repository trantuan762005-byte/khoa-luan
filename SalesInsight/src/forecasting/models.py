"""Real implementations of 7 Time Series Forecasting models (Phase 5).

Models:
    1. naive          — Naive Forecast (random walk baseline)
    2. moving_average — Moving Average (auto-selected window on training data ONLY)
    3. ses            — Simple Exponential Smoothing
    4. holt_linear    — Holt's Linear Trend (with damped trend option)
    5. holt_winters   — Holt-Winters Exponential Smoothing (s=12, N >= 24)
    6. arima          — ARIMA(p,d,q) selected by AIC strictly on training slice
    7. sarima         — SARIMA(p,d,q)(P,D,Q,12) (N >= 24)

Every model gracefully checks eligibility, catches convergence/linear-algebra
exceptions, and returns structured warnings/errors instead of crashing.
"""

from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

CONFIDENCE_Z: Dict[float, float] = {
    0.80: 1.2816,
    0.90: 1.6449,
    0.95: 1.9600,
}

MODEL_REGISTRY: Dict[str, Dict[str, Any]] = {
    "naive": {"name": "Naive Forecast", "min_months": 4, "category": "Baseline"},
    "moving_average": {"name": "Moving Average", "min_months": 4, "category": "Baseline"},
    "ses": {"name": "Simple Exponential Smoothing (SES)", "min_months": 6, "category": "Exponential Smoothing"},
    "holt_linear": {"name": "Holt's Linear Trend", "min_months": 12, "category": "Exponential Smoothing"},
    "holt_winters": {"name": "Holt-Winters Exponential Smoothing", "min_months": 24, "category": "Seasonal"},
    "arima": {"name": "ARIMA", "min_months": 12, "category": "Statistical"},
    "sarima": {"name": "SARIMA", "min_months": 24, "category": "Seasonal"},
}


@dataclass
class ModelForecastResult:
    """Standardized output contract returned by every forecasting model."""

    model_id: str
    model_name: str
    success: bool
    eligible: bool = True
    eligibility_reason: str = ""
    parameters: Dict[str, Any] = field(default_factory=dict)
    point_forecasts: List[float] = field(default_factory=list)
    lower_bounds: List[Optional[float]] = field(default_factory=list)
    upper_bounds: List[Optional[float]] = field(default_factory=list)
    residuals: List[float] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _z_score(confidence_level: float) -> float:
    return CONFIDENCE_Z.get(round(float(confidence_level), 2), 1.96)


def _residual_intervals(
    forecasts: List[float],
    residuals: List[float],
    confidence_level: float,
    expanding: bool = True,
) -> Tuple[List[Optional[float]], List[Optional[float]]]:
    import numpy as np

    if len(residuals) < 2:
        return [None] * len(forecasts), [None] * len(forecasts)
    sigma = float(np.std(residuals, ddof=1))
    z = _z_score(confidence_level)
    lowers: List[Optional[float]] = []
    uppers: List[Optional[float]] = []
    for h_idx, f_val in enumerate(forecasts, start=1):
        scale = (h_idx ** 0.5) if expanding else 1.0
        margin = z * sigma * scale
        lowers.append(round(float(f_val - margin), 2))
        uppers.append(round(float(f_val + margin), 2))
    return lowers, uppers


def check_model_eligibility(model_id: str, train_length: int) -> Tuple[bool, str]:
    spec = MODEL_REGISTRY.get(model_id)
    if spec is None:
        return False, f"Mô hình không hợp lệ: {model_id}"
    min_m = int(spec["min_months"])
    if train_length < min_m:
        return False, f"Cần tối thiểu {min_m} tháng dữ liệu huấn luyện (hiện có {train_length} tháng)."
    return True, ""


def _fit_naive(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    import numpy as np

    last_val = float(y[-1])
    preds = [round(last_val, 2)] * horizon
    residuals = [float(y[i] - y[i - 1]) for i in range(1, len(y))] if len(y) > 1 else []
    lows, highs = _residual_intervals(preds, residuals, confidence_level, expanding=True)
    return ModelForecastResult(
        model_id="naive",
        model_name=MODEL_REGISTRY["naive"]["name"],
        success=True,
        parameters={"last_observed_value": round(last_val, 2), "method": "last_value"},
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=[round(float(r), 2) for r in residuals],
    )


def _fit_moving_average(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    import numpy as np

    # Choose optimal window strictly on training data (one-step-ahead MAE) — zero future leakage
    candidate_windows = [w for w in (2, 3, 4, 6) if w < len(y)]
    if not candidate_windows:
        candidate_windows = [max(1, len(y) - 1)]

    best_w = candidate_windows[0]
    best_mae = float("inf")
    for w in candidate_windows:
        errs = [abs(float(y[i]) - float(np.mean(y[i - w : i]))) for i in range(w, len(y))]
        mae = float(np.mean(errs)) if errs else float("inf")
        if mae < best_mae:
            best_mae = mae
            best_w = w

    # Recursive multi-step forecast (each forecasted step feeds next rolling window)
    history = [float(v) for v in y]
    preds: List[float] = []
    for _ in range(horizon):
        next_val = float(np.mean(history[-best_w:]))
        preds.append(round(next_val, 2))
        history.append(next_val)

    residuals = [float(y[i] - np.mean(y[i - best_w : i])) for i in range(best_w, len(y))]
    lows, highs = _residual_intervals(preds, residuals, confidence_level, expanding=True)
    return ModelForecastResult(
        model_id="moving_average",
        model_name=MODEL_REGISTRY["moving_average"]["name"],
        success=True,
        parameters={"window": int(best_w), "selection_metric": "in_sample_1step_mae"},
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=[round(float(r), 2) for r in residuals],
    )


def _fit_ses(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    from statsmodels.tsa.holtwinters import SimpleExpSmoothing

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = SimpleExpSmoothing(y, initialization_method="estimated")
        fit = model.fit(optimized=True)

    preds = [round(float(v), 2) for v in fit.forecast(horizon)]
    residuals = [float(v) for v in fit.resid]
    lows, highs = _residual_intervals(preds, residuals, confidence_level, expanding=True)
    alpha = fit.params.get("smoothing_level")
    return ModelForecastResult(
        model_id="ses",
        model_name=MODEL_REGISTRY["ses"]["name"],
        success=True,
        parameters={"smoothing_level": round(float(alpha), 4) if alpha is not None else None},
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=[round(r, 2) for r in residuals],
    )


def _fit_holt_linear(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    from statsmodels.tsa.holtwinters import Holt

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = Holt(y, damped_trend=True, initialization_method="estimated")
        fit = model.fit(optimized=True)

    preds = [round(float(v), 2) for v in fit.forecast(horizon)]
    residuals = [float(v) for v in fit.resid]
    lows, highs = _residual_intervals(preds, residuals, confidence_level, expanding=True)
    params = {
        "damped_trend": True,
        "smoothing_level": round(float(fit.params["smoothing_level"]), 4) if "smoothing_level" in fit.params else None,
        "smoothing_trend": round(float(fit.params["smoothing_trend"]), 4) if "smoothing_trend" in fit.params else None,
        "damping_trend": round(float(fit.params["damping_trend"]), 4) if "damping_trend" in fit.params else None,
    }
    return ModelForecastResult(
        model_id="holt_linear",
        model_name=MODEL_REGISTRY["holt_linear"]["name"],
        success=True,
        parameters=params,
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=[round(r, 2) for r in residuals],
    )


def _fit_holt_winters(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    import numpy as np
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    seasonal_type = "mul" if bool((np.asarray(y) > 0).all()) else "add"
    model_warnings: List[str] = []
    if seasonal_type == "add":
        model_warnings.append("Sử dụng mùa vụ cộng tính (additive) vì chuỗi chứa giá trị ≤ 0.")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = ExponentialSmoothing(
            y,
            trend="add",
            damped_trend=False,
            seasonal=seasonal_type,
            seasonal_periods=12,
            initialization_method="estimated",
        )
        fit = model.fit(optimized=True)

    preds = [round(float(v), 2) for v in fit.forecast(horizon)]
    residuals = [float(v) for v in fit.resid]
    lows, highs = _residual_intervals(preds, residuals, confidence_level, expanding=True)
    params = {
        "trend": "add",
        "seasonal": seasonal_type,
        "seasonal_periods": 12,
        "smoothing_level": round(float(fit.params["smoothing_level"]), 4) if "smoothing_level" in fit.params else None,
        "smoothing_trend": round(float(fit.params["smoothing_trend"]), 4) if "smoothing_trend" in fit.params else None,
        "smoothing_seasonal": round(float(fit.params["smoothing_seasonal"]), 4) if "smoothing_seasonal" in fit.params else None,
    }
    return ModelForecastResult(
        model_id="holt_winters",
        model_name=MODEL_REGISTRY["holt_winters"]["name"],
        success=True,
        parameters=params,
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=[round(r, 2) for r in residuals],
        warnings=model_warnings,
    )


def _select_d_order(y: Any) -> int:
    try:
        from statsmodels.tsa.stattools import adfuller

        if len(y) >= 10:
            pval = float(adfuller(y, autolag="AIC")[1])
            return 0 if pval < 0.05 else 1
    except Exception:
        pass
    return 1


def _fit_arima(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    from statsmodels.tsa.arima.model import ARIMA

    d = _select_d_order(y)
    candidates = [(p, d, q) for p in (0, 1, 2) for q in (0, 1, 2) if not (p == 0 and q == 0)]
    candidates.insert(0, (0, d, 0))

    best_aic = float("inf")
    best_fit = None
    best_order = (0, d, 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for order in candidates:
            try:
                fit = ARIMA(y, order=order).fit()
                if fit.aic < best_aic and bool(getattr(fit, "mle_retvals", {}).get("converged", True)):
                    best_aic = float(fit.aic)
                    best_fit = fit
                    best_order = order
            except Exception:
                continue

    if best_fit is None:
        return ModelForecastResult(
            model_id="arima",
            model_name=MODEL_REGISTRY["arima"]["name"],
            success=False,
            error_message="ARIMA không hội tụ trên tập dữ liệu huấn luyện hiện tại.",
        )

    fc = best_fit.get_forecast(steps=horizon)
    alpha = round(1.0 - float(confidence_level), 4)
    ci = fc.conf_int(alpha=alpha)
    preds = [round(float(v), 2) for v in fc.predicted_mean]
    lows = [round(float(row[0]), 2) for row in ci]
    highs = [round(float(row[1]), 2) for row in ci]
    residuals = [round(float(v), 2) for v in best_fit.resid]

    return ModelForecastResult(
        model_id="arima",
        model_name=MODEL_REGISTRY["arima"]["name"],
        success=True,
        parameters={"order": list(best_order), "aic": round(best_aic, 2), "selection": "min_aic_train_only"},
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=residuals,
    )


def _fit_sarima(y: Any, horizon: int, confidence_level: float) -> ModelForecastResult:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    d = _select_d_order(y)
    # Compact statistically sound candidate grid for monthly data (s = 12)
    orders = [(1, d, 0), (0, d, 1), (1, d, 1)]
    seasonal_orders = [(1, 0, 0, 12), (0, 1, 0, 12), (1, 1, 0, 12), (0, 1, 1, 12)]

    best_aic = float("inf")
    best_fit = None
    best_cfg: Optional[Tuple[Tuple[int, int, int], Tuple[int, int, int, int]]] = None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for order in orders:
            for s_order in seasonal_orders:
                try:
                    model = SARIMAX(
                        y,
                        order=order,
                        seasonal_order=s_order,
                        enforce_stationarity=False,
                        enforce_invertibility=False,
                    )
                    fit = model.fit(disp=False, maxiter=120)
                    if fit.aic < best_aic and bool(getattr(fit, "mle_retvals", {}).get("converged", True)):
                        best_aic = float(fit.aic)
                        best_fit = fit
                        best_cfg = (order, s_order)
                except Exception:
                    continue

    if best_fit is None or best_cfg is None:
        return ModelForecastResult(
            model_id="sarima",
            model_name=MODEL_REGISTRY["sarima"]["name"],
            success=False,
            error_message="SARIMA không hội tụ với chu kỳ mùa vụ s=12 trên chuỗi hiện tại.",
        )

    fc = best_fit.get_forecast(steps=horizon)
    alpha = round(1.0 - float(confidence_level), 4)
    ci = fc.conf_int(alpha=alpha)
    preds = [round(float(v), 2) for v in fc.predicted_mean]
    lows = [round(float(row[0]), 2) for row in ci]
    highs = [round(float(row[1]), 2) for row in ci]
    residuals = [round(float(v), 2) for v in best_fit.resid]

    return ModelForecastResult(
        model_id="sarima",
        model_name=MODEL_REGISTRY["sarima"]["name"],
        success=True,
        parameters={
            "order": list(best_cfg[0]),
            "seasonal_order": list(best_cfg[1]),
            "aic": round(best_aic, 2),
            "selection": "min_aic_train_only",
        },
        point_forecasts=preds,
        lower_bounds=lows,
        upper_bounds=highs,
        residuals=residuals,
    )


_DISPATCH: Dict[str, Callable[[Any, int, float], ModelForecastResult]] = {
    "naive": _fit_naive,
    "moving_average": _fit_moving_average,
    "ses": _fit_ses,
    "holt_linear": _fit_holt_linear,
    "holt_winters": _fit_holt_winters,
    "arima": _fit_arima,
    "sarima": _fit_sarima,
}


def fit_and_forecast_model(
    model_id: str,
    train_values: Any,
    horizon: int = 3,
    confidence_level: float = 0.95,
) -> ModelForecastResult:
    """Safely fit a single forecasting model on training data ONLY and forecast `horizon` steps."""
    import numpy as np

    if model_id not in MODEL_REGISTRY:
        return ModelForecastResult(
            model_id=model_id,
            model_name=model_id,
            success=False,
            eligible=False,
            eligibility_reason=f"Mô hình '{model_id}' chưa được đăng ký.",
            error_message=f"Unsupported model_id: {model_id}",
        )

    y = np.asarray(train_values, dtype=float)
    if np.isnan(y).any():
        return ModelForecastResult(
            model_id=model_id,
            model_name=MODEL_REGISTRY[model_id]["name"],
            success=False,
            eligible=False,
            eligibility_reason="Chuỗi huấn luyện còn chứa giá trị thiếu (NaN).",
            error_message="Training series contains NaN values.",
        )

    eligible, reason = check_model_eligibility(model_id, len(y))
    if not eligible:
        return ModelForecastResult(
            model_id=model_id,
            model_name=MODEL_REGISTRY[model_id]["name"],
            success=False,
            eligible=False,
            eligibility_reason=reason,
        )

    # Constant series edge case: return honest flat prediction without crashing statsmodels
    if float(np.std(y)) < 1e-9:
        const_val = round(float(y[-1]), 2)
        return ModelForecastResult(
            model_id=model_id,
            model_name=MODEL_REGISTRY[model_id]["name"],
            success=True,
            parameters={"constant_value": const_val},
            point_forecasts=[const_val] * horizon,
            lower_bounds=[const_val] * horizon,
            upper_bounds=[const_val] * horizon,
            residuals=[0.0] * len(y),
            warnings=["Chuỗi huấn luyện có phương sai bằng 0 (giá trị không đổi); dự báo trả về hằng số."],
        )

    try:
        res = _DISPATCH[model_id](y, int(horizon), float(confidence_level))
        # Guard against NaN / Inf forecasts from unstable fits
        if res.success and any(not np.isfinite(v) for v in res.point_forecasts):
            return ModelForecastResult(
                model_id=model_id,
                model_name=MODEL_REGISTRY[model_id]["name"],
                success=False,
                error_message="Mô hình trả về giá trị dự báo không hữu hạn (NaN/Inf).",
            )
        return res
    except Exception as exc:
        return ModelForecastResult(
            model_id=model_id,
            model_name=MODEL_REGISTRY[model_id]["name"],
            success=False,
            error_message=f"Lỗi huấn luyện mô hình: {exc}",
        )

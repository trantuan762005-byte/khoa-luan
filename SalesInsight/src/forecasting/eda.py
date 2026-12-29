"""Exploratory Time Series Analysis (EDA) for monthly Net Revenue (Phase 5).

Provides plain-Vietnamese interpretations of:
    - Descriptive distribution stats
    - Linear trend slope & direction
    - Augmented Dickey-Fuller (ADF) stationarity test
    - Seasonal Decomposition (additive / multiplicative when N >= 24)
    - ACF & PACF values with 95% confidence bounds (±1.96 / sqrt(N))
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class EDAReport:
    """Structured exploratory time series diagnostics with human-readable summaries."""

    n_months: int
    mean: float = 0.0
    std: float = 0.0
    cv_pct: Optional[float] = None
    min_value: float = 0.0
    max_value: float = 0.0
    median: float = 0.0
    trend_direction: str = "CHƯA ĐỦ DỮ LIỆU"
    trend_slope_per_month: float = 0.0
    trend_summary: str = ""
    adf_available: bool = False
    adf_statistic: Optional[float] = None
    adf_pvalue: Optional[float] = None
    is_stationary: Optional[bool] = None
    adf_summary: str = ""
    decomposition_available: bool = False
    decomposition_model: Optional[str] = None
    seasonal_strength: Optional[float] = None
    decomposition_df: Optional[Any] = None
    seasonality_summary: str = ""
    acf_values: List[float] = field(default_factory=list)
    pacf_values: List[float] = field(default_factory=list)
    acf_conf_bound: float = 0.0
    acf_summary: str = ""

    def to_summary_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.pop("decomposition_df", None)
        return d


def analyze_time_series_eda(series_df: Any, max_lags: int = 12) -> EDAReport:
    """Run statistical EDA on a gap-free monthly Net Revenue DataFrame."""
    import numpy as np
    import pandas as pd

    if series_df is None or len(series_df) == 0 or "NetRevenue" not in series_df.columns:
        return EDAReport(n_months=0, trend_summary="Không có dữ liệu chuỗi thời gian.")

    clean_df = series_df.dropna(subset=["NetRevenue"]).sort_values("MonthStart").reset_index(drop=True)
    y = clean_df["NetRevenue"].astype(float).to_numpy()
    n = len(y)
    if n == 0:
        return EDAReport(n_months=0, trend_summary="Chuỗi không có giá trị hợp lệ.")

    mean_v = float(np.mean(y))
    std_v = float(np.std(y, ddof=1)) if n >= 2 else 0.0
    cv_pct = round((std_v / abs(mean_v)) * 100.0, 2) if abs(mean_v) > 1e-9 else None

    # 1. Trend slope (simple OLS on time index)
    trend_dir = "ỔN ĐỊNH"
    slope = 0.0
    if n >= 3:
        t = np.arange(n, dtype=float)
        slope = float(np.polyfit(t, y, 1)[0])
        rel_change = (slope * (n - 1)) / abs(mean_v) if abs(mean_v) > 1e-9 else 0.0
        if rel_change > 0.08:
            trend_dir = "TĂNG"
            trend_summary = f"Xu hướng TĂNG trung bình {slope:+,.2f}/tháng ({rel_change * 100:+.1f}% trên toàn giai đoạn)."
        elif rel_change < -0.08:
            trend_dir = "GIẢM"
            trend_summary = f"Xu hướng GIẢM trung bình {slope:+,.2f}/tháng ({rel_change * 100:+.1f}% trên toàn giai đoạn)."
        else:
            trend_dir = "ỔN ĐỊNH"
            trend_summary = f"Doanh thu tương đối ỔN ĐỊNH (độ dốc {slope:+,.2f}/tháng, biên độ {cv_pct or 0:.1f}%)."
    else:
        trend_summary = "Cần tối thiểu 3 tháng dữ liệu để ước lượng xu hướng."

    # 2. ADF Stationarity Test
    adf_available = False
    adf_stat: Optional[float] = None
    adf_pval: Optional[float] = None
    is_stat: Optional[bool] = None
    adf_summary = "Cần tối thiểu 8 tháng có biến thiên để kiểm định tính dừng ADF."
    if n >= 8 and std_v > 1e-9:
        try:
            from statsmodels.tsa.stattools import adfuller

            res = adfuller(y, autolag="AIC")
            adf_available = True
            adf_stat = round(float(res[0]), 4)
            adf_pval = round(float(res[1]), 4)
            is_stat = bool(adf_pval < 0.05)
            if is_stat:
                adf_summary = (
                    f"Chuỗi CÓ tính dừng ở mức ý nghĩa 5% (ADF = {adf_stat:.3f}, p-value = {adf_pval:.4f} < 0.05). "
                    "Có thể mô hình hóa trực tiếp mà không bắt buộc sai phân."
                )
            else:
                adf_summary = (
                    f"Chuỗi KHÔNG dừng (ADF = {adf_stat:.3f}, p-value = {adf_pval:.4f} ≥ 0.05). "
                    "Nên áp dụng sai phân (d ≥ 1) cho ARIMA/SARIMA hoặc dùng mô hình có xu hướng như Holt."
                )
        except Exception as exc:
            adf_summary = f"Không thực hiện được kiểm định ADF: {exc}"

    # 3. Seasonal Decomposition (requires >= 2 full cycles = 24 months)
    decomp_available = False
    decomp_model: Optional[str] = None
    seasonal_strength: Optional[float] = None
    decomp_df: Optional[Any] = None
    seasonality_summary = (
        f"Chưa đủ 24 tháng ({n}/24) để tách chu kỳ mùa vụ 12 tháng một cách đáng tin cậy."
    )
    if n >= 24 and std_v > 1e-9:
        try:
            from statsmodels.tsa.seasonal import seasonal_decompose

            decomp_model = "multiplicative" if bool((y > 0).all()) else "additive"
            s = pd.Series(y, index=pd.to_datetime(clean_df["MonthStart"]))
            dec = seasonal_decompose(s, model=decomp_model, period=12, extrapolate_trend="freq")
            resid = np.asarray(dec.resid.dropna(), dtype=float)
            seas_plus_resid = np.asarray((dec.seasonal + dec.resid).dropna(), dtype=float)
            var_sr = float(np.var(seas_plus_resid))
            if var_sr > 1e-9:
                seasonal_strength = round(max(0.0, 1.0 - float(np.var(resid)) / var_sr), 3)
            decomp_df = pd.DataFrame(
                {
                    "Period": clean_df["Period"].values,
                    "Observed": y,
                    "Trend": dec.trend.values,
                    "Seasonal": dec.seasonal.values,
                    "Residual": dec.resid.values,
                }
            )
            decomp_available = True
            if (seasonal_strength or 0.0) >= 0.4:
                seasonality_summary = (
                    f"Phát hiện tính mùa vụ RÕ RỆT (strength = {seasonal_strength:.2f}, mô hình {decomp_model}). "
                    "Rất nên ưu tiên Holt-Winters và SARIMA để so sánh."
                )
            else:
                seasonality_summary = (
                    f"Tính mùa vụ yếu/trung bình (strength = {seasonal_strength or 0:.2f}, mô hình {decomp_model}). "
                    "Các mô hình xu hướng đơn giản (Holt, ARIMA) có thể ổn định hơn."
                )
        except Exception as exc:
            seasonality_summary = f"Không tách được mùa vụ: {exc}"

    # 4. ACF & PACF analysis
    acf_vals: List[float] = []
    pacf_vals: List[float] = []
    conf_bound = round(1.96 / (n ** 0.5), 4) if n > 0 else 0.0
    acf_summary = "Cần tối thiểu 6 tháng để phân tích tự tương quan ACF/PACF."
    if n >= 6 and std_v > 1e-9:
        safe_lag_acf = min(max_lags, n - 1)
        safe_lag_pacf = min(max_lags, max(1, (n // 2) - 1))
        try:
            from statsmodels.tsa.stattools import acf, pacf

            acf_vals = [round(float(v), 4) for v in acf(y, nlags=safe_lag_acf, fft=False)]
            pacf_vals = [round(float(v), 4) for v in pacf(y, nlags=safe_lag_pacf, method="ywm")]
            sig_lags = [idx for idx, val in enumerate(acf_vals[1:], start=1) if abs(val) > conf_bound]
            if sig_lags:
                acf_summary = (
                    f"ACF có độ trễ vượt ngưỡng ý nghĩa 95% (±{conf_bound:.2f}) tại lag: {sig_lags[:5]}. "
                    "Điều này gợi ý doanh thu tháng sau phụ thuộc vào các tháng trước đó."
                )
            else:
                acf_summary = (
                    f"Không có độ trễ nào vượt ngưỡng ±{conf_bound:.2f}; chuỗi có tự tương quan yếu."
                )
        except Exception as exc:
            acf_summary = f"Không tính được ACF/PACF: {exc}"

    return EDAReport(
        n_months=n,
        mean=round(mean_v, 2),
        std=round(std_v, 2),
        cv_pct=cv_pct,
        min_value=round(float(np.min(y)), 2),
        max_value=round(float(np.max(y)), 2),
        median=round(float(np.median(y)), 2),
        trend_direction=trend_dir,
        trend_slope_per_month=round(slope, 2),
        trend_summary=trend_summary,
        adf_available=adf_available,
        adf_statistic=adf_stat,
        adf_pvalue=adf_pval,
        is_stationary=is_stat,
        adf_summary=adf_summary,
        decomposition_available=decomp_available,
        decomposition_model=decomp_model,
        seasonal_strength=seasonal_strength,
        decomposition_df=decomp_df,
        seasonality_summary=seasonality_summary,
        acf_values=acf_vals,
        pacf_values=pacf_vals,
        acf_conf_bound=conf_bound,
        acf_summary=acf_summary,
    )

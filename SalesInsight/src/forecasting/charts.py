"""Interactive Plotly chart builders for Time Series EDA, Forecasting & Evaluation (Phase 5)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from config import COLORS
from src.forecasting.eda import EDAReport


def _apply_layout(fig: Any, title: str, height: int = 340, xaxis_title: str = "", yaxis_title: str = "") -> Any:
    fig.update_layout(
        title=dict(text=title, x=0.01, font=dict(size=14, color=COLORS["navy"], family="Be Vietnam Pro, Inter, sans-serif")),
        height=height,
        margin=dict(l=16, r=16, t=48, b=20),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color=COLORS["text_secondary"], size=12, family="Inter, Be Vietnam Pro, sans-serif"),
        xaxis=dict(title=xaxis_title, gridcolor="#F1F5F9", linecolor="#E2E8F0", tickfont=dict(size=11)),
        yaxis=dict(title=yaxis_title, gridcolor="#F1F5F9", linecolor="#E2E8F0", tickfont=dict(size=11)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, font=dict(size=11)),
        hovermode="x unified",
    )
    return fig


def build_monthly_series_eda_chart(series_df: Any, title: str = "Chuỗi thời gian Net Revenue theo tháng") -> Any:
    """Plot observed monthly revenue highlighting filled gap months distinctly."""
    import plotly.graph_objects as go

    fig = go.Figure()
    actual_mask = ~series_df["WasFilled"]
    fig.add_trace(
        go.Scatter(
            x=series_df["Period"],
            y=series_df["NetRevenue"],
            mode="lines+markers",
            name="Net Revenue",
            line=dict(color=COLORS["royal_blue"], width=2.5),
            marker=dict(
                size=7,
                color=[COLORS["royal_blue"] if ok else COLORS["alert_orange"] for ok in actual_mask],
            ),
            hovertemplate="<b>%{x}</b><br>Net Revenue: %{y:,.2f}<extra></extra>",
        )
    )
    filled_df = series_df[series_df["WasFilled"]]
    if len(filled_df) > 0:
        fig.add_trace(
            go.Scatter(
                x=filled_df["Period"],
                y=filled_df["NetRevenue"],
                mode="markers",
                name="Tháng đã xử lý thiếu",
                marker=dict(size=10, color=COLORS["alert_orange"], symbol="diamond"),
                hovertemplate="<b>%{x}</b> (Đã điền)<br>Giá trị: %{y:,.2f}<extra></extra>",
            )
        )
    return _apply_layout(fig, title, height=330, xaxis_title="Tháng", yaxis_title="Net Revenue")


def build_distribution_histogram(series_df: Any, title: str = "Phân phối doanh thu theo tháng") -> Any:
    import plotly.graph_objects as go

    vals = series_df["NetRevenue"].dropna()
    fig = go.Figure(
        go.Histogram(
            x=vals,
            nbinsx=min(15, max(5, len(vals) // 2)),
            marker=dict(color=COLORS["royal_blue"], line=dict(color="#FFFFFF", width=1)),
            hovertemplate="Khoảng doanh thu: %{x}<br>Số tháng: %{y}<extra></extra>",
        )
    )
    _apply_layout(fig, title, height=280, xaxis_title="Net Revenue / tháng", yaxis_title="Số tháng")
    fig.update_layout(hovermode="closest")
    return fig


def build_acf_pacf_chart(values: Sequence[float], conf_bound: float, title: str) -> Any:
    import plotly.graph_objects as go

    lags = list(range(len(values)))
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=lags,
            y=list(values),
            width=0.35,
            marker=dict(
                color=[
                    COLORS["navy"] if i == 0 else (COLORS["royal_blue"] if abs(v) > conf_bound else "#94A3B8")
                    for i, v in enumerate(values)
                ]
            ),
            hovertemplate="Lag %{x}: %{y:.3f}<extra></extra>",
            name="Correlation",
        )
    )
    fig.add_hline(y=conf_bound, line_dash="dash", line_color=COLORS["alert_orange"], line_width=1.2)
    fig.add_hline(y=-conf_bound, line_dash="dash", line_color=COLORS["alert_orange"], line_width=1.2)
    fig.add_hline(y=0, line_color="#64748B", line_width=1)
    _apply_layout(fig, title, height=270, xaxis_title="Lag (tháng)", yaxis_title="Hệ số")
    fig.update_layout(hovermode="closest", showlegend=False)
    return fig


def build_decomposition_chart(eda_report: EDAReport) -> Optional[Any]:
    if not eda_report.decomposition_available or eda_report.decomposition_df is None:
        return None
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    ddf = eda_report.decomposition_df
    fig = make_subplots(
        rows=4,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        subplot_titles=("Observed (Thực tế)", "Trend (Xu hướng)", "Seasonal (Mùa vụ)", "Residual (Phần dư)"),
    )
    series_cfg = [
        ("Observed", COLORS["navy"], 1),
        ("Trend", COLORS["royal_blue"], 2),
        ("Seasonal", COLORS["growth_green"], 3),
        ("Residual", COLORS["alert_orange"], 4),
    ]
    for col, color, row in series_cfg:
        fig.add_trace(
            go.Scatter(
                x=ddf["Period"],
                y=ddf[col],
                mode="lines",
                line=dict(color=color, width=2),
                name=col,
                hovertemplate="<b>%{x}</b><br>" + col + ": %{y:,.2f}<extra></extra>",
            ),
            row=row,
            col=1,
        )
    fig.update_layout(
        title=dict(
            text=f"Seasonal Decomposition ({eda_report.decomposition_model})",
            x=0.01,
            font=dict(size=14, color=COLORS["navy"]),
        ),
        height=540,
        margin=dict(l=16, r=16, t=54, b=20),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        showlegend=False,
        hovermode="x unified",
    )
    return fig


def build_forecast_comparison_chart(
    series_df: Any,
    future_rows: List[Dict[str, Any]],
    holdout_rows: List[Dict[str, Any]],
    selected_model_ids: Sequence[str],
    confidence_level: float = 0.95,
    title: str = "Actual Revenue vs. Forecasted Revenue (kèm Prediction Interval)",
) -> Any:
    import plotly.graph_objects as go

    palette = [COLORS["growth_green"], COLORS["royal_blue"], "#7C3AED", COLORS["alert_orange"], "#0EA5E9", "#475569"]
    fig = go.Figure()

    # Historical actuals
    hist_periods = series_df["Period"].astype(str).tolist()
    hist_vals = series_df["NetRevenue"].astype(float).tolist()
    fig.add_trace(
        go.Scatter(
            x=hist_periods,
            y=hist_vals,
            mode="lines+markers",
            name="Actual Revenue",
            line=dict(color=COLORS["navy"], width=2.8),
            marker=dict(size=6, color=COLORS["navy"]),
            hovertemplate="<b>%{x}</b><br>Actual: %{y:,.2f}<extra></extra>",
        )
    )

    last_hist_x = hist_periods[-1] if hist_periods else None
    last_hist_y = hist_vals[-1] if hist_vals else None

    for idx, model_id in enumerate(selected_model_ids):
        color = palette[idx % len(palette)]
        m_future = [r for r in future_rows if r["model_id"] == model_id]
        if not m_future:
            continue
        m_name = m_future[0]["model_name"]
        fx = [r["target_period"] for r in m_future]
        fy = [float(r["predicted_revenue"]) for r in m_future]

        # Connect seamlessly from the last historical observation
        plot_x = [last_hist_x] + fx if last_hist_x is not None else fx
        plot_y = [last_hist_y] + fy if last_hist_y is not None else fy

        # Prediction Interval band ONLY for the primary (first) selected model to stay uncluttered
        if idx == 0 and all(r.get("lower_bound") is not None and r.get("upper_bound") is not None for r in m_future):
            uppers = [float(r["upper_bound"]) for r in m_future]
            lowers = [float(r["lower_bound"]) for r in m_future]
            fig.add_trace(
                go.Scatter(
                    x=fx + fx[::-1],
                    y=uppers + lowers[::-1],
                    fill="toself",
                    fillcolor="rgba(22, 163, 74, 0.14)",
                    line=dict(color="rgba(255,255,255,0)"),
                    hoverinfo="skip",
                    name=f"{int(confidence_level * 100)}% Prediction Interval ({m_name})",
                )
            )

        fig.add_trace(
            go.Scatter(
                x=plot_x,
                y=plot_y,
                mode="lines+markers",
                name=f"Forecast — {m_name}",
                line=dict(color=color, width=2.4, dash="dash"),
                marker=dict(size=7, symbol="diamond", color=color),
                hovertemplate="<b>%{x}</b><br>" + m_name + ": %{y:,.2f}<extra></extra>",
            )
        )

        # Optional holdout validation overlay for primary model
        if idx == 0:
            m_hold = [r for r in holdout_rows if r["model_id"] == model_id]
            if m_hold:
                fig.add_trace(
                    go.Scatter(
                        x=[r["target_period"] for r in m_hold],
                        y=[float(r["predicted_revenue"]) for r in m_hold],
                        mode="markers+lines",
                        name=f"Validation Backtest ({m_name})",
                        line=dict(color=COLORS["alert_orange"], width=1.6, dash="dot"),
                        marker=dict(size=7, symbol="x", color=COLORS["alert_orange"]),
                        hovertemplate="<b>%{x}</b><br>Backtest: %{y:,.2f}<extra></extra>",
                    )
                )

    return _apply_layout(fig, title, height=390, xaxis_title="Tháng", yaxis_title="Net Revenue")


def build_model_metrics_bar_chart(evaluations: List[Dict[str, Any]], metric: str = "wape") -> Optional[Any]:
    import plotly.graph_objects as go

    ok = [e for e in evaluations if e.get("status") == "SUCCESS" and e.get(metric) is not None]
    if not ok:
        return None
    ok_sorted = sorted(ok, key=lambda e: float(e[metric]))
    labels = [e["model_name"] for e in ok_sorted]
    vals = [float(e[metric]) for e in ok_sorted]
    colors = [COLORS["growth_green"] if e.get("is_recommended") else COLORS["royal_blue"] for e in ok_sorted]
    unit = "%" if metric in ("wape", "mape", "smape") else ""
    fig = go.Figure(
        go.Bar(
            x=labels,
            y=vals,
            marker=dict(color=colors),
            text=[f"{v:,.2f}{unit}" if metric != "composite_score" else f"{v:.3f}" for v in vals],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>" + metric.upper() + ": %{y:,.3f}" + unit + "<extra></extra>",
        )
    )
    _apply_layout(
        fig,
        f"So sánh hiệu suất mô hình theo {metric.upper()} (thấp hơn = tốt hơn)",
        height=310,
        xaxis_title="Mô hình",
        yaxis_title=f"{metric.upper()} {f'({unit})' if unit else ''}",
    )
    fig.update_layout(hovermode="closest")
    return fig


def build_residuals_chart(holdout_rows: List[Dict[str, Any]], model_id: str) -> Optional[Any]:
    import plotly.graph_objects as go

    rows = [r for r in holdout_rows if r.get("model_id") == model_id]
    if not rows:
        return None
    fig = go.Figure(
        go.Bar(
            x=[r["target_period"] for r in rows],
            y=[float(r["residual"]) for r in rows],
            marker=dict(
                color=[COLORS["royal_blue"] if float(r["residual"]) >= 0 else COLORS["alert_orange"] for r in rows]
            ),
            hovertemplate="<b>%{x}</b><br>Phần dư (Actual − Pred): %{y:+,.2f}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_color="#64748B", line_width=1)
    _apply_layout(fig, f"Residual Analysis — {rows[0]['model_name']}", height=290, xaxis_title="Tháng kiểm định", yaxis_title="Phần dư")
    fig.update_layout(hovermode="closest")
    return fig


def build_actual_vs_predicted_chart(
    holdout_rows: List[Dict[str, Any]],
    model_ids: Sequence[str],
) -> Optional[Any]:
    """Direct Actual vs Predicted comparison on the validation window."""
    import plotly.graph_objects as go

    if not holdout_rows or not model_ids:
        return None

    palette = [COLORS["royal_blue"], COLORS["growth_green"], "#7C3AED", COLORS["alert_orange"], "#0EA5E9"]
    fig = go.Figure()

    # Plot actual series from first matching model
    first_rows = sorted(
        [r for r in holdout_rows if r.get("model_id") == model_ids[0]],
        key=lambda r: r["target_period"],
    )
    if first_rows:
        fig.add_trace(
            go.Scatter(
                x=[r["target_period"] for r in first_rows],
                y=[float(r["actual_revenue"]) for r in first_rows],
                mode="lines+markers",
                name="Actual Revenue",
                line=dict(color=COLORS["navy"], width=3),
                marker=dict(size=8, color=COLORS["navy"]),
                hovertemplate="<b>%{x}</b><br>Actual: %{y:,.2f}<extra></extra>",
            )
        )

    for idx, mid in enumerate(model_ids):
        rows = sorted(
            [r for r in holdout_rows if r.get("model_id") == mid],
            key=lambda r: r["target_period"],
        )
        if not rows:
            continue
        fig.add_trace(
            go.Scatter(
                x=[r["target_period"] for r in rows],
                y=[float(r["predicted_revenue"]) for r in rows],
                mode="lines+markers",
                name=f"Predicted — {rows[0]['model_name']}",
                line=dict(color=palette[idx % len(palette)], width=2.2, dash="dash"),
                marker=dict(size=7, symbol="diamond", color=palette[idx % len(palette)]),
                hovertemplate="<b>%{x}</b><br>" + rows[0]["model_name"] + ": %{y:,.2f}<extra></extra>",
            )
        )

    return _apply_layout(
        fig,
        "Actual vs. Predicted (trên tập kiểm định theo thời gian)",
        height=320,
        xaxis_title="Tháng kiểm định",
        yaxis_title="Net Revenue",
    )


def build_error_distribution_chart(
    holdout_rows: List[Dict[str, Any]],
    model_id: str,
) -> Optional[Any]:
    """Histogram of validation forecast errors (Actual - Predicted)."""
    import plotly.graph_objects as go

    rows = [r for r in holdout_rows if r.get("model_id") == model_id]
    if not rows:
        return None
    errors = [float(r["residual"]) for r in rows]
    fig = go.Figure(
        go.Histogram(
            x=errors,
            nbinsx=min(10, max(3, len(errors))),
            marker=dict(color=COLORS["royal_blue"], line=dict(color="#FFFFFF", width=1)),
            hovertemplate="Khoảng sai số: %{x}<br>Số điểm: %{y}<extra></extra>",
        )
    )
    fig.add_vline(x=0, line_dash="dash", line_color=COLORS["alert_orange"], line_width=1.6)
    _apply_layout(
        fig,
        f"Forecast Error Distribution — {rows[0]['model_name']}",
        height=290,
        xaxis_title="Sai số (Actual − Predicted)",
        yaxis_title="Tần suất",
    )
    fig.update_layout(hovermode="closest")
    return fig


def build_dimension_comparison_chart(evaluations: List[Dict[str, Any]]) -> Optional[Any]:
    """Grouped bar chart comparing top models across the 5 selection dimensions (0–100)."""
    import plotly.graph_objects as go

    ranked = [
        e for e in evaluations
        if e.get("status") == "SUCCESS" and e.get("selection_scores")
    ][:5]
    if not ranked:
        return None

    dims = [
        ("accuracy", "Accuracy"),
        ("stability", "Stability"),
        ("complexity", "Complexity"),
        ("data_suitability", "Suitability"),
        ("forecast_consistency", "Consistency"),
    ]
    palette = [COLORS["growth_green"], COLORS["royal_blue"], COLORS["navy"], COLORS["alert_orange"], "#6366F1"]
    fig = go.Figure()
    for idx, entry in enumerate(ranked):
        sc = entry["selection_scores"]
        fig.add_trace(
            go.Bar(
                name=entry["model_name"],
                x=[label for _, label in dims],
                y=[float(sc.get(key, 0.0)) for key, _ in dims],
                marker=dict(color=palette[idx % len(palette)]),
                hovertemplate="<b>%{x}</b><br>" + entry["model_name"] + ": %{y:.1f}/100<extra></extra>",
            )
        )
    fig.update_layout(barmode="group")
    _apply_layout(
        fig,
        "So sánh đa tiêu chí 5 chiều lựa chọn mô hình (thang điểm 0–100, cao hơn = tốt hơn)",
        height=340,
        xaxis_title="Tiêu chí đánh giá",
        yaxis_title="Điểm (0–100)",
    )
    fig.update_yaxes(range=[0, 105])
    fig.update_layout(hovermode="closest")
    return fig

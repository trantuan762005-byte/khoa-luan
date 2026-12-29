"""Phase 3 Data Quality & Analytics Plotly chart helpers."""

from __future__ import annotations

from typing import Any, List, Optional

from config import COLORS
from src.data.models import SEVERITY_CRITICAL, SEVERITY_INFO, SEVERITY_WARNING, ValidationReport


def _base_layout(fig: Any, title: str, height: int = 340, xaxis_title: str = "", yaxis_title: str = "") -> Any:
    fig.update_layout(
        title=dict(text=title, x=0.01, font=dict(size=14, color=COLORS["navy"], family="Be Vietnam Pro, Inter, sans-serif")),
        height=height,
        margin=dict(l=16, r=16, t=46, b=18),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color=COLORS["text_secondary"], size=12, family="Inter, Be Vietnam Pro, sans-serif"),
        xaxis=dict(title=xaxis_title, gridcolor="#F1F5F9", linecolor="#E2E8F0", tickfont=dict(size=11)),
        yaxis=dict(title=yaxis_title, gridcolor="#F1F5F9", linecolor="#E2E8F0", tickfont=dict(size=11)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, font=dict(size=11)),
        hovermode="x unified",
    )
    return fig


def build_quality_issues_chart(report: ValidationReport) -> Optional[Any]:
    """Horizontal bar chart summarizing detected data quality issues by severity."""
    issues = [i for i in report.issues if i.affected_count > 0]
    if not issues:
        return None
    import plotly.graph_objects as go

    issues_sorted = sorted(issues, key=lambda i: i.affected_count)
    labels = [i.name[:44] + ("..." if len(i.name) > 44 else "") for i in issues_sorted]
    counts = [i.affected_count for i in issues_sorted]
    color_map = {
        SEVERITY_CRITICAL: COLORS["danger_red"],
        SEVERITY_WARNING: COLORS["alert_orange"],
        SEVERITY_INFO: COLORS["royal_blue"],
    }
    colors = [color_map.get(i.severity, COLORS["royal_blue"]) for i in issues_sorted]

    fig = go.Figure(
        go.Bar(
            x=counts,
            y=labels,
            orientation="h",
            marker=dict(color=colors, line=dict(width=0)),
            text=[f"{i.affected_count} ({i.affected_pct:.1f}%)" for i in issues_sorted],
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>Bản ghi ảnh hưởng: %{x}<extra></extra>",
        )
    )
    _base_layout(fig, "Phân bố lỗi chất lượng dữ liệu theo số bản ghi", height=max(260, len(issues) * 34 + 90), xaxis_title="Số bản ghi")
    fig.update_layout(hovermode="closest")
    return fig


def build_revenue_trend_chart(df_period: Any, x_col: str, title: str = "Xu hướng doanh thu", height: int = 340) -> Any:
    """Line chart showing Net Revenue alongside Gross Revenue."""
    import plotly.graph_objects as go

    fig = go.Figure()
    if "NetRevenue" in df_period.columns:
        fig.add_trace(
            go.Scatter(
                x=df_period[x_col],
                y=df_period["NetRevenue"],
                mode="lines+markers",
                name="Net Revenue",
                line=dict(color=COLORS["royal_blue"], width=2.8),
                marker=dict(size=6, color=COLORS["royal_blue"]),
                hovertemplate="<b>%{x}</b><br>Net Revenue: %{y:,.2f}<extra></extra>",
            )
        )
    if "GrossRevenue" in df_period.columns:
        fig.add_trace(
            go.Scatter(
                x=df_period[x_col],
                y=df_period["GrossRevenue"],
                mode="lines",
                name="Gross Revenue",
                line=dict(color=COLORS["navy"], width=1.6, dash="dot"),
                hovertemplate="<b>%{x}</b><br>Gross Revenue: %{y:,.2f}<extra></extra>",
            )
        )
    if "ReturnValue" in df_period.columns and bool((df_period["ReturnValue"] > 0).any()):
        fig.add_trace(
            go.Bar(
                x=df_period[x_col],
                y=-df_period["ReturnValue"],
                name="Return Value",
                marker=dict(color="rgba(234, 88, 12, 0.45)"),
                hovertemplate="<b>%{x}</b><br>Return Value: %{customdata:,.2f}<extra></extra>",
                customdata=df_period["ReturnValue"],
            )
        )
    return _base_layout(fig, title, height=height, xaxis_title="Kỳ", yaxis_title="Doanh thu")


def build_bar_chart(
    df: Any,
    x_col: str,
    y_col: str,
    title: str,
    color: Optional[str] = None,
    height: int = 320,
    x_title: str = "",
    y_title: str = "Doanh thu",
) -> Any:
    import plotly.graph_objects as go

    fig = go.Figure(
        go.Bar(
            x=df[x_col],
            y=df[y_col],
            marker=dict(color=color or COLORS["royal_blue"]),
            hovertemplate="<b>%{x}</b><br>" + y_title + ": %{y:,.2f}<extra></extra>",
        )
    )
    _base_layout(fig, title, height=height, xaxis_title=x_title, yaxis_title=y_title)
    fig.update_layout(hovermode="closest")
    return fig


def build_horizontal_bar_chart(
    df: Any,
    label_col: str,
    value_col: str,
    title: str,
    color: Optional[str] = None,
    height: int = 340,
    value_label: str = "Giá trị",
    extra_col: Optional[str] = None,
    extra_label: str = "Tỷ trọng (%)",
) -> Any:
    import plotly.graph_objects as go

    plot_df = df.iloc[::-1] if len(df) > 1 else df
    hover = "<b>%{y}</b><br>" + value_label + ": %{x:,.2f}"
    custom = None
    if extra_col and extra_col in plot_df.columns:
        custom = plot_df[extra_col]
        hover += "<br>" + extra_label + ": %{customdata:.2f}%"
    hover += "<extra></extra>"

    fig = go.Figure(
        go.Bar(
            x=plot_df[value_col],
            y=plot_df[label_col],
            orientation="h",
            marker=dict(color=color or COLORS["royal_blue"]),
            customdata=custom,
            hovertemplate=hover,
        )
    )
    _base_layout(fig, title, height=height, xaxis_title=value_label)
    fig.update_layout(hovermode="closest")
    return fig


def build_donut_chart(
    df: Any,
    label_col: str,
    value_col: str,
    title: str,
    height: int = 320,
    max_slices: int = 7,
) -> Any:
    import pandas as pd
    import plotly.graph_objects as go

    positive = df[df[value_col] > 0].sort_values(value_col, ascending=False).copy()
    if len(positive) > max_slices:
        head = positive.iloc[:max_slices].copy()
        other_sum = float(positive.iloc[max_slices:][value_col].sum())
        other_row = pd.DataFrame([{label_col: "Khác", value_col: other_sum}])
        positive = pd.concat([head[[label_col, value_col]], other_row], ignore_index=True)

    palette: List[str] = [
        COLORS["royal_blue"],
        COLORS["navy"],
        "#3B82F6",
        COLORS["growth_green"],
        COLORS["alert_orange"],
        "#6366F1",
        "#0EA5E9",
        "#64748B",
    ]
    fig = go.Figure(
        go.Pie(
            labels=positive[label_col],
            values=positive[value_col],
            hole=0.52,
            marker=dict(colors=palette[: max(1, len(positive))]),
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>Net Revenue: %{value:,.2f}<br>Tỷ trọng: %{percent}<extra></extra>",
        )
    )
    fig.update_layout(
        title=dict(text=title, x=0.01, font=dict(size=14, color=COLORS["navy"], family="Be Vietnam Pro, Inter, sans-serif")),
        height=height,
        margin=dict(l=16, r=16, t=46, b=16),
        paper_bgcolor="#FFFFFF",
        legend=dict(orientation="v", yanchor="middle", y=0.5, font=dict(size=11)),
    )
    return fig


def build_heatmap_chart(
    pivot_df: Any,
    title: str,
    height: int = 320,
    xaxis_title: str = "Tháng",
    yaxis_title: str = "Năm",
) -> Any:
    import plotly.graph_objects as go

    fig = go.Figure(
        go.Heatmap(
            z=pivot_df.values,
            x=[str(c) for c in pivot_df.columns],
            y=[str(r) for r in pivot_df.index],
            colorscale=[[0.0, "#EFF6FF"], [0.5, "#60A5FA"], [1.0, "#0F172A"]],
            hovertemplate="<b>%{y} — %{x}</b><br>Net Revenue: %{z:,.2f}<extra></extra>",
        )
    )
    _base_layout(fig, title, height=height, xaxis_title=xaxis_title, yaxis_title=yaxis_title)
    fig.update_layout(hovermode="closest")
    return fig


def build_treemap_chart(df: Any, path_cols: List[str], value_col: str, title: str, height: int = 380) -> Any:
    import plotly.express as px

    fig = px.treemap(
        df,
        path=path_cols,
        values=value_col,
        color=value_col,
        color_continuous_scale=["#DBEAFE", "#2563EB", "#0F172A"],
        title=title,
    )
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=46, b=8),
        paper_bgcolor="#FFFFFF",
        title=dict(x=0.01, font=dict(size=14, color=COLORS["navy"], family="Be Vietnam Pro, Inter, sans-serif")),
        coloraxis_showscale=False,
    )
    fig.update_traces(hovertemplate="<b>%{label}</b><br>Net Revenue: %{value:,.2f}<extra></extra>")
    return fig


def build_growth_bar_chart(
    df_period: Any,
    period_col: str = "Period",
    growth_col: str = "GrowthPct",
    title: str = "Tốc độ tăng trưởng qua các kỳ (%)",
    height: int = 280,
) -> Any:
    """Bar chart coloring positive growth green and declines orange/red."""
    import pandas as pd
    import plotly.graph_objects as go

    valid = df_period[df_period[growth_col].notna()].copy()
    colors = [
        COLORS["growth_green"] if float(v) >= 0 else COLORS["alert_orange"]
        for v in valid[growth_col]
    ]
    fig = go.Figure(
        go.Bar(
            x=valid[period_col],
            y=valid[growth_col],
            marker=dict(color=colors),
            text=[f"{float(v):+.1f}%" for v in valid[growth_col]],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>Tăng trưởng: %{y:+.2f}%<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_color="#94A3B8", line_width=1)
    _base_layout(fig, title, height=height, xaxis_title="Kỳ", yaxis_title="Tăng trưởng (%)")
    fig.update_layout(hovermode="closest")
    _ = pd
    return fig


def build_product_delta_chart(
    df: Any,
    label_col: str = "Product",
    delta_col: str = "RevenueDelta",
    title: str = "Biến động doanh thu giữa 2 nửa kỳ",
    height: int = 340,
) -> Any:
    """Diverging horizontal bar chart for increasing vs declining products."""
    import plotly.graph_objects as go

    ordered = df.sort_values(delta_col, ascending=True)
    colors = [
        COLORS["growth_green"] if float(v) >= 0 else COLORS["danger_red"]
        for v in ordered[delta_col]
    ]
    fig = go.Figure(
        go.Bar(
            x=ordered[delta_col],
            y=ordered[label_col],
            orientation="h",
            marker=dict(color=colors),
            hovertemplate="<b>%{y}</b><br>Chênh lệch Net Revenue: %{x:+,.2f}<extra></extra>",
        )
    )
    fig.add_vline(x=0, line_color="#94A3B8", line_width=1)
    _base_layout(fig, title, height=height, xaxis_title="Chênh lệch doanh thu")
    fig.update_layout(hovermode="closest")
    return fig


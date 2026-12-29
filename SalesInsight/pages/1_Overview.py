"""Module 1: Overview Dashboard (Phase 4 — Full Live Analytics)."""

from __future__ import annotations

from typing import Optional

import streamlit as st

from src.analytics import (
    aggregate_revenue_by_period,
    analyze_categories,
    analyze_products,
    apply_filters,
    calculate_kpis,
    inspect_analytics_capabilities,
    normalize_processed_dataframe,
)
from src.analytics.charts import (
    build_bar_chart,
    build_donut_chart,
    build_horizontal_bar_chart,
    build_revenue_trend_chart,
)
from src.database.storage import StorageError, get_repository
from src.ui.components import (
    init_page_shell,
    render_chart_slot,
    render_empty_state,
    render_error_state,
    render_global_filter_bar,
    render_kpi_grid,
    render_loading_state,
    render_section_header,
    render_view_state_review_control,
)
from src.ui.state import get_active_dataset


def _fmt_money(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:,.2f}"


def _fmt_pct(value: Optional[float], signed: bool = True) -> str:
    if value is None:
        return "—"
    return f"{value:+.2f}%" if signed else f"{value:.2f}%"


init_page_shell("overview")
view_state = render_view_state_review_control("overview")
filters = render_global_filter_bar("overview")
active_meta = get_active_dataset()

if view_state == "loading":
    render_loading_state(
        title="Đang tính toán chỉ số KPI và biểu đồ tổng quan...",
        detail="Đang tổng hợp Gross Revenue, Return Value, Net Revenue và biểu đồ theo bộ lọc.",
    )
elif view_state == "error":
    render_error_state("overview")
elif active_meta is None or view_state == "empty":
    render_empty_state(
        title="Chưa có dữ liệu bán hàng để tổng hợp KPI",
        message=(
            "Màn hình Overview Dashboard chỉ hiển thị số liệu từ Processed Data thực tế. "
            "Hãy tải lên và chạy ETL tại Data Management để kích hoạt toàn bộ KPI và 5 biểu đồ."
        ),
        icon="📊",
        tips=[
            "Net Revenue (= Gross Revenue − Return Value) là chỉ số doanh thu chính.",
            "Đơn hủy (InvoiceNo bắt đầu bằng 'C') không được tính vào doanh thu.",
        ],
        primary_action_label="Tải dataset tại Data Management",
        primary_action_page="pages/2_Data_Management.py",
        button_key="si_overview_goto_dm",
    )
else:
    try:
        repo = get_repository()
        raw_processed = repo.read_processed_df(active_meta.dataset_id)
        full_df = normalize_processed_dataframe(raw_processed)
    except (StorageError, Exception) as exc:
        render_error_state(
            "overview",
            title="Không thể đọc Processed Data của bộ dữ liệu đang chọn",
            message=str(exc),
            error_code="OVERVIEW_DATA_LOAD_ERROR",
            suggestion="Chạy lại ETL tại Data Management hoặc chọn dataset khác trong thư viện.",
        )
        st.stop()

    caps = inspect_analytics_capabilities(full_df)
    filtered_df = apply_filters(full_df, filters)

    if len(filtered_df) == 0:
        render_empty_state(
            title="Không có giao dịch nào khớp với bộ lọc hiện tại",
            message="Hãy mở rộng khoảng thời gian hoặc bỏ bớt bộ lọc Danh mục / Khu vực / Sản phẩm.",
            icon="🔎",
        )
        st.stop()

    kpis = calculate_kpis(filtered_df, full_df=full_df, filters=filters)

    # Audit banner showing reconciliation & cancelled exclusions transparently
    order_def_label = (
        "số InvoiceNo duy nhất hợp lệ"
        if kpis.orders_definition == "UNIQUE_INVOICES"
        else "số dòng giao dịch bán hợp lệ (dataset thiếu InvoiceNo)"
    )
    st.caption(
        f"**Quy tắc hạch toán:** Net Revenue = Gross Revenue − Return Value "
        f"({_fmt_money(kpis.gross_revenue)} − {_fmt_money(kpis.return_value)} = {_fmt_money(kpis.net_revenue)}) · "
        f"**Total Orders:** {order_def_label} · **AOV:** Net Revenue ÷ Total Orders · "
        f"**Loại trừ đơn hủy:** {kpis.cancelled_rows:,} dòng ({_fmt_money(kpis.cancelled_value)})."
    )

    render_section_header(
        "Chỉ số kinh doanh cốt lõi (KPI)",
        f"Khoảng dữ liệu đang lọc: {kpis.date_start or '—'} → {kpis.date_end or '—'} ({kpis.calendar_days} ngày lịch / {kpis.active_trading_days} ngày phát sinh đơn).",
    )

    growth_tone = "neutral"
    if kpis.revenue_growth_pct is not None:
        growth_tone = "positive" if kpis.revenue_growth_pct >= 0 else "warning"

    return_sub = (
        f"Tỷ lệ hoàn trả: {kpis.return_rate_pct:.2f}% ({kpis.return_rows:,} dòng)"
        if kpis.return_rate_pct is not None
        else f"{kpis.return_rows:,} dòng hoàn trả"
    )

    render_kpi_grid(
        [
            {
                "label": "Net Revenue (Chính)",
                "value": _fmt_money(kpis.net_revenue),
                "icon": "💰",
                "delta": _fmt_pct(kpis.revenue_growth_pct) if kpis.revenue_growth_pct is not None else None,
                "delta_tone": growth_tone,
                "subtitle": kpis.growth_label,
            },
            {
                "label": "Gross Revenue",
                "value": _fmt_money(kpis.gross_revenue),
                "icon": "💵",
                "subtitle": "Tổng doanh thu đơn bán dương (không tính đơn hủy)",
            },
            {
                "label": "Return Value",
                "value": _fmt_money(kpis.return_value),
                "icon": "↩️",
                "subtitle": return_sub,
            },
            {
                "label": "Total Orders",
                "value": f"{kpis.total_orders:,}",
                "icon": "🧾",
                "subtitle": "Đơn bán duy nhất" if kpis.orders_definition == "UNIQUE_INVOICES" else "Dòng bán (thiếu InvoiceNo)",
            },
            {
                "label": "Total Products Sold",
                "value": f"{kpis.total_products_sold:,.0f}",
                "icon": "📦",
                "subtitle": f"Bán ra {kpis.gross_units_sold:,.0f} · Trả lại {kpis.returned_units:,.0f}",
            },
            {
                "label": "Average Order Value (AOV)",
                "value": _fmt_money(kpis.average_order_value),
                "icon": "🎯",
                "subtitle": "Net Revenue ÷ Total Orders",
            },
            {
                "label": "Revenue Growth",
                "value": _fmt_pct(kpis.revenue_growth_pct),
                "icon": "📈",
                "subtitle": kpis.growth_label,
            },
            {
                "label": "Average Daily Revenue",
                "value": _fmt_money(kpis.average_daily_revenue),
                "icon": "📅",
                "subtitle": f"Trung bình trên {kpis.calendar_days} ngày lịch",
            },
        ],
        columns=4,
    )

    # ── 5 Synchronized Interactive Charts ──
    render_section_header(
        "Biểu đồ tổng quan",
        "Toàn bộ 5 biểu đồ Plotly đều cập nhật đồng bộ theo bộ lọc ở trên.",
    )

    monthly_df = aggregate_revenue_by_period(filtered_df, granularity="monthly")
    if len(monthly_df) > 0:
        st.plotly_chart(
            build_revenue_trend_chart(
                monthly_df,
                x_col="Period",
                title="Revenue Trend — Net Revenue, Gross Revenue & Return Value theo tháng",
                height=340,
            ),
            use_container_width=True,
        )
    else:
        render_chart_slot("Revenue Trend", "Cần dữ liệu có cột InvoiceDate hợp lệ.", "Plotly Line Chart")

    cat_res = analyze_categories(filtered_df)
    prod_res = analyze_products(filtered_df, top_n=10)

    row1_l, row1_r = st.columns(2)
    with row1_l:
        if cat_res["available"] and len(cat_res["summary"]) > 0:
            st.plotly_chart(
                build_bar_chart(
                    cat_res["summary"],
                    x_col="Category",
                    y_col="NetRevenue",
                    title="Revenue by Category (Net Revenue)",
                    height=330,
                    x_title="Danh mục",
                    y_title="Net Revenue",
                ),
                use_container_width=True,
            )
        else:
            render_chart_slot(
                "Revenue by Category",
                "So sánh doanh thu giữa các danh mục sản phẩm.",
                "Plotly Bar Chart",
                empty_message=cat_res.get("reason") or "Thiếu cột Category trong dataset.",
            )

    with row1_r:
        if prod_res["available"] and len(prod_res["top_by_revenue"]) > 0:
            st.plotly_chart(
                build_horizontal_bar_chart(
                    prod_res["top_by_revenue"],
                    label_col="Product",
                    value_col="NetRevenue",
                    title="Top 10 Products by Net Revenue",
                    height=330,
                    value_label="Net Revenue",
                    extra_col="ContributionPct",
                    extra_label="Tỷ trọng",
                ),
                use_container_width=True,
            )
        else:
            render_chart_slot("Top 10 Products", "Sản phẩm đóng góp doanh thu cao nhất.", "Plotly Horizontal Bar")

    row2_l, row2_r = st.columns(2)
    with row2_l:
        if cat_res["available"] and len(cat_res["summary"]) > 0:
            st.plotly_chart(
                build_donut_chart(
                    cat_res["summary"],
                    label_col="Category",
                    value_col="NetRevenue",
                    title="Sales Distribution theo Danh mục (Net Revenue)",
                    height=330,
                ),
                use_container_width=True,
            )
        elif prod_res["available"] and len(prod_res["top_by_revenue"]) > 0:
            st.plotly_chart(
                build_donut_chart(
                    prod_res["top_by_revenue"],
                    label_col="Product",
                    value_col="NetRevenue",
                    title="Sales Distribution — Top 10 Products (không có Category)",
                    height=330,
                ),
                use_container_width=True,
            )
        else:
            render_chart_slot("Sales Distribution", "Cơ cấu tỷ trọng doanh thu.", "Plotly Donut Chart")

    with row2_r:
        if len(monthly_df) > 0:
            st.plotly_chart(
                build_bar_chart(
                    monthly_df,
                    x_col="Period",
                    y_col="NetRevenue",
                    title="Monthly Performance (Net Revenue theo tháng)",
                    height=330,
                    x_title="Tháng",
                    y_title="Net Revenue",
                ),
                use_container_width=True,
            )
        else:
            render_chart_slot("Monthly Performance", "So sánh doanh thu giữa các tháng.", "Plotly Column Chart")

    # Helpful capability transparency note
    missing_dims = []
    if not caps["has_category"]:
        missing_dims.append("Category")
    if not caps["has_region"]:
        missing_dims.append("Country/Region")
    if not caps["has_customer"]:
        missing_dims.append("CustomerID")
    if missing_dims:
        st.info(
            f"Lưu ý phạm vi dữ liệu: Bộ dữ liệu hiện không có trường {', '.join(missing_dims)}. "
            "Các biểu đồ và tab tương ứng sẽ tự động ẩn hoặc chuyển sang hiển thị theo sản phẩm."
        )

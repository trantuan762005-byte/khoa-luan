"""Module 3: Sales Analytics (Phase 4 — Full Interactive Implementation)."""

from __future__ import annotations

from typing import Optional

import streamlit as st

from src.analytics import (
    GRANULARITY_OPTIONS,
    aggregate_revenue_by_period,
    analyze_categories,
    analyze_customers,
    analyze_products,
    analyze_regions,
    apply_filters,
    build_year_month_heatmap_pivot,
    compute_period_comparisons,
    inspect_analytics_capabilities,
    normalize_processed_dataframe,
)
from src.analytics.charts import (
    build_bar_chart,
    build_donut_chart,
    build_growth_bar_chart,
    build_heatmap_chart,
    build_horizontal_bar_chart,
    build_product_delta_chart,
    build_revenue_trend_chart,
    build_treemap_chart,
)
from src.database.storage import StorageError, get_repository
from src.ui.components import (
    init_page_shell,
    render_empty_state,
    render_error_state,
    render_global_filter_bar,
    render_kpi_grid,
    render_loading_state,
    render_section_header,
    render_view_state_review_control,
)
from src.ui.state import KEY_ANALYTICS_DRILLDOWN, get_active_dataset


def _fmt_money(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:,.2f}"


def _fmt_pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:+.2f}%"


init_page_shell("sales_analytics")
view_state = render_view_state_review_control("sales_analytics")
filters = render_global_filter_bar("sales_analytics")
active_meta = get_active_dataset()

if view_state == "loading":
    render_loading_state(
        title="Đang thực thi phân tích bán hàng đa chiều...",
        detail="Đang tổng hợp dữ liệu theo thời gian, sản phẩm, danh mục, khu vực và khách hàng.",
    )
elif view_state == "error":
    render_error_state("sales_analytics")
elif active_meta is None or view_state == "empty":
    render_empty_state(
        title="Chưa có dữ liệu để phân tích chuyên sâu",
        message=(
            "Hãy tải lên và chạy ETL tại Data Management. Toàn bộ phân tích Doanh thu, Sản phẩm, "
            "Danh mục, Khu vực, Heatmap và Khách hàng sẽ sử dụng Processed Data thực tế."
        ),
        icon="📈",
        primary_action_label="Đi tới Data Management",
        primary_action_page="pages/2_Data_Management.py",
        button_key="si_analytics_goto_dm",
    )
else:
    try:
        repo = get_repository()
        full_df = normalize_processed_dataframe(repo.read_processed_df(active_meta.dataset_id))
    except (StorageError, Exception) as exc:
        render_error_state(
            "sales_analytics",
            title="Không thể tải Processed Data cho Sales Analytics",
            message=str(exc),
            error_code="ANALYTICS_LOAD_ERROR",
            suggestion="Kiểm tra lại dataset đang chọn hoặc chạy lại ETL tại Data Management.",
        )
        st.stop()

    caps = inspect_analytics_capabilities(full_df)
    base_filtered = apply_filters(full_df, filters)

    if len(base_filtered) == 0:
        render_empty_state(
            title="Không có bản ghi phù hợp với bộ lọc",
            message="Hãy mở rộng khoảng thời gian hoặc bỏ chọn bớt bộ lọc.",
            icon="🔎",
        )
        st.stop()

    # Interactive Drill-down state: All -> Category -> Product
    drill = dict(st.session_state.get(KEY_ANALYTICS_DRILLDOWN) or {"category": None, "product": None})
    with st.container(border=True):
        dd_cols = st.columns([1.8, 1.8, 2.2, 0.9])
        cat_choices = (
            ["— Tất cả danh mục —"] + sorted(base_filtered["Category"].dropna().unique().tolist())
            if caps["has_category"]
            else ["— Dataset thiếu Category —"]
        )
        cur_cat = drill.get("category") if drill.get("category") in cat_choices else cat_choices[0]
        with dd_cols[0]:
            chosen_cat = st.selectbox(
                "Drill-down Danh mục",
                options=cat_choices,
                index=cat_choices.index(cur_cat),
                disabled=not caps["has_category"],
                key="si_sa_dd_cat",
            )
            drill["category"] = None if chosen_cat.startswith("—") else chosen_cat

        prod_pool = (
            base_filtered[base_filtered["Category"] == drill["category"]]
            if (drill["category"] and caps["has_category"])
            else base_filtered
        )
        prod_choices = ["— Tất cả sản phẩm —"] + sorted(prod_pool["Product"].dropna().unique().tolist())
        cur_prod = drill.get("product") if drill.get("product") in prod_choices else prod_choices[0]
        with dd_cols[1]:
            chosen_prod = st.selectbox(
                "Drill-down Sản phẩm",
                options=prod_choices,
                index=prod_choices.index(cur_prod),
                key="si_sa_dd_prod",
            )
            drill["product"] = None if chosen_prod.startswith("—") else chosen_prod

        st.session_state[KEY_ANALYTICS_DRILLDOWN] = drill
        breadcrumb = "Toàn bộ dữ liệu"
        if drill["category"]:
            breadcrumb += f"  →  {drill['category']}"
        if drill["product"]:
            breadcrumb += f"  →  {drill['product']}"
        with dd_cols[2]:
            st.write("")
            st.caption(f"**Đường dẫn phân tích:** {breadcrumb}")
        with dd_cols[3]:
            st.write("")
            if st.button("Reset Drill", key="si_sa_dd_reset", use_container_width=True):
                st.session_state[KEY_ANALYTICS_DRILLDOWN] = {"category": None, "product": None}
                st.rerun()

    filtered_df = apply_filters(
        base_filtered,
        filters=None,
        drilldown_category=drill["category"],
        drilldown_product=drill["product"],
        include_date=False,
    )

    if len(filtered_df) == 0:
        render_empty_state(
            title="Không có giao dịch ở cấp độ Drill-down hiện tại",
            message="Nhấn 'Reset Drill' để quay lại toàn bộ dữ liệu đã lọc.",
            icon="🧭",
        )
        st.stop()

    # Build dynamic tabs hiding optional modules gracefully when columns are absent
    tab_names = ["Revenue Analysis", "Product Performance"]
    if caps["has_category"]:
        tab_names.append("Category Performance")
    if caps["has_region"]:
        tab_names.append("Regional Performance")
    tab_names.append("Monthly & Quarterly")
    if caps["has_customer"]:
        tab_names.append("Customer Analysis")

    hidden_notes = []
    if not caps["has_category"]:
        hidden_notes.append("Category Performance (thiếu cột `Category`)")
    if not caps["has_region"]:
        hidden_notes.append("Regional Performance (thiếu cột `Country` / `Region`)")
    if not caps["has_customer"]:
        hidden_notes.append("Customer Analysis (thiếu cột `CustomerID`)")
    if hidden_notes:
        st.info("Một số tab đã tự động ẩn vì bộ dữ liệu thiếu trường tương ứng: " + ", ".join(hidden_notes) + ".")

    tabs = st.tabs(tab_names)
    tab_map = dict(zip(tab_names, tabs))

    # ── TAB: Revenue Analysis ──
    with tab_map["Revenue Analysis"]:
        render_section_header(
            "Phân tích doanh thu theo chu kỳ & so sánh tăng trưởng",
            "Net Revenue là chỉ số chính; Gross Revenue và Return Value được tách bạch minh bạch (không tính đơn hủy).",
        )
        gran = st.radio(
            "Mức độ tổng hợp thời gian",
            options=list(GRANULARITY_OPTIONS.keys()),
            index=2,  # default Monthly
            format_func=lambda k: GRANULARITY_OPTIONS[k],
            horizontal=True,
            key="si_sa_granularity",
        )
        period_df = aggregate_revenue_by_period(filtered_df, granularity=gran)
        comps = compute_period_comparisons(filtered_df)

        def _comp_card(label: str, c: Optional[dict], icon: str) -> dict:
            if not c or not c.get("available"):
                return {"label": label, "value": None, "icon": icon, "subtitle": "Chưa đủ kỳ để so sánh"}
            tone = "positive" if (c["growth_pct"] or 0) >= 0 else "warning"
            return {
                "label": label,
                "value": _fmt_pct(c["growth_pct"]),
                "icon": icon,
                "delta": f"{c['delta_abs']:+,.2f}",
                "delta_tone": tone,
                "subtitle": f"{c['current_period']} vs {c['previous_period']}",
            }

        render_kpi_grid(
            [
                _comp_card("MoM Growth", comps["mom"], "📆"),
                _comp_card("QoQ Growth", comps["qoq"], "📊"),
                _comp_card("YoY (Cùng tháng)", comps["yoy_same_month"], "🗓️"),
                _comp_card("YoY (Theo năm)", comps["yoy_annual"], "📈"),
            ],
            columns=4,
        )

        if len(period_df) > 0:
            st.plotly_chart(
                build_revenue_trend_chart(
                    period_df,
                    x_col="Period",
                    title=f"Diễn biến Gross / Return / Net Revenue — {GRANULARITY_OPTIONS[gran]}",
                    height=350,
                ),
                use_container_width=True,
            )
            if period_df["GrowthPct"].notna().any():
                st.plotly_chart(
                    build_growth_bar_chart(
                        period_df,
                        period_col="Period",
                        growth_col="GrowthPct",
                        title=f"Tốc độ tăng trưởng giữa các kỳ liên tiếp ({GRANULARITY_OPTIONS[gran]})",
                        height=280,
                    ),
                    use_container_width=True,
                )
            with st.expander("Xem bảng tổng hợp doanh thu chi tiết", expanded=False):
                st.dataframe(period_df, use_container_width=True, hide_index=True)

    # ── TAB: Product Performance ──
    with tab_map["Product Performance"]:
        render_section_header(
            "Hiệu quả sản phẩm",
            "Top 10 theo doanh thu/số lượng, tỷ trọng đóng góp và nhóm sản phẩm tăng/giảm mạnh nhất giữa 2 nửa kỳ.",
        )
        prod_res = analyze_products(filtered_df, top_n=10)
        if not prod_res["available"]:
            st.warning("Dataset không có đủ thông tin sản phẩm để phân tích.")
        else:
            p1, p2 = st.columns(2)
            with p1:
                st.plotly_chart(
                    build_horizontal_bar_chart(
                        prod_res["top_by_revenue"],
                        label_col="Product",
                        value_col="NetRevenue",
                        title="Top 10 Products by Net Revenue",
                        height=350,
                        value_label="Net Revenue",
                        extra_col="ContributionPct",
                        extra_label="Tỷ trọng",
                    ),
                    use_container_width=True,
                )
            with p2:
                st.plotly_chart(
                    build_horizontal_bar_chart(
                        prod_res["top_by_quantity"],
                        label_col="Product",
                        value_col="Quantity",
                        title="Top 10 Products by Quantity",
                        height=350,
                        value_label="Số lượng bán thuần",
                    ),
                    use_container_width=True,
                )

            import pandas as pd

            delta_frames = []
            if len(prod_res["increasing"]) > 0:
                delta_frames.append(prod_res["increasing"].head(5))
            if len(prod_res["declining"]) > 0:
                delta_frames.append(prod_res["declining"].head(5))
            if delta_frames:
                combined_delta = pd.concat(delta_frames, ignore_index=True).drop_duplicates(subset=["Product"])
                st.plotly_chart(
                    build_product_delta_chart(
                        combined_delta,
                        title="Sản phẩm tăng trưởng vs suy giảm doanh thu (nửa sau so với nửa đầu)",
                        height=340,
                    ),
                    use_container_width=True,
                )

            inc_col, dec_col = st.columns(2)
            with inc_col:
                st.markdown("**Sản phẩm tăng doanh thu (Increasing Revenue)**")
                if len(prod_res["increasing"]) > 0:
                    st.dataframe(
                        prod_res["increasing"][["Product", "NetRevenue", "RevenueDelta", "GrowthPct", "ContributionPct"]],
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.caption("Chưa đủ 2 kỳ thời gian để đánh giá xu hướng tăng.")
            with dec_col:
                st.markdown("**Sản phẩm suy giảm doanh thu (Declining Revenue)**")
                if len(prod_res["declining"]) > 0:
                    st.dataframe(
                        prod_res["declining"][["Product", "NetRevenue", "RevenueDelta", "GrowthPct", "ContributionPct"]],
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.caption("Không ghi nhận sản phẩm suy giảm trong khoảng thời gian đã lọc.")

            with st.expander("Bảng đóng góp toàn bộ sản phẩm (Product Contribution)", expanded=False):
                st.dataframe(prod_res["summary"], use_container_width=True, hide_index=True)

    # ── TAB: Category Performance ──
    if "Category Performance" in tab_map:
        with tab_map["Category Performance"]:
            render_section_header("Hiệu quả & xếp hạng danh mục sản phẩm")
            cat_res = analyze_categories(filtered_df)
            if not cat_res["available"] or len(cat_res["summary"]) == 0:
                st.info(cat_res.get("reason") or "Không có dữ liệu danh mục.")
            else:
                c_left, c_right = st.columns(2)
                with c_left:
                    st.plotly_chart(
                        build_bar_chart(
                            cat_res["summary"],
                            x_col="Category",
                            y_col="NetRevenue",
                            title="Net Revenue by Category",
                            height=330,
                            x_title="Danh mục",
                            y_title="Net Revenue",
                        ),
                        use_container_width=True,
                    )
                with c_right:
                    st.plotly_chart(
                        build_donut_chart(
                            cat_res["summary"],
                            label_col="Category",
                            value_col="NetRevenue",
                            title="Category Contribution (%)",
                            height=330,
                        ),
                        use_container_width=True,
                    )
                if len(cat_res["hierarchy"]) > 0:
                    st.plotly_chart(
                        build_treemap_chart(
                            cat_res["hierarchy"],
                            path_cols=["Category", "Product"],
                            value_col="NetRevenue",
                            title="Category → Product Hierarchy Treemap (Drill-down tương tác)",
                            height=390,
                        ),
                        use_container_width=True,
                    )
                st.dataframe(
                    cat_res["summary"][["Rank", "Category", "NetRevenue", "Quantity", "Orders", "ContributionPct", "GrowthPct"]],
                    use_container_width=True,
                    hide_index=True,
                )

    # ── TAB: Regional Performance ──
    if "Regional Performance" in tab_map:
        with tab_map["Regional Performance"]:
            reg_res = analyze_regions(filtered_df)
            render_section_header(
                f"Hiệu quả theo khu vực ({reg_res.get('region_column') or 'Region'})",
                "So sánh doanh thu thuần, số đơn hàng, tỷ trọng và tăng trưởng giữa các khu vực.",
            )
            if not reg_res["available"] or len(reg_res["summary"]) == 0:
                st.info(reg_res.get("reason") or "Không có dữ liệu khu vực.")
            else:
                r_left, r_right = st.columns(2)
                with r_left:
                    st.plotly_chart(
                        build_horizontal_bar_chart(
                            reg_res["summary"].head(12),
                            label_col="Region",
                            value_col="NetRevenue",
                            title="Revenue by Region (Top 12)",
                            height=340,
                            value_label="Net Revenue",
                            extra_col="ContributionPct",
                            extra_label="Tỷ trọng",
                        ),
                        use_container_width=True,
                    )
                with r_right:
                    st.plotly_chart(
                        build_horizontal_bar_chart(
                            reg_res["summary"].sort_values("Orders", ascending=False).head(12),
                            label_col="Region",
                            value_col="Orders",
                            title="Orders by Region (Top 12)",
                            height=340,
                            value_label="Số đơn hợp lệ",
                        ),
                        use_container_width=True,
                    )
                st.dataframe(
                    reg_res["summary"][["Rank", "Region", "NetRevenue", "Orders", "Quantity", "ContributionPct", "GrowthPct"]],
                    use_container_width=True,
                    hide_index=True,
                )

    # ── TAB: Monthly & Quarterly Heatmap ──
    with tab_map["Monthly & Quarterly"]:
        render_section_header("Bản đồ nhiệt doanh thu theo Tháng & hiệu quả theo Quý")
        pivot = build_year_month_heatmap_pivot(filtered_df)
        if not pivot.empty:
            st.plotly_chart(
                build_heatmap_chart(
                    pivot,
                    title="Year × Month Net Revenue Heatmap",
                    height=max(260, len(pivot) * 75 + 110),
                    xaxis_title="Tháng",
                    yaxis_title="Năm",
                ),
                use_container_width=True,
            )
        q_df = aggregate_revenue_by_period(filtered_df, granularity="quarterly")
        if len(q_df) > 0:
            st.plotly_chart(
                build_bar_chart(
                    q_df,
                    x_col="Period",
                    y_col="NetRevenue",
                    title="Quarterly Net Revenue",
                    height=300,
                    x_title="Quý",
                    y_title="Net Revenue",
                ),
                use_container_width=True,
            )
            st.dataframe(q_df[["Period", "GrossRevenue", "ReturnValue", "NetRevenue", "Orders", "AOV", "GrowthPct"]], use_container_width=True, hide_index=True)

    # ── TAB: Customer Analysis ──
    if "Customer Analysis" in tab_map:
        with tab_map["Customer Analysis"]:
            render_section_header(
                "Phân tích khách hàng (từ CustomerID thực tế)",
                "Không tự suy diễn nhân khẩu học hay thông tin ngoài bộ dữ liệu.",
            )
            cust_res = analyze_customers(filtered_df, top_n=10)
            if not cust_res["available"]:
                st.info(cust_res["reason"])
            else:
                render_kpi_grid(
                    [
                        {"label": "Unique Customers", "value": f"{cust_res['unique_customers']:,}", "icon": "👥", "subtitle": "Khách hàng định danh duy nhất"},
                        {"label": "Revenue / Customer", "value": _fmt_money(cust_res["revenue_per_customer"]), "icon": "💳", "subtitle": "Net Revenue ÷ Unique Customers"},
                        {"label": "Purchase Frequency", "value": f"{cust_res['avg_frequency']:.2f}" if cust_res["avg_frequency"] is not None else "—", "icon": "🔁", "subtitle": "Số đơn trung bình / khách hàng"},
                        {"label": "Repeat Customer Rate", "value": f"{cust_res['repeat_customer_rate_pct']:.1f}%" if cust_res["repeat_customer_rate_pct"] is not None else "—", "icon": "⭐", "subtitle": "Tỷ lệ khách có ≥ 2 đơn hàng"},
                    ],
                    columns=4,
                )
                st.plotly_chart(
                    build_horizontal_bar_chart(
                        cust_res["top_customers"],
                        label_col="CustomerID",
                        value_col="NetRevenue",
                        title="Top 10 Customers by Net Revenue",
                        height=350,
                        value_label="Net Revenue",
                        extra_col="ContributionPct",
                        extra_label="Tỷ trọng",
                    ),
                    use_container_width=True,
                )
                st.dataframe(
                    cust_res["top_customers"][["Rank", "CustomerID", "NetRevenue", "Orders", "AvgOrderValue", "ContributionPct"]],
                    use_container_width=True,
                    hide_index=True,
                )

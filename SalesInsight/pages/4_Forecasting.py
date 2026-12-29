"""Module 4: Revenue Forecasting (Phase 5 — Full Time Series Implementation)."""

from __future__ import annotations

import json
from typing import List, Optional

import streamlit as st

from config import FORECAST_MODELS, VALIDATION_METHODS
from src.analytics import normalize_processed_dataframe
from src.database.forecast_store import ForecastStore
from src.database.storage import StorageError, get_repository
from src.forecasting import (
    GAP_STRATEGIES,
    MODEL_REGISTRY,
    analyze_time_series_eda,
    build_monthly_revenue_series,
    check_model_eligibility,
    run_forecasting_pipeline,
)
from src.forecasting.charts import (
    build_acf_pacf_chart,
    build_decomposition_chart,
    build_distribution_histogram,
    build_forecast_comparison_chart,
    build_monthly_series_eda_chart,
)
from src.ui.components import (
    init_page_shell,
    render_empty_state,
    render_error_state,
    render_kpi_grid,
    render_loading_state,
    render_section_header,
    render_view_state_review_control,
)
from src.ui.state import get_active_dataset


def _fmt_money(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:,.2f}"


init_page_shell("forecasting")
view_state = render_view_state_review_control("forecasting")
active_meta = get_active_dataset()

if view_state == "loading":
    render_loading_state(
        title="Đang huấn luyện các mô hình dự báo chuỗi thời gian...",
        detail="Đang thực hiện kiểm định không rò rỉ tương lai và ước lượng khoảng tin cậy.",
    )
elif view_state == "error":
    render_error_state("forecasting")
elif active_meta is None or view_state == "empty":
    render_empty_state(
        title="Chưa có chuỗi doanh thu theo tháng để dự báo",
        message=(
            "Hãy tải lên và xử lý ETL bộ dữ liệu tại Data Management trước. "
            "Hệ thống sẽ tự động tổng hợp Net Revenue theo tháng, phân tích xu hướng/mùa vụ "
            "và huấn luyện 7 mô hình chuỗi thời gian phù hợp với độ dài dữ liệu."
        ),
        icon="🔮",
        tips=[
            "Dưới 6 tháng: cảnh báo không đủ dữ liệu dự báo đáng tin cậy.",
            "Từ 24 tháng trở lên: mở khóa đầy đủ Holt-Winters và SARIMA (s = 12).",
        ],
        primary_action_label="Tải dataset tại Data Management",
        primary_action_page="pages/2_Data_Management.py",
        button_key="si_fc_goto_dm",
    )
else:
    try:
        repo = get_repository()
        full_df = normalize_processed_dataframe(repo.read_processed_df(active_meta.dataset_id))
    except (StorageError, Exception) as exc:
        render_error_state(
            "forecasting",
            title="Không thể tải Processed Data cho Forecasting",
            message=str(exc),
            error_code="FORECAST_DATA_LOAD_ERROR",
            suggestion="Kiểm tra dataset đang chọn tại Data Management.",
        )
        st.stop()

    store = ForecastStore()

    # Step 1: Monthly aggregation & explicit missing-month handling
    render_section_header(
        "1. Tổng hợp chuỗi thời gian theo tháng & Xử lý tháng thiếu",
        "Không tự ý điền giá trị 0 khi chưa xác định nguyên nhân thiếu tháng dữ liệu.",
    )
    gap_strategy = st.selectbox(
        "Phương án xử lý tháng thiếu dữ liệu (Missing Months)",
        options=list(GAP_STRATEGIES.keys()),
        format_func=lambda k: GAP_STRATEGIES[k],
        key="si_fc_gap_strategy",
    )
    series_res = build_monthly_revenue_series(full_df, gap_strategy=gap_strategy)

    render_kpi_grid(
        [
            {"label": "Tháng có giao dịch", "value": str(series_res.raw_month_count), "icon": "📆", "subtitle": f"{series_res.date_start or '—'} → {series_res.date_end or '—'}"},
            {"label": "Tháng thiếu dữ liệu", "value": str(len(series_res.missing_months)), "icon": "⚠️", "subtitle": ", ".join(series_res.missing_months[:3]) if series_res.missing_months else "Không thiếu tháng"},
            {"label": "Tháng Net Revenue = 0", "value": str(len(series_res.zero_transaction_months)), "icon": "0️⃣", "subtitle": "Tách biệt với tháng thiếu dữ liệu"},
            {"label": "Trạng thái sẵn sàng", "value": "Sẵn sàng" if series_res.ready_for_forecasting else "Cần xử lý", "icon": "✅" if series_res.ready_for_forecasting else "⛔", "subtitle": f"Tổng trục {series_res.total_calendar_months} tháng"},
        ],
        columns=4,
    )

    for warn_msg in series_res.readiness_warnings:
        st.warning(warn_msg)

    tab_eda, tab_train, tab_history = st.tabs(
        [
            "1. Exploratory Time Series Analysis (EDA)",
            "2. Huấn luyện & Dự báo 3 tháng tới",
            "3. Lịch sử huấn luyện (Reproducibility)",
        ]
    )

    # ── TAB 1: EDA ──
    with tab_eda:
        if len(series_res.series_df) == 0:
            st.info("Chưa có dữ liệu tháng để phân tích EDA.")
        else:
            st.plotly_chart(
                build_monthly_series_eda_chart(series_res.series_df),
                use_container_width=True,
            )
            eda = analyze_time_series_eda(series_res.series_df)
            render_kpi_grid(
                [
                    {"label": "Xu hướng (Trend)", "value": eda.trend_direction, "icon": "📈", "subtitle": f"Độ dốc {eda.trend_slope_per_month:+,.2f}/tháng"},
                    {"label": "Tính dừng (ADF)", "value": ("Có dừng" if eda.is_stationary else "Không dừng") if eda.adf_available else "N/A", "icon": "🧪", "subtitle": f"p-value = {eda.adf_pvalue:.4f}" if eda.adf_pvalue is not None else "Cần ≥ 8 tháng"},
                    {"label": "Seasonal Strength", "value": f"{eda.seasonal_strength:.2f}" if eda.seasonal_strength is not None else "N/A", "icon": "🌊", "subtitle": eda.decomposition_model or "Cần ≥ 24 tháng"},
                    {"label": "Mean / CV%", "value": _fmt_money(eda.mean), "icon": "📊", "subtitle": f"CV = {eda.cv_pct:.1f}% · Std = {_fmt_money(eda.std)}" if eda.cv_pct is not None else "—"},
                ],
                columns=4,
            )
            with st.container(border=True):
                st.markdown("**Diễn giải kết quả phân tích chuỗi thời gian**")
                st.markdown(f"- **Xu hướng:** {eda.trend_summary}")
                st.markdown(f"- **Tính dừng (ADF Test):** {eda.adf_summary}")
                st.markdown(f"- **Mùa vụ:** {eda.seasonality_summary}")
                st.markdown(f"- **Tự tương quan (ACF/PACF):** {eda.acf_summary}")

            d_left, d_right = st.columns(2)
            with d_left:
                st.plotly_chart(build_distribution_histogram(series_res.series_df), use_container_width=True)
            with d_right:
                if eda.acf_values:
                    st.plotly_chart(
                        build_acf_pacf_chart(eda.acf_values, eda.acf_conf_bound, "Autocorrelation Function (ACF)"),
                        use_container_width=True,
                    )
            if eda.pacf_values:
                st.plotly_chart(
                    build_acf_pacf_chart(eda.pacf_values, eda.acf_conf_bound, "Partial Autocorrelation Function (PACF)"),
                    use_container_width=True,
                )

            decomp_fig = build_decomposition_chart(eda)
            if decomp_fig is not None:
                st.plotly_chart(decomp_fig, use_container_width=True)

            with st.expander("Bảng chuỗi doanh thu tháng đã tổng hợp", expanded=False):
                st.dataframe(series_res.series_df, use_container_width=True, hide_index=True)

    # ── TAB 2: Model Configuration, Training & Forecast ──
    with tab_train:
        render_section_header(
            "Cấu hình huấn luyện & dự báo",
            "Không sử dụng random split; mọi lựa chọn tham số đều chỉ dùng tập train (không rò rỉ tương lai).",
        )
        with st.container(border=True):
            cfg_l, cfg_r = st.columns([1, 1.4])
            with cfg_l:
                horizon = st.slider(
                    "Forecast Horizon (số tháng dự báo)",
                    min_value=1,
                    max_value=12,
                    value=3,
                    key="si_fc_horizon_live",
                )
                val_labels = {k: v for k, v in VALIDATION_METHODS}
                validation_method = st.selectbox(
                    "Phương pháp kiểm định chuỗi thời gian",
                    options=list(val_labels.keys()),
                    format_func=lambda k: val_labels[k],
                    key="si_fc_val_live",
                )
                ci_choice = st.selectbox(
                    "Khoảng tin cậy dự báo (Prediction Interval)",
                    options=[0.95, 0.80],
                    format_func=lambda v: f"{int(v * 100)}%",
                    key="si_fc_ci_live",
                )
                run_clicked = st.button(
                    "Chạy huấn luyện & dự báo",
                    type="primary",
                    disabled=not series_res.ready_for_forecasting,
                    use_container_width=True,
                    key="si_fc_train_btn",
                )
            with cfg_r:
                st.markdown("**Chọn mô hình huấn luyện (kiểm tra điều kiện tự động)**")
                selected_models: List[str] = []
                for model in FORECAST_MODELS:
                    m_id = model["id"]
                    ok, reason = check_model_eligibility(m_id, series_res.total_calendar_months)
                    label = f"{model['name']} — {model['requirement']}"
                    if not ok:
                        label += f" [Chưa đủ: {reason}]"
                    checked = st.checkbox(
                        label,
                        value=ok,
                        disabled=not ok,
                        key=f"si_fc_chk_{m_id}",
                    )
                    if checked and ok:
                        selected_models.append(m_id)

        if run_clicked:
            if not selected_models:
                st.error("Vui lòng chọn ít nhất một mô hình đủ điều kiện để huấn luyện.")
            else:
                with st.spinner("Đang thực hiện kiểm định thời gian và huấn luyện các mô hình..."):
                    result = run_forecasting_pipeline(
                        series_res,
                        dataset_id=active_meta.dataset_id,
                        dataset_name=active_meta.dataset_name,
                        selected_models=selected_models,
                        horizon=horizon,
                        validation_method=validation_method,
                        confidence_level=ci_choice,
                    )
                    store.save_run(result)
                    st.session_state["si_fc_latest_run_id"] = result.run_id
                    st.success(f"Huấn luyện hoàn tất! Run ID: `{result.run_id}`")

        # Resolve latest run for active dataset
        run_id = st.session_state.get("si_fc_latest_run_id")
        latest_run = store.load_run(run_id) if run_id else None
        if latest_run is None or latest_run.dataset_id != active_meta.dataset_id:
            existing = store.list_runs(active_meta.dataset_id)
            latest_run = store.load_run(existing[0]["run_id"]) if existing else None

        if latest_run is None:
            st.info("Chưa có kết quả dự báo nào cho dataset này. Nhấn **Chạy huấn luyện & dự báo** để bắt đầu.")
        else:
            best_future = [r for r in latest_run.future_forecasts if r["model_id"] == latest_run.best_model_id]
            pred_total = sum(float(r["predicted_revenue"]) for r in best_future) if best_future else None
            render_kpi_grid(
                [
                    {"label": "Best Performing Model", "value": latest_run.best_model_name or "—", "icon": "🏆", "subtitle": f"Run ID: {latest_run.run_id}"},
                    {"label": "Forecast Horizon", "value": f"{latest_run.horizon} tháng", "icon": "🗓️", "subtitle": f"Validation: {latest_run.validation_method}"},
                    {"label": f"Tổng dự báo ({latest_run.horizon}T)", "value": _fmt_money(pred_total), "icon": "🔮", "subtitle": f"Khoảng tin cậy {int(latest_run.confidence_level * 100)}%"},
                ],
                columns=3,
            )

            avail_models = [e["model_id"] for e in latest_run.evaluations if e["status"] == "SUCCESS"]
            default_cmp = [latest_run.best_model_id] if latest_run.best_model_id in avail_models else avail_models[:1]
            if len(avail_models) > 1:
                for mid in avail_models:
                    if mid not in default_cmp:
                        default_cmp.append(mid)
                        break

            compare_ids = st.multiselect(
                "Chọn mô hình hiển thị trên biểu đồ Actual vs. Forecast",
                options=avail_models,
                default=default_cmp,
                format_func=lambda mid: MODEL_REGISTRY.get(mid, {}).get("name", mid),
                key="si_fc_compare_models",
            )
            if compare_ids:
                st.plotly_chart(
                    build_forecast_comparison_chart(
                        series_res.series_df,
                        latest_run.future_forecasts,
                        latest_run.holdout_forecasts,
                        compare_ids,
                        confidence_level=latest_run.confidence_level,
                    ),
                    use_container_width=True,
                )

            render_section_header("Bảng dự báo doanh thu theo tháng")
            if best_future:
                st.caption(f"Mặc định hiển thị mô hình tốt nhất (**{latest_run.best_model_name}**); toàn bộ mô hình ở bảng mở rộng bên dưới.")
                st.dataframe(best_future, use_container_width=True, hide_index=True)

            with st.expander("Xem dự báo của tất cả mô hình đã chạy", expanded=False):
                st.dataframe(latest_run.future_forecasts, use_container_width=True, hide_index=True)

            with st.expander("Xem chi tiết tham số & cảnh báo từng mô hình", expanded=False):
                for ev in latest_run.evaluations:
                    st.markdown(f"**{ev['model_name']}** — Trạng thái: `{ev['status']}` · Rank: `{ev.get('rank_order') or '—'}`")
                    if ev.get("skip_reason"):
                        st.caption(f"Lý do bỏ qua/lỗi: {ev['skip_reason']}")
                    if ev.get("parameters"):
                        st.code(json.dumps(ev["parameters"], indent=2, ensure_ascii=False), language="json")
                    for w in ev.get("warnings") or []:
                        st.caption(f"⚠ {w}")

    # ── TAB 3: Training History ──
    with tab_history:
        render_section_header(
            "Lịch sử huấn luyện & tái lập kết quả (Reproducibility)",
            "Lưu Dataset ID, Training Period, Horizon, Model Parameters, Metrics và Timestamp.",
        )
        runs = store.list_runs(active_meta.dataset_id)
        if not runs:
            st.info("Chưa có phiên huấn luyện nào được lưu cho dataset này.")
        else:
            st.dataframe(
                [
                    {
                        "Run ID": r["run_id"],
                        "Training Period": f"{r['training_period_start']} → {r['training_period_end']}",
                        "Months": r["total_months"],
                        "Horizon": r["horizon"],
                        "Validation": r["validation_method"],
                        "Gap Strategy": r["gap_strategy"],
                        "Best Model": r["best_model_name"] or "—",
                        "Created At": r["created_at"],
                    }
                    for r in runs
                ],
                use_container_width=True,
                hide_index=True,
            )

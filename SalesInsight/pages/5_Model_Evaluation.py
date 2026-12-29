"""Module 5: Model Evaluation (Phase 6 — Full Scientific Evaluation Workbench)."""

from __future__ import annotations

import json
from typing import Optional

import streamlit as st

from src.database.forecast_store import ForecastStore
from src.forecasting import METRIC_DEFINITIONS, SELECTION_WEIGHTS, check_comparability
from src.forecasting.charts import (
    build_actual_vs_predicted_chart,
    build_dimension_comparison_chart,
    build_error_distribution_chart,
    build_model_metrics_bar_chart,
    build_residuals_chart,
)
from src.reports.csv_export import build_model_metrics_csv_bytes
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


def _fmt(v: Optional[float], suffix: str = "") -> str:
    return "N/A" if v is None else f"{v:,.2f}{suffix}"


init_page_shell("model_evaluation")
view_state = render_view_state_review_control("model_evaluation")
active_meta = get_active_dataset()
store = ForecastStore()

if view_state == "loading":
    render_loading_state(
        title="Đang tổng hợp bảng đánh giá và phân tích 5 tiêu chí mô hình...",
        detail="Đang đọc MAE, RMSE, WAPE, MAPE, sMAPE, phần dư và lịch sử kiểm định.",
    )
elif view_state == "error":
    render_error_state("model_evaluation")
elif active_meta is None or view_state == "empty":
    render_empty_state(
        title="Chưa có dữ liệu đánh giá mô hình",
        message="Hãy nạp dataset tại Data Management và chạy ít nhất một phiên huấn luyện tại Revenue Forecasting.",
        icon="🎯",
        primary_action_label="Đi tới Revenue Forecasting",
        primary_action_page="pages/4_Forecasting.py",
        button_key="si_eval_goto_fc",
    )
else:
    runs = store.list_runs(active_meta.dataset_id)
    if not runs:
        render_empty_state(
            title="Dataset này chưa có phiên huấn luyện nào",
            message="Chuyển sang module Revenue Forecasting để huấn luyện các mô hình và lưu kết quả đánh giá.",
            icon="🎯",
            primary_action_label="Đi tới Revenue Forecasting",
            primary_action_page="pages/4_Forecasting.py",
            button_key="si_eval_no_runs_goto_fc",
        )
        st.stop()

    run_options = {
        f"{r['run_id']} · {r['best_model_name'] or '—'} ({r['validation_method']}, h={r['horizon']})": r["run_id"]
        for r in runs
    }
    chosen_label = st.selectbox("Chọn phiên huấn luyện (RunID)", options=list(run_options.keys()), key="si_eval_run_pick")
    selected_run = store.load_run(run_options[chosen_label])
    if selected_run is None:
        st.error("Không tìm thấy dữ liệu cho Run ID đã chọn.")
        st.stop()

    evals = selected_run.evaluations
    ok_evals = [e for e in evals if e.get("status") == "SUCCESS" and e.get("rmse") is not None]
    fairness = check_comparability(evals)
    best_entry = next((e for e in ok_evals if e.get("is_recommended")), ok_evals[0] if ok_evals else None)

    best_mae = min((e["mae"] for e in ok_evals if e.get("mae") is not None), default=None)
    best_rmse = min((e["rmse"] for e in ok_evals if e.get("rmse") is not None), default=None)
    best_wape = min((e["wape"] for e in ok_evals if e.get("wape") is not None), default=None)
    best_smape = min((e["smape"] for e in ok_evals if e.get("smape") is not None), default=None)

    render_kpi_grid(
        [
            {"label": "Lowest MAE", "value": _fmt(best_mae), "icon": "📏", "subtitle": "Sai số tuyệt đối TB"},
            {"label": "Lowest RMSE", "value": _fmt(best_rmse), "icon": "📐", "subtitle": "Phạt mạnh sai số lớn"},
            {"label": "Lowest WAPE", "value": _fmt(best_wape, "%"), "icon": "⚖️", "subtitle": "Ưu tiên cho bán lẻ"},
            {"label": "Lowest sMAPE", "value": _fmt(best_smape, "%"), "icon": "🔁", "subtitle": "Đối xứng, xử lý tốt số 0"},
        ],
        columns=4,
    )

    # Fairness / comparability notice
    if fairness["all_comparable"]:
        st.success(f"Kiểm tra điều kiện so sánh: {fairness['note']}")
    else:
        st.warning(fairness["note"])

    # Automated Selection Rationale Card
    if best_entry is not None:
        with st.container(border=True):
            st.markdown(f"**🏆 Mô hình được khuyến nghị: {best_entry['model_name']}**")
            st.markdown(best_entry.get("selection_rationale") or "Lựa chọn dựa trên xếp hạng đa tiêu chí 5 chiều.")
            sc = best_entry.get("selection_scores") or {}
            if sc:
                render_kpi_grid(
                    [
                        {"label": "Accuracy (40%)", "value": f"{sc.get('accuracy', 0):.0f}/100", "icon": "🎯", "subtitle": "WAPE + RMSE + sMAPE"},
                        {"label": "Stability (20%)", "value": f"{sc.get('stability', 0):.0f}/100", "icon": "🧱", "subtitle": "Ổn định qua các fold"},
                        {"label": "Complexity (12%)", "value": f"{sc.get('complexity', 0):.0f}/100", "icon": "🧩", "subtitle": "Tính gọn nhẹ / dễ giải thích"},
                        {"label": "Suitability (15%)", "value": f"{sc.get('data_suitability', 0):.0f}/100", "icon": "🧬", "subtitle": "Phù hợp độ dài & mùa vụ"},
                        {"label": "Consistency (13%)", "value": f"{sc.get('forecast_consistency', 0):.0f}/100", "icon": "🛡️", "subtitle": "Không âm / không nhảy sốc"},
                    ],
                    columns=5,
                )

    with st.expander("Giải thích công thức & quy tắc xử lý trường hợp biên (MAE / RMSE / WAPE / MAPE / sMAPE)", expanded=False):
        st.dataframe(
            [
                {
                    "Chỉ số": d["name"],
                    "Công thức": d["formula"],
                    "Đơn vị": d["unit"],
                    "Ý nghĩa": d["meaning"],
                    "Quy tắc trường hợp biên": d["edge_rule"],
                }
                for d in METRIC_DEFINITIONS
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            "Trọng số lựa chọn mô hình 5 chiều: "
            + ", ".join(f"{k}={int(v * 100)}%" for k, v in SELECTION_WEIGHTS.items())
        )

    # Model Comparison Table
    render_section_header(
        "Bảng so sánh & xếp hạng mô hình",
        f"Training: {selected_run.training_period_start} → {selected_run.training_period_end} · Validation: {selected_run.validation_method}",
    )
    table_rows = [
        {
            "Model": e["model_name"],
            "MAE": e["mae"],
            "RMSE": e["rmse"],
            "WAPE (%)": e["wape"] if e["wape"] is not None else "N/A",
            "MAPE (%)": e["mape"] if e["mape"] is not None else "N/A",
            "sMAPE (%)": e.get("smape") if e.get("smape") is not None else "N/A",
            "Bias": e.get("bias") if e.get("bias") is not None else "N/A",
            "Composite": e.get("composite_score"),
            "Ranking": e.get("rank_order"),
            "Folds": e.get("folds"),
            "Status": e["status"],
            "Note": e.get("skip_reason") or ("; ".join(e.get("warnings") or [])[:120]),
        }
        for e in evals
    ]
    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    csv_bytes = build_model_metrics_csv_bytes(evals)
    st.download_button(
        "Tải bảng đánh giá mô hình (CSV UTF-8)",
        data=csv_bytes,
        file_name=f"model_evaluation_{selected_run.run_id}.csv",
        mime="text/csv",
        key="si_eval_dl_csv",
    )

    # ── 5 Visualizations ──
    render_section_header("Trực quan hóa đánh giá mô hình (5 biểu đồ)")

    v_left, v_right = st.columns(2)
    with v_left:
        metric_pick = st.selectbox(
            "Chỉ số trên biểu đồ Model Performance Comparison",
            options=["wape", "rmse", "mae", "smape", "mape", "composite_score"],
            format_func=lambda m: m.upper(),
            key="si_eval_metric_pick",
        )
        m_fig = build_model_metrics_bar_chart(evals, metric=metric_pick)
        if m_fig is not None:
            st.plotly_chart(m_fig, use_container_width=True)
        else:
            st.info(f"Không có giá trị hợp lệ cho chỉ số {metric_pick.upper()} (ví dụ MAPE bị tắt khi có 0 hoặc số âm).")

    with v_right:
        dim_fig = build_dimension_comparison_chart(evals)
        if dim_fig is not None:
            st.plotly_chart(dim_fig, use_container_width=True)
        else:
            st.info("Chưa có điểm 5 tiêu chí để hiển thị biểu đồ Metric Comparison.")

    avail_holdout = sorted({r["model_id"]: r["model_name"] for r in selected_run.holdout_forecasts}.items())
    if avail_holdout:
        avp_ids = st.multiselect(
            "Chọn mô hình trên biểu đồ Actual vs. Predicted (tập kiểm định)",
            options=[m[0] for m in avail_holdout],
            default=[m[0] for m in avail_holdout[:2]],
            format_func=lambda mid: dict(avail_holdout)[mid],
            key="si_eval_avp_pick",
        )
        if avp_ids:
            avp_fig = build_actual_vs_predicted_chart(selected_run.holdout_forecasts, avp_ids)
            if avp_fig is not None:
                st.plotly_chart(avp_fig, use_container_width=True)

        err_col_l, err_col_r = st.columns(2)
        with err_col_l:
            rm_pick = st.selectbox(
                "Chọn mô hình phân tích phần dư & phân phối sai số",
                options=[m[0] for m in avail_holdout],
                format_func=lambda mid: dict(avail_holdout)[mid],
                key="si_eval_resid_pick",
            )
            r_fig = build_residuals_chart(selected_run.holdout_forecasts, rm_pick)
            if r_fig is not None:
                st.plotly_chart(r_fig, use_container_width=True)
        with err_col_r:
            d_fig = build_error_distribution_chart(selected_run.holdout_forecasts, rm_pick)
            if d_fig is not None:
                st.plotly_chart(d_fig, use_container_width=True)
    else:
        st.info("Phiên chạy này chưa có dữ liệu kiểm định out-of-sample (backtest).")

    with st.expander("Chi tiết tham số & cảnh báo trường hợp biên từng mô hình", expanded=False):
        for e in evals:
            val_span = (
                f"{e.get('validation_period_start')} → {e.get('validation_period_end')}"
                if e.get("validation_period_start")
                else "—"
            )
            st.markdown(f"**{e['model_name']}** · Status: `{e['status']}` · Validation: `{val_span}`")
            if e.get("parameters"):
                st.code(json.dumps(e["parameters"], indent=2, ensure_ascii=False), language="json")
            for w in e.get("warnings") or []:
                st.caption(f"⚠ {w}")

    # Persistent History
    render_section_header("Lịch sử đánh giá & lưu vết (Dataset · Period · Metrics · Timestamp)")
    st.dataframe(
        [
            {
                "RunID": r["run_id"],
                "Dataset": r["dataset_name"],
                "Training Period": f"{r['training_period_start']} → {r['training_period_end']}",
                "Validation": r["validation_method"],
                "Horizon": r["horizon"],
                "Best Model": r["best_model_name"] or "—",
                "Timestamp": r["created_at"],
            }
            for r in runs
        ],
        use_container_width=True,
        hide_index=True,
    )

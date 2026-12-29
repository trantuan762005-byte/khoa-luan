"""Module 6: Business Insights (Phase 7 — Automated Evidence-Based Insights)."""

from __future__ import annotations

import html
import json

import streamlit as st

from src.analytics import apply_filters, normalize_processed_dataframe
from src.database.forecast_store import ForecastStore
from src.database.storage import StorageError, get_repository
from src.insights import INSIGHT_CATEGORIES, INSIGHT_SEVERITIES, generate_business_insights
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
from src.ui.state import get_active_dataset

_SEV_STYLE = {
    "POSITIVE": ("#16A34A", "#F0FDF4", "POSITIVE"),
    "WARNING": ("#EA580C", "#FFF7ED", "WARNING"),
    "CRITICAL": ("#DC2626", "#FEF2F2", "CRITICAL"),
    "NEUTRAL": ("#2563EB", "#EFF6FF", "NEUTRAL"),
}

_CAT_LABELS = {
    "REVENUE": "Doanh thu",
    "PRODUCT": "Sản phẩm",
    "CATEGORY": "Danh mục",
    "FORECAST": "Dự báo",
}


init_page_shell("business_insights")
view_state = render_view_state_review_control("business_insights")
filters = render_global_filter_bar("business_insights")
active_meta = get_active_dataset()

if view_state == "loading":
    render_loading_state(
        title="Đang phân tích và tạo nhận định kinh doanh từ dữ liệu thực...",
        detail="Đang kiểm tra biến động doanh thu, sản phẩm, danh mục và xu hướng dự báo.",
        show_kpi_skeleton=False,
    )
elif view_state == "error":
    render_error_state("business_insights")
elif active_meta is None or view_state == "empty":
    render_empty_state(
        title="Chưa có dữ liệu để sinh nhận định kinh doanh",
        message=(
            "SalesInsight tuyệt đối không tạo nhận định giả. "
            "Hãy tải dữ liệu tại Data Management để hệ thống tự động phát hiện vấn đề và đề xuất hành động có bằng chứng."
        ),
        icon="💡",
        primary_action_label="Đi tới Data Management",
        primary_action_page="pages/2_Data_Management.py",
        button_key="si_ins_goto_dm",
    )
else:
    try:
        repo = get_repository()
        full_df = normalize_processed_dataframe(repo.read_processed_df(active_meta.dataset_id))
        filtered_df = apply_filters(full_df, filters)
    except (StorageError, Exception) as exc:
        render_error_state(
            "business_insights",
            title="Không thể tải dữ liệu cho Business Insights",
            message=str(exc),
            error_code="INSIGHTS_DATA_LOAD_ERROR",
            suggestion="Kiểm tra lại dataset tại Data Management.",
        )
        st.stop()

    store = ForecastStore()
    runs = store.list_runs(active_meta.dataset_id)
    latest_run = store.load_run(runs[0]["run_id"]) if runs else None

    insights = generate_business_insights(filtered_df, forecast_run=latest_run)

    counts = {sev: sum(1 for i in insights if i.severity == sev) for sev in INSIGHT_SEVERITIES}
    render_kpi_grid(
        [
            {"label": "Tổng nhận định", "value": str(len(insights)), "icon": "💡", "subtitle": "Tự động từ dữ liệu thực"},
            {"label": "Positive", "value": str(counts["POSITIVE"]), "icon": "✅", "subtitle": "Tăng trưởng / tích cực"},
            {"label": "Warning", "value": str(counts["WARNING"]), "icon": "⚠️", "subtitle": "Cần theo dõi / rủi ro vừa"},
            {"label": "Critical", "value": str(counts["CRITICAL"]), "icon": "🚨", "subtitle": "Cảnh báo ưu tiên cao"},
        ],
        columns=4,
    )

    with st.container(border=True):
        f1, f2 = st.columns(2)
        with f1:
            sel_cats = st.multiselect(
                "Lọc theo nhóm nhận định",
                options=list(INSIGHT_CATEGORIES),
                default=list(INSIGHT_CATEGORIES),
                format_func=lambda c: _CAT_LABELS.get(c, c),
                key="si_ins_cat_live",
            )
        with f2:
            sel_sevs = st.multiselect(
                "Lọc theo mức độ",
                options=list(INSIGHT_SEVERITIES),
                default=list(INSIGHT_SEVERITIES),
                key="si_ins_sev_live",
            )

    shown = [i for i in insights if i.category in sel_cats and i.severity in sel_sevs]
    render_section_header(
        f"Danh sách nhận định ({len(shown)})",
        "Phân biệt rõ: (1) Sự kiện xác nhận từ dữ liệu, (2) Giả thuyết cần kiểm chứng, (3) Hành động đề xuất.",
    )

    if not shown:
        st.info("Không có nhận định nào khớp bộ lọc hiện tại.")
    else:
        for ins in shown:
            border_color, bg_tint, badge_label = _SEV_STYLE.get(ins.severity, _SEV_STYLE["NEUTRAL"])
            cat_label = _CAT_LABELS.get(ins.category, ins.category)
            causes_html = "".join(f"<li>{html.escape(c)}</li>" for c in ins.possible_causes)
            actions_html = "".join(f"<li>{html.escape(a)}</li>" for a in ins.recommended_actions)

            st.markdown(
                f"""
                <div style="background:#FFFFFF;border:1px solid #E2E8F0;border-left:5px solid {border_color};
                            border-radius:12px;padding:1.05rem 1.25rem;margin-bottom:0.85rem;">
                    <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.45rem;">
                        <strong style="font-size:0.98rem;color:#0F172A;">{html.escape(ins.title)}</strong>
                        <span style="font-size:0.7rem;font-weight:700;padding:0.2rem 0.6rem;border-radius:999px;
                                     background:{bg_tint};color:{border_color};border:1px solid {border_color}33;">
                            {badge_label} · {html.escape(cat_label)} · Ảnh hưởng: {html.escape(ins.impact_level)}
                        </span>
                    </div>
                    <p style="font-size:0.86rem;color:#334155;margin:0 0 0.45rem 0;"><strong>Mô tả:</strong> {html.escape(ins.problem_description)}</p>
                    <p style="font-size:0.84rem;color:#0F172A;background:#F8FAFC;border:1px solid #E2E8F0;
                              border-radius:8px;padding:0.55rem 0.75rem;margin:0 0 0.5rem 0;">
                        <strong>📊 Sự kiện xác nhận từ dữ liệu:</strong> {html.escape(ins.evidence_text)}
                    </p>
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:0.75rem;font-size:0.82rem;color:#475569;">
                        <div>
                            <strong style="color:#64748B;">🔎 Giả thuyết cần kiểm chứng:</strong>
                            <ul style="margin:0.25rem 0 0 1.1rem;padding:0;">{causes_html}</ul>
                        </div>
                        <div>
                            <strong style="color:#0F172A;">✅ Hành động đề xuất:</strong>
                            <ul style="margin:0.25rem 0 0 1.1rem;padding:0;">{actions_html}</ul>
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if ins.evidence_data:
                with st.expander(f"Xem dữ liệu bằng chứng chi tiết — {ins.insight_id}", expanded=False):
                    st.code(json.dumps(ins.evidence_data, indent=2, ensure_ascii=False, default=str), language="json")

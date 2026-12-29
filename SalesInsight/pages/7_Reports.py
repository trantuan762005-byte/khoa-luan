"""Module 7: Reports & Export (Phase 8 — PDF, Excel, CSV & Export History)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional

import streamlit as st

from src.analytics import normalize_processed_dataframe
from src.data.loader import load_dataset_bytes
from src.database.forecast_store import ForecastStore
from src.database.storage import StorageError, get_repository
from src.reports import (
    PDF_SECTION_SPECS,
    ReportHistoryStore,
    build_excel_report_bytes,
    build_forecast_csv_bytes,
    build_model_metrics_csv_bytes,
    build_monthly_revenue_csv_bytes,
    build_pdf_report_bytes,
    build_product_performance_csv_bytes,
    build_report_context,
    find_unicode_font_path,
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

_EXCEL_SHEETS: List[str] = [
    "KPI Summary",
    "Monthly Revenue",
    "Product Analysis",
    "Category Analysis",
    "Forecast Results",
    "Model Evaluation",
    "Processed Data",
    "Raw Data",
]


def _safe_slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_").lower() or "salesinsight"


def _df_to_records(df: Any) -> List[Dict[str, Any]]:
    if df is None or len(df) == 0:
        return []
    return df.where(df.notna(), None).to_dict(orient="records")


def _record_export_log(
    history_store: ReportHistoryStore,
    dataset_id: str,
    dataset_name: str,
    export_format: str,
    date_range: str,
    summary: str,
) -> None:
    try:
        history_store.record_export(
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            export_format=export_format,
            date_range=date_range,
            summary=summary,
        )
    except Exception:
        pass


init_page_shell("reports")
view_state = render_view_state_review_control("reports")
active_meta = get_active_dataset()

if view_state == "loading":
    render_loading_state(
        title="Đang tổng hợp báo cáo quản trị và định dạng tệp xuất...",
        detail="Đang kết hợp bảng KPI, biểu đồ, dự báo và nhận định vào gói báo cáo.",
        show_kpi_skeleton=False,
    )
elif view_state == "error":
    render_error_state(
        "reports",
        title="Không thể tạo báo cáo xuất tệp",
        message="Chưa đủ dữ liệu phân tích hoặc xảy ra lỗi khi kết xuất định dạng PDF / Excel / CSV.",
        error_code="REPORT_EXPORT_ERROR",
        suggestion="Đảm bảo đã có dataset hoạt động và hoàn tất phân tích / dự báo trước khi xuất báo cáo.",
    )
else:
    try:
        repo = get_repository()
        all_datasets = repo.list_datasets()
    except (StorageError, Exception) as exc:
        render_error_state(
            "reports",
            title="Không thể truy cập kho dữ liệu báo cáo",
            message=str(exc),
            error_code="REPORT_REPO_ERROR",
            suggestion="Kiểm tra lại Local Mode database hoặc nạp dữ liệu mới tại Data Management.",
        )
        st.stop()

    if not all_datasets or view_state == "empty":
        render_empty_state(
            title="Chưa có dữ liệu để kết xuất báo cáo",
            message=(
                "SalesInsight không xuất báo cáo giả. Hãy tải dữ liệu tại Data Management "
                "để mở khóa xem trước và xuất báo cáo PDF (11 phần), Excel (8 sheet) và CSV (UTF-8-SIG)."
            ),
            icon="📄",
            primary_action_label="Đi tới Data Management",
            primary_action_page="pages/2_Data_Management.py",
            button_key="si_reports_goto_dm",
        )
        st.stop()

    # ── 1. Report Configuration ──
    render_section_header(
        "Cấu hình báo cáo",
        "Chọn bộ dữ liệu, khoảng thời gian, nội dung báo cáo PDF/Excel và thông tin bổ sung.",
    )

    ds_map = {ds.dataset_id: ds for ds in all_datasets}
    ds_ids = list(ds_map.keys())
    default_idx = ds_ids.index(active_meta.dataset_id) if (active_meta and active_meta.dataset_id in ds_map) else 0

    with st.container(border=True):
        top_c1, top_c2 = st.columns([1.4, 1.0])
        with top_c1:
            selected_ds_id = st.selectbox(
                "Bộ dữ liệu xuất báo cáo",
                options=ds_ids,
                index=default_idx,
                format_func=lambda did: f"{ds_map[did].dataset_name} ({ds_map[did].clean_row_count:,} dòng)",
                key="si_rep_dataset_select",
            )
        selected_record = ds_map[selected_ds_id]

        try:
            processed_df = normalize_processed_dataframe(repo.read_processed_df(selected_ds_id))
            etl_history = repo.list_etl_history(selected_ds_id)
        except (StorageError, Exception) as exc:
            render_error_state(
                "reports",
                title="Không thể đọc dữ liệu đã làm sạch",
                message=str(exc),
                error_code="REPORT_READ_PROCESSED_ERROR",
                suggestion="Kiểm tra lại dataset tại Data Management và chạy lại bước làm sạch.",
            )
            st.stop()

        raw_df: Optional[Any] = None
        try:
            raw_bytes = repo.read_raw_bytes(selected_ds_id)
            if raw_bytes:
                raw_df, _ = load_dataset_bytes(
                    selected_record.source_file_name,
                    raw_bytes,
                    encoding_override=selected_record.encoding or None,
                    delimiter_override=selected_record.delimiter or None,
                    sheet_name=selected_record.selected_sheet or None,
                )
        except Exception:
            raw_df = None

        # Determine valid date bounds from processed data
        valid_dates = processed_df["InvoiceDate"].dropna() if "InvoiceDate" in processed_df.columns else []
        with top_c2:
            if len(valid_dates) > 0:
                min_d: date = valid_dates.min().date()
                max_d: date = valid_dates.max().date()
                picked_range = st.date_input(
                    "Khoảng thời gian báo cáo",
                    value=(min_d, max_d),
                    min_value=min_d,
                    max_value=max_d,
                    key="si_rep_date_range",
                )
                if isinstance(picked_range, (tuple, list)) and len(picked_range) == 2:
                    date_start_str = picked_range[0].isoformat()
                    date_end_str = picked_range[1].isoformat()
                elif isinstance(picked_range, date):
                    date_start_str = picked_range.isoformat()
                    date_end_str = picked_range.isoformat()
                else:
                    date_start_str = min_d.isoformat()
                    date_end_str = max_d.isoformat()
            else:
                date_start_str = selected_record.date_start or ""
                date_end_str = selected_record.date_end or ""
                st.caption("Không phát hiện cột ngày hợp lệ trong dữ liệu.")

        cfg_left, cfg_mid, cfg_right = st.columns([1.2, 1.0, 1.1])
        with cfg_left:
            st.markdown("**Các phần báo cáo PDF (11 mục)**")
            selected_pdf_sections: List[str] = []
            for sec in PDF_SECTION_SPECS:
                if st.checkbox(sec["title"], value=True, key=f"si_rep_pdf_sec_{sec['id']}"):
                    selected_pdf_sections.append(sec["id"])
        with cfg_mid:
            st.markdown("**Các sheet Excel (8 sheet)**")
            selected_excel_sheets: List[str] = []
            for sheet in _EXCEL_SHEETS:
                is_raw = sheet == "Raw Data"
                checked = st.checkbox(
                    sheet + (" (nếu khả dụng)" if is_raw else ""),
                    value=(not is_raw) or (raw_df is not None),
                    disabled=is_raw and raw_df is None,
                    key=f"si_rep_xlsx_sheet_{_safe_slug(sheet)}",
                )
                if checked:
                    selected_excel_sheets.append(sheet)
        with cfg_right:
            st.markdown("**Thông tin bổ sung**")
            author_name = st.text_input(
                "Người lập báo cáo (tùy chọn)",
                placeholder="VD: Nguyễn Văn A — Bộ phận BI",
                key="si_rep_author",
            )
            management_note = st.text_area(
                "Ghi chú quản lý (tùy chọn)",
                placeholder="Thêm bối cảnh kinh doanh hoặc ghi chú cho hội đồng...",
                height=140,
                key="si_rep_note",
            )

    # Load latest forecast run if available
    forecast_store = ForecastStore()
    fc_runs = forecast_store.list_runs(selected_ds_id)
    latest_run = forecast_store.load_run(fc_runs[0]["run_id"]) if fc_runs else None

    ctx = build_report_context(
        dataset_record=selected_record,
        processed_df=processed_df,
        raw_df=raw_df,
        etl_history=etl_history,
        forecast_run=latest_run,
        date_start=date_start_str or None,
        date_end=date_end_str or None,
        author_name=author_name,
        management_note=management_note,
    )

    date_range_label = f"{ctx.date_start or '—'} → {ctx.date_end or '—'}"
    slug = _safe_slug(ctx.dataset_name)
    history_store = ReportHistoryStore()

    # ── 2. Live Report Preview ──
    render_section_header(
        "Xem trước báo cáo trực tiếp",
        "Toàn bộ số liệu bên dưới được tính trực tiếp từ dữ liệu thật và sẽ xuất đồng nhất ra PDF / Excel / CSV.",
    )

    prev_tabs = st.tabs([
        "Executive Summary",
        "Monthly Revenue",
        "Products & Categories",
        "Forecast & Evaluation",
        "Business Insights",
    ])
    k = ctx.kpis
    with prev_tabs[0]:
        render_kpi_grid(
            [
                {"label": "Net Revenue", "value": f"{k.net_revenue:,.2f}", "icon": "💰", "subtitle": "Gross - Return"},
                {"label": "Gross Revenue", "value": f"{k.gross_revenue:,.2f}", "icon": "🧾", "subtitle": f"Return: {k.return_value:,.2f}"},
                {"label": "Total Orders", "value": f"{k.total_orders:,}", "icon": "🛒", "subtitle": f"AOV: {k.average_order_value:,.2f}" if k.average_order_value is not None else "AOV: —"},
                {
                    "label": "Revenue Growth",
                    "value": f"{k.revenue_growth_pct:+.2f}%" if k.revenue_growth_pct is not None else "N/A",
                    "icon": "📈",
                    "subtitle": k.growth_label,
                },
            ],
            columns=4,
        )
        growth_txt = f"{k.revenue_growth_pct:+.2f}%" if k.revenue_growth_pct is not None else "N/A"
        st.info(
            f"**Tóm tắt điều hành ({date_range_label}):** Doanh thu thuần đạt **{k.net_revenue:,.2f}** "
            f"(Gross: {k.gross_revenue:,.2f}, Return: {k.return_value:,.2f}) từ **{k.total_orders:,}** đơn hàng hợp lệ "
            f"và **{k.total_products_sold:,.0f}** sản phẩm bán thuần. Tăng trưởng gần nhất: **{growth_txt}**."
        )
    with prev_tabs[1]:
        if ctx.monthly_df is not None and len(ctx.monthly_df) > 0:
            st.dataframe(ctx.monthly_df, use_container_width=True, hide_index=True)
        else:
            st.caption("Chưa có dữ liệu doanh thu theo tháng trong khoảng thời gian đã chọn.")
    with prev_tabs[2]:
        pc1, pc2 = st.columns(2)
        with pc1:
            st.markdown("**Top sản phẩm (theo Net Revenue)**")
            if ctx.product_summary_df is not None and len(ctx.product_summary_df) > 0:
                st.dataframe(ctx.product_summary_df.head(15), use_container_width=True, hide_index=True)
            else:
                st.caption("Không có dữ liệu sản phẩm.")
        with pc2:
            st.markdown("**Cơ cấu danh mục**")
            if ctx.category_summary_df is not None and len(ctx.category_summary_df) > 0:
                st.dataframe(ctx.category_summary_df, use_container_width=True, hide_index=True)
            else:
                st.caption("Bộ dữ liệu này không có trường Category.")
    with prev_tabs[3]:
        if latest_run is not None:
            st.caption(
                f"Run ID: `{latest_run.run_id}` · Mô hình khuyến nghị: **{latest_run.best_model_name or 'N/A'}** "
                f"· Horizon: {latest_run.horizon} tháng · Validation: `{latest_run.validation_method}`"
            )
            if latest_run.future_forecasts:
                best_fc = [r for r in latest_run.future_forecasts if r["model_id"] == latest_run.best_model_id]
                st.dataframe(best_fc or latest_run.future_forecasts, use_container_width=True, hide_index=True)
            if latest_run.evaluations:
                st.dataframe(
                    [
                        {
                            "Model": e.get("model_name"),
                            "Status": e.get("status"),
                            "MAE": e.get("mae"),
                            "RMSE": e.get("rmse"),
                            "WAPE (%)": e.get("wape"),
                            "MAPE (%)": e.get("mape") if e.get("mape") is not None else "N/A",
                            "sMAPE (%)": e.get("smape"),
                            "Rank": e.get("rank_order"),
                        }
                        for e in latest_run.evaluations
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
        else:
            st.caption("Chưa có kết quả dự báo cho dataset này. Hãy chạy tại Revenue Forecasting.")
    with prev_tabs[4]:
        if ctx.insights:
            for ins in ctx.insights:
                st.markdown(f"- **[{ins.severity} · {ins.category}]** {ins.title} — _{ins.evidence_text}_")
        else:
            st.caption("Chưa có nhận định kinh doanh nào.")

    # ── 3. Real Export Downloads ──
    render_section_header(
        "Xuất báo cáo (PDF, Excel & CSV)",
        "Tất cả tệp xuất đều sử dụng UTF-8-SIG (CSV), OpenPyXL có định dạng (Excel) và ReportLab Unicode tiếng Việt (PDF).",
    )

    if find_unicode_font_path() is None:
        st.warning(
            "Không tìm thấy font TTF hỗ trợ tiếng Việt (DejaVuSans / BeVietnamPro / LiberationSans / Arial) trên máy chủ. "
            "PDF sẽ tạm dùng Helvetica — hãy đặt file `BeVietnamPro-Regular.ttf` hoặc `DejaVuSans.ttf` vào `assets/fonts/` để hiển thị đầy đủ dấu tiếng Việt."
        )

    exp_pdf_col, exp_xlsx_col = st.columns(2)
    with exp_pdf_col:
        with st.container(border=True):
            st.markdown("**Báo cáo PDF điều hành (11 phần)**")
            st.caption(f"Đã chọn {len(selected_pdf_sections)}/{len(PDF_SECTION_SPECS)} phần · Biểu đồ vector thực tế")
            if not selected_pdf_sections:
                st.warning("Hãy chọn ít nhất 1 phần báo cáo PDF.")
            elif not ctx.has_data:
                st.button("Không có dữ liệu trong kỳ", disabled=True, use_container_width=True, key="si_rep_pdf_nodata")
            else:
                try:
                    pdf_bytes = build_pdf_report_bytes(ctx, selected_sections=selected_pdf_sections)
                    st.download_button(
                        label="Tải xuống PDF (.pdf)",
                        data=pdf_bytes,
                        file_name=f"salesinsight_report_{slug}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        key="si_rep_dl_pdf",
                        on_click=_record_export_log,
                        args=(
                            history_store,
                            selected_ds_id,
                            ctx.dataset_name,
                            "PDF",
                            date_range_label,
                            f"{len(selected_pdf_sections)} phần · Net={k.net_revenue:,.2f}",
                        ),
                    )
                except ImportError:
                    st.error("Chưa cài thư viện `reportlab`. Chạy: `pip install reportlab` hoặc `pip install -r requirements.txt`.")
                except Exception as exc:
                    st.error(f"Lỗi kết xuất PDF: {exc}")

    with exp_xlsx_col:
        with st.container(border=True):
            st.markdown("**Báo cáo Excel đa sheet (OpenPyXL)**")
            st.caption(f"Đã chọn {len(selected_excel_sheets)}/{len(_EXCEL_SHEETS)} sheet · Có tiêu đề & định dạng số")
            if not selected_excel_sheets:
                st.warning("Hãy chọn ít nhất 1 worksheet Excel.")
            else:
                try:
                    xlsx_bytes = build_excel_report_bytes(
                        ctx,
                        include_raw_data="Raw Data" in selected_excel_sheets,
                        selected_sheets=selected_excel_sheets,
                    )
                    st.download_button(
                        label="Tải xuống Excel (.xlsx)",
                        data=xlsx_bytes,
                        file_name=f"salesinsight_workbook_{slug}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="si_rep_dl_xlsx",
                        on_click=_record_export_log,
                        args=(
                            history_store,
                            selected_ds_id,
                            ctx.dataset_name,
                            "XLSX",
                            date_range_label,
                            f"{len(selected_excel_sheets)} sheet · {len(ctx.processed_df) if ctx.processed_df is not None else 0:,} dòng",
                        ),
                    )
                except ImportError:
                    st.error("Chưa cài thư viện `openpyxl`. Chạy: `pip install openpyxl` hoặc `pip install -r requirements.txt`.")
                except Exception as exc:
                    st.error(f"Lỗi kết xuất Excel: {exc}")

    csv_cols = st.columns(4)
    fc_future_rows = list(latest_run.future_forecasts) if (latest_run and latest_run.future_forecasts) else []
    eval_rows = list(latest_run.evaluations) if (latest_run and latest_run.evaluations) else []
    monthly_records = _df_to_records(ctx.monthly_df)
    product_records = _df_to_records(ctx.product_summary_df)

    csv_specs = [
        (
            "Forecast Results CSV",
            f"{len(fc_future_rows)} dòng dự báo",
            f"salesinsight_forecast_{slug}.csv",
            build_forecast_csv_bytes(fc_future_rows) if fc_future_rows else None,
            "si_rep_dl_fc_csv",
            "CSV (Forecast)",
        ),
        (
            "Monthly Revenue CSV",
            f"{len(monthly_records)} tháng",
            f"salesinsight_monthly_{slug}.csv",
            build_monthly_revenue_csv_bytes(monthly_records) if monthly_records else None,
            "si_rep_dl_monthly_csv",
            "CSV (Monthly)",
        ),
        (
            "Product Performance CSV",
            f"{len(product_records)} sản phẩm",
            f"salesinsight_products_{slug}.csv",
            build_product_performance_csv_bytes(product_records) if product_records else None,
            "si_rep_dl_prod_csv",
            "CSV (Products)",
        ),
        (
            "Model Metrics CSV",
            f"{len(eval_rows)} mô hình",
            f"salesinsight_metrics_{slug}.csv",
            build_model_metrics_csv_bytes(eval_rows) if eval_rows else None,
            "si_rep_dl_metrics_csv",
            "CSV (Metrics)",
        ),
    ]

    for col, (label, cap, fname, payload, key, fmt_tag) in zip(csv_cols, csv_specs):
        with col:
            with st.container(border=True):
                st.markdown(f"**{label}**")
                st.caption(cap)
                if payload is not None:
                    st.download_button(
                        label="Tải CSV",
                        data=payload,
                        file_name=fname,
                        mime="text/csv",
                        use_container_width=True,
                        key=key,
                        on_click=_record_export_log,
                        args=(history_store, selected_ds_id, ctx.dataset_name, fmt_tag, date_range_label, cap),
                    )
                else:
                    st.button("Chưa có dữ liệu", disabled=True, use_container_width=True, key=f"{key}_empty")

    # ── 4. Persistent Export History ──
    render_section_header("Lịch sử xuất báo cáo")
    export_history = history_store.list_exports(selected_ds_id)
    if export_history:
        st.dataframe(
            [
                {
                    "Time (UTC)": r["created_at"],
                    "Dataset": r["dataset_name"],
                    "Format": r["export_format"],
                    "Date Range": r["date_range"],
                    "Summary": r["summary"],
                }
                for r in export_history
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("Chưa có lịch sử xuất báo cáo nào được ghi nhận cho bộ dữ liệu này.")

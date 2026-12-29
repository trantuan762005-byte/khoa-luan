"""Module 2: Data Management & ETL (Phase 3 — Full Interactive Implementation)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import streamlit as st

from config import (
    CANONICAL_COLUMNS,
    COLUMN_LABELS,
    REQUIRED_COLUMNS,
    SAMPLE_DATA_PATH,
    SUPPORTED_UPLOAD_EXTENSIONS,
)
from src.analytics.charts import build_quality_issues_chart
from src.data.loader import (
    CANDIDATE_DELIMITERS,
    CANDIDATE_ENCODINGS,
    DataLoadError,
    list_excel_sheets,
    load_dataset_bytes,
)
from src.data.mapping import (
    apply_column_mapping_df,
    suggest_column_mapping,
    validate_column_mapping,
)
from src.data.models import (
    DUPLICATE_STRATEGIES,
    INVALID_DATE_STRATEGIES,
    NEGATIVE_PRICE_STRATEGIES,
    NULL_STRATEGIES,
    OUTLIER_STRATEGIES,
    REVENUE_MODES,
    SEVERITY_CRITICAL,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    CleaningConfig,
    DatasetRecord,
)
from src.data.pipeline import run_etl_pipeline
from src.data.validator import validate_canonical_dataframe
from src.database.service import DatabaseService
from src.database.storage import StorageError, get_repository, serialize_json
from src.ui.components import (
    init_page_shell,
    render_empty_state,
    render_error_state,
    render_kpi_grid,
    render_loading_state,
    render_section_header,
    render_table_blueprint,
    render_view_state_review_control,
)
from src.ui.state import DatasetMeta, clear_active_dataset, get_active_dataset, set_active_dataset


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _activate_dataset_from_record(repo: Any, record: DatasetRecord) -> None:
    """Load lightweight filter metadata from processed CSV and set active dataset."""
    categories: List[str] = []
    regions: List[str] = []
    products: List[str] = []
    if record.processed_path:
        try:
            df = repo.read_processed_df(record.dataset_id)
            if "Category" in df.columns:
                categories = sorted(df["Category"].dropna().astype(str).unique().tolist())[:200]
            if "Country" in df.columns:
                regions = sorted(df["Country"].dropna().astype(str).unique().tolist())[:200]
            if "Product" in df.columns:
                products = sorted(df["Product"].dropna().astype(str).unique().tolist())[:200]
        except Exception:
            pass

    meta = DatasetMeta(
        dataset_id=record.dataset_id,
        dataset_name=record.dataset_name,
        source_file_name=record.source_file_name,
        file_type=record.file_type,
        row_count=record.clean_row_count or record.raw_row_count,
        date_start=record.date_start,
        date_end=record.date_end,
        month_count=record.month_count,
        data_hash=f"{record.content_hash}:{record.latest_processing_id or 'raw'}",
        revenue_mode=record.revenue_mode,
        has_category=record.has_category,
        has_region=record.has_region,
        has_customer=record.has_customer,
        has_invoice_no=record.has_invoice_no,
        has_stock_code=record.has_stock_code,
        processing_id=record.latest_processing_id,
        quality_score=record.quality_score,
        storage_mode=record.storage_mode,
        categories=categories,
        regions=regions,
        products=products,
    )
    set_active_dataset(meta)


init_page_shell("data_management")
view_state = render_view_state_review_control("data_management")

db_service = DatabaseService()
repo = db_service.repo

with st.expander("Cơ sở dữ liệu & Schema Migration (Local / SQL Server)", expanded=False):
    st_info = db_service.get_status(live_ping=False)
    dc1, dc2, dc3 = st.columns([1.4, 1, 1])
    with dc1:
        st.markdown(f"**Chế độ:** `{st_info['mode']}`")
        st.caption(st_info["status_note"])
        if st_info["mode"] == "sql_server":
            st.caption(
                f"Host: `{st_info.get('host')}` · DB: `{st_info.get('database')}` · "
                f"Auth: {st_info.get('auth_mode')} · Password: `{st_info.get('password')}`"
            )
    with dc2:
        if st.button("Kiểm tra kết nối", use_container_width=True, key="si_dm_db_ping_btn"):
            ping_res = db_service.test_connection()
            if ping_res.get("connected"):
                st.success(ping_res.get("status_note", "Kết nối thành công."))
            else:
                st.error(ping_res.get("status_note", "Không thể kết nối."))
    with dc3:
        if st.button("Chạy Migration an toàn", use_container_width=True, key="si_dm_db_mig_btn"):
            try:
                mig_res = db_service.run_migrations()
                st.success(
                    f"Schema đã cập nhật (mới: {len(mig_res.get('applied_now', []))} · "
                    f"hiện tại: {mig_res.get('latest_version') or '—'})."
                )
            except Exception as exc:
                st.error(f"Migration thất bại: {exc}")

# Determine active ETL step highlight
has_staged = "si_dm_staged_df" in st.session_state and st.session_state["si_dm_staged_df"] is not None
has_etl_result = "si_dm_last_etl" in st.session_state and st.session_state["si_dm_last_etl"] is not None

step_classes = ["si-step"] * 5
if not has_staged:
    step_classes[0] = "si-step active"
elif not has_etl_result:
    step_classes[1] = "si-step active"
else:
    step_classes[4] = "si-step active"

st.markdown(
    f"""
    <div class="si-stepper">
        <div class="{step_classes[0]}"><span class="si-step-num">Bước 1</span><span class="si-step-name">Raw Data</span><span class="si-step-desc">Upload CSV / Excel &amp; ánh xạ cột</span></div>
        <div class="{step_classes[1]}"><span class="si-step-num">Bước 2</span><span class="si-step-name">Validation</span><span class="si-step-desc">8 kiểm tra chất lượng dữ liệu</span></div>
        <div class="{step_classes[2]}"><span class="si-step-num">Bước 3</span><span class="si-step-name">Cleaning</span><span class="si-step-desc">Quy tắc minh bạch, không xóa raw</span></div>
        <div class="{step_classes[3]}"><span class="si-step-num">Bước 4</span><span class="si-step-name">Transformation</span><span class="si-step-desc">LineRevenue &amp; chiều thời gian</span></div>
        <div class="{step_classes[4]}"><span class="si-step-num">Bước 5</span><span class="si-step-name">Processed Data</span><span class="si-step-desc">Lưu Local / SQL &amp; lịch sử ETL</span></div>
    </div>
    """,
    unsafe_allow_html=True,
)

if view_state == "loading":
    render_loading_state(
        title="Đang xử lý tệp dữ liệu và chạy kiểm định chất lượng...",
        detail="Đang phân tích encoding, delimiter, kiểu dữ liệu và ngoại lai.",
    )
elif view_state == "error":
    render_error_state("data_management")
else:
    tabs = st.tabs(
        [
            "1. Dataset Library",
            "2. Upload & Preview",
            "3. Column Mapping",
            "4. Data Quality Report",
            "5. Cleaning & ETL Run",
            "6. Processing History",
        ]
    )

    # ── TAB 1: Dataset Library ──
    with tabs[0]:
        render_section_header(
            "Thư viện bộ dữ liệu (Dataset Library)",
            f"Chế độ lưu trữ hiện tại: {repo.mode_name.upper()} — Hỗ trợ quản lý nhiều dataset độc lập.",
        )
        try:
            datasets = repo.list_datasets()
        except StorageError as exc:
            st.error(str(exc))
            datasets = []

        if not datasets:
            render_empty_state(
                title="Chưa có bộ dữ liệu nào trong thư viện",
                message="Chuyển sang tab '2. Upload & Preview' để tải CSV/Excel riêng hoặc nạp bộ dữ liệu mẫu bán lẻ 24 tháng.",
                icon="🗂️",
            )
        else:
            active_meta = get_active_dataset()
            rows_display = [
                {
                    "Dataset ID": d.dataset_id,
                    "Tên dataset": d.dataset_name,
                    "File nguồn": d.source_file_name,
                    "Định dạng": d.file_type,
                    "Raw Rows": d.raw_row_count,
                    "Clean Rows": d.clean_row_count,
                    "Quality Score": d.quality_score if d.quality_score is not None else "—",
                    "Khoảng thời gian": f"{d.date_start} → {d.date_end}" if d.date_start else "Chưa ETL",
                    "Revenue Mode": d.revenue_mode,
                    "Đang chọn": "Active" if (active_meta and active_meta.dataset_id == d.dataset_id) else "",
                }
                for d in datasets
            ]
            st.dataframe(rows_display, use_container_width=True, hide_index=True)

            act_col1, act_col2, act_col3 = st.columns([2, 1, 1])
            ds_options = {f"{d.dataset_name} ({d.dataset_id})": d for d in datasets}
            with act_col1:
                chosen_label = st.selectbox("Chọn dataset để thao tác", options=list(ds_options.keys()), key="si_dm_lib_select")
            chosen_ds = ds_options[chosen_label]
            with act_col2:
                st.write("")
                if st.button("Kích hoạt dataset", type="primary", use_container_width=True, key="si_dm_lib_activate"):
                    _activate_dataset_from_record(repo, chosen_ds)
                    st.success(f"Đã kích hoạt dataset: {chosen_ds.dataset_name}")
                    st.rerun()
            with act_col3:
                st.write("")
                if st.button("Xóa dataset", use_container_width=True, key="si_dm_lib_delete"):
                    repo.delete_dataset(chosen_ds.dataset_id)
                    if active_meta and active_meta.dataset_id == chosen_ds.dataset_id:
                        clear_active_dataset()
                    st.warning(f"Đã xóa dataset: {chosen_ds.dataset_name}")
                    st.rerun()

    # ── TAB 2: Upload Dataset & Preview ──
    with tabs[1]:
        render_section_header(
            "Tải lên & Xem trước dữ liệu nguồn (Raw Data)",
            "Hỗ trợ CSV, XLSX và XLS (nếu có thư viện xlrd). Dữ liệu gốc luôn được lưu bất biến.",
        )

        u_left, u_right = st.columns([2, 1])
        with u_left:
            uploaded = st.file_uploader(
                "Chọn tệp CSV / Excel",
                type=SUPPORTED_UPLOAD_EXTENSIONS,
                key="si_dm_uploader",
            )
        with u_right:
            st.write("")
            use_sample = st.button(
                "Nạp Dataset mẫu (24 tháng)",
                use_container_width=True,
                help="Nạp sample_retail_sales.csv gồm cả dữ liệu sạch và lỗi chất lượng thực tế để kiểm thử ETL.",
                key="si_dm_load_sample",
            )

        raw_bytes: Optional[bytes] = None
        source_name: Optional[str] = None
        if use_sample:
            if SAMPLE_DATA_PATH.exists():
                st.session_state["si_dm_raw_bytes"] = SAMPLE_DATA_PATH.read_bytes()
                st.session_state["si_dm_raw_name"] = SAMPLE_DATA_PATH.name
                st.session_state["si_dm_last_etl"] = None
            else:
                st.error(f"Không tìm thấy dataset mẫu tại {SAMPLE_DATA_PATH}")
        elif uploaded is not None:
            st.session_state["si_dm_raw_bytes"] = uploaded.getvalue()
            st.session_state["si_dm_raw_name"] = uploaded.name
            st.session_state["si_dm_last_etl"] = None

        raw_bytes = st.session_state.get("si_dm_raw_bytes")
        source_name = st.session_state.get("si_dm_raw_name")

        if raw_bytes and source_name:
            ext = source_name.rsplit(".", 1)[-1].lower() if "." in source_name else ""
            enc_override: Optional[str] = None
            delim_override: Optional[str] = None
            chosen_sheet: Optional[str] = None

            opt_cols = st.columns(3)
            with opt_cols[0]:
                dataset_name_input = st.text_input(
                    "Tên dataset",
                    value=st.session_state.get("si_dm_ds_name") or source_name.rsplit(".", 1)[0],
                    key="si_dm_ds_name_input",
                )
                st.session_state["si_dm_ds_name"] = dataset_name_input

            if ext == "csv":
                with opt_cols[1]:
                    enc_choice = st.selectbox("Encoding CSV", options=["Tự động"] + list(CANDIDATE_ENCODINGS), key="si_dm_enc")
                    enc_override = None if enc_choice == "Tự động" else enc_choice
                with opt_cols[2]:
                    delim_labels = {"Tự động": None, "Dấu phẩy (,)": ",", "Chấm phẩy (;)": ";", "Tab (\\t)": "\t", "Pipe (|)": "|"}
                    delim_choice = st.selectbox("Delimiter CSV", options=list(delim_labels.keys()), key="si_dm_delim")
                    delim_override = delim_labels[delim_choice]
            elif ext in ("xlsx", "xls"):
                try:
                    sheets = list_excel_sheets(raw_bytes, ext)
                    with opt_cols[1]:
                        chosen_sheet = st.selectbox("Chọn sheet Excel", options=sheets, key="si_dm_sheet")
                except DataLoadError as exc:
                    st.error(str(exc))

            try:
                raw_df, inspection = load_dataset_bytes(
                    source_name,
                    raw_bytes,
                    encoding_override=enc_override,
                    delimiter_override=delim_override,
                    sheet_name=chosen_sheet,
                )
                st.session_state["si_dm_staged_df"] = raw_df
                st.session_state["si_dm_inspection"] = inspection
                st.session_state["si_dm_suggested_map"] = suggest_column_mapping(inspection.columns)

                render_kpi_grid(
                    [
                        {"label": "Số dòng (Rows)", "value": f"{inspection.row_count:,}", "icon": "↕️", "subtitle": "Bản ghi thô"},
                        {"label": "Số cột (Columns)", "value": f"{inspection.column_count}", "icon": "↔️", "subtitle": inspection.file_type},
                        {"label": "Dung lượng file", "value": inspection.file_size_human, "icon": "💾", "subtitle": inspection.file_name},
                        {
                            "label": "Encoding / Delimiter",
                            "value": f"{inspection.encoding} | {repr(inspection.delimiter)}" if inspection.file_type == "CSV" else f"Sheet: {inspection.selected_sheet}",
                            "icon": "🔎",
                            "subtitle": f"Hash: {inspection.content_hash[:10]}",
                        },
                    ],
                    columns=4,
                )

                st.markdown("**Xem trước dữ liệu thô (50 dòng đầu tiên)**")
                st.dataframe(raw_df.head(50), use_container_width=True, hide_index=True)
            except DataLoadError as exc:
                st.error(str(exc))
                st.session_state["si_dm_staged_df"] = None
        else:
            render_empty_state(
                title="Chưa có tệp nào được nạp",
                message="Tải lên tệp CSV/Excel hoặc nhấn 'Nạp Dataset mẫu (24 tháng)' để bắt đầu ánh xạ cột và kiểm định ETL.",
                icon="📤",
            )

    # ── TAB 3: Column Mapping ──
    with tabs[2]:
        render_section_header(
            "Ánh xạ cột dữ liệu (Column Mapping)",
            "Tự động gợi ý ánh xạ về 9 trường chuẩn SalesInsight; cho phép chỉnh sửa thủ công.",
        )
        staged_df = st.session_state.get("si_dm_staged_df")
        inspection = st.session_state.get("si_dm_inspection")
        if staged_df is None or inspection is None:
            render_empty_state(
                title="Chưa có dữ liệu để ánh xạ cột",
                message="Hãy tải tệp CSV/Excel tại tab '2. Upload & Preview' trước.",
                icon="🧩",
            )
        else:
            suggested = st.session_state.get("si_dm_suggested_map") or suggest_column_mapping(inspection.columns)
            options_with_none = ["— Không ánh xạ —"] + list(inspection.columns)
            current_mapping: Dict[str, Optional[str]] = {}

            map_cols = st.columns(3)
            for idx, canonical in enumerate(CANONICAL_COLUMNS):
                with map_cols[idx % 3]:
                    default_src = suggested.get(canonical)
                    default_idx = options_with_none.index(default_src) if default_src in options_with_none else 0
                    chosen = st.selectbox(
                        COLUMN_LABELS[canonical],
                        options=options_with_none,
                        index=default_idx,
                        key=f"si_dm_map_{canonical}",
                    )
                    current_mapping[canonical] = None if chosen == "— Không ánh xạ —" else chosen

            val_result = validate_column_mapping(current_mapping, list(staged_df.columns))
            st.session_state["si_dm_mapping"] = current_mapping
            st.session_state["si_dm_mapping_valid"] = val_result["is_valid"]

            if val_result["is_valid"]:
                st.success(
                    f"Ánh xạ hợp lệ! Đủ 4 trường bắt buộc ({', '.join(REQUIRED_COLUMNS)}) "
                    f"và {len(val_result['mapped_optional'])} trường tùy chọn."
                )
            else:
                if val_result["missing_required"]:
                    st.error(f"Thiếu trường bắt buộc: {', '.join(val_result['missing_required'])}")
                if val_result["duplicate_sources"]:
                    st.error(f"Cột nguồn bị ánh xạ trùng lặp: {val_result['duplicate_sources']}")

    # ── TAB 4: Data Quality Report ──
    with tabs[3]:
        render_section_header(
            "Báo cáo chất lượng dữ liệu (Data Quality Report)",
            "Kiểm tra đầy đủ 8 hạng mục lỗi, phân loại Critical / Warning / Informational và ví dụ thực tế.",
        )
        staged_df = st.session_state.get("si_dm_staged_df")
        current_mapping = st.session_state.get("si_dm_mapping")
        if staged_df is None or not st.session_state.get("si_dm_mapping_valid"):
            render_empty_state(
                title="Chưa thể chạy kiểm định chất lượng",
                message="Vui lòng hoàn tất tải file (tab 2) và ánh xạ đủ 4 cột bắt buộc (tab 3).",
                icon="🧪",
            )
        else:
            mapped_df = apply_column_mapping_df(staged_df, current_mapping)
            report = validate_canonical_dataframe(mapped_df)
            st.session_state["si_dm_validation_report"] = report

            render_kpi_grid(
                [
                    {"label": "Data Quality Score", "value": f"{report.quality_score:.1f}/100", "icon": "🛡️", "subtitle": "Thang điểm tổng hợp có trọng số"},
                    {"label": "Critical Errors", "value": str(report.critical_count), "icon": "⛔", "subtitle": "Cần xem xét trước khi phân tích"},
                    {"label": "Warnings", "value": str(report.warning_count), "icon": "⚠️", "subtitle": "Trùng lặp, số lượng âm, ngày lạ"},
                    {"label": "Informational", "value": str(report.info_count), "icon": "ℹ️", "subtitle": "Hủy đơn, giá 0, ngoại lai IQR"},
                ],
                columns=4,
            )

            q_fig = build_quality_issues_chart(report)
            if q_fig is not None:
                st.plotly_chart(q_fig, use_container_width=True)

            if report.issues:
                st.dataframe(
                    [
                        {
                            "Mức độ": i.severity,
                            "Tên lỗi": i.name,
                            "Cột": i.column,
                            "Số bản ghi": i.affected_count,
                            "Tỷ lệ (%)": i.affected_pct,
                            "Ví dụ": " | ".join(i.examples[:2]),
                            "Đề xuất xử lý": i.recommendation,
                        }
                        for i in report.issues
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

            with st.expander("Xem hồ sơ chi tiết từng cột (Column Profiles)", expanded=False):
                st.dataframe(report.column_profiles, use_container_width=True, hide_index=True)

    # ── TAB 5: Cleaning Config & ETL Execution ──
    with tabs[4]:
        render_section_header(
            "Cấu hình làm sạch & Thực thi ETL Pipeline",
            "Raw Data không bao giờ bị sửa đổi. Ngoại lai KHÔNG bị tự động xóa nếu bạn chưa chọn.",
        )
        staged_df = st.session_state.get("si_dm_staged_df")
        inspection = st.session_state.get("si_dm_inspection")
        current_mapping = st.session_state.get("si_dm_mapping")
        if staged_df is None or not st.session_state.get("si_dm_mapping_valid"):
            render_empty_state(
                title="Chưa sẵn sàng chạy ETL",
                message="Cần hoàn tất Upload (tab 2) và ánh xạ đủ trường bắt buộc (tab 3).",
                icon="⚙️",
            )
        else:
            with st.container(border=True):
                c1, c2 = st.columns(2)
                with c1:
                    revenue_mode = st.selectbox(
                        "Chế độ doanh thu & hủy/hoàn trả",
                        options=list(REVENUE_MODES.keys()),
                        format_func=lambda k: REVENUE_MODES[k],
                        key="si_dm_cfg_rev",
                    )
                    null_strategy = st.selectbox(
                        "Xử lý NULL trường bắt buộc",
                        options=list(NULL_STRATEGIES.keys()),
                        format_func=lambda k: NULL_STRATEGIES[k],
                        key="si_dm_cfg_null",
                    )
                    duplicate_strategy = st.selectbox(
                        "Xử lý bản ghi trùng lặp",
                        options=list(DUPLICATE_STRATEGIES.keys()),
                        format_func=lambda k: DUPLICATE_STRATEGIES[k],
                        key="si_dm_cfg_dup",
                    )
                with c2:
                    invalid_date_strategy = st.selectbox(
                        "Xử lý ngày tháng không hợp lệ",
                        options=list(INVALID_DATE_STRATEGIES.keys()),
                        format_func=lambda k: INVALID_DATE_STRATEGIES[k],
                        key="si_dm_cfg_date",
                    )
                    negative_price_strategy = st.selectbox(
                        "Xử lý UnitPrice âm",
                        options=list(NEGATIVE_PRICE_STRATEGIES.keys()),
                        format_func=lambda k: NEGATIVE_PRICE_STRATEGIES[k],
                        key="si_dm_cfg_negp",
                    )
                    outlier_strategy = st.selectbox(
                        "Xử lý giá trị bất thường (IQR Outliers)",
                        options=list(OUTLIER_STRATEGIES.keys()),
                        format_func=lambda k: OUTLIER_STRATEGIES[k],
                        key="si_dm_cfg_out",
                    )

                run_clicked = st.button(
                    "Chạy ETL Pipeline & Lưu bộ dữ liệu",
                    type="primary",
                    use_container_width=True,
                    key="si_dm_run_etl_btn",
                )

            if run_clicked:
                cfg = CleaningConfig(
                    revenue_mode=revenue_mode,
                    null_strategy=null_strategy,
                    duplicate_strategy=duplicate_strategy,
                    invalid_date_strategy=invalid_date_strategy,
                    negative_price_strategy=negative_price_strategy,
                    outlier_strategy=outlier_strategy,
                )
                ds_id = f"ds_{inspection.content_hash[:10]}_{uuid.uuid4().hex[:6]}"
                ds_name = st.session_state.get("si_dm_ds_name") or inspection.file_name
                now = _utc_now_iso()
                ds_record = DatasetRecord(
                    dataset_id=ds_id,
                    dataset_name=ds_name,
                    source_file_name=inspection.file_name,
                    file_type=inspection.file_type,
                    file_size_bytes=inspection.file_size_bytes,
                    encoding=inspection.encoding,
                    delimiter=inspection.delimiter,
                    selected_sheet=inspection.selected_sheet,
                    storage_mode=repo.mode_name,
                    raw_path="",
                    processed_path=None,
                    content_hash=inspection.content_hash,
                    raw_row_count=inspection.row_count,
                    clean_row_count=0,
                    column_count=inspection.column_count,
                    quality_score=None,
                    revenue_mode=cfg.revenue_mode,
                    date_start=None,
                    date_end=None,
                    month_count=0,
                    has_category=bool(current_mapping.get("Category")),
                    has_region=bool(current_mapping.get("Country")),
                    has_customer=bool(current_mapping.get("CustomerID")),
                    has_invoice_no=bool(current_mapping.get("InvoiceNo")),
                    has_stock_code=bool(current_mapping.get("StockCode")),
                    column_mapping_json=serialize_json(current_mapping),
                    cleaning_config_json=serialize_json(cfg.to_dict()),
                    created_at=now,
                    updated_at=now,
                )

                try:
                    repo.save_raw_dataset(ds_record, st.session_state["si_dm_raw_bytes"])
                except StorageError as exc:
                    st.error(str(exc))
                    st.stop()

                with st.spinner("Đang thực thi ETL: Validation → Cleaning → Transformation..."):
                    result = run_etl_pipeline(
                        dataset_id=ds_id,
                        raw_df=staged_df,
                        column_mapping=current_mapping,
                        cleaning_config=cfg,
                        repository=repo,
                    )
                st.session_state["si_dm_last_etl"] = result

                if result.success:
                    updated_rec = repo.get_dataset(ds_id)
                    if updated_rec:
                        _activate_dataset_from_record(repo, updated_rec)
                    st.success(f"ETL hoàn tất thành công! Processing ID: `{result.processing_id}`")
                else:
                    st.error(f"ETL thất bại: {result.error_message}")

            last_etl = st.session_state.get("si_dm_last_etl")
            if last_etl and last_etl.success:
                ba = last_etl.before_after_summary
                render_kpi_grid(
                    [
                        {"label": "Đầu vào (Raw)", "value": f"{ba['before_rows']:,}", "icon": "📥", "subtitle": "Không bị chỉnh sửa"},
                        {"label": "Đầu ra (Processed)", "value": f"{ba['after_rows']:,}", "icon": "✅", "subtitle": f"Giữ lại {ba['retention_pct']}%"},
                        {"label": "Đã loại bỏ", "value": f"{ba['dropped_rows']:,}", "icon": "🧹", "subtitle": "Theo quy tắc đã chọn"},
                        {"label": "Gắn cờ cảnh báo", "value": f"{ba['flagged_rows']:,}", "icon": "🚩", "subtitle": "Hủy/hoàn trả/ngoại lai"},
                    ],
                    columns=4,
                )
                if last_etl.cleaning_log:
                    st.markdown("**Nhật ký các quy tắc làm sạch đã áp dụng**")
                    st.dataframe([e.to_dict() for e in last_etl.cleaning_log], use_container_width=True, hide_index=True)

                b_col, a_col = st.columns(2)
                with b_col:
                    st.markdown("**Trước khi làm sạch (Before — 30 dòng đầu)**")
                    st.dataframe(last_etl.cleaned_preview_before.head(30), use_container_width=True, hide_index=True)
                with a_col:
                    st.markdown("**Sau khi làm sạch & biến đổi (After — 30 dòng đầu)**")
                    st.dataframe(last_etl.processed_df.head(30), use_container_width=True, hide_index=True)

    # ── TAB 6: Processing History ──
    with tabs[5]:
        render_section_header(
            "Lịch sử thực thi ETL (Processing History)",
            "Lưu trữ đầy đủ Dataset ID, Processing ID, thời gian, số dòng, quy tắc xử lý và trạng thái.",
        )
        try:
            history = repo.list_etl_history()
        except StorageError as exc:
            st.error(str(exc))
            history = []

        if not history:
            render_table_blueprint(
                columns=["Processing ID", "Dataset ID", "Status", "Input", "Output", "Dropped", "Warnings", "Duration (ms)", "Timestamp"],
                empty_message="Chưa có lần chạy ETL nào được ghi nhận.",
            )
        else:
            st.dataframe(
                [
                    {
                        "Processing ID": h.processing_id,
                        "Dataset ID": h.dataset_id,
                        "Status": h.status,
                        "Input": h.input_rows,
                        "Output": h.output_rows,
                        "Dropped": h.dropped_rows,
                        "Warnings": h.warning_rows,
                        "Quality": h.quality_score if h.quality_score is not None else "—",
                        "Duration (ms)": h.duration_ms,
                        "Started At": h.started_at,
                        "Error": h.error_message or "",
                    }
                    for h in history
                ],
                use_container_width=True,
                hide_index=True,
            )
            with st.expander("Xem JSON quy tắc xử lý của lần chạy gần nhất", expanded=False):
                st.code(json.dumps(json.loads(history[0].rules_json), indent=2, ensure_ascii=False), language="json")

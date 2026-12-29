"""Reusable UI components for SalesInsight (Phase 2)."""

from __future__ import annotations

import base64
import html
from typing import Dict, List, Optional, Sequence

import streamlit as st

from config import (
    APP_NAME,
    APP_TAGLINE,
    APP_VERSION,
    LOGO_PATH,
    PAGE_MAP,
    PAGES,
    STYLES_PATH,
    PageSpec,
)
from src.ui.state import (
    clear_page_error,
    get_active_dataset,
    get_dataset_capability_flags,
    get_filters,
    get_page_error,
    get_page_view_mode,
    init_session_state,
    reset_filters,
    resolve_effective_state,
    set_page_view_mode,
    update_filters,
)


def _load_logo_data_uri() -> str:
    """Return embedded SVG data URI for crisp rendering without broken relative paths."""
    if not LOGO_PATH.exists():
        return ""
    encoded = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def load_custom_css() -> None:
    """Inject SalesInsight design system CSS once per page render."""
    if STYLES_PATH.exists():
        css = STYLES_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_sidebar(current_page_id: str) -> None:
    """Render fixed left navigation sidebar with branding and active dataset status."""
    dataset = get_active_dataset()
    logo_uri = _load_logo_data_uri()

    with st.sidebar:
        logo_html = (
            f'<img src="{logo_uri}" alt="SalesInsight Logo" width="40" height="40" '
            f'style="border-radius:10px;flex-shrink:0;" />'
            if logo_uri
            else ""
        )
        st.markdown(
            f"""
            <div class="si-brand">
                {logo_html}
                <div class="si-brand-text">
                    <span class="si-brand-name">{html.escape(APP_NAME)}</span>
                    <span class="si-brand-sub">Retail Analytics &amp; Forecasting</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Active dataset box (strictly honest — never displays fake dataset names)
        if dataset is None:
            st.markdown(
                """
                <div class="si-sidebar-dataset">
                    <div class="si-sidebar-dataset-label">Active Dataset</div>
                    <div class="si-sidebar-dataset-name" style="color:#EA580C;">Chưa chọn bộ dữ liệu</div>
                    <div class="si-sidebar-dataset-meta">Tải CSV/Excel tại Data Management để bắt đầu.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if current_page_id != "data_management":
                if st.button(
                    "Đi tới Data Management",
                    key=f"si_sidebar_goto_dm_{current_page_id}",
                    use_container_width=True,
                    type="primary",
                ):
                    st.switch_page("pages/2_Data_Management.py")
        else:
            date_info = (
                f"{dataset.date_start} → {dataset.date_end}"
                if dataset.date_start and dataset.date_end
                else "Chưa xác định khoảng thời gian"
            )
            st.markdown(
                f"""
                <div class="si-sidebar-dataset">
                    <div class="si-sidebar-dataset-label">Active Dataset</div>
                    <div class="si-sidebar-dataset-name">{html.escape(dataset.dataset_name)}</div>
                    <div class="si-sidebar-dataset-meta">{html.escape(date_info)} · {dataset.row_count:,} dòng</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown('<div class="si-sidebar-section-label">Điều hướng</div>', unsafe_allow_html=True)

        # Home link
        home_page = PAGE_MAP["home"]
        st.page_link(
            home_page.page_path,
            label=f"{home_page.icon}  {home_page.nav_label}",
            use_container_width=True,
        )

        st.markdown('<div class="si-sidebar-section-label">Modules (7)</div>', unsafe_allow_html=True)
        for page in PAGES:
            if page.id == "home":
                continue
            st.page_link(
                page.page_path,
                label=f"{page.icon}  {page.module_number}. {page.nav_label}",
                use_container_width=True,
            )

        st.markdown(
            f"""
            <div class="si-sidebar-footer">
                <strong>{html.escape(APP_NAME)}</strong> · v{html.escape(APP_VERSION)}<br/>
                {html.escape(APP_TAGLINE)}
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_page_header(page: PageSpec) -> None:
    """Render standardized page header with title, description, and active dataset chip."""
    dataset = get_active_dataset()
    if dataset is None:
        chip_html = (
            '<span class="si-dataset-chip empty">Chưa có dữ liệu đang hoạt động</span>'
        )
    else:
        chip_html = (
            f'<span class="si-dataset-chip active">'
            f'Dataset: {html.escape(dataset.dataset_name)}</span>'
        )

    eyebrow = (
        "WORKSPACE HUB"
        if page.id == "home"
        else f"MODULE {page.module_number} · {page.nav_label.upper()}"
    )

    st.markdown(
        f"""
        <div class="si-page-header">
            <div class="si-page-header-left">
                <div class="si-page-eyebrow">{html.escape(eyebrow)}</div>
                <h1 class="si-page-title">{html.escape(page.title)}</h1>
                <p class="si-page-desc">{html.escape(page.description)}</p>
            </div>
            <div class="si-page-header-right">
                {chip_html}
                <span class="si-phase-note">Xử lý nghiệp vụ hoàn chỉnh: {html.escape(page.phase_logic)}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def init_page_shell(page_id: str, page_title: Optional[str] = None) -> PageSpec:
    """Standard bootstrap for every SalesInsight page (entry + all 7 modules).

    Sets page config, injects design system CSS, initializes session state,
    renders sidebar and unified header.
    """
    page = PAGE_MAP[page_id]
    st.set_page_config(
        page_title=f"{page_title or page.title} | {APP_NAME}",
        page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else page.icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    init_session_state()
    load_custom_css()
    render_sidebar(current_page_id=page_id)
    render_page_header(page)
    return page


def render_view_state_review_control(page_id: str) -> str:
    """Collapsed review control enabling QA of Empty / Loading / Error states.

    Defaults to 'auto' (real honest Empty State when no dataset is loaded).
    Does not inject any fake data or clutter the default interface.
    """
    options = {
        "auto": "Mặc định (theo trạng thái dữ liệu thực)",
        "empty": "Empty State (Chưa có dữ liệu)",
        "loading": "Loading State (Đang tải / xử lý)",
        "error": "Error State (Cảnh báo lỗi)",
    }
    current = get_page_view_mode(page_id)
    if current not in options:
        current = "auto"

    with st.expander("Kiểm tra trạng thái giao diện (Review: Empty / Loading / Error)", expanded=False):
        selected = st.radio(
            "Chọn trạng thái hiển thị cho màn hình này:",
            options=list(options.keys()),
            index=list(options.keys()).index(current),
            format_func=lambda k: options[k],
            horizontal=True,
            key=f"si_view_mode_radio_{page_id}",
        )
        if selected != current:
            set_page_view_mode(page_id, selected)
            if selected != "error":
                clear_page_error(page_id)
            st.rerun()

    return resolve_effective_state(page_id)


def render_stage_notice(message: str, stage_label: str = "Giai đoạn 2 — Khung giao diện") -> None:
    """Display concise scope notice reminding users which phase implements live logic."""
    st.markdown(
        f"""
        <div class="si-stage-banner">
            <strong>{html.escape(stage_label)}:</strong> {html.escape(message)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title: str, description: Optional[str] = None) -> None:
    """Consistent section heading."""
    desc_html = f'<p class="si-section-desc">{html.escape(description)}</p>' if description else ""
    st.markdown(
        f"""
        <div class="si-section-header">
            <div>
                <h2 class="si-section-title">{html.escape(title)}</h2>
                {desc_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_global_filter_bar(
    page_id: str,
    *,
    show_date: bool = True,
    show_category: bool = True,
    show_region: bool = True,
    show_product: bool = True,
) -> Dict[str, object]:
    """Render synchronized cross-page filters backed by Session State.

    When no dataset is loaded, controls remain disabled with zero fake options.
    """
    dataset = get_active_dataset()
    caps = get_dataset_capability_flags()
    filters = get_filters()
    is_disabled = not caps["is_loaded"]

    with st.container(border=True):
        head_cols = st.columns([5, 1])
        with head_cols[0]:
            st.markdown(
                '<div class="si-filter-label">Bộ lọc đồng bộ toàn hệ thống</div>',
                unsafe_allow_html=True,
            )
        with head_cols[1]:
            if st.button(
                "Đặt lại bộ lọc",
                key=f"si_reset_filters_{page_id}",
                disabled=is_disabled,
                use_container_width=True,
            ):
                reset_filters()
                st.rerun()

        cols = st.columns(4)
        updated: Dict[str, object] = {}

        with cols[0]:
            if show_date:
                from datetime import date as _date

                min_d = _date.fromisoformat(dataset.date_start) if (dataset and dataset.date_start) else None
                max_d = _date.fromisoformat(dataset.date_end) if (dataset and dataset.date_end) else None
                default_range = ()
                if not is_disabled and filters.get("date_start") and filters.get("date_end"):
                    try:
                        ds = _date.fromisoformat(str(filters["date_start"]))
                        de = _date.fromisoformat(str(filters["date_end"]))
                        if min_d and max_d:
                            ds = max(min_d, min(ds, max_d))
                            de = max(ds, min(de, max_d))
                        default_range = (ds, de)
                    except ValueError:
                        default_range = ()
                elif not is_disabled and min_d and max_d:
                    default_range = (min_d, max_d)

                selected_dates = st.date_input(
                    "Khoảng thời gian",
                    value=default_range,
                    min_value=min_d,
                    max_value=max_d,
                    disabled=is_disabled or (min_d is None or max_d is None),
                    help="Tự động giới hạn theo ngày đầu và cuối của dataset đang chọn.",
                    key=f"si_filter_date_{page_id}",
                )
                if not is_disabled and isinstance(selected_dates, (list, tuple)) and len(selected_dates) == 2:
                    updated["date_start"] = selected_dates[0].isoformat()
                    updated["date_end"] = selected_dates[1].isoformat()

        with cols[1]:
            if show_category:
                cat_disabled = is_disabled or not caps["has_category"]
                cat_options = dataset.categories if dataset else []
                default_cats = [c for c in filters["categories"] if c in cat_options]
                selected_cats = st.multiselect(
                    "Danh mục sản phẩm",
                    options=cat_options,
                    default=default_cats,
                    placeholder="Chưa có dữ liệu" if cat_disabled else "Tất cả danh mục",
                    disabled=cat_disabled,
                    key=f"si_filter_category_{page_id}",
                )
                updated["categories"] = selected_cats

        with cols[2]:
            if show_region:
                reg_disabled = is_disabled or not caps["has_region"]
                reg_options = dataset.regions if dataset else []
                default_regs = [r for r in filters["regions"] if r in reg_options]
                selected_regs = st.multiselect(
                    "Khu vực",
                    options=reg_options,
                    default=default_regs,
                    placeholder="Chưa có dữ liệu" if reg_disabled else "Tất cả khu vực",
                    disabled=reg_disabled,
                    key=f"si_filter_region_{page_id}",
                )
                updated["regions"] = selected_regs

        with cols[3]:
            if show_product:
                prod_options = dataset.products if dataset else []
                default_prods = [p for p in filters["products"] if p in prod_options]
                selected_prods = st.multiselect(
                    "Sản phẩm",
                    options=prod_options,
                    default=default_prods,
                    placeholder="Chưa có dữ liệu" if is_disabled else "Tất cả sản phẩm",
                    disabled=is_disabled,
                    key=f"si_filter_product_{page_id}",
                )
                updated["products"] = selected_prods

        if not is_disabled and updated:
            update_filters(updated)

        if is_disabled:
            st.caption("Bộ lọc sẽ tự động kích hoạt sau khi bạn tải và chọn dataset tại Data Management.")

    return get_filters()


def render_kpi_grid(items: Sequence[Dict[str, Optional[str]]], columns: int = 3) -> None:
    """Render responsive KPI cards. Empty items display '—' (never fake figures)."""
    rows = [items[i : i + columns] for i in range(0, len(items), columns)]
    for row in rows:
        cols = st.columns(columns)
        for col, item in zip(cols, row):
            label = item.get("label") or ""
            value = item.get("value")
            subtitle = item.get("subtitle") or "Chưa có dữ liệu thực"
            icon = item.get("icon") or "•"
            delta = item.get("delta")
            delta_tone = item.get("delta_tone") or "neutral"
            is_empty = value is None or value == ""
            card_cls = "si-kpi-card empty" if is_empty else "si-kpi-card"
            val_cls = "si-kpi-value muted" if is_empty else "si-kpi-value"
            display_val = "—" if is_empty else str(value)
            delta_cls = {
                "positive": "si-delta-positive",
                "warning": "si-delta-warning",
                "negative": "si-delta-negative",
            }.get(delta_tone, "")
            delta_html = (
                f'<span class="{delta_cls}">{html.escape(str(delta))}</span> · '
                if delta
                else ""
            )
            with col:
                st.markdown(
                    f"""
                    <div class="{card_cls}">
                        <div class="si-kpi-top">
                            <span class="si-kpi-label">{html.escape(label)}</span>
                            <span class="si-kpi-icon">{html.escape(icon)}</span>
                        </div>
                        <div class="{val_cls}">{html.escape(display_val)}</div>
                        <div class="si-kpi-foot">{delta_html}{html.escape(subtitle)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def render_chart_slot(
    title: str,
    subtitle: str,
    chart_type: str,
    height: int = 260,
    empty_message: str = "Biểu đồ Plotly tương tác sẽ tự động hiển thị sau khi nạp dữ liệu thật.",
) -> None:
    """Render honest chart placeholder container with zero fabricated data series."""
    st.markdown(
        f"""
        <div class="si-chart-slot">
            <div class="si-chart-slot-head">
                <div>
                    <h3 class="si-chart-slot-title">{html.escape(title)}</h3>
                    <p class="si-chart-slot-sub">{html.escape(subtitle)}</p>
                </div>
                <span class="si-chart-type-tag">{html.escape(chart_type)}</span>
            </div>
            <div class="si-chart-slot-body" style="min-height:{int(height)}px;">
                <div class="si-chart-slot-body-title">Chưa có dữ liệu để trực quan hóa</div>
                <div class="si-chart-slot-body-msg">{html.escape(empty_message)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(
    title: str,
    message: str,
    *,
    icon: str = "📂",
    tips: Optional[List[str]] = None,
    primary_action_label: Optional[str] = None,
    primary_action_page: Optional[str] = None,
    button_key: Optional[str] = None,
) -> None:
    """Render standardized Empty State card with optional navigation CTA."""
    tips_html = ""
    if tips:
        tip_items = "".join(f"<div>• {html.escape(tip)}</div>" for tip in tips)
        tips_html = f'<div class="si-empty-tips">{tip_items}</div>'

    st.markdown(
        f"""
        <div class="si-empty-state">
            <div class="si-empty-icon">{html.escape(icon)}</div>
            <h3 class="si-empty-title">{html.escape(title)}</h3>
            <p class="si-empty-msg">{html.escape(message)}</p>
            {tips_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
    if primary_action_label and primary_action_page:
        col_left, col_mid, col_right = st.columns([2, 1.5, 2])
        with col_mid:
            if st.button(
                primary_action_label,
                key=button_key or f"si_cta_{primary_action_page}",
                type="primary",
                use_container_width=True,
            ):
                st.switch_page(primary_action_page)


def render_loading_state(
    title: str = "Đang chuẩn bị và đồng bộ dữ liệu...",
    detail: str = "Hệ thống đang đọc cấu trúc dữ liệu và cập nhật các thành phần giao diện.",
    *,
    show_kpi_skeleton: bool = True,
) -> None:
    """Render clean shimmer Loading State skeleton."""
    kpi_skel = (
        '<div class="si-skeleton-grid">'
        '<div class="si-skeleton-box"></div>'
        '<div class="si-skeleton-box"></div>'
        '<div class="si-skeleton-box"></div>'
        '</div>'
        if show_kpi_skeleton
        else ""
    )
    st.markdown(
        f"""
        <div class="si-loading-card" role="status" aria-live="polite">
            <p class="si-loading-title">{html.escape(title)}</p>
            <p class="si-loading-sub">{html.escape(detail)}</p>
            {kpi_skel}
            <div class="si-skeleton-row" style="width:92%;"></div>
            <div class="si-skeleton-row" style="width:76%;"></div>
            <div class="si-skeleton-row" style="width:84%;"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_error_state(
    page_id: str,
    title: Optional[str] = None,
    message: Optional[str] = None,
    *,
    error_code: Optional[str] = None,
    suggestion: Optional[str] = None,
) -> None:
    """Render actionable Error State card backed by session state error record."""
    stored = get_page_error(page_id) or {}
    err_title = title or stored.get("title") or "Không thể hiển thị nội dung màn hình"
    err_message = (
        message
        or stored.get("message")
        or "Đã xảy ra lỗi khi tải trạng thái dữ liệu hoặc kiểm tra cấu hình đầu vào."
    )
    err_code = error_code or stored.get("error_code") or "UI_STATE_CHECK"
    err_suggestion = (
        suggestion
        or stored.get("suggestion")
        or "Vui lòng kiểm tra lại định dạng dataset tại Data Management hoặc nhấn Thử lại."
    )

    st.markdown(
        f"""
        <div class="si-error-card" role="alert">
            <h3 class="si-error-title">⚠ {html.escape(err_title)}</h3>
            <p class="si-error-msg">{html.escape(err_message)}</p>
            <div class="si-error-meta">
                <strong>Mã tham chiếu:</strong> {html.escape(err_code)} &nbsp;·&nbsp;
                <strong>Hướng xử lý:</strong> {html.escape(err_suggestion)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_a, col_b, _ = st.columns([1.2, 1.4, 3.4])
    with col_a:
        if st.button("Thử lại", key=f"si_retry_{page_id}", use_container_width=True):
            clear_page_error(page_id)
            st.rerun()
    with col_b:
        if page_id != "data_management":
            if st.button(
                "Kiểm tra dữ liệu",
                key=f"si_goto_dm_err_{page_id}",
                type="primary",
                use_container_width=True,
            ):
                clear_page_error(page_id)
                st.switch_page("pages/2_Data_Management.py")


def render_table_blueprint(columns: Sequence[str], empty_message: str) -> None:
    """Render an honest empty table header structure without fabricated rows."""
    headers_html = "".join(f"<th>{html.escape(col)}</th>" for col in columns)
    colspan = max(1, len(columns))
    st.markdown(
        f"""
        <div class="si-table-blueprint">
            <table>
                <thead><tr>{headers_html}</tr></thead>
                <tbody>
                    <tr>
                        <td colspan="{colspan}" style="text-align:center;padding:1.6rem;">
                            {html.escape(empty_message)}
                        </td>
                    </tr>
                </tbody>
            </table>
        </div>
        """,
        unsafe_allow_html=True,
    )

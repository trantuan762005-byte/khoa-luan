"""SalesInsight — Entry point & Workspace Navigation Hub (Phase 2)."""

from __future__ import annotations

import streamlit as st

from config import PAGES
from src.ui.components import (
    init_page_shell,
    render_empty_state,
    render_error_state,
    render_loading_state,
    render_section_header,
    render_stage_notice,
    render_view_state_review_control,
)

init_page_shell("home")
view_state = render_view_state_review_control("home")

render_stage_notice(
    "Toàn bộ 7 module phân tích bán lẻ, dự báo chuỗi thời gian, đánh giá mô hình, nhận định kinh doanh, "
    "xuất báo cáo PDF/Excel/CSV và tích hợp lưu trữ Local SQLite / SQL Server đã sẵn sàng hoạt động."
)

from src.database import DatabaseService

_db_info = DatabaseService().get_status(live_ping=False)
if _db_info["mode"] == "sql_server":
    st.caption(f"Chế độ lưu trữ: **SQL Server** · Trạng thái: {_db_info['status_note']}")
else:
    st.caption("Chế độ lưu trữ: **Local Mode (SQLite + CSV)** · Sẵn sàng chuyển sang SQL Server qua `.env`.")

if view_state == "loading":
    render_loading_state(
        title="Đang khởi tạo không gian làm việc SalesInsight...",
        detail="Đang đồng bộ danh sách module và trạng thái dataset từ Session State.",
    )
elif view_state == "error":
    render_error_state(
        "home",
        title="Không thể khởi tạo phiên làm việc",
        message="Kiểm tra kết nối hoặc trạng thái cấu hình giao diện trước khi tiếp tục.",
        error_code="WORKSPACE_INIT_CHECK",
        suggestion="Nhấn Thử lại để khôi phục trạng thái mặc định của ứng dụng.",
    )
else:
    if view_state == "empty":
        render_empty_state(
            title="Bắt đầu phân tích bán lẻ với SalesInsight",
            message=(
                "Chưa có bộ dữ liệu nào được tải trong phiên làm việc hiện tại. "
                "Vui lòng đi tới module Data Management để tải lên dữ liệu bán hàng thật (CSV/Excel)."
            ),
            icon="🚀",
            tips=[
                "Hỗ trợ ánh xạ cột linh hoạt cho UCI Online Retail, Retail Sales hoặc dữ liệu riêng.",
                "Hệ thống chỉ hiển thị KPI và biểu đồ từ dữ liệu đã qua kiểm định chất lượng.",
                "Các bộ lọc và dataset đang chọn sẽ được giữ xuyên suốt khi chuyển giữa 7 module.",
            ],
            primary_action_label="Mở Data Management",
            primary_action_page="pages/2_Data_Management.py",
            button_key="si_home_goto_dm",
        )

    render_section_header(
        "Bản đồ 7 Module chức năng",
        "Chọn trực tiếp bất kỳ màn hình nào bên dưới hoặc sử dụng thanh điều hướng cố định bên trái.",
    )

    module_pages = [p for p in PAGES if p.id != "home"]
    for row_start in range(0, len(module_pages), 2):
        cols = st.columns(2)
        for col, page in zip(cols, module_pages[row_start : row_start + 2]):
            with col:
                with st.container(border=True):
                    st.markdown(f"**{page.icon} Module {page.module_number} — {page.title}**")
                    st.caption(page.description)
                    meta_col, btn_col = st.columns([1.4, 1])
                    with meta_col:
                        st.caption(f"Giao diện: {page.phase_ready} · Logic: {page.phase_logic}")
                    with btn_col:
                        st.page_link(
                            page.page_path,
                            label="Mở màn hình →",
                            use_container_width=True,
                        )

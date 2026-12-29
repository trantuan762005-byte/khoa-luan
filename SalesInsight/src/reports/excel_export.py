"""Professional multi-sheet OpenPyXL Excel Report Exporter (Phase 8).

Worksheets generated:
    1. Raw Data (when available)
    2. Processed Data
    3. KPI Summary
    4. Monthly Revenue
    5. Product Analysis
    6. Category Analysis
    7. Forecast Results
    8. Model Evaluation
"""

from __future__ import annotations

import io
from typing import Any, List, Optional, Sequence

from src.reports.context import ReportContext

_NAVY_FILL = "0F172A"
_BLUE_FILL = "2563EB"
_SUBTLE_FILL = "F1F5F9"
_BORDER_COLOR = "CBD5E1"


def _write_styled_sheet(
    ws: Any,
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    number_formats: Optional[dict[int, str]] = None,
) -> None:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    thin_side = Side(style="thin", color=_BORDER_COLOR)
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.views.sheetView[0].showGridLines = True

    # Title banner
    ws.cell(row=1, column=1, value=title).font = Font(name="Calibri", size=14, bold=True, color=_NAVY_FILL)
    ws.cell(row=2, column=1, value=subtitle).font = Font(name="Calibri", size=10, italic=True, color="475569")

    header_row = 4
    col_count = max(1, len(headers))
    if col_count > 1:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_count)
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=col_count)

    header_fill = PatternFill("solid", fgColor=_NAVY_FILL)
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=c_idx, value=str(h))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[header_row].height = 24

    stripe_fill = PatternFill("solid", fgColor=_SUBTLE_FILL)
    if not rows:
        empty_cell = ws.cell(row=header_row + 1, column=1, value="Chưa có dữ liệu cho mục này.")
        empty_cell.font = Font(name="Calibri", size=10, italic=True, color="64748B")
        if col_count > 1:
            ws.merge_cells(start_row=header_row + 1, start_column=1, end_row=header_row + 1, end_column=col_count)
    else:
        for r_offset, row_vals in enumerate(rows):
            r_num = header_row + 1 + r_offset
            is_alt = r_offset % 2 == 1
            for c_idx, val in enumerate(row_vals, start=1):
                # Convert pandas NA/Timestamp safely
                if hasattr(val, "isoformat") and not isinstance(val, str):
                    try:
                        val = val.strftime("%Y-%m-%d")
                    except Exception:
                        val = str(val)
                cell = ws.cell(row=r_num, column=c_idx, value=val)
                cell.border = border
                if is_alt:
                    cell.fill = stripe_fill
                cell.font = Font(name="Calibri", size=10, color="0F172A")
                if number_formats and c_idx in number_formats and isinstance(val, (int, float)):
                    cell.number_format = number_formats[c_idx]
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")

    ws.freeze_panes = f"A{header_row + 1}"

    # Auto-fit column widths (bounded to keep sheets readable)
    for c_idx in range(1, col_count + 1):
        col_letter = get_column_letter(c_idx)
        max_len = len(str(headers[c_idx - 1])) if c_idx <= len(headers) else 10
        for row_vals in rows[:200]:
            if c_idx <= len(row_vals) and row_vals[c_idx - 1] is not None:
                max_len = max(max_len, len(str(row_vals[c_idx - 1])))
        ws.column_dimensions[col_letter].width = min(44, max(12, max_len + 4))


def _df_to_table(df: Any, max_rows: int = 50000) -> tuple[List[str], List[List[Any]]]:
    import pandas as pd

    if df is None or len(df) == 0:
        return [], []
    sliced = df.head(max_rows)
    headers = [str(c) for c in sliced.columns]
    rows: List[List[Any]] = []
    for tup in sliced.itertuples(index=False, name=None):
        clean_row = []
        for v in tup:
            if pd.isna(v):
                clean_row.append(None)
            elif hasattr(v, "item"):
                try:
                    clean_row.append(v.item())
                except Exception:
                    clean_row.append(str(v))
            else:
                clean_row.append(v)
        rows.append(clean_row)
    return headers, rows


def build_excel_report_bytes(
    ctx: ReportContext,
    *,
    include_raw_data: bool = True,
    selected_sheets: Optional[Sequence[str]] = None,
) -> bytes:
    """Build formatted 8-sheet `.xlsx` workbook strictly from real ReportContext data."""
    from openpyxl import Workbook

    wanted = set(selected_sheets) if selected_sheets else {
        "Raw Data", "Processed Data", "KPI Summary", "Monthly Revenue",
        "Product Analysis", "Category Analysis", "Forecast Results", "Model Evaluation",
    }

    wb = Workbook()
    # Remove initial default sheet after creating first real sheet
    default_ws = wb.active
    sub = f"SalesInsight · Dataset: {ctx.dataset_name} · Kỳ: {ctx.date_start or '—'} → {ctx.date_end or '—'} · Xuất lúc: {ctx.generated_at}"

    # 1. KPI Summary (put first for executives!)
    if "KPI Summary" in wanted:
        ws = wb.create_sheet("KPI Summary")
        k = ctx.kpis
        rows = [
            ["Net Revenue (Doanh thu thuần — chính)", k.net_revenue, "Gross Revenue - Return Value (loại trừ đơn hủy)"],
            ["Gross Revenue (Doanh thu bán gộp)", k.gross_revenue, "Tổng LineRevenue dương của đơn bán hợp lệ"],
            ["Return Value (Giá trị hoàn trả)", k.return_value, f"{k.return_rows} dòng hoàn trả"],
            ["Return Rate (%)", k.return_rate_pct, "Return Value / Gross Revenue × 100"],
            ["Total Orders (Tổng đơn hợp lệ)", k.total_orders, k.orders_definition],
            ["Total Products Sold (Sản lượng thuần)", k.total_products_sold, f"Bán ra {k.gross_units_sold:,.0f} · Trả {k.returned_units:,.0f}"],
            ["Average Order Value (AOV)", k.average_order_value, "Net Revenue / Total Orders"],
            ["Average Daily Revenue", k.average_daily_revenue, f"{k.calendar_days} ngày lịch"],
            ["Revenue Growth (%)", k.revenue_growth_pct, k.growth_label],
            ["Cancelled Rows (Đã loại trừ)", k.cancelled_rows, f"Giá trị loại trừ: {k.cancelled_value:,.2f}"],
        ]
        _write_styled_sheet(ws, "KPI SUMMARY", sub, ["Chỉ số", "Giá trị", "Ghi chú & Công thức"], rows, {2: "#,##0.00"})

    # 2. Monthly Revenue
    if "Monthly Revenue" in wanted:
        ws = wb.create_sheet("Monthly Revenue")
        h, r = _df_to_table(ctx.monthly_df)
        _write_styled_sheet(
            ws,
            "MONTHLY REVENUE ANALYSIS",
            sub,
            h or ["Period", "GrossRevenue", "ReturnValue", "NetRevenue", "Orders", "Quantity", "AOV", "GrowthPct"],
            r,
            {3: "#,##0.00", 4: "#,##0.00", 5: "#,##0.00", 6: "#,##0", 7: "#,##0.00", 8: "#,##0.00", 9: "#,##0.00", 10: "0.00\"%\""},
        )

    # 3. Product Analysis
    if "Product Analysis" in wanted:
        ws = wb.create_sheet("Product Analysis")
        h, r = _df_to_table(ctx.product_summary_df)
        _write_styled_sheet(ws, "PRODUCT ANALYSIS", sub, h or ["Product", "NetRevenue", "Quantity", "ContributionPct"], r)

    # 4. Category Analysis
    if "Category Analysis" in wanted:
        ws = wb.create_sheet("Category Analysis")
        h, r = _df_to_table(ctx.category_summary_df)
        _write_styled_sheet(ws, "CATEGORY ANALYSIS", sub, h or ["Category", "NetRevenue", "Quantity", "ContributionPct"], r)

    # 5. Forecast Results
    if "Forecast Results" in wanted:
        ws = wb.create_sheet("Forecast Results")
        headers = ["Model", "Step", "Target Period", "Predicted Revenue", "Lower Bound", "Upper Bound", "Confidence"]
        rows = []
        if ctx.forecast_run:
            for item in ctx.forecast_run.future_forecasts:
                rows.append([
                    item.get("model_name"),
                    item.get("step"),
                    item.get("target_period"),
                    item.get("predicted_revenue"),
                    item.get("lower_bound"),
                    item.get("upper_bound"),
                    item.get("confidence_level"),
                ])
        _write_styled_sheet(ws, "FORECAST RESULTS", sub, headers, rows, {4: "#,##0.00", 5: "#,##0.00", 6: "#,##0.00", 7: "0%"})

    # 6. Model Evaluation
    if "Model Evaluation" in wanted:
        ws = wb.create_sheet("Model Evaluation")
        headers = ["Model", "Status", "MAE", "RMSE", "WAPE (%)", "MAPE (%)", "sMAPE (%)", "Bias", "Stability", "Composite", "Ranking", "Note"]
        rows = []
        if ctx.forecast_run:
            for e in ctx.forecast_run.evaluations:
                rows.append([
                    e.get("model_name"),
                    e.get("status"),
                    e.get("mae"),
                    e.get("rmse"),
                    e.get("wape"),
                    e.get("mape") if e.get("mape") is not None else "N/A",
                    e.get("smape"),
                    e.get("bias"),
                    e.get("stability_score"),
                    e.get("composite_score"),
                    e.get("rank_order"),
                    e.get("skip_reason") or "",
                ])
        _write_styled_sheet(ws, "MODEL EVALUATION", sub, headers, rows, {3: "#,##0.00", 4: "#,##0.00", 5: "0.00", 7: "0.00", 8: "#,##0.00"})

    # 7. Processed Data
    if "Processed Data" in wanted:
        ws = wb.create_sheet("Processed Data")
        h, r = _df_to_table(ctx.processed_df, max_rows=20000)
        _write_styled_sheet(ws, "PROCESSED DATA (SAU LÀM SẠCH)", sub + " (giới hạn 20,000 dòng đầu để giữ hiệu năng tệp)", h or ["InvoiceDate", "Product", "Quantity", "UnitPrice", "LineRevenue"], r)

    # 8. Raw Data
    if "Raw Data" in wanted and include_raw_data:
        ws = wb.create_sheet("Raw Data")
        h, r = _df_to_table(ctx.raw_df, max_rows=20000)
        _write_styled_sheet(ws, "RAW DATA (DỮ LIỆU GỐC)", sub + " (giới hạn 20,000 dòng đầu)", h or ["Chưa nạp Raw Data"], r)

    # Drop placeholder empty sheet created by Workbook()
    if len(wb.sheetnames) > 1 and default_ws in wb.worksheets:
        wb.remove(default_ws)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

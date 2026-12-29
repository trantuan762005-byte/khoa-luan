"""Executive 11-Section ReportLab PDF Generator with Vietnamese Unicode Font & Real Charts (Phase 8)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from xml.sax.saxutils import escape as _xml_esc

from config import ASSETS_DIR
from src.reports.context import ReportContext

PDF_SECTION_SPECS: List[Dict[str, str]] = [
    {"id": "cover", "title": "1. Cover Page"},
    {"id": "executive_summary", "title": "2. Executive Summary"},
    {"id": "dataset_overview", "title": "3. Dataset Overview"},
    {"id": "data_quality", "title": "4. Data Quality"},
    {"id": "sales_performance", "title": "5. Sales Performance"},
    {"id": "revenue_analysis", "title": "6. Revenue Analysis"},
    {"id": "product_category", "title": "7. Product and Category Analysis"},
    {"id": "revenue_forecast", "title": "8. Revenue Forecast"},
    {"id": "model_evaluation", "title": "9. Model Evaluation"},
    {"id": "business_insights", "title": "10. Business Insights"},
    {"id": "recommendations", "title": "11. Recommendations"},
]


def find_unicode_font_path() -> Optional[Path]:
    """Locate a Unicode TTF font supporting full Vietnamese diacritics."""
    candidates = [
        ASSETS_DIR / "fonts" / "BeVietnamPro-Regular.ttf",
        ASSETS_DIR / "fonts" / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def _register_font() -> tuple[str, bool]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    font_path = find_unicode_font_path()
    if font_path is None:
        return "Helvetica", False
    font_name = "SalesInsightUnicode"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
    return font_name, True


def _make_bar_drawing(labels: Sequence[str], values: Sequence[float], width: float = 480, height: float = 170) -> Any:
    """Native ReportLab vector bar chart drawn strictly from real numeric values."""
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors

    d = Drawing(width, height)
    chart = VerticalBarChart()
    chart.x = 52
    chart.y = 32
    chart.width = width - 70
    chart.height = height - 52
    chart.data = [[float(v) for v in values]]
    chart.categoryAxis.categoryNames = [str(lbl)[:10] for lbl in labels]
    chart.categoryAxis.labels.angle = 30 if len(labels) > 6 else 0
    chart.categoryAxis.labels.fontSize = 6.5
    chart.valueAxis.labels.fontSize = 6.5
    chart.valueAxis.valueMin = min(0.0, min(values) * 1.1)
    chart.bars[0].fillColor = colors.HexColor("#2563EB")
    chart.bars[0].strokeColor = colors.HexColor("#1D4ED8")
    d.add(chart)
    return d


def _styled_table(data: List[List[Any]], font_name: str, col_widths: Optional[List[float]] = None) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def build_pdf_report_bytes(
    ctx: ReportContext,
    selected_sections: Optional[Sequence[str]] = None,
) -> bytes:
    """Render complete 11-section executive PDF strictly from real data."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    wanted = set(selected_sections) if selected_sections else {s["id"] for s in PDF_SECTION_SPECS}
    font_name, _has_unicode = _register_font()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title=f"SalesInsight Report — {ctx.dataset_name}",
    )

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle("SITitle", parent=styles["Title"], fontName=font_name, fontSize=24, leading=30, textColor=colors.HexColor("#0F172A"))
    s_sub = ParagraphStyle("SISub", parent=styles["Normal"], fontName=font_name, fontSize=12, leading=18, textColor=colors.HexColor("#2563EB"))
    s_h1 = ParagraphStyle("SIH1", parent=styles["Heading1"], fontName=font_name, fontSize=14, leading=19, textColor=colors.HexColor("#0F172A"), spaceBefore=12, spaceAfter=6)
    s_body = ParagraphStyle("SIBody", parent=styles["Normal"], fontName=font_name, fontSize=9.5, leading=14, textColor=colors.HexColor("#334155"), spaceAfter=5)
    s_small = ParagraphStyle("SISmall", parent=styles["Normal"], fontName=font_name, fontSize=8.5, leading=12, textColor=colors.HexColor("#64748B"), spaceAfter=4)

    story: List[Any] = []
    k = ctx.kpis

    # 1. Cover Page
    if "cover" in wanted:
        story.append(Spacer(1, 4.5 * cm))
        story.append(Paragraph("SALESINSIGHT", s_sub))
        story.append(Spacer(1, 0.3 * cm))
        story.append(Paragraph("Báo cáo Phân tích Doanh thu & Dự báo Chuỗi thời gian", s_title))
        story.append(Spacer(1, 0.9 * cm))
        meta_rows = [
            ["Thông tin", "Chi tiết"],
            ["Bộ dữ liệu (Dataset)", ctx.dataset_name],
            ["Khoảng thời gian", f"{ctx.date_start or '—'} → {ctx.date_end or '—'}"],
            ["Chế độ doanh thu", ctx.dataset_record.revenue_mode if ctx.dataset_record else "NET"],
            ["Người lập báo cáo", ctx.author_name or "SalesInsight Automated Reporting"],
            ["Thời điểm xuất báo cáo", ctx.generated_at],
        ]
        story.append(_styled_table(meta_rows, font_name, col_widths=[5.5 * cm, 11.5 * cm]))
        if ctx.management_note:
            story.append(Spacer(1, 0.6 * cm))
            story.append(Paragraph(f"Ghi chú quản lý: {_xml_esc(ctx.management_note)}", s_body))
        story.append(PageBreak())

    # 2. Executive Summary
    if "executive_summary" in wanted:
        story.append(Paragraph("2. Executive Summary", s_h1))
        growth_txt = f"{k.revenue_growth_pct:+.2f}%" if k.revenue_growth_pct is not None else "N/A"
        story.append(
            Paragraph(
                f"Trong giai đoạn {ctx.date_start or '—'} đến {ctx.date_end or '—'}, "
                f"Net Revenue đạt {k.net_revenue:,.2f} (Gross: {k.gross_revenue:,.2f}, Return: {k.return_value:,.2f}), "
                f"trên tổng số {k.total_orders:,} đơn hàng hợp lệ và {k.total_products_sold:,.0f} sản phẩm bán thuần. "
                f"Tăng trưởng gần nhất: {growth_txt} ({k.growth_label}).",
                s_body,
            )
        )
        if ctx.forecast_run and ctx.forecast_run.best_model_name:
            best_f = [r for r in ctx.forecast_run.future_forecasts if r["model_id"] == ctx.forecast_run.best_model_id]
            if best_f:
                fc_total = sum(float(r["predicted_revenue"]) for r in best_f)
                story.append(
                    Paragraph(
                        f"Mô hình dự báo được khuyến nghị là {_xml_esc(str(ctx.forecast_run.best_model_name))} "
                        f"với tổng doanh thu dự báo {ctx.forecast_run.horizon} tháng tới đạt {fc_total:,.2f}.",
                        s_body,
                    )
                )

    # 3. Dataset Overview
    if "dataset_overview" in wanted:
        story.append(Paragraph("3. Dataset Overview", s_h1))
        ds = ctx.dataset_record
        if ds:
            rows = [
                ["Thuộc tính", "Giá trị"],
                ["Tên file nguồn", ds.source_file_name],
                ["Định dạng / Chế độ lưu", f"{ds.file_type} / {ds.storage_mode}"],
                ["Số dòng thô / Sau làm sạch", f"{ds.raw_row_count:,} / {ds.clean_row_count:,}"],
                ["Số tháng dữ liệu", str(ds.month_count)],
                ["Trường mở rộng có sẵn", ", ".join([
                    n for n, flag in [
                        ("Category", ds.has_category),
                        ("Country/Region", ds.has_region),
                        ("CustomerID", ds.has_customer),
                        ("InvoiceNo", ds.has_invoice_no),
                    ] if flag
                ]) or "Không có"],
            ]
            story.append(_styled_table(rows, font_name, col_widths=[6 * cm, 11 * cm]))

    # 4. Data Quality
    if "data_quality" in wanted:
        story.append(Paragraph("4. Data Quality & ETL Summary", s_h1))
        if ctx.etl_history:
            last = ctx.etl_history[0]
            dq_rows = [
                ["Processing ID", "Status", "Quality Score", "Input", "Output", "Dropped", "Warnings"],
                [
                    last.processing_id,
                    last.status,
                    f"{last.quality_score:.1f}/100" if last.quality_score is not None else "—",
                    f"{last.input_rows:,}",
                    f"{last.output_rows:,}",
                    f"{last.dropped_rows:,}",
                    f"{last.warning_rows:,}",
                ],
            ]
            story.append(_styled_table(dq_rows, font_name))
        else:
            story.append(Paragraph("Chưa ghi nhận lịch sử ETL chi tiết cho bộ dữ liệu này.", s_small))

    # 5. Sales Performance
    if "sales_performance" in wanted:
        story.append(Paragraph("5. Sales Performance (KPI)", s_h1))
        kpi_rows = [
            ["Chỉ số KPI", "Giá trị", "Định nghĩa"],
            ["Net Revenue", f"{k.net_revenue:,.2f}", "Gross Revenue - Return Value"],
            ["Gross Revenue", f"{k.gross_revenue:,.2f}", "Đơn bán dương không hủy"],
            ["Return Value", f"{k.return_value:,.2f}", f"{k.return_rows:,} dòng hoàn trả"],
            ["Total Orders", f"{k.total_orders:,}", k.orders_definition],
            ["Total Products Sold", f"{k.total_products_sold:,.0f}", "Sản lượng thuần"],
            ["Average Order Value", f"{k.average_order_value:,.2f}" if k.average_order_value is not None else "—", "Net Revenue / Total Orders"],
            ["Average Daily Revenue", f"{k.average_daily_revenue:,.2f}" if k.average_daily_revenue is not None else "—", f"{k.calendar_days} ngày lịch"],
            ["Đơn hủy đã loại trừ", f"{k.cancelled_rows:,} dòng", f"Giá trị: {k.cancelled_value:,.2f}"],
        ]
        story.append(_styled_table(kpi_rows, font_name, col_widths=[5 * cm, 4.5 * cm, 7.5 * cm]))

    # 6. Revenue Analysis (with real vector chart!)
    if "revenue_analysis" in wanted:
        story.append(Paragraph("6. Revenue Analysis (Monthly Trend)", s_h1))
        if ctx.monthly_df is not None and len(ctx.monthly_df) > 0:
            m_tail = ctx.monthly_df.tail(18)
            story.append(
                _make_bar_drawing(
                    m_tail["Period"].astype(str).tolist(),
                    m_tail["NetRevenue"].astype(float).tolist(),
                )
            )
            story.append(Spacer(1, 0.2 * cm))
            m_rows = [["Tháng", "Gross Revenue", "Return Value", "Net Revenue", "Orders", "Growth (%)"]]
            for _, row in ctx.monthly_df.tail(12).iterrows():
                gp = row["GrowthPct"]
                m_rows.append([
                    str(row["Period"]),
                    f"{float(row['GrossRevenue']):,.2f}",
                    f"{float(row['ReturnValue']):,.2f}",
                    f"{float(row['NetRevenue']):,.2f}",
                    f"{int(row['Orders']):,}",
                    f"{float(gp):+.2f}%" if gp is not None and str(gp) != "nan" else "—",
                ])
            story.append(_styled_table(m_rows, font_name))
        else:
            story.append(Paragraph("Chưa có dữ liệu doanh thu theo tháng.", s_small))

    # 7. Product & Category Analysis
    if "product_category" in wanted:
        story.append(Paragraph("7. Product and Category Analysis", s_h1))
        if ctx.product_summary_df is not None and len(ctx.product_summary_df) > 0:
            p_rows = [["Rank", "Sản phẩm", "Net Revenue", "Quantity", "Tỷ trọng (%)"]]
            for _, row in ctx.product_summary_df.head(10).iterrows():
                p_rows.append([
                    str(int(row["Rank"])),
                    str(row["Product"])[:34],
                    f"{float(row['NetRevenue']):,.2f}",
                    f"{float(row['Quantity']):,.0f}",
                    f"{float(row['ContributionPct']):.2f}%",
                ])
            story.append(_styled_table(p_rows, font_name))
        else:
            story.append(Paragraph("Không có dữ liệu sản phẩm.", s_small))

        story.append(Spacer(1, 0.3 * cm))
        if ctx.category_summary_df is not None and len(ctx.category_summary_df) > 0:
            c_rows = [["Rank", "Danh mục", "Net Revenue", "Quantity", "Tỷ trọng (%)"]]
            for _, row in ctx.category_summary_df.head(10).iterrows():
                c_rows.append([
                    str(int(row["Rank"])),
                    str(row["Category"])[:30],
                    f"{float(row['NetRevenue']):,.2f}",
                    f"{float(row['Quantity']):,.0f}",
                    f"{float(row['ContributionPct']):.2f}%",
                ])
            story.append(_styled_table(c_rows, font_name))
        else:
            story.append(Paragraph("Dataset không có trường Category.", s_small))

    # 8. Revenue Forecast
    if "revenue_forecast" in wanted:
        story.append(Paragraph("8. Revenue Forecast", s_h1))
        if ctx.forecast_run and ctx.forecast_run.best_model_id:
            best_f = [r for r in ctx.forecast_run.future_forecasts if r["model_id"] == ctx.forecast_run.best_model_id]
            story.append(
                Paragraph(
                    f"Mô hình: {_xml_esc(str(ctx.forecast_run.best_model_name))} · Horizon: {ctx.forecast_run.horizon} tháng · "
                    f"Validation: {_xml_esc(str(ctx.forecast_run.validation_method))} · CI: {int(ctx.forecast_run.confidence_level * 100)}%.",
                    s_body,
                )
            )
            if best_f:
                story.append(
                    _make_bar_drawing(
                        [r["target_period"] for r in best_f],
                        [float(r["predicted_revenue"]) for r in best_f],
                        height=135,
                    )
                )
                f_rows = [["Tháng dự báo", "Dự báo (Predicted)", "Cận dưới (Lower)", "Cận trên (Upper)"]]
                for r in best_f:
                    f_rows.append([
                        str(r["target_period"]),
                        f"{float(r['predicted_revenue']):,.2f}",
                        f"{float(r['lower_bound']):,.2f}" if r.get("lower_bound") is not None else "—",
                        f"{float(r['upper_bound']):,.2f}" if r.get("upper_bound") is not None else "—",
                    ])
                story.append(_styled_table(f_rows, font_name))
        else:
            story.append(Paragraph("Chưa có kết quả dự báo. Hãy chạy mô hình tại module Revenue Forecasting.", s_small))

    # 9. Model Evaluation
    if "model_evaluation" in wanted:
        story.append(Paragraph("9. Model Evaluation", s_h1))
        if ctx.forecast_run and ctx.forecast_run.evaluations:
            e_rows = [["Model", "MAE", "RMSE", "WAPE (%)", "MAPE (%)", "sMAPE (%)", "Rank"]]
            for e in ctx.forecast_run.evaluations:
                e_rows.append([
                    str(e["model_name"])[:24],
                    f"{e['mae']:,.2f}" if e.get("mae") is not None else "—",
                    f"{e['rmse']:,.2f}" if e.get("rmse") is not None else "—",
                    f"{e['wape']:.2f}%" if e.get("wape") is not None else "N/A",
                    f"{e['mape']:.2f}%" if e.get("mape") is not None else "N/A",
                    f"{e['smape']:.2f}%" if e.get("smape") is not None else "—",
                    str(e.get("rank_order") or "—"),
                ])
            story.append(_styled_table(e_rows, font_name))
        else:
            story.append(Paragraph("Chưa có bảng đánh giá mô hình.", s_small))

    # 10. Business Insights
    if "business_insights" in wanted:
        story.append(Paragraph("10. Business Insights", s_h1))
        if ctx.insights:
            for ins in ctx.insights:
                story.append(Paragraph(f"[{_xml_esc(ins.severity)} · {_xml_esc(ins.category)}] {_xml_esc(ins.title)}", s_body))
                story.append(Paragraph(f"Bằng chứng: {_xml_esc(ins.evidence_text)}", s_small))
        else:
            story.append(Paragraph("Chưa có nhận định kinh doanh nào.", s_small))

    # 11. Recommendations
    if "recommendations" in wanted:
        story.append(Paragraph("11. Recommendations", s_h1))
        recs: List[str] = []
        for ins in ctx.insights:
            for act in ins.recommended_actions:
                if act not in recs:
                    recs.append(act)
        if recs:
            for i_rec, rec in enumerate(recs, start=1):
                story.append(Paragraph(f"{i_rec}. {_xml_esc(rec)}", s_body))
        else:
            story.append(Paragraph("Chưa có khuyến nghị hành động.", s_small))

    doc.build(story)
    return buf.getvalue()

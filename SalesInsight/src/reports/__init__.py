"""Report generation & export package (Phase 8: PDF, Excel, CSV)."""

from src.reports.context import ReportContext, build_report_context
from src.reports.csv_export import (
    build_csv_bytes,
    build_forecast_csv_bytes,
    build_model_metrics_csv_bytes,
    build_monthly_revenue_csv_bytes,
    build_product_performance_csv_bytes,
)
from src.reports.excel_export import build_excel_report_bytes
from src.reports.history import ReportHistoryStore
from src.reports.pdf_export import PDF_SECTION_SPECS, build_pdf_report_bytes, find_unicode_font_path

__all__ = [
    "PDF_SECTION_SPECS",
    "ReportContext",
    "ReportHistoryStore",
    "build_csv_bytes",
    "build_excel_report_bytes",
    "build_forecast_csv_bytes",
    "build_model_metrics_csv_bytes",
    "build_monthly_revenue_csv_bytes",
    "build_pdf_report_bytes",
    "build_product_performance_csv_bytes",
    "build_report_context",
    "find_unicode_font_path",
]

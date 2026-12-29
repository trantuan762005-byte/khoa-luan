"""Unit & integration tests for Phase 8 — CSV, Excel, PDF Reports & Export History."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from src.data.models import DatasetRecord
from src.reports.csv_export import (
    build_forecast_csv_bytes,
    build_model_metrics_csv_bytes,
    build_monthly_revenue_csv_bytes,
    build_product_performance_csv_bytes,
)
from src.reports.history import ReportHistoryStore


def test_csv_exports_have_utf8_sig_bom_and_vietnamese_integrity() -> None:
    fc_bytes = build_forecast_csv_bytes([
        {
            "model_name": "Holt-Winters Mùa Vụ",
            "step": 1,
            "target_period": "2026-01",
            "predicted_revenue": 123456.78,
            "lower_bound": 110000.0,
            "upper_bound": 135000.0,
            "confidence_level": 0.95,
        }
    ])
    assert fc_bytes.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(fc_bytes.decode("utf-8-sig"))))
    assert rows[0]["model_name"] == "Holt-Winters Mùa Vụ"
    assert rows[0]["target_period"] == "2026-01"

    m_bytes = build_monthly_revenue_csv_bytes([
        {
            "Period": "2025-12",
            "GrossRevenue": 5000.0,
            "ReturnValue": 200.0,
            "NetRevenue": 4800.0,
            "Orders": 40,
            "Quantity": 120,
            "AOV": 120.0,
            "GrowthPct": 12.5,
        }
    ])
    assert m_bytes.startswith(b"\xef\xbb\xbf")
    m_rows = list(csv.DictReader(io.StringIO(m_bytes.decode("utf-8-sig"))))
    assert m_rows[0]["NetRevenue"] == "4800.0"

    p_bytes = build_product_performance_csv_bytes([
        {
            "Rank": 1,
            "Product": "Cà phê sữa đá đặc biệt",
            "Category": "Đồ uống",
            "GrossRevenue": 2000.0,
            "ReturnValue": 0.0,
            "NetRevenue": 2000.0,
            "Quantity": 50,
            "Orders": 25,
            "ContributionPct": 41.7,
            "CumulativeSharePct": 41.7,
            "RevenueDelta": 300.0,
            "GrowthPct": 17.6,
        }
    ])
    assert p_bytes.startswith(b"\xef\xbb\xbf")
    p_rows = list(csv.DictReader(io.StringIO(p_bytes.decode("utf-8-sig"))))
    assert p_rows[0]["Product"] == "Cà phê sữa đá đặc biệt"

    e_bytes = build_model_metrics_csv_bytes([
        {
            "model_name": "SES",
            "status": "SUCCESS",
            "mae": 10.0,
            "rmse": 12.0,
            "wape": 5.0,
            "mape": None,
            "smape": 5.1,
            "bias": -1.2,
            "stability_score": 0.8,
            "selection_scores": {"accuracy": 92.0, "data_suitability": 80.0, "forecast_consistency": 100.0},
            "composite_score": 0.11,
            "rank_order": 1,
            "folds": 3,
            "validation_period_start": "2025-09",
            "validation_period_end": "2025-12",
            "skip_reason": "",
        }
    ])
    assert e_bytes.startswith(b"\xef\xbb\xbf")
    e_rows = list(csv.DictReader(io.StringIO(e_bytes.decode("utf-8-sig"))))
    assert e_rows[0]["MAPE_pct"] == "N/A"
    assert e_rows[0]["Ranking"] == "1"


def test_report_history_store_round_trip(tmp_path: Path) -> None:
    store = ReportHistoryStore(db_path=tmp_path / "hist.db")
    exp_id = store.record_export(
        dataset_id="ds_001",
        dataset_name="Cửa hàng Hà Nội",
        export_format="PDF",
        date_range="2025-01-01 → 2025-12-31",
        summary="11 phần · Net=1,250,000.00",
    )
    assert exp_id.startswith("exp_")
    items = store.list_exports("ds_001")
    assert len(items) == 1
    assert items[0]["dataset_name"] == "Cửa hàng Hà Nội"
    assert items[0]["export_format"] == "PDF"
    assert store.list_exports("other_ds") == []


def test_excel_and_pdf_exports_with_optional_deps() -> None:
    pd = pytest.importorskip("pandas")
    openpyxl = pytest.importorskip("openpyxl")
    pytest.importorskip("reportlab")

    from src.reports.context import build_report_context
    from src.reports.excel_export import build_excel_report_bytes
    from src.reports.pdf_export import PDF_SECTION_SPECS, build_pdf_report_bytes

    df = pd.DataFrame([
        {
            "InvoiceNo": "INV-1",
            "InvoiceDate": "2025-01-10",
            "Product": "Trà ô long & Mật ong",
            "Category": "Đồ uống",
            "Quantity": 10,
            "UnitPrice": 50.0,
            "LineRevenue": 500.0,
            "IsCancelled": False,
            "IsReturn": False,
        },
        {
            "InvoiceNo": "INV-2",
            "InvoiceDate": "2025-02-15",
            "Product": "Trà ô long & Mật ong",
            "Category": "Đồ uống",
            "Quantity": 14,
            "UnitPrice": 50.0,
            "LineRevenue": 700.0,
            "IsCancelled": False,
            "IsReturn": False,
        },
    ])
    rec = DatasetRecord(
        dataset_id="ds_rep",
        dataset_name="Bán lẻ R&D Việt Nam",
        source_file_name="sales.csv",
        file_type="CSV",
        file_size_bytes=1024,
        raw_path="raw.csv",
        content_hash="abc123",
        raw_row_count=2,
        clean_row_count=2,
        column_count=9,
        month_count=2,
        has_category=True,
        has_invoice_no=True,
        created_at="2025-02-20T00:00:00+00:00",
        updated_at="2025-02-20T00:00:00+00:00",
    )
    ctx = build_report_context(
        dataset_record=rec,
        processed_df=df,
        raw_df=df,
        author_name="Kiểm thử viên",
        management_note="Ghi chú có ký tự & đặc biệt <ok>",
    )

    xlsx_bytes = build_excel_report_bytes(ctx, include_raw_data=True)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert len(wb.sheetnames) == 8
    assert "KPI Summary" in wb.sheetnames
    assert "Raw Data" in wb.sheetnames

    pdf_bytes = build_pdf_report_bytes(ctx, selected_sections=[s["id"] for s in PDF_SECTION_SPECS])
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000

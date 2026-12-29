"""Phase 3 pytest suite covering Upload, Mapping, Validation, Cleaning, ETL, and Storage."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import pytest

from src.data.cleaner import clean_canonical_dataframe
from src.data.loader import (
    DataLoadError,
    detect_csv_delimiter,
    detect_csv_encoding,
    load_dataset_bytes,
)
from src.data.mapping import suggest_column_mapping, validate_column_mapping
from src.data.models import CleaningConfig, DatasetRecord
from src.data.pipeline import run_etl_pipeline
from src.data.validator import validate_canonical_dataframe
from src.database.storage import LocalDatasetRepository


def test_detect_encoding_and_delimiter() -> None:
    utf8_bytes = "InvoiceNo;InvoiceDate;Product;Quantity;UnitPrice\n1;2025-01-01;Áo thun;2;15.5\n".encode("utf-8")
    assert detect_csv_encoding(utf8_bytes) == "utf-8"
    assert detect_csv_delimiter(utf8_bytes.decode("utf-8")) == ";"

    bom_bytes = b"\xef\xbb\xbfa,b,c\n1,2,3\n"
    assert detect_csv_encoding(bom_bytes) == "utf-8-sig"
    assert detect_csv_delimiter(bom_bytes.decode("utf-8-sig")) == ","


def test_upload_valid_csv_and_invalid_format() -> None:
    csv_bytes = (
        "InvoiceNo,InvoiceDate,Product,Quantity,UnitPrice\n"
        "INV-1,2025-01-01,Mouse,2,25.0\n"
        "INV-2,2025-01-02,Keyboard,1,80.0\n"
    ).encode("utf-8")
    df, info = load_dataset_bytes("sales.csv", csv_bytes)
    assert info.row_count == 2
    assert info.column_count == 5
    assert info.file_type == "CSV"
    assert list(df.columns) == ["InvoiceNo", "InvoiceDate", "Product", "Quantity", "UnitPrice"]

    with pytest.raises(DataLoadError):
        load_dataset_bytes("notes.txt", b"hello world")


def test_empty_dataset_rejected() -> None:
    with pytest.raises(DataLoadError):
        load_dataset_bytes("empty.csv", b"")

    with pytest.raises(DataLoadError):
        load_dataset_bytes("header_only.csv", b"InvoiceDate,Product,Quantity,UnitPrice\n")


def test_column_mapping_and_missing_required() -> None:
    cols = ["OrderID", "Order_Date", "Item Name", "Qty", "Price", "Region"]
    suggested = suggest_column_mapping(cols)
    assert suggested["InvoiceNo"] == "OrderID"
    assert suggested["InvoiceDate"] == "Order_Date"
    assert suggested["Product"] == "Item Name"
    assert suggested["Quantity"] == "Qty"
    assert suggested["UnitPrice"] == "Price"
    assert suggested["Country"] == "Region"
    assert validate_column_mapping(suggested, cols)["is_valid"] is True

    incomplete = dict(suggested)
    incomplete["UnitPrice"] = None
    res = validate_column_mapping(incomplete, cols)
    assert res["is_valid"] is False
    assert "UnitPrice" in res["missing_required"]


def test_validation_detects_null_duplicate_negatives_cancel_invalid_date() -> None:
    raw = pd.DataFrame(
        [
            {"InvoiceNo": "INV-1", "InvoiceDate": "2025-01-05", "Product": "Lamp", "Quantity": "2", "UnitPrice": "30"},
            {"InvoiceNo": "INV-1", "InvoiceDate": "2025-01-05", "Product": "Lamp", "Quantity": "2", "UnitPrice": "30"},
            {"InvoiceNo": "C1001", "InvoiceDate": "2025-01-06", "Product": "Lamp", "Quantity": "-1", "UnitPrice": "30"},
            {"InvoiceNo": "INV-2", "InvoiceDate": "2025-13-40", "Product": "Pen", "Quantity": "3", "UnitPrice": "5"},
            {"InvoiceNo": "INV-3", "InvoiceDate": "2025-01-08", "Product": None, "Quantity": "1", "UnitPrice": "-4"},
        ]
    )
    report = validate_canonical_dataframe(raw)
    codes = {i.code for i in report.issues}
    assert "DUPLICATE_RECORDS" in codes
    assert "CANCELLED_INVOICES" in codes
    assert "NEGATIVE_QUANTITY" in codes
    assert "INVALID_DATE" in codes
    assert "MISSING_PRODUCT" in codes
    assert "NEGATIVE_UNITPRICE" in codes
    assert report.has_critical_errors is True


def test_cleaner_does_not_mutate_raw_or_autodelete_outliers() -> None:
    rows = [
        {"InvoiceNo": f"INV-{i}", "InvoiceDate": "2025-02-01", "Product": "Mouse", "Quantity": "2", "UnitPrice": "20"}
        for i in range(15)
    ]
    rows.append({"InvoiceNo": "INV-99", "InvoiceDate": "2025-02-02", "Product": "Mouse", "Quantity": "500", "UnitPrice": "20"})
    raw_df = pd.DataFrame(rows)
    raw_snapshot = raw_df.copy(deep=True)

    cfg = CleaningConfig(outlier_strategy="flag_only")
    cleaned, _, summary = clean_canonical_dataframe(raw_df, cfg)
    pd.testing.assert_frame_equal(raw_df, raw_snapshot)
    assert len(cleaned) == len(raw_df)
    assert bool(cleaned["IsOutlier"].any()) is True
    assert summary["outlier_hits"] >= 1


def test_etl_pipeline_success_and_failure_persisted(tmp_path: Path) -> None:
    repo = LocalDatasetRepository(
        db_path=tmp_path / "local.db",
        raw_dir=tmp_path / "raw",
        processed_dir=tmp_path / "processed",
    )
    raw_csv = (
        "InvoiceNo,InvoiceDate,Product,Category,Quantity,UnitPrice,Country,CustomerID\n"
        "INV-1,2025-01-05,Mouse,Electronics,2,25,Vietnam,C1\n"
        "INV-2,2025-02-10,Lamp,Home,1,40,Vietnam,C2\n"
    ).encode("utf-8")
    df, info = load_dataset_bytes("test.csv", raw_csv)
    mapping = suggest_column_mapping(info.columns)
    cfg = CleaningConfig(revenue_mode="NET")

    rec = DatasetRecord(
        dataset_id="ds_test_1",
        dataset_name="Test Retail",
        source_file_name="test.csv",
        file_type="CSV",
        file_size_bytes=len(raw_csv),
        encoding=info.encoding,
        delimiter=info.delimiter,
        selected_sheet=None,
        storage_mode="local",
        raw_path="",
        processed_path=None,
        content_hash=info.content_hash,
        raw_row_count=info.row_count,
        clean_row_count=0,
        column_count=info.column_count,
        quality_score=None,
        revenue_mode="NET",
        date_start=None,
        date_end=None,
        month_count=0,
        has_category=True,
        has_region=True,
        has_customer=True,
        has_invoice_no=True,
        has_stock_code=False,
        column_mapping_json="{}",
        cleaning_config_json="{}",
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )
    repo.save_raw_dataset(rec, raw_csv)

    # Success run
    ok_res = run_etl_pipeline(
        dataset_id="ds_test_1",
        raw_df=df,
        column_mapping=mapping,
        cleaning_config=cfg,
        repository=repo,
    )
    assert ok_res.success is True
    assert ok_res.run_record.output_rows == 2
    assert repo.read_raw_bytes("ds_test_1") == raw_csv
    proc_df = repo.read_processed_df("ds_test_1")
    assert "LineRevenue" in proc_df.columns

    # Failure run (missing required mapping)
    bad_mapping = dict(mapping)
    bad_mapping["UnitPrice"] = None
    fail_res = run_etl_pipeline(
        dataset_id="ds_test_1",
        raw_df=df,
        column_mapping=bad_mapping,
        cleaning_config=cfg,
        repository=repo,
    )
    assert fail_res.success is False
    assert fail_res.run_record.status == "FAILED"

    history = repo.list_etl_history("ds_test_1")
    assert len(history) == 2
    assert {h.status for h in history} == {"SUCCESS", "FAILED"}

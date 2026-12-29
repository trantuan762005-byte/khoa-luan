"""Input validation guards executed before writing records into SQLite or SQL Server (Phase 9)."""

from __future__ import annotations

import math
import re
from typing import Any, Dict

from src.data.models import DatasetRecord, ETLRunRecord

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$")
_VALID_ETL_STATUS = {"SUCCESS", "FAILED", "RUNNING"}
_VALID_REVENUE_MODES = {"NET", "GROSS", "EXCLUDE_AND_LOG"}
_VALID_ACTION_TYPES = {
    "ETL",
    "FORECAST",
    "EVALUATION",
    "INSIGHT",
    "EXPORT_PDF",
    "EXPORT_XLSX",
    "EXPORT_CSV",
    "DB_MIGRATION",
    "DATASET_DELETE",
}


class DataValidationError(ValueError):
    """Raised when a record fails schema, boundary, or safety validation before DB persistence."""


def validate_identifier(value: str, field_name: str = "id") -> str:
    text = str(value or "").strip()
    if not text or not _SAFE_ID_RE.match(text):
        raise DataValidationError(
            f"Trường '{field_name}' không hợp lệ (chỉ chấp nhận chữ, số, _, -, :, . dài 1–128 ký tự)."
        )
    return text


def validate_dataset_record(record: DatasetRecord) -> None:
    validate_identifier(record.dataset_id, "dataset_id")
    if not str(record.dataset_name or "").strip():
        raise DataValidationError("dataset_name không được để trống.")
    if len(record.dataset_name) > 255:
        raise DataValidationError("dataset_name vượt quá 255 ký tự.")
    if not str(record.source_file_name or "").strip():
        raise DataValidationError("source_file_name không được để trống.")
    if int(record.file_size_bytes) < 0:
        raise DataValidationError("file_size_bytes không được âm.")
    if record.revenue_mode not in _VALID_REVENUE_MODES:
        raise DataValidationError(f"revenue_mode không hợp lệ: {record.revenue_mode}")
    if record.raw_row_count < 0 or record.clean_row_count < 0 or record.column_count < 0:
        raise DataValidationError("Số dòng/cột của dataset không được âm.")
    if record.quality_score is not None:
        q = float(record.quality_score)
        if not math.isfinite(q) or q < 0 or q > 100:
            raise DataValidationError("quality_score phải nằm trong khoảng [0, 100].")


def validate_etl_run_record(run: ETLRunRecord) -> None:
    validate_identifier(run.processing_id, "processing_id")
    validate_identifier(run.dataset_id, "dataset_id")
    if run.status not in _VALID_ETL_STATUS:
        raise DataValidationError(f"ETL status không hợp lệ: {run.status}")
    if run.duration_ms < 0 or run.input_rows < 0 or run.output_rows < 0 or run.dropped_rows < 0:
        raise DataValidationError("Các bộ đếm ETL không được âm.")
    if run.quality_score is not None:
        q = float(run.quality_score)
        if not math.isfinite(q) or q < 0 or q > 100:
            raise DataValidationError("quality_score ETL phải nằm trong khoảng [0, 100].")


def validate_transaction_row(row: Dict[str, Any]) -> None:
    if not str(row.get("Product") or "").strip():
        raise DataValidationError("Giao dịch thiếu tên sản phẩm (Product).")
    qty = float(row.get("Quantity", 0.0))
    price = float(row.get("UnitPrice", 0.0))
    rev = float(row.get("LineRevenue", qty * price))
    if not (math.isfinite(qty) and math.isfinite(price) and math.isfinite(rev)):
        raise DataValidationError("Quantity/UnitPrice/LineRevenue phải là số hữu hạn.")
    if not row.get("InvoiceDate"):
        raise DataValidationError("Giao dịch thiếu ngày (InvoiceDate).")


def validate_analysis_history_entry(
    *,
    dataset_id: str,
    action_type: str,
    summary: str,
) -> None:
    validate_identifier(dataset_id, "dataset_id")
    if action_type not in _VALID_ACTION_TYPES:
        raise DataValidationError(f"action_type không hợp lệ: {action_type}")
    if not str(summary or "").strip():
        raise DataValidationError("summary của AnalysisHistory không được để trống.")
    if len(summary) > 1000:
        raise DataValidationError("summary vượt quá 1000 ký tự.")

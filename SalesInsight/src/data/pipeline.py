"""End-to-end ETL Pipeline Orchestrator for SalesInsight (Phase 3).

Pipeline stages:
    Raw Data -> Validation -> Cleaning -> Transformation -> Processed Data

Every execution records an immutable ETLRunRecord (SUCCESS or FAILED) in storage
without ever modifying the stored raw dataset bytes.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.data.cleaner import clean_canonical_dataframe
from src.data.mapping import apply_column_mapping_df
from src.data.models import (
    CleaningConfig,
    CleaningLogEntry,
    ETLRunRecord,
    ValidationReport,
)
from src.data.transformer import transform_processed_dataframe
from src.data.validator import validate_canonical_dataframe
from src.database.storage import BaseDatasetRepository, serialize_json


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ETLResult:
    """Complete result object returned by a single ETL pipeline execution."""

    success: bool
    processing_id: str
    dataset_id: str
    run_record: ETLRunRecord
    validation_report: Optional[ValidationReport] = None
    cleaned_preview_before: Any = None
    processed_df: Any = None
    cleaning_log: List[CleaningLogEntry] = field(default_factory=list)
    before_after_summary: Dict[str, Any] = field(default_factory=dict)
    meta_summary: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None


def run_etl_pipeline(
    *,
    dataset_id: str,
    raw_df: Any,
    column_mapping: Dict[str, Optional[str]],
    cleaning_config: CleaningConfig,
    repository: Optional[BaseDatasetRepository] = None,
) -> ETLResult:
    """Execute the full ETL pipeline and persist audit history + processed data."""
    processing_id = f"etl_{uuid.uuid4().hex[:12]}"
    started_at = _utc_now_iso()
    t0 = time.perf_counter()
    input_rows = int(len(raw_df)) if raw_df is not None else 0

    try:
        if raw_df is None or input_rows == 0:
            raise ValueError("Dataset rỗng — không có bản ghi nào để thực thi ETL.")

        # Validate cleaning configuration up front
        cleaning_config.validate()

        # Step 1: Canonical column mapping (operates on a copy; raw_df untouched)
        mapped_df = apply_column_mapping_df(raw_df, column_mapping, keep_unmapped=False)

        # Step 2: Data Validation on mapped raw copy
        validation_report = validate_canonical_dataframe(
            mapped_df,
            iqr_multiplier=cleaning_config.iqr_multiplier,
        )

        # Step 3: Auditable Cleaning (raw_df and mapped_df remain unmodified)
        cleaned_df, cleaning_log, before_after = clean_canonical_dataframe(
            mapped_df,
            cleaning_config,
        )

        # Step 4: Feature & Time Transformation
        processed_df, meta_summary = transform_processed_dataframe(cleaned_df)
        output_rows = int(len(processed_df))
        if output_rows == 0:
            raise ValueError(
                "Sau khi áp dụng quy tắc làm sạch, không còn bản ghi hợp lệ nào. "
                "Vui lòng điều chỉnh quy tắc xử lý NULL / ngày không hợp lệ / đơn hủy."
            )

        dropped_rows = max(0, input_rows - output_rows)
        warning_rows = int(before_after.get("flagged_rows", 0))
        duration_ms = int((time.perf_counter() - t0) * 1000)
        finished_at = _utc_now_iso()

        run_record = ETLRunRecord(
            processing_id=processing_id,
            dataset_id=dataset_id,
            status="SUCCESS",
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=duration_ms,
            input_rows=input_rows,
            output_rows=output_rows,
            dropped_rows=dropped_rows,
            warning_rows=warning_rows,
            rules_json=serialize_json(cleaning_config.to_dict()),
            mapping_json=serialize_json(column_mapping),
            quality_score=validation_report.quality_score,
            error_message=None,
            log_json=serialize_json([entry.to_dict() for entry in cleaning_log]),
        )

        if repository is not None:
            repository.save_processed_dataset(
                dataset_id=dataset_id,
                processed_df=processed_df,
                updates={
                    "clean_row_count": output_rows,
                    "quality_score": validation_report.quality_score,
                    "revenue_mode": cleaning_config.revenue_mode,
                    "date_start": meta_summary.get("date_start"),
                    "date_end": meta_summary.get("date_end"),
                    "month_count": meta_summary.get("month_count", 0),
                    "has_category": meta_summary.get("has_category", False),
                    "has_region": meta_summary.get("has_region", False),
                    "has_customer": meta_summary.get("has_customer", False),
                    "has_invoice_no": meta_summary.get("has_invoice_no", False),
                    "has_stock_code": meta_summary.get("has_stock_code", False),
                    "column_mapping_json": serialize_json(column_mapping),
                    "cleaning_config_json": serialize_json(cleaning_config.to_dict()),
                    "latest_processing_id": processing_id,
                },
            )
            repository.record_etl_run(run_record)

        return ETLResult(
            success=True,
            processing_id=processing_id,
            dataset_id=dataset_id,
            run_record=run_record,
            validation_report=validation_report,
            cleaned_preview_before=mapped_df.head(50),
            processed_df=processed_df,
            cleaning_log=cleaning_log,
            before_after_summary=before_after,
            meta_summary=meta_summary,
        )

    except Exception as exc:
        duration_ms = int((time.perf_counter() - t0) * 1000)
        finished_at = _utc_now_iso()
        err_msg = str(exc)

        run_record = ETLRunRecord(
            processing_id=processing_id,
            dataset_id=dataset_id,
            status="FAILED",
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=duration_ms,
            input_rows=input_rows,
            output_rows=0,
            dropped_rows=0,
            warning_rows=0,
            rules_json=serialize_json(cleaning_config.to_dict()),
            mapping_json=serialize_json(column_mapping),
            quality_score=None,
            error_message=err_msg,
            log_json="[]",
        )
        if repository is not None:
            try:
                repository.record_etl_run(run_record)
            except Exception:
                pass

        return ETLResult(
            success=False,
            processing_id=processing_id,
            dataset_id=dataset_id,
            run_record=run_record,
            error_message=err_msg,
        )

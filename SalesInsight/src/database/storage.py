"""Unified storage repository supporting Local Mode (SQLite + CSV) and SQL Server Mode.

Raw data files are ALWAYS saved immutably and never overwritten by cleaning steps.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import LOCAL_DB_PATH, PROCESSED_DATA_DIR, RAW_DATA_DIR, STORAGE_MODE
from src.data.models import DatasetRecord, ETLRunRecord


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_id(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_") or "dataset"


class StorageError(RuntimeError):
    """Raised when persistence operations fail."""


class BaseDatasetRepository(ABC):
    """Storage contract shared by Local Mode and SQL Server Mode."""

    mode_name: str

    @abstractmethod
    def save_raw_dataset(
        self,
        record: DatasetRecord,
        raw_bytes: bytes,
    ) -> DatasetRecord:
        """Persist immutable raw file bytes and dataset metadata."""

    @abstractmethod
    def save_processed_dataset(
        self,
        dataset_id: str,
        processed_df: Any,
        updates: Dict[str, Any],
    ) -> Path:
        """Save cleaned & transformed processed data without altering raw data."""

    @abstractmethod
    def record_etl_run(self, run: ETLRunRecord) -> None:
        """Insert an immutable ETL processing history row."""

    @abstractmethod
    def list_datasets(self) -> List[DatasetRecord]:
        """List all datasets ordered by updated_at descending."""

    @abstractmethod
    def get_dataset(self, dataset_id: str) -> Optional[DatasetRecord]:
        """Fetch single dataset metadata by ID."""

    @abstractmethod
    def update_dataset_metadata(self, dataset_id: str, updates: Dict[str, Any]) -> None:
        """Update dataset metadata fields (mapping, config, stats)."""

    @abstractmethod
    def list_etl_history(self, dataset_id: Optional[str] = None) -> List[ETLRunRecord]:
        """Fetch ETL processing history, optionally filtered by dataset_id."""

    @abstractmethod
    def read_raw_bytes(self, dataset_id: str) -> bytes:
        """Read immutable raw file bytes for a stored dataset."""

    @abstractmethod
    def read_processed_df(self, dataset_id: str) -> Any:
        """Read processed DataFrame for a stored dataset."""

    @abstractmethod
    def delete_dataset(self, dataset_id: str) -> None:
        """Remove a dataset, its ETL history, and stored local files."""


class LocalDatasetRepository(BaseDatasetRepository):
    """Local Mode repository backed by SQLite metadata DB + raw/processed disk files."""

    mode_name = "local"

    def __init__(
        self,
        db_path: Optional[Path] = None,
        raw_dir: Optional[Path] = None,
        processed_dir: Optional[Path] = None,
    ) -> None:
        self.db_path = Path(db_path or LOCAL_DB_PATH)
        self.raw_dir = Path(raw_dir or RAW_DATA_DIR)
        self.processed_dir = Path(processed_dir or PROCESSED_DATA_DIR)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS datasets (
                    dataset_id TEXT PRIMARY KEY,
                    dataset_name TEXT NOT NULL,
                    source_file_name TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    encoding TEXT,
                    delimiter TEXT,
                    selected_sheet TEXT,
                    storage_mode TEXT NOT NULL,
                    raw_path TEXT NOT NULL,
                    processed_path TEXT,
                    content_hash TEXT NOT NULL,
                    raw_row_count INTEGER NOT NULL DEFAULT 0,
                    clean_row_count INTEGER NOT NULL DEFAULT 0,
                    column_count INTEGER NOT NULL DEFAULT 0,
                    quality_score REAL,
                    revenue_mode TEXT NOT NULL DEFAULT 'NET',
                    date_start TEXT,
                    date_end TEXT,
                    month_count INTEGER NOT NULL DEFAULT 0,
                    has_category INTEGER NOT NULL DEFAULT 0,
                    has_region INTEGER NOT NULL DEFAULT 0,
                    has_customer INTEGER NOT NULL DEFAULT 0,
                    has_invoice_no INTEGER NOT NULL DEFAULT 0,
                    has_stock_code INTEGER NOT NULL DEFAULT 0,
                    column_mapping_json TEXT NOT NULL DEFAULT '{}',
                    cleaning_config_json TEXT NOT NULL DEFAULT '{}',
                    latest_processing_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS etl_history (
                    processing_id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    input_rows INTEGER NOT NULL,
                    output_rows INTEGER NOT NULL,
                    dropped_rows INTEGER NOT NULL,
                    warning_rows INTEGER NOT NULL,
                    rules_json TEXT NOT NULL,
                    mapping_json TEXT NOT NULL,
                    quality_score REAL,
                    error_message TEXT,
                    log_json TEXT NOT NULL DEFAULT '[]',
                    FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_etl_history_dataset
                    ON etl_history(dataset_id, started_at DESC);
                """
            )

    @staticmethod
    def _row_to_dataset(row: sqlite3.Row) -> DatasetRecord:
        return DatasetRecord(
            dataset_id=row["dataset_id"],
            dataset_name=row["dataset_name"],
            source_file_name=row["source_file_name"],
            file_type=row["file_type"],
            file_size_bytes=int(row["file_size_bytes"]),
            encoding=row["encoding"],
            delimiter=row["delimiter"],
            selected_sheet=row["selected_sheet"],
            storage_mode=row["storage_mode"],
            raw_path=row["raw_path"],
            processed_path=row["processed_path"],
            content_hash=row["content_hash"],
            raw_row_count=int(row["raw_row_count"]),
            clean_row_count=int(row["clean_row_count"]),
            column_count=int(row["column_count"]),
            quality_score=row["quality_score"],
            revenue_mode=row["revenue_mode"],
            date_start=row["date_start"],
            date_end=row["date_end"],
            month_count=int(row["month_count"]),
            has_category=bool(row["has_category"]),
            has_region=bool(row["has_region"]),
            has_customer=bool(row["has_customer"]),
            has_invoice_no=bool(row["has_invoice_no"]),
            has_stock_code=bool(row["has_stock_code"]),
            column_mapping_json=row["column_mapping_json"],
            cleaning_config_json=row["cleaning_config_json"],
            latest_processing_id=row["latest_processing_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_etl(row: sqlite3.Row) -> ETLRunRecord:
        return ETLRunRecord(
            processing_id=row["processing_id"],
            dataset_id=row["dataset_id"],
            status=row["status"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            duration_ms=int(row["duration_ms"]),
            input_rows=int(row["input_rows"]),
            output_rows=int(row["output_rows"]),
            dropped_rows=int(row["dropped_rows"]),
            warning_rows=int(row["warning_rows"]),
            rules_json=row["rules_json"],
            mapping_json=row["mapping_json"],
            quality_score=row["quality_score"],
            error_message=row["error_message"],
            log_json=row["log_json"],
        )

    def save_raw_dataset(self, record: DatasetRecord, raw_bytes: bytes) -> DatasetRecord:
        safe_ds_id = _safe_id(record.dataset_id)
        ds_raw_dir = self.raw_dir / safe_ds_id
        ds_raw_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(record.source_file_name).name
        raw_file_path = ds_raw_dir / f"raw_{safe_name}"

        # Raw immutability: only write bytes if the raw snapshot does not already exist
        if not raw_file_path.exists():
            raw_file_path.write_bytes(raw_bytes)

        record.raw_path = str(raw_file_path)
        record.storage_mode = self.mode_name
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    dataset_id, dataset_name, source_file_name, file_type, file_size_bytes,
                    encoding, delimiter, selected_sheet, storage_mode, raw_path, processed_path,
                    content_hash, raw_row_count, clean_row_count, column_count, quality_score,
                    revenue_mode, date_start, date_end, month_count,
                    has_category, has_region, has_customer, has_invoice_no, has_stock_code,
                    column_mapping_json, cleaning_config_json, latest_processing_id,
                    created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    record.dataset_id,
                    record.dataset_name,
                    record.source_file_name,
                    record.file_type,
                    record.file_size_bytes,
                    record.encoding,
                    record.delimiter,
                    record.selected_sheet,
                    record.storage_mode,
                    record.raw_path,
                    record.processed_path,
                    record.content_hash,
                    record.raw_row_count,
                    record.clean_row_count,
                    record.column_count,
                    record.quality_score,
                    record.revenue_mode,
                    record.date_start,
                    record.date_end,
                    record.month_count,
                    int(record.has_category),
                    int(record.has_region),
                    int(record.has_customer),
                    int(record.has_invoice_no),
                    int(record.has_stock_code),
                    record.column_mapping_json,
                    record.cleaning_config_json,
                    record.latest_processing_id,
                    record.created_at,
                    record.updated_at,
                ),
            )
        return record

    def save_processed_dataset(
        self,
        dataset_id: str,
        processed_df: Any,
        updates: Dict[str, Any],
    ) -> Path:
        safe_ds_id = _safe_id(dataset_id)
        ds_proc_dir = self.processed_dir / safe_ds_id
        ds_proc_dir.mkdir(parents=True, exist_ok=True)
        out_path = ds_proc_dir / "processed.csv"
        processed_df.to_csv(out_path, index=False, encoding="utf-8-sig")

        merged_updates = dict(updates)
        merged_updates["processed_path"] = str(out_path)
        merged_updates["updated_at"] = _utc_now_iso()
        self.update_dataset_metadata(dataset_id, merged_updates)
        return out_path

    def update_dataset_metadata(self, dataset_id: str, updates: Dict[str, Any]) -> None:
        allowed_cols = {
            "dataset_name", "processed_path", "clean_row_count", "quality_score",
            "revenue_mode", "date_start", "date_end", "month_count",
            "has_category", "has_region", "has_customer", "has_invoice_no",
            "has_stock_code", "column_mapping_json", "cleaning_config_json",
            "latest_processing_id", "updated_at",
        }
        filtered = {k: v for k, v in updates.items() if k in allowed_cols}
        if not filtered:
            return
        if "updated_at" not in filtered:
            filtered["updated_at"] = _utc_now_iso()

        assignments = ", ".join(f"{col} = ?" for col in filtered.keys())
        values: List[Any] = [
            int(v) if isinstance(v, bool) else v for v in filtered.values()
        ]
        values.append(dataset_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE datasets SET {assignments} WHERE dataset_id = ?", values)

    def record_etl_run(self, run: ETLRunRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO etl_history (
                    processing_id, dataset_id, status, started_at, finished_at,
                    duration_ms, input_rows, output_rows, dropped_rows, warning_rows,
                    rules_json, mapping_json, quality_score, error_message, log_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.processing_id,
                    run.dataset_id,
                    run.status,
                    run.started_at,
                    run.finished_at,
                    run.duration_ms,
                    run.input_rows,
                    run.output_rows,
                    run.dropped_rows,
                    run.warning_rows,
                    run.rules_json,
                    run.mapping_json,
                    run.quality_score,
                    run.error_message,
                    run.log_json,
                ),
            )

    def list_datasets(self) -> List[DatasetRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM datasets ORDER BY updated_at DESC, created_at DESC"
            ).fetchall()
        return [self._row_to_dataset(r) for r in rows]

    def get_dataset(self, dataset_id: str) -> Optional[DatasetRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)
            ).fetchone()
        return self._row_to_dataset(row) if row else None

    def list_etl_history(self, dataset_id: Optional[str] = None) -> List[ETLRunRecord]:
        with self._connect() as conn:
            if dataset_id:
                rows = conn.execute(
                    "SELECT * FROM etl_history WHERE dataset_id = ? ORDER BY started_at DESC",
                    (dataset_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM etl_history ORDER BY started_at DESC"
                ).fetchall()
        return [self._row_to_etl(r) for r in rows]

    def read_raw_bytes(self, dataset_id: str) -> bytes:
        rec = self.get_dataset(dataset_id)
        if not rec:
            raise StorageError(f"Không tìm thấy dataset '{dataset_id}'.")
        path = Path(rec.raw_path)
        if not path.exists():
            raise StorageError(f"Không tìm thấy tệp raw data trên đĩa: {path}")
        return path.read_bytes()

    def read_processed_df(self, dataset_id: str) -> Any:
        rec = self.get_dataset(dataset_id)
        if not rec or not rec.processed_path:
            raise StorageError(f"Dataset '{dataset_id}' chưa có dữ liệu đã xử lý (processed).")
        path = Path(rec.processed_path)
        if not path.exists():
            raise StorageError(f"Không tìm thấy tệp processed data: {path}")
        import pandas as pd

        return pd.read_csv(path, encoding="utf-8-sig")

    def delete_dataset(self, dataset_id: str) -> None:
        rec = self.get_dataset(dataset_id)
        with self._connect() as conn:
            conn.execute("DELETE FROM datasets WHERE dataset_id = ?", (dataset_id,))
        if rec:
            safe_ds_id = _safe_id(dataset_id)
            for folder in (self.raw_dir / safe_ds_id, self.processed_dir / safe_ds_id):
                if folder.exists():
                    shutil.rmtree(folder, ignore_errors=True)


def get_repository(mode: Optional[str] = None) -> BaseDatasetRepository:
    """Factory returning LocalDatasetRepository (default) or SQLServerDatasetRepository."""
    selected = (mode or STORAGE_MODE).strip().lower()
    if selected == "sql_server":
        from src.database.sqlserver_repository import SQLServerDatasetRepository

        return SQLServerDatasetRepository()
    return LocalDatasetRepository()


def serialize_json(value: Any) -> str:
    """Compact deterministic UTF-8 JSON serializer for metadata/rules/logs."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


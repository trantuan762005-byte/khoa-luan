"""SQL Server Repository implementation powered by SQLAlchemy + PyODBC (Phase 9).

Design guarantees:
    - Uses parameterized SQLAlchemy ORM queries exclusively (zero SQL string concatenation).
    - Validates domain records before every database write.
    - Stores immutable raw upload bytes safely on disk under RAW_DATA_DIR (never overwritten).
    - Normalizes processed retail rows into Categories, Products, Customers & SalesTransactions
      inside transactional batches.
    - Exposes connect(), disconnect(), connection_status(), and ensure_schema().
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import PROCESSED_DATA_DIR, RAW_DATA_DIR
from src.data.models import DatasetRecord, ETLRunRecord
from src.database.connection import (
    DatabaseConnectionError,
    DatabaseConnectionManager,
    SQLServerConfig,
)
from src.database.migrations import SQLServerMigrationRunner
from src.database.orm_models import build_orm_models
from src.database.storage import BaseDatasetRepository, StorageError
from src.database.validation import (
    validate_analysis_history_entry,
    validate_dataset_record,
    validate_etl_run_record,
    validate_identifier,
    validate_transaction_row,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _safe_id(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_") or "dataset"


def _opt_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "nat"):
        return None
    return s


class SQLServerDatasetRepository(BaseDatasetRepository):
    """Transactional SQL Server repository covering all 9 SalesInsight relational tables."""

    mode_name = "sql_server"

    def __init__(
        self,
        connection_manager: Optional[DatabaseConnectionManager] = None,
        raw_dir: Optional[Path] = None,
        processed_dir: Optional[Path] = None,
    ) -> None:
        self.conn_mgr = connection_manager or DatabaseConnectionManager(SQLServerConfig.from_env())
        self.raw_dir = Path(raw_dir or RAW_DATA_DIR)
        self.processed_dir = Path(processed_dir or PROCESSED_DATA_DIR)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)

    # ── Connection lifecycle ──
    def connect(self) -> None:
        try:
            self.conn_mgr.connect()
        except DatabaseConnectionError as exc:
            raise StorageError(str(exc)) from exc

    def disconnect(self) -> None:
        self.conn_mgr.disconnect()

    def connection_status(self, live_ping: bool = False) -> Dict[str, Any]:
        info = self.conn_mgr.check_status(live_ping=live_ping)
        info["mode"] = self.mode_name
        return info

    def ensure_schema(self) -> Dict[str, Any]:
        try:
            runner = SQLServerMigrationRunner(self.conn_mgr.engine)
            applied = runner.run_pending()
            st = runner.status()
            st["applied_now"] = applied
            return st
        except Exception as exc:
            raise StorageError(f"Lỗi khởi tạo/cập nhật schema SQL Server: {exc}") from exc

    def migration_status(self) -> Dict[str, Any]:
        try:
            return SQLServerMigrationRunner(self.conn_mgr.engine).status()
        except Exception as exc:
            return {
                "mode": self.mode_name,
                "applied_versions": [],
                "pending_versions": [],
                "is_up_to_date": False,
                "error": str(exc),
            }

    # ── Mapping helpers ──
    @staticmethod
    def _orm_to_dataset(row: Any) -> DatasetRecord:
        return DatasetRecord(
            dataset_id=row.dataset_id,
            dataset_name=row.dataset_name,
            source_file_name=row.source_file_name,
            file_type=row.file_type,
            file_size_bytes=int(row.file_size_bytes),
            encoding=row.encoding,
            delimiter=row.delimiter,
            selected_sheet=row.selected_sheet,
            storage_mode=row.storage_mode,
            raw_path=row.raw_path or "",
            processed_path=row.processed_path,
            content_hash=row.content_hash,
            raw_row_count=int(row.raw_row_count),
            clean_row_count=int(row.clean_row_count),
            column_count=int(row.column_count),
            quality_score=row.quality_score,
            revenue_mode=row.revenue_mode,
            date_start=row.date_start,
            date_end=row.date_end,
            month_count=int(row.month_count),
            has_category=bool(row.has_category),
            has_region=bool(row.has_region),
            has_customer=bool(row.has_customer),
            has_invoice_no=bool(row.has_invoice_no),
            has_stock_code=bool(row.has_stock_code),
            column_mapping_json=row.column_mapping_json or "{}",
            cleaning_config_json=row.cleaning_config_json or "{}",
            latest_processing_id=row.latest_processing_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _orm_to_etl(row: Any) -> ETLRunRecord:
        return ETLRunRecord(
            processing_id=row.processing_id,
            dataset_id=row.dataset_id,
            status=row.status,
            started_at=row.started_at,
            finished_at=row.finished_at,
            duration_ms=int(row.duration_ms),
            input_rows=int(row.input_rows),
            output_rows=int(row.output_rows),
            dropped_rows=int(row.dropped_rows),
            warning_rows=int(row.warning_rows),
            rules_json=row.rules_json or "{}",
            mapping_json=row.mapping_json or "{}",
            quality_score=row.quality_score,
            error_message=row.error_message,
            log_json=row.log_json or "[]",
        )

    # ── Core Dataset Repository Contract ──
    def save_raw_dataset(self, record: DatasetRecord, raw_bytes: bytes) -> DatasetRecord:
        validate_dataset_record(record)
        self.ensure_schema()

        safe_ds_id = _safe_id(record.dataset_id)
        ds_raw_dir = (self.raw_dir / safe_ds_id).resolve()
        if not str(ds_raw_dir).startswith(str(self.raw_dir.resolve())):
            raise StorageError("Đường dẫn dataset không hợp lệ.")
        ds_raw_dir.mkdir(parents=True, exist_ok=True)
        raw_file_path = ds_raw_dir / f"raw_{Path(record.source_file_name).name}"
        if not raw_file_path.exists():
            raw_file_path.write_bytes(raw_bytes)

        record.raw_path = str(raw_file_path)
        record.storage_mode = self.mode_name

        _, models = build_orm_models()
        ds_cls = models["Datasets"]
        try:
            with self.conn_mgr.session_scope() as session:
                session.add(
                    ds_cls(
                        dataset_id=record.dataset_id,
                        dataset_name=record.dataset_name,
                        source_file_name=record.source_file_name,
                        file_type=record.file_type,
                        file_size_bytes=int(record.file_size_bytes),
                        encoding=record.encoding,
                        delimiter=record.delimiter,
                        selected_sheet=record.selected_sheet,
                        storage_mode=self.mode_name,
                        raw_path=record.raw_path,
                        processed_path=record.processed_path,
                        content_hash=record.content_hash,
                        raw_row_count=int(record.raw_row_count),
                        clean_row_count=int(record.clean_row_count),
                        column_count=int(record.column_count),
                        quality_score=record.quality_score,
                        revenue_mode=record.revenue_mode,
                        date_start=record.date_start,
                        date_end=record.date_end,
                        month_count=int(record.month_count),
                        has_category=bool(record.has_category),
                        has_region=bool(record.has_region),
                        has_customer=bool(record.has_customer),
                        has_invoice_no=bool(record.has_invoice_no),
                        has_stock_code=bool(record.has_stock_code),
                        column_mapping_json=record.column_mapping_json,
                        cleaning_config_json=record.cleaning_config_json,
                        latest_processing_id=record.latest_processing_id,
                        created_at=record.created_at,
                        updated_at=record.updated_at,
                    )
                )
        except Exception as exc:
            raise StorageError(f"Không thể lưu metadata dataset vào SQL Server: {exc}") from exc
        return record

    def save_processed_dataset(
        self,
        dataset_id: str,
        processed_df: Any,
        updates: Dict[str, Any],
    ) -> Path:
        import pandas as pd
        import sqlalchemy as sa

        validate_identifier(dataset_id, "dataset_id")
        self.ensure_schema()

        # Also persist a backup CSV snapshot for fast offline caching / recovery
        safe_ds_id = _safe_id(dataset_id)
        ds_proc_dir = (self.processed_dir / safe_ds_id).resolve()
        if not str(ds_proc_dir).startswith(str(self.processed_dir.resolve())):
            raise StorageError("Đường dẫn lưu processed data không hợp lệ.")
        ds_proc_dir.mkdir(parents=True, exist_ok=True)
        out_path = ds_proc_dir / "processed.csv"
        processed_df.to_csv(out_path, index=False, encoding="utf-8-sig")

        _, models = build_orm_models()
        cat_cls = models["Categories"]
        prod_cls = models["Products"]
        cust_cls = models["Customers"]
        tx_cls = models["SalesTransactions"]
        now = _utc_now_iso()

        try:
            with self.conn_mgr.session_scope() as session:
                # Replace prior processed rows for this dataset inside one transaction
                session.execute(sa.delete(tx_cls).where(tx_cls.dataset_id == dataset_id))

                cat_cache: Dict[str, int] = {
                    r.category_name: int(r.category_id)
                    for r in session.execute(sa.select(cat_cls)).scalars().all()
                }
                prod_cache: Dict[tuple[str, str], int] = {
                    (r.stock_code or "", r.product_name): int(r.product_id)
                    for r in session.execute(sa.select(prod_cls)).scalars().all()
                }
                cust_cache: Dict[str, int] = {
                    r.external_customer_id: int(r.customer_id)
                    for r in session.execute(sa.select(cust_cls)).scalars().all()
                }

                # Upsert dimensions first
                records = processed_df.to_dict(orient="records")
                for row in records:
                    cat_name = _opt_str(row.get("Category"))
                    if cat_name and cat_name not in cat_cache:
                        obj = cat_cls(category_name=cat_name[:150], created_at=now)
                        session.add(obj)
                        session.flush()
                        cat_cache[cat_name] = int(obj.category_id)

                    prod_name = (_opt_str(row.get("Product")) or "Unknown")[:255]
                    stock_code = (_opt_str(row.get("StockCode")) or "")[:64]
                    p_key = (stock_code, prod_name)
                    if p_key not in prod_cache:
                        obj = prod_cls(
                            stock_code=stock_code,
                            product_name=prod_name,
                            category_id=cat_cache.get(cat_name) if cat_name else None,
                            created_at=now,
                        )
                        session.add(obj)
                        session.flush()
                        prod_cache[p_key] = int(obj.product_id)

                    ext_cust = _opt_str(row.get("CustomerID"))
                    if ext_cust and ext_cust not in cust_cache:
                        obj = cust_cls(
                            external_customer_id=ext_cust[:128],
                            country=(_opt_str(row.get("Country")) or "")[:128] or None,
                            created_at=now,
                        )
                        session.add(obj)
                        session.flush()
                        cust_cache[ext_cust] = int(obj.customer_id)

                # Chunked parameterized bulk insert into SalesTransactions
                batch: List[Dict[str, Any]] = []
                for row in records:
                    validate_transaction_row(row)
                    dt_val = pd.to_datetime(row["InvoiceDate"], errors="coerce")
                    if pd.isna(dt_val):
                        continue
                    py_dt = dt_val.to_pydatetime()
                    prod_name = (_opt_str(row.get("Product")) or "Unknown")[:255]
                    stock_code = (_opt_str(row.get("StockCode")) or "")[:64]
                    ext_cust = _opt_str(row.get("CustomerID"))
                    qty = float(row.get("Quantity", 0.0))
                    unit_price = float(row.get("UnitPrice", 0.0))
                    line_rev = float(row.get("LineRevenue", qty * unit_price))

                    batch.append(
                        {
                            "dataset_id": dataset_id,
                            "invoice_no": (_opt_str(row.get("InvoiceNo")) or "")[:64] or None,
                            "invoice_date": py_dt,
                            "product_id": prod_cache.get((stock_code, prod_name)),
                            "customer_id": cust_cache.get(ext_cust) if ext_cust else None,
                            "country": (_opt_str(row.get("Country")) or "")[:128] or None,
                            "quantity": qty,
                            "unit_price": unit_price,
                            "line_revenue": line_rev,
                            "is_cancelled": bool(row.get("IsCancelled", False)),
                            "is_return": bool(row.get("IsReturn", False)),
                            "record_status": str(row.get("RecordStatus") or "SALE")[:32],
                            "is_outlier": bool(row.get("IsOutlier", False)),
                            "year": int(py_dt.year),
                            "month": int(py_dt.month),
                            "quarter": int((py_dt.month - 1) // 3 + 1),
                            "year_month": py_dt.strftime("%Y-%m"),
                            "day_of_week": _opt_str(row.get("DayOfWeek")),
                            "is_weekend": bool(row.get("IsWeekend", py_dt.weekday() >= 5)),
                        }
                    )
                    if len(batch) >= 1000:
                        session.execute(sa.insert(tx_cls), batch)
                        batch.clear()
                if batch:
                    session.execute(sa.insert(tx_cls), batch)

            merged = dict(updates)
            merged["processed_path"] = str(out_path)
            merged["updated_at"] = now
            self.update_dataset_metadata(dataset_id, merged)
        except Exception as exc:
            raise StorageError(f"Không thể lưu dữ liệu giao dịch vào SQL Server: {exc}") from exc
        return out_path

    def update_dataset_metadata(self, dataset_id: str, updates: Dict[str, Any]) -> None:
        import sqlalchemy as sa

        validate_identifier(dataset_id, "dataset_id")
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

        _, models = build_orm_models()
        ds_cls = models["Datasets"]
        try:
            with self.conn_mgr.session_scope() as session:
                session.execute(
                    sa.update(ds_cls).where(ds_cls.dataset_id == dataset_id).values(**filtered)
                )
        except Exception as exc:
            raise StorageError(f"Không thể cập nhật dataset trên SQL Server: {exc}") from exc

    def record_etl_run(self, run: ETLRunRecord) -> None:
        validate_etl_run_record(run)
        self.ensure_schema()
        _, models = build_orm_models()
        etl_cls = models["ETLHistory"]
        try:
            with self.conn_mgr.session_scope() as session:
                session.add(
                    etl_cls(
                        processing_id=run.processing_id,
                        dataset_id=run.dataset_id,
                        status=run.status,
                        started_at=run.started_at,
                        finished_at=run.finished_at,
                        duration_ms=int(run.duration_ms),
                        input_rows=int(run.input_rows),
                        output_rows=int(run.output_rows),
                        dropped_rows=int(run.dropped_rows),
                        warning_rows=int(run.warning_rows),
                        rules_json=run.rules_json,
                        mapping_json=run.mapping_json,
                        quality_score=run.quality_score,
                        error_message=run.error_message,
                        log_json=run.log_json,
                    )
                )
        except Exception as exc:
            raise StorageError(f"Không thể ghi ETLHistory vào SQL Server: {exc}") from exc

    def list_datasets(self) -> List[DatasetRecord]:
        import sqlalchemy as sa

        _, models = build_orm_models()
        ds_cls = models["Datasets"]
        try:
            with self.conn_mgr.session_scope() as session:
                rows = session.execute(
                    sa.select(ds_cls).order_by(ds_cls.updated_at.desc(), ds_cls.created_at.desc())
                ).scalars().all()
                return [self._orm_to_dataset(r) for r in rows]
        except Exception as exc:
            raise StorageError(f"Không thể đọc danh sách dataset từ SQL Server: {exc}") from exc

    def get_dataset(self, dataset_id: str) -> Optional[DatasetRecord]:
        import sqlalchemy as sa

        validate_identifier(dataset_id, "dataset_id")
        _, models = build_orm_models()
        ds_cls = models["Datasets"]
        try:
            with self.conn_mgr.session_scope() as session:
                row = session.execute(
                    sa.select(ds_cls).where(ds_cls.dataset_id == dataset_id)
                ).scalar_one_or_none()
                return self._orm_to_dataset(row) if row else None
        except Exception as exc:
            raise StorageError(f"Không thể truy vấn dataset '{dataset_id}' từ SQL Server: {exc}") from exc

    def list_etl_history(self, dataset_id: Optional[str] = None) -> List[ETLRunRecord]:
        import sqlalchemy as sa

        _, models = build_orm_models()
        etl_cls = models["ETLHistory"]
        try:
            with self.conn_mgr.session_scope() as session:
                stmt = sa.select(etl_cls).order_by(etl_cls.started_at.desc())
                if dataset_id:
                    validate_identifier(dataset_id, "dataset_id")
                    stmt = stmt.where(etl_cls.dataset_id == dataset_id)
                rows = session.execute(stmt).scalars().all()
                return [self._orm_to_etl(r) for r in rows]
        except Exception as exc:
            raise StorageError(f"Không thể đọc ETLHistory từ SQL Server: {exc}") from exc

    def read_raw_bytes(self, dataset_id: str) -> bytes:
        rec = self.get_dataset(dataset_id)
        if not rec:
            raise StorageError(f"Không tìm thấy dataset '{dataset_id}'.")
        path = Path(rec.raw_path)
        if not path.exists():
            raise StorageError(f"Không tìm thấy tệp raw data trên đĩa: {path}")
        return path.read_bytes()

    def read_processed_df(self, dataset_id: str) -> Any:
        import pandas as pd
        import sqlalchemy as sa

        validate_identifier(dataset_id, "dataset_id")
        _, models = build_orm_models()
        tx_cls = models["SalesTransactions"]
        prod_cls = models["Products"]
        cat_cls = models["Categories"]
        cust_cls = models["Customers"]

        try:
            with self.conn_mgr.session_scope() as session:
                stmt = (
                    sa.select(
                        tx_cls.invoice_no.label("InvoiceNo"),
                        tx_cls.invoice_date.label("InvoiceDate"),
                        prod_cls.stock_code.label("StockCode"),
                        prod_cls.product_name.label("Product"),
                        cat_cls.category_name.label("Category"),
                        tx_cls.quantity.label("Quantity"),
                        tx_cls.unit_price.label("UnitPrice"),
                        cust_cls.external_customer_id.label("CustomerID"),
                        tx_cls.country.label("Country"),
                        tx_cls.line_revenue.label("LineRevenue"),
                        tx_cls.is_cancelled.label("IsCancelled"),
                        tx_cls.is_return.label("IsReturn"),
                        tx_cls.record_status.label("RecordStatus"),
                        tx_cls.is_outlier.label("IsOutlier"),
                        tx_cls.year.label("Year"),
                        tx_cls.month.label("Month"),
                        tx_cls.quarter.label("Quarter"),
                        tx_cls.year_month.label("YearMonth"),
                        tx_cls.day_of_week.label("DayOfWeek"),
                        tx_cls.is_weekend.label("IsWeekend"),
                    )
                    .select_from(tx_cls)
                    .outerjoin(prod_cls, tx_cls.product_id == prod_cls.product_id)
                    .outerjoin(cat_cls, prod_cls.category_id == cat_cls.category_id)
                    .outerjoin(cust_cls, tx_cls.customer_id == cust_cls.customer_id)
                    .where(tx_cls.dataset_id == dataset_id)
                    .order_by(tx_cls.invoice_date.asc())
                )
                rows = session.execute(stmt).mappings().all()
            if rows:
                return pd.DataFrame([dict(r) for r in rows])
        except Exception as exc:
            raise StorageError(f"Không thể đọc SalesTransactions từ SQL Server: {exc}") from exc

        # Fallback to verified processed CSV snapshot if no rows in table
        rec = self.get_dataset(dataset_id)
        if rec and rec.processed_path and Path(rec.processed_path).exists():
            return pd.read_csv(rec.processed_path, encoding="utf-8-sig")
        return pd.DataFrame()

    def delete_dataset(self, dataset_id: str) -> None:
        import sqlalchemy as sa

        validate_identifier(dataset_id, "dataset_id")
        _, models = build_orm_models()
        ds_cls = models["Datasets"]
        try:
            with self.conn_mgr.session_scope() as session:
                session.execute(sa.delete(ds_cls).where(ds_cls.dataset_id == dataset_id))
        except Exception as exc:
            raise StorageError(f"Không thể xóa dataset '{dataset_id}' trên SQL Server: {exc}") from exc

    # ── Analysis History (Report / ETL / Forecast audit) ──
    def record_analysis_history(
        self,
        *,
        dataset_id: str,
        dataset_name: str,
        action_type: str,
        summary: str,
        export_format: Optional[str] = None,
        date_range: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> str:
        validate_analysis_history_entry(dataset_id=dataset_id, action_type=action_type, summary=summary)
        self.ensure_schema()
        history_id = f"ah_{uuid.uuid4().hex[:10]}"
        _, models = build_orm_models()
        ah_cls = models["AnalysisHistory"]
        with self.conn_mgr.session_scope() as session:
            session.add(
                ah_cls(
                    history_id=history_id,
                    dataset_id=dataset_id,
                    dataset_name=dataset_name[:255],
                    action_type=action_type,
                    export_format=export_format,
                    date_range=date_range,
                    summary=summary[:1000],
                    details_json=json.dumps(details or {}, ensure_ascii=False),
                    created_at=_utc_now_iso(),
                )
            )
        return history_id

    def list_analysis_history(self, dataset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        import sqlalchemy as sa

        _, models = build_orm_models()
        ah_cls = models["AnalysisHistory"]
        with self.conn_mgr.session_scope() as session:
            stmt = sa.select(ah_cls).order_by(ah_cls.created_at.desc())
            if dataset_id:
                validate_identifier(dataset_id, "dataset_id")
                stmt = stmt.where(ah_cls.dataset_id == dataset_id)
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "history_id": r.history_id,
                    "dataset_id": r.dataset_id,
                    "dataset_name": r.dataset_name,
                    "action_type": r.action_type,
                    "export_format": r.export_format,
                    "date_range": r.date_range,
                    "summary": r.summary,
                    "details_json": r.details_json,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

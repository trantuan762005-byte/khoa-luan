"""Unit & integration tests for Phase 9 — SQL Server Config, Validation, Migrations & Service Layer."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from src.data.models import DatasetRecord, ETLRunRecord
from src.database.connection import DatabaseConnectionError, DatabaseConnectionManager, SQLServerConfig, _sanitize_error, load_env_file
from src.database.migrations import MIGRATION_STEPS, LocalMigrationRunner
from src.database.orm_models import ERD_MERMAID, SCHEMA_TABLES
from src.database.service import DatabaseService
from src.database.validation import (
    DataValidationError,
    validate_analysis_history_entry,
    validate_dataset_record,
    validate_etl_run_record,
    validate_identifier,
    validate_transaction_row,
)


def _sample_dataset(ds_id: str = "ds_p9_test") -> DatasetRecord:
    return DatasetRecord(
        dataset_id=ds_id,
        dataset_name="Retail Test DB",
        source_file_name="sales.csv",
        file_type="CSV",
        file_size_bytes=512,
        encoding="utf-8",
        delimiter=",",
        selected_sheet=None,
        storage_mode="local",
        raw_path="raw.csv",
        processed_path=None,
        content_hash="hash123456",
        raw_row_count=10,
        clean_row_count=9,
        column_count=6,
        quality_score=95.0,
        revenue_mode="NET",
        date_start="2025-01-01",
        date_end="2025-03-01",
        month_count=3,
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


def test_schema_spec_covers_all_9_required_tables() -> None:
    expected = {
        "Datasets", "SalesTransactions", "Products", "Categories",
        "Customers", "ETLHistory", "ForecastResults", "ModelEvaluations", "AnalysisHistory",
    }
    assert expected.issubset(set(SCHEMA_TABLES))
    for tbl in expected:
        assert tbl in ERD_MERMAID


def test_sqlserver_config_masks_password_and_sanitizes_errors() -> None:
    secret = "S3cr3t!P@ss;word"
    cfg = SQLServerConfig(
        host="db.example.local",
        port="1433",
        database="SalesInsightDB",
        username="app_user",
        password=secret,
        encrypt=True,
    )
    assert cfg.is_configured is True
    summary = cfg.safe_summary()
    assert secret not in str(summary)
    assert summary["password"] == "********"
    odbc = cfg.build_odbc_connect_str()
    assert "DRIVER={ODBC Driver 17 for SQL Server}" in odbc
    # Semicolon inside password must be braced safely
    assert "PWD={S3cr3t!P@ss;word}" in odbc
    assert secret not in _sanitize_error(RuntimeError(f"Login failed for {secret}"), secret)


def test_unconfigured_sqlserver_fails_gracefully_without_crashing_local() -> None:
    cfg = SQLServerConfig(host="", database="")
    mgr = DatabaseConnectionManager(cfg)
    assert mgr.is_connected is False
    st = mgr.check_status(live_ping=False)
    assert st["configured"] is False
    assert st["connected"] is False
    with pytest.raises(DatabaseConnectionError):
        mgr.connect()


def test_load_env_file_does_not_override_existing_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('SI_TEST_A="from_file"\nSI_TEST_B=hello\n# comment\n', encoding="utf-8")
    monkeypatch.setenv("SI_TEST_A", "from_os")
    monkeypatch.delenv("SI_TEST_B", raising=False)
    load_env_file(env_file)
    assert os.environ["SI_TEST_A"] == "from_os"
    assert os.environ["SI_TEST_B"] == "hello"


def test_validation_guards_reject_unsafe_or_invalid_inputs() -> None:
    assert validate_identifier("ds_abc-123") == "ds_abc-123"
    with pytest.raises(DataValidationError):
        validate_identifier("ds_1; DROP TABLE Datasets;--", "dataset_id")

    validate_dataset_record(_sample_dataset())
    bad_ds = _sample_dataset()
    bad_ds.quality_score = 150.0
    with pytest.raises(DataValidationError):
        validate_dataset_record(bad_ds)

    etl = ETLRunRecord(
        processing_id="etl_001", dataset_id="ds_p9_test", status="SUCCESS",
        started_at="2026-01-01", finished_at="2026-01-01", duration_ms=10,
        input_rows=10, output_rows=9, dropped_rows=1, warning_rows=0,
        rules_json="{}", mapping_json="{}", quality_score=95.0,
    )
    validate_etl_run_record(etl)
    etl_bad = ETLRunRecord(**{**etl.to_dict(), "status": "BOGUS"})
    with pytest.raises(DataValidationError):
        validate_etl_run_record(etl_bad)

    validate_transaction_row({"Product": "Coffee", "Quantity": 2, "UnitPrice": 35.0, "LineRevenue": 70.0, "InvoiceDate": "2025-01-01"})
    with pytest.raises(DataValidationError):
        validate_transaction_row({"Product": "", "Quantity": 1, "UnitPrice": 10.0, "InvoiceDate": "2025-01-01"})

    validate_analysis_history_entry(dataset_id="ds_1", action_type="EXPORT_PDF", summary="Xuất PDF 11 phần")
    with pytest.raises(DataValidationError):
        validate_analysis_history_entry(dataset_id="ds_1", action_type="UNKNOWN", summary="x")


def test_local_migration_runner_is_idempotent_and_preserves_data(tmp_path: Path) -> None:
    db_path = tmp_path / "salesinsight.db"
    # Seed legacy model_evaluations row before migration
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE forecast_runs (run_id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE model_evaluations (eval_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, model_id TEXT NOT NULL, mae REAL);
            INSERT INTO forecast_runs VALUES ('r1', 'd1', '2026-01-01');
            INSERT INTO model_evaluations (run_id, model_id, mae) VALUES ('r1', 'naive', 12.5);
            """
        )

    runner = LocalMigrationRunner(db_path)
    first = runner.run_pending()
    assert set(first) == {s.version for s in MIGRATION_STEPS}
    # Second run must be a no-op
    assert runner.run_pending() == []
    st = runner.status()
    assert st["is_up_to_date"] is True

    # Verify original row survived migration intact + new column exists
    with sqlite3.connect(str(db_path)) as conn:
        row = conn.execute("SELECT model_id, mae, smape FROM model_evaluations WHERE run_id = 'r1'").fetchone()
        assert row == ("naive", 12.5, None)


def test_database_service_local_mode_end_to_end(tmp_path: Path) -> None:
    db_path = tmp_path / "service_test.db"
    svc = DatabaseService(mode="local", db_path=db_path)
    status = svc.get_status()
    assert status["mode"] == "local"
    assert status["connected"] is True

    mig = svc.run_migrations()
    assert mig["is_up_to_date"] is True

    hid = svc.record_analysis_history(
        dataset_id="ds_1",
        dataset_name="Cửa hàng HCM",
        action_type="EXPORT_XLSX",
        export_format="XLSX",
        date_range="2025-01-01 → 2025-12-31",
        summary="Xuất Excel 8 sheet thành công",
    )
    assert hid.startswith("ah_")
    rows = svc.list_analysis_history("ds_1")
    assert len(rows) == 1
    assert rows[0]["dataset_name"] == "Cửa hàng HCM"
    assert svc.list_analysis_history("other") == []


def test_sqlserver_repository_optional_integration() -> None:
    pytest.importorskip("sqlalchemy")
    pytest.importorskip("pyodbc")
    cfg = SQLServerConfig.from_env()
    if not cfg.is_configured:
        pytest.skip("SQL Server env vars not configured on this machine.")
    from src.database.sqlserver_repository import SQLServerDatasetRepository

    repo = SQLServerDatasetRepository(DatabaseConnectionManager(cfg))
    try:
        st = repo.connection_status(live_ping=True)
        assert st["connected"] is True
        mig = repo.ensure_schema()
        assert mig["is_up_to_date"] is True
    finally:
        repo.disconnect()

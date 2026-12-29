"""Database Service Layer separating Streamlit UI from Repository & SQL internals (Phase 9)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import LOCAL_DB_PATH, STORAGE_MODE
from src.database.connection import SQLServerConfig
from src.database.migrations import LocalMigrationRunner
from src.database.storage import LocalDatasetRepository, StorageError, get_repository
from src.database.validation import validate_analysis_history_entry, validate_identifier


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class DatabaseService:
    """High-level database façade used by UI pages without exposing SQL queries."""

    def __init__(self, mode: Optional[str] = None, db_path: Optional[Path] = None) -> None:
        self.mode = (mode or STORAGE_MODE).strip().lower()
        self.db_path = Path(db_path or LOCAL_DB_PATH)
        self.repo = get_repository(self.mode) if db_path is None else LocalDatasetRepository(db_path=self.db_path)

    def get_status(self, live_ping: bool = False) -> Dict[str, Any]:
        """Return safe, secret-free database diagnostics for UI display."""
        if self.mode == "sql_server":
            st = self.repo.connection_status(live_ping=live_ping)  # type: ignore[attr-defined]
            return st
        cfg = SQLServerConfig.from_env()
        mig = LocalMigrationRunner(self.db_path).status()
        return {
            "mode": "local",
            "connected": True,
            "configured": True,
            "db_path": str(self.db_path.name),
            "sqlserver_env_configured": cfg.is_configured,
            "migration": mig,
            "status_note": "Đang hoạt động ở Local Mode (SQLite + CSV cục bộ, không cần SQL Server).",
            "last_error": None,
        }

    def run_migrations(self) -> Dict[str, Any]:
        """Execute pending schema migrations safely without dropping existing data."""
        if self.mode == "sql_server":
            return self.repo.ensure_schema()  # type: ignore[attr-defined]
        runner = LocalMigrationRunner(self.db_path)
        applied_now = runner.run_pending()
        st = runner.status()
        st["applied_now"] = applied_now
        return st

    def test_connection(self) -> Dict[str, Any]:
        return self.get_status(live_ping=True)

    def disconnect(self) -> None:
        if self.mode == "sql_server" and hasattr(self.repo, "disconnect"):
            self.repo.disconnect()  # type: ignore[attr-defined]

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
        """Persist unified AnalysisHistory row in either SQL Server or Local SQLite."""
        validate_analysis_history_entry(dataset_id=dataset_id, action_type=action_type, summary=summary)
        if self.mode == "sql_server" and hasattr(self.repo, "record_analysis_history"):
            return self.repo.record_analysis_history(  # type: ignore[attr-defined]
                dataset_id=dataset_id,
                dataset_name=dataset_name,
                action_type=action_type,
                summary=summary,
                export_format=export_format,
                date_range=date_range,
                details=details,
            )

        LocalMigrationRunner(self.db_path).run_pending()
        history_id = f"ah_{uuid.uuid4().hex[:10]}"
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO analysis_history (
                    history_id, dataset_id, dataset_name, action_type,
                    export_format, date_range, summary, details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    history_id,
                    dataset_id,
                    dataset_name[:255],
                    action_type,
                    export_format,
                    date_range,
                    summary[:1000],
                    json.dumps(details or {}, ensure_ascii=False),
                    _utc_now_iso(),
                ),
            )
        return history_id

    def list_analysis_history(self, dataset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        if self.mode == "sql_server" and hasattr(self.repo, "list_analysis_history"):
            return self.repo.list_analysis_history(dataset_id=dataset_id)  # type: ignore[attr-defined]

        LocalMigrationRunner(self.db_path).run_pending()
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            if dataset_id:
                validate_identifier(dataset_id, "dataset_id")
                rows = conn.execute(
                    "SELECT * FROM analysis_history WHERE dataset_id = ? ORDER BY created_at DESC",
                    (dataset_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM analysis_history ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def list_datasets_safe(self) -> tuple[List[Any], Optional[str]]:
        try:
            return self.repo.list_datasets(), None
        except StorageError as exc:
            return [], str(exc)

"""SQLite history log for generated Reports & Exports (Phase 8)."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import LOCAL_DB_PATH


class ReportHistoryStore:
    """Persists report export metadata without storing duplicate large binaries."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or LOCAL_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS report_history (
                    export_id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    dataset_name TEXT NOT NULL,
                    export_format TEXT NOT NULL,
                    date_range TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def record_export(
        self,
        *,
        dataset_id: str,
        dataset_name: str,
        export_format: str,
        date_range: str,
        summary: str,
    ) -> str:
        export_id = f"exp_{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO report_history (
                    export_id, dataset_id, dataset_name, export_format, date_range, summary, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (export_id, dataset_id, dataset_name, export_format, date_range, summary, now),
            )
        return export_id

    def list_exports(self, dataset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if dataset_id:
                rows = conn.execute(
                    "SELECT * FROM report_history WHERE dataset_id = ? ORDER BY created_at DESC",
                    (dataset_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM report_history ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

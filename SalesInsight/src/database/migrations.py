"""Controlled, idempotent, non-destructive schema migrations for Local SQLite & SQL Server (Phase 9)."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.database.orm_models import build_orm_models


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class MigrationStep:
    version: str
    description: str


MIGRATION_STEPS: List[MigrationStep] = [
    MigrationStep("v001_initial_schema", "Create core Datasets, ETL, Forecast, Evaluation & AnalysisHistory tables"),
    MigrationStep("v002_phase6_eval_columns", "Add non-destructive Phase 6 evaluation columns (sMAPE, Bias, 5D selection)"),
    MigrationStep("v003_analysis_history_indexes", "Ensure composite indexes on AnalysisHistory & ForecastRuns"),
]


class LocalMigrationRunner:
    """Applies additive, data-preserving migrations on Local SQLite databases."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _ensure_tracking_table(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )

    def get_applied_versions(self) -> List[str]:
        with self._connect() as conn:
            self._ensure_tracking_table(conn)
            rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version ASC").fetchall()
            return [str(r["version"]) for r in rows]

    def run_pending(self) -> List[str]:
        """Run all unapplied migrations safely without ever dropping existing data."""
        applied_now: List[str] = []
        with self._connect() as conn:
            self._ensure_tracking_table(conn)
            already = {
                str(r["version"])
                for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }

            for step in MIGRATION_STEPS:
                if step.version in already:
                    continue
                if step.version == "v001_initial_schema":
                    conn.executescript(
                        """
                        CREATE TABLE IF NOT EXISTS analysis_history (
                            history_id TEXT PRIMARY KEY,
                            dataset_id TEXT NOT NULL,
                            dataset_name TEXT NOT NULL,
                            action_type TEXT NOT NULL,
                            export_format TEXT,
                            date_range TEXT,
                            summary TEXT NOT NULL,
                            details_json TEXT NOT NULL DEFAULT '{}',
                            created_at TEXT NOT NULL
                        );
                        """
                    )
                elif step.version == "v002_phase6_eval_columns":
                    tbl_exists = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='model_evaluations'"
                    ).fetchone()
                    if tbl_exists:
                        existing_cols = {
                            r["name"] for r in conn.execute("PRAGMA table_info(model_evaluations)").fetchall()
                        }
                        for col_name, col_type in [
                            ("smape", "REAL"),
                            ("bias", "REAL"),
                            ("validation_period_start", "TEXT"),
                            ("validation_period_end", "TEXT"),
                            ("metric_flags_json", "TEXT NOT NULL DEFAULT '{}'"),
                            ("selection_scores_json", "TEXT NOT NULL DEFAULT '{}'"),
                            ("selection_rationale", "TEXT NOT NULL DEFAULT ''"),
                        ]:
                            if col_name not in existing_cols:
                                conn.execute(f"ALTER TABLE model_evaluations ADD COLUMN {col_name} {col_type}")
                elif step.version == "v003_analysis_history_indexes":
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS idx_analysis_history_ds ON analysis_history(dataset_id, created_at DESC)"
                    )
                    fc_exists = conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='forecast_runs'"
                    ).fetchone()
                    if fc_exists:
                        conn.execute(
                            "CREATE INDEX IF NOT EXISTS idx_fc_runs_dataset ON forecast_runs(dataset_id, created_at DESC)"
                        )

                conn.execute(
                    "INSERT INTO schema_migrations (version, description, checksum, applied_at) VALUES (?, ?, ?, ?)",
                    (step.version, step.description, _checksum(step.version + step.description), _utc_now_iso()),
                )
                applied_now.append(step.version)
        return applied_now

    def status(self) -> Dict[str, Any]:
        applied = self.get_applied_versions()
        pending = [s.version for s in MIGRATION_STEPS if s.version not in applied]
        return {
            "mode": "local",
            "applied_versions": applied,
            "pending_versions": pending,
            "is_up_to_date": len(pending) == 0,
            "latest_version": applied[-1] if applied else None,
        }


class SQLServerMigrationRunner:
    """Applies idempotent ORM schema creation & additive column checks on SQL Server."""

    def __init__(self, engine: Any) -> None:
        self.engine = engine

    def run_pending(self) -> List[str]:
        import sqlalchemy as sa

        base, models = build_orm_models()
        # create_all is strictly non-destructive (checkfirst=True by default)
        base.metadata.create_all(bind=self.engine, checkfirst=True)

        applied_now: List[str] = []
        mig_cls = models["SchemaMigrations"]
        with self.engine.begin() as conn:
            # Verify Phase 6 additive columns if ModelEvaluations existed from an earlier build
            insp = sa.inspect(conn)
            if insp.has_table("ModelEvaluations"):
                existing_cols = {c["name"] for c in insp.get_columns("ModelEvaluations")}
                additive = {
                    "smape": "FLOAT NULL",
                    "bias": "FLOAT NULL",
                    "validation_period_start": "VARCHAR(16) NULL",
                    "validation_period_end": "VARCHAR(16) NULL",
                    "metric_flags_json": "NVARCHAR(MAX) NOT NULL DEFAULT '{}'",
                    "selection_scores_json": "NVARCHAR(MAX) NOT NULL DEFAULT '{}'",
                    "selection_rationale": "NVARCHAR(MAX) NOT NULL DEFAULT ''",
                }
                for col_name, col_ddl in additive.items():
                    if col_name not in existing_cols:
                        conn.execute(sa.text(f"ALTER TABLE [ModelEvaluations] ADD [{col_name}] {col_ddl}"))

            existing_versions = {
                str(r[0])
                for r in conn.execute(sa.select(mig_cls.version)).fetchall()
            }
            for step in MIGRATION_STEPS:
                if step.version not in existing_versions:
                    conn.execute(
                        sa.insert(mig_cls).values(
                            version=step.version,
                            description=step.description,
                            checksum=_checksum(step.version + step.description),
                            applied_at=_utc_now_iso(),
                        )
                    )
                    applied_now.append(step.version)
        return applied_now

    def status(self) -> Dict[str, Any]:
        import sqlalchemy as sa

        _, models = build_orm_models()
        insp = sa.inspect(self.engine)
        if not insp.has_table("SchemaMigrations"):
            return {
                "mode": "sql_server",
                "applied_versions": [],
                "pending_versions": [s.version for s in MIGRATION_STEPS],
                "is_up_to_date": False,
                "latest_version": None,
            }
        mig_cls = models["SchemaMigrations"]
        with self.engine.connect() as conn:
            applied = [str(r[0]) for r in conn.execute(sa.select(mig_cls.version).order_by(mig_cls.version)).fetchall()]
        pending = [s.version for s in MIGRATION_STEPS if s.version not in applied]
        return {
            "mode": "sql_server",
            "applied_versions": applied,
            "pending_versions": pending,
            "is_up_to_date": len(pending) == 0,
            "latest_version": applied[-1] if applied else None,
        }

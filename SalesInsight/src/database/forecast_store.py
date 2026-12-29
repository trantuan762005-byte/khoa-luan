"""SQLite reproducibility store for Forecasting runs, evaluations & predictions (Phase 5).

Reuses LOCAL_DB_PATH alongside Phase 3 tables without altering existing schema.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import LOCAL_DB_PATH
from src.forecasting.pipeline import ForecastRunResult


class ForecastStore:
    """Stores immutable ForecastRunResult snapshots for full thesis reproducibility."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or LOCAL_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
                CREATE TABLE IF NOT EXISTS forecast_runs (
                    run_id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    dataset_name TEXT NOT NULL,
                    validation_method TEXT NOT NULL,
                    horizon INTEGER NOT NULL,
                    confidence_level REAL NOT NULL,
                    gap_strategy TEXT NOT NULL,
                    training_period_start TEXT NOT NULL,
                    training_period_end TEXT NOT NULL,
                    total_months INTEGER NOT NULL,
                    best_model_id TEXT,
                    best_model_name TEXT,
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS model_evaluations (
                    eval_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    skip_reason TEXT,
                    mae REAL,
                    rmse REAL,
                    wape REAL,
                    mape REAL,
                    smape REAL,
                    bias REAL,
                    validation_period_start TEXT,
                    validation_period_end TEXT,
                    metric_flags_json TEXT NOT NULL DEFAULT '{}',
                    selection_scores_json TEXT NOT NULL DEFAULT '{}',
                    selection_rationale TEXT NOT NULL DEFAULT '',
                    stability_score REAL,
                    composite_score REAL,
                    rank_order INTEGER,
                    is_recommended INTEGER NOT NULL DEFAULT 0,
                    folds INTEGER NOT NULL DEFAULT 0,
                    train_months INTEGER NOT NULL DEFAULT 0,
                    parameters_json TEXT NOT NULL DEFAULT '{}',
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    FOREIGN KEY (run_id) REFERENCES forecast_runs(run_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS forecast_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    step INTEGER,
                    target_period TEXT NOT NULL,
                    actual_revenue REAL,
                    predicted_revenue REAL NOT NULL,
                    lower_bound REAL,
                    upper_bound REAL,
                    residual REAL,
                    confidence_level REAL,
                    is_holdout INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (run_id) REFERENCES forecast_runs(run_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_fc_runs_dataset
                    ON forecast_runs(dataset_id, created_at DESC);
                """
            )
            # Safe idempotent migration for databases created in Phase 5
            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(model_evaluations)").fetchall()
            }
            migrations = [
                ("smape", "REAL"),
                ("bias", "REAL"),
                ("validation_period_start", "TEXT"),
                ("validation_period_end", "TEXT"),
                ("metric_flags_json", "TEXT NOT NULL DEFAULT '{}'"),
                ("selection_scores_json", "TEXT NOT NULL DEFAULT '{}'"),
                ("selection_rationale", "TEXT NOT NULL DEFAULT ''"),
            ]
            for col_name, col_type in migrations:
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE model_evaluations ADD COLUMN {col_name} {col_type}")

    def save_run(self, result: ForecastRunResult) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO forecast_runs (
                    run_id, dataset_id, dataset_name, validation_method, horizon,
                    confidence_level, gap_strategy, training_period_start, training_period_end,
                    total_months, best_model_id, best_model_name, warnings_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.run_id,
                    result.dataset_id,
                    result.dataset_name,
                    result.validation_method,
                    result.horizon,
                    result.confidence_level,
                    result.gap_strategy,
                    result.training_period_start,
                    result.training_period_end,
                    result.total_months,
                    result.best_model_id,
                    result.best_model_name,
                    json.dumps(result.warnings, ensure_ascii=False),
                    result.created_at,
                ),
            )
            conn.execute("DELETE FROM model_evaluations WHERE run_id = ?", (result.run_id,))
            conn.execute("DELETE FROM forecast_results WHERE run_id = ?", (result.run_id,))

            for e in result.evaluations:
                conn.execute(
                    """
                    INSERT INTO model_evaluations (
                        run_id, model_id, model_name, status, skip_reason,
                        mae, rmse, wape, mape, smape, bias,
                        validation_period_start, validation_period_end,
                        metric_flags_json, selection_scores_json, selection_rationale,
                        stability_score, composite_score,
                        rank_order, is_recommended, folds, train_months,
                        parameters_json, warnings_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        result.run_id,
                        e["model_id"],
                        e["model_name"],
                        e["status"],
                        e.get("skip_reason") or "",
                        e.get("mae"),
                        e.get("rmse"),
                        e.get("wape"),
                        e.get("mape"),
                        e.get("smape"),
                        e.get("bias"),
                        e.get("validation_period_start") or "",
                        e.get("validation_period_end") or "",
                        json.dumps(e.get("metric_flags") or {}, ensure_ascii=False),
                        json.dumps(e.get("selection_scores") or {}, ensure_ascii=False),
                        e.get("selection_rationale") or "",
                        e.get("stability_score"),
                        e.get("composite_score"),
                        e.get("rank_order"),
                        int(bool(e.get("is_recommended"))),
                        int(e.get("folds") or 0),
                        int(e.get("train_months") or 0),
                        json.dumps(e.get("parameters") or {}, ensure_ascii=False),
                        json.dumps(e.get("warnings") or [], ensure_ascii=False),
                    ),
                )

            for r in result.holdout_forecasts:
                conn.execute(
                    """
                    INSERT INTO forecast_results (
                        run_id, model_id, model_name, step, target_period,
                        actual_revenue, predicted_revenue, lower_bound, upper_bound,
                        residual, confidence_level, is_holdout
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        result.run_id,
                        r["model_id"],
                        r["model_name"],
                        None,
                        r["target_period"],
                        r.get("actual_revenue"),
                        r["predicted_revenue"],
                        r.get("lower_bound"),
                        r.get("upper_bound"),
                        r.get("residual"),
                        result.confidence_level,
                    ),
                )
            for r in result.future_forecasts:
                conn.execute(
                    """
                    INSERT INTO forecast_results (
                        run_id, model_id, model_name, step, target_period,
                        actual_revenue, predicted_revenue, lower_bound, upper_bound,
                        residual, confidence_level, is_holdout
                    ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, NULL, ?, 0)
                    """,
                    (
                        result.run_id,
                        r["model_id"],
                        r["model_name"],
                        r.get("step"),
                        r["target_period"],
                        r["predicted_revenue"],
                        r.get("lower_bound"),
                        r.get("upper_bound"),
                        r.get("confidence_level", result.confidence_level),
                    ),
                )

    def list_runs(self, dataset_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if dataset_id:
                rows = conn.execute(
                    "SELECT * FROM forecast_runs WHERE dataset_id = ? ORDER BY created_at DESC",
                    (dataset_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM forecast_runs ORDER BY created_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def load_run(self, run_id: str) -> Optional[ForecastRunResult]:
        with self._connect() as conn:
            run_row = conn.execute(
                "SELECT * FROM forecast_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if run_row is None:
                return None
            eval_rows = conn.execute(
                "SELECT * FROM model_evaluations WHERE run_id = ? ORDER BY COALESCE(rank_order, 999), model_name",
                (run_id,),
            ).fetchall()
            fc_rows = conn.execute(
                "SELECT * FROM forecast_results WHERE run_id = ? ORDER BY is_holdout DESC, model_id, target_period",
                (run_id,),
            ).fetchall()

        evaluations: List[Dict[str, Any]] = []
        for er in eval_rows:
            evaluations.append(
                {
                    "model_id": er["model_id"],
                    "model_name": er["model_name"],
                    "status": er["status"],
                    "skip_reason": er["skip_reason"],
                    "mae": er["mae"],
                    "rmse": er["rmse"],
                    "wape": er["wape"],
                    "mape": er["mape"],
                    "smape": er["smape"],
                    "bias": er["bias"],
                    "validation_period_start": er["validation_period_start"] or "",
                    "validation_period_end": er["validation_period_end"] or "",
                    "metric_flags": json.loads(er["metric_flags_json"] or "{}"),
                    "selection_scores": json.loads(er["selection_scores_json"] or "{}"),
                    "selection_rationale": er["selection_rationale"] or "",
                    "stability_score": er["stability_score"],
                    "composite_score": er["composite_score"],
                    "rank_order": er["rank_order"],
                    "is_recommended": bool(er["is_recommended"]),
                    "folds": int(er["folds"]),
                    "train_months": int(er["train_months"]),
                    "parameters": json.loads(er["parameters_json"] or "{}"),
                    "warnings": json.loads(er["warnings_json"] or "[]"),
                }
            )

        holdout_rows: List[Dict[str, Any]] = []
        future_rows: List[Dict[str, Any]] = []
        for fr in fc_rows:
            entry = {
                "model_id": fr["model_id"],
                "model_name": fr["model_name"],
                "step": fr["step"],
                "target_period": fr["target_period"],
                "actual_revenue": fr["actual_revenue"],
                "predicted_revenue": fr["predicted_revenue"],
                "lower_bound": fr["lower_bound"],
                "upper_bound": fr["upper_bound"],
                "residual": fr["residual"],
                "confidence_level": fr["confidence_level"],
                "is_holdout": bool(fr["is_holdout"]),
            }
            if entry["is_holdout"]:
                holdout_rows.append(entry)
            else:
                future_rows.append(entry)

        return ForecastRunResult(
            run_id=run_row["run_id"],
            dataset_id=run_row["dataset_id"],
            dataset_name=run_row["dataset_name"],
            created_at=run_row["created_at"],
            validation_method=run_row["validation_method"],
            horizon=int(run_row["horizon"]),
            confidence_level=float(run_row["confidence_level"]),
            gap_strategy=run_row["gap_strategy"],
            training_period_start=run_row["training_period_start"],
            training_period_end=run_row["training_period_end"],
            total_months=int(run_row["total_months"]),
            best_model_id=run_row["best_model_id"],
            best_model_name=run_row["best_model_name"],
            evaluations=evaluations,
            holdout_forecasts=holdout_rows,
            future_forecasts=future_rows,
            warnings=json.loads(run_row["warnings_json"] or "[]"),
        )

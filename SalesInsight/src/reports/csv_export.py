"""UTF-8-SIG CSV exporters for Excel-safe Vietnamese downloads (Phase 8)."""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Optional, Sequence


def build_csv_bytes(
    rows: Sequence[Dict[str, Any]],
    columns: Optional[Sequence[str]] = None,
) -> bytes:
    """Serialize row dicts into UTF-8-SIG CSV bytes with deterministic column order."""
    buf = io.StringIO()
    if columns is None:
        if rows:
            columns = list(rows[0].keys())
        else:
            columns = []
    writer = csv.DictWriter(buf, fieldnames=list(columns), extrasaction="ignore")
    if columns:
        writer.writeheader()
    for row in rows:
        clean = {k: ("" if row.get(k) is None else row.get(k)) for k in columns}
        writer.writerow(clean)
    return buf.getvalue().encode("utf-8-sig")


def build_forecast_csv_bytes(future_rows: Sequence[Dict[str, Any]]) -> bytes:
    cols = [
        "model_name",
        "step",
        "target_period",
        "predicted_revenue",
        "lower_bound",
        "upper_bound",
        "confidence_level",
    ]
    return build_csv_bytes(future_rows, columns=cols)


def build_monthly_revenue_csv_bytes(monthly_rows: Sequence[Dict[str, Any]]) -> bytes:
    cols = [
        "Period",
        "GrossRevenue",
        "ReturnValue",
        "NetRevenue",
        "Orders",
        "Quantity",
        "AOV",
        "GrowthPct",
    ]
    return build_csv_bytes(monthly_rows, columns=cols)


def build_product_performance_csv_bytes(product_rows: Sequence[Dict[str, Any]]) -> bytes:
    cols = [
        "Rank",
        "Product",
        "Category",
        "GrossRevenue",
        "ReturnValue",
        "NetRevenue",
        "Quantity",
        "Orders",
        "ContributionPct",
        "CumulativeSharePct",
        "RevenueDelta",
        "GrowthPct",
    ]
    return build_csv_bytes(product_rows, columns=cols)


def build_model_metrics_csv_bytes(evaluations: Sequence[Dict[str, Any]]) -> bytes:
    rows: List[Dict[str, Any]] = []
    for e in evaluations:
        sc = e.get("selection_scores") or {}
        rows.append(
            {
                "Model": e.get("model_name"),
                "Status": e.get("status"),
                "MAE": e.get("mae"),
                "RMSE": e.get("rmse"),
                "WAPE_pct": e.get("wape"),
                "MAPE_pct": e.get("mape") if e.get("mape") is not None else "N/A",
                "sMAPE_pct": e.get("smape"),
                "Bias": e.get("bias"),
                "Stability": e.get("stability_score"),
                "Accuracy_Score": sc.get("accuracy"),
                "Suitability_Score": sc.get("data_suitability"),
                "Consistency_Score": sc.get("forecast_consistency"),
                "Composite_Score": e.get("composite_score"),
                "Ranking": e.get("rank_order"),
                "Folds": e.get("folds"),
                "Validation_Start": e.get("validation_period_start"),
                "Validation_End": e.get("validation_period_end"),
                "Note": e.get("skip_reason") or "",
            }
        )
    cols = [
        "Model", "Status", "MAE", "RMSE", "WAPE_pct", "MAPE_pct", "sMAPE_pct",
        "Bias", "Stability", "Accuracy_Score", "Suitability_Score", "Consistency_Score",
        "Composite_Score", "Ranking", "Folds", "Validation_Start", "Validation_End", "Note",
    ]
    return build_csv_bytes(rows, columns=cols)

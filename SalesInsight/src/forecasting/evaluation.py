"""Forecast Evaluation Metrics, Fairness Checks & 5-Dimension Selection (Phase 6).

Metrics implemented:
    - MAE   = mean(|y_t - yhat_t|)
    - RMSE  = sqrt(mean((y_t - yhat_t)^2))
    - WAPE  = sum(|y_t - yhat_t|) / sum(|y_t|) * 100
              (returns None if sum(|y_t|) == 0)
    - MAPE  = mean(|(y_t - yhat_t) / y_t|) * 100
              (returns None when ANY y_t == 0 OR ANY y_t < 0 to prevent invalid distortion)
    - sMAPE = mean(2 * |y_t - yhat_t| / (|y_t| + |yhat_t|)) * 100
              (0.0 when both y_t == 0 and yhat_t == 0)
    - Bias  = mean(y_t - yhat_t)  (positive = under-forecast, negative = over-forecast)

5-Dimension Model Selection (all scored 0..100, higher = better):
    1. Accuracy             (weight 0.40): normalized WAPE, RMSE, and sMAPE
    2. Stability            (weight 0.20): consistency of WAPE across validation folds
    3. Complexity           (weight 0.12): parsimony / interpretability relative to sample size
    4. Data Suitability     (weight 0.15): match with series length, seasonality & non-negativity
    5. Forecast Consistency (weight 0.13): absence of erratic spikes or illogical negative forecasts
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

METRIC_DEFINITIONS: List[Dict[str, str]] = [
    {
        "id": "mae",
        "name": "MAE (Mean Absolute Error)",
        "formula": "mean(|y_t - ŷ_t|)",
        "unit": "Đơn vị doanh thu",
        "meaning": "Sai số tuyệt đối trung bình mỗi tháng. Dễ hiểu nhất đối với nhà quản lý vì cùng đơn vị với doanh thu.",
        "edge_rule": "Hoạt động ổn định cả khi doanh thu bằng 0 hoặc âm.",
    },
    {
        "id": "rmse",
        "name": "RMSE (Root Mean Squared Error)",
        "formula": "sqrt(mean((y_t - ŷ_t)²))",
        "unit": "Đơn vị doanh thu",
        "meaning": "Phạt mạnh hơn các sai số lớn đột biến so với MAE. Hữu ích khi doanh nghiệp muốn tránh lệch lớn vào tháng cao điểm.",
        "edge_rule": "Hoạt động ổn định với mọi giá trị hữu hạn.",
    },
    {
        "id": "wape",
        "name": "WAPE (Weighted Absolute Percentage Error)",
        "formula": "sum(|y_t - ŷ_t|) / sum(|y_t|) × 100",
        "unit": "%",
        "meaning": "Chỉ số sai số phần trăm tổng thể có trọng số theo quy mô doanh thu, ổn định hơn MAPE khi có tháng nhỏ hoặc bằng 0.",
        "edge_rule": "Không xác định (N/A) nếu tổng |doanh thu thực tế| = 0.",
    },
    {
        "id": "mape",
        "name": "MAPE (Mean Absolute Percentage Error)",
        "formula": "mean(|(y_t - ŷ_t) / y_t|) × 100",
        "unit": "%",
        "meaning": "Phần trăm sai số trung bình từng tháng. Chỉ phù hợp khi toàn bộ doanh thu thực tế dương nghiêm ngặt.",
        "edge_rule": "Tự động tắt (N/A) khi tồn tại giá trị thực tế = 0 hoặc < 0 (do hoàn trả).",
    },
    {
        "id": "smape",
        "name": "sMAPE (Symmetric Mean Absolute Percentage Error)",
        "formula": "mean(2·|y_t - ŷ_t| / (|y_t| + |ŷ_t|)) × 100",
        "unit": "%",
        "meaning": "Sai số phần trăm đối xứng bị chặn trong [0%, 200%], xử lý tốt khi một số tháng có doanh thu = 0.",
        "edge_rule": "Cặp (0, 0) được tính là 0% sai số. Cần lưu ý diễn giải nếu doanh thu hoặc dự báo mang dấu âm.",
    },
]

# Intrinsic parsimony / simplicity base scores (higher = simpler & more interpretable)
MODEL_SIMPLICITY_SCORE: Dict[str, float] = {
    "naive": 100.0,
    "moving_average": 90.0,
    "ses": 80.0,
    "holt_linear": 68.0,
    "arima": 52.0,
    "holt_winters": 42.0,
    "sarima": 32.0,
}

SELECTION_WEIGHTS: Dict[str, float] = {
    "accuracy": 0.40,
    "stability": 0.20,
    "complexity": 0.12,
    "data_suitability": 0.15,
    "forecast_consistency": 0.13,
}


def compute_error_metrics(
    actuals: Sequence[float],
    predictions: Sequence[float],
    *,
    include_extended: bool = False,
) -> Dict[str, Any]:
    """Compute MAE, RMSE, WAPE, conditional MAPE, and optionally sMAPE/Bias/edge flags.

    When `include_extended=False` (default), preserves the exact Phase 5 return keys
    `{mae, rmse, wape, mape, n_obs}` for full backward compatibility.
    """
    pairs = [(float(a), float(p)) for a, p in zip(actuals, predictions)]
    if not pairs:
        base: Dict[str, Any] = {"mae": None, "rmse": None, "wape": None, "mape": None, "n_obs": 0}
        if include_extended:
            base.update(
                {
                    "smape": None,
                    "bias": None,
                    "has_zero_actual": False,
                    "has_zero_total_actual": True,
                    "has_negative_actual": False,
                    "has_negative_prediction": False,
                    "mape_disabled_reason": "NO_VALIDATION_DATA",
                    "wape_disabled_reason": "NO_VALIDATION_DATA",
                    "metric_warnings": ["Không có cặp Actual/Predicted để tính chỉ số."],
                }
            )
        return base

    abs_errors = [abs(a - p) for a, p in pairs]
    sq_errors = [(a - p) ** 2 for a, p in pairs]
    signed_errors = [a - p for a, p in pairs]

    mae = sum(abs_errors) / len(pairs)
    rmse = math.sqrt(sum(sq_errors) / len(pairs))
    bias = sum(signed_errors) / len(pairs)

    has_zero_actual = any(abs(a) <= 1e-12 for a, _ in pairs)
    has_negative_actual = any(a < -1e-12 for a, _ in pairs)
    has_negative_prediction = any(p < -1e-12 for _, p in pairs)

    denom_wape = sum(abs(a) for a, _ in pairs)
    has_zero_total_actual = denom_wape <= 1e-12
    wape: Optional[float] = None if has_zero_total_actual else (sum(abs_errors) / denom_wape) * 100.0
    wape_reason = "Tổng doanh thu thực tế bằng 0." if has_zero_total_actual else ""

    mape_reason = ""
    if has_zero_actual:
        mape = None
        mape_reason = "Dữ liệu kiểm định có giá trị thực tế bằng 0 (tránh chia cho 0)."
    elif has_negative_actual:
        mape = None
        mape_reason = "Dữ liệu kiểm định có giá trị âm do hoàn trả (MAPE dễ bị sai lệch diễn giải)."
    else:
        mape = (sum(abs((a - p) / a) for a, p in pairs) / len(pairs)) * 100.0

    # Symmetric MAPE (handles single zero safely; 0 vs 0 => 0% error)
    smape_terms: List[float] = []
    for a, p in pairs:
        denom = abs(a) + abs(p)
        if denom <= 1e-12:
            smape_terms.append(0.0)
        else:
            smape_terms.append((2.0 * abs(a - p) / denom) * 100.0)
    smape = sum(smape_terms) / len(smape_terms)

    result: Dict[str, Any] = {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "wape": round(wape, 2) if wape is not None else None,
        "mape": round(mape, 2) if mape is not None else None,
        "n_obs": len(pairs),
    }

    if include_extended:
        warnings: List[str] = []
        if has_zero_total_actual:
            warnings.append("Tổng doanh thu thực tế bằng 0 nên WAPE không xác định (N/A).")
        if has_zero_actual:
            warnings.append("Tồn tại tháng doanh thu thực tế bằng 0 nên MAPE đã tắt (N/A).")
        if has_negative_actual:
            warnings.append("Tồn tại doanh thu thực tế âm do hoàn trả; ưu tiên dùng MAE, RMSE, WAPE.")
        if has_negative_prediction:
            warnings.append("Mô hình sinh giá trị dự báo âm; cần kiểm tra tính hợp lý nghiệp vụ.")

        result.update(
            {
                "smape": round(smape, 2),
                "bias": round(bias, 2),
                "has_zero_actual": has_zero_actual,
                "has_zero_total_actual": has_zero_total_actual,
                "has_negative_actual": has_negative_actual,
                "has_negative_prediction": has_negative_prediction,
                "mape_disabled_reason": mape_reason,
                "wape_disabled_reason": wape_reason,
                "metric_warnings": warnings,
            }
        )
    return result


def _min_max_norm(values: List[Optional[float]]) -> List[float]:
    valid = [v for v in values if v is not None]
    if not valid:
        return [0.0] * len(values)
    lo, hi = min(valid), max(valid)
    span = hi - lo
    if span <= 1e-12:
        return [0.0 if v is not None else 1.0 for v in values]
    return [((v - lo) / span) if v is not None else 1.0 for v in values]


def compute_consistency_score(
    future_preds: Sequence[float],
    historical_values: Sequence[float],
) -> Tuple[float, List[str]]:
    """Score Forecast Consistency (0..100) checking negativity and extreme jumps."""
    if not future_preds:
        return 75.0, []

    warnings: List[str] = []
    score = 100.0
    hist = [float(v) for v in historical_values if v is not None and math.isfinite(float(v))]
    preds = [float(v) for v in future_preds if v is not None]

    if not preds or any(not math.isfinite(v) for v in preds):
        return 0.0, ["Dự báo chứa giá trị không hữu hạn (NaN/Inf)."]

    hist_non_neg = bool(hist) and all(v >= 0 for v in hist)
    if hist_non_neg and any(p < 0 for p in preds):
        score -= 40.0
        warnings.append("Dự báo âm dù doanh thu lịch sử không âm.")

    if hist:
        hist_max = max(abs(v) for v in hist)
        hist_mean = sum(hist) / len(hist)
        if hist_max > 1e-9 and any(abs(p) > hist_max * 2.5 for p in preds):
            score -= 30.0
            warnings.append("Dự báo vượt quá 2.5× đỉnh lịch sử (nguy cơ bùng nổ bất thường).")
        # Penalize erratic step-to-step swings exceeding 100% of historical mean
        if len(preds) >= 2 and abs(hist_mean) > 1e-9:
            max_jump = max(abs(preds[i] - preds[i - 1]) for i in range(1, len(preds)))
            if max_jump > abs(hist_mean) * 0.9:
                score -= 20.0
                warnings.append("Biên độ dao động giữa các tháng dự báo quá lớn.")

    return round(max(0.0, min(100.0, score)), 1), warnings


def compute_data_suitability_score(
    model_id: str,
    train_months: int,
    has_negatives: bool = False,
    has_strong_seasonality: Optional[bool] = None,
) -> float:
    """Score how well a model matches the dataset length & statistical characteristics."""
    score = 70.0
    if model_id in ("holt_winters", "sarima"):
        if train_months >= 36:
            score = 92.0
        elif train_months >= 24:
            score = 84.0
        else:
            score = 25.0
        if has_strong_seasonality is True:
            score = min(100.0, score + 8.0)
        elif has_strong_seasonality is False:
            score = max(35.0, score - 22.0)
        if has_negatives and model_id == "holt_winters":
            score = max(40.0, score - 10.0)
    elif model_id in ("holt_linear", "arima"):
        score = 88.0 if train_months >= 18 else (78.0 if train_months >= 12 else 30.0)
        if has_strong_seasonality is True:
            score = max(55.0, score - 10.0)
    elif model_id == "ses":
        score = 82.0 if train_months < 18 else 72.0
    elif model_id in ("naive", "moving_average"):
        score = 85.0 if train_months < 12 else 65.0
    return round(score, 1)


def check_comparability(evaluations: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Verify whether evaluated models were tested on identical validation fold counts."""
    successful = [e for e in evaluations if e.get("status") == "SUCCESS" and (e.get("folds") or 0) > 0]
    if len(successful) <= 1:
        return {
            "all_comparable": True,
            "reference_folds": successful[0]["folds"] if successful else 0,
            "non_comparable_models": [],
            "note": "Cần tối thiểu 2 mô hình có kiểm định để đối chiếu tính công bằng.",
        }
    fold_counts = [int(e["folds"]) for e in successful]
    target_folds = max(set(fold_counts), key=fold_counts.count)
    diff_models = [e["model_name"] for e in successful if int(e["folds"]) != target_folds]
    if not diff_models:
        return {
            "all_comparable": True,
            "reference_folds": target_folds,
            "non_comparable_models": [],
            "note": f"Công bằng: tất cả {len(successful)} mô hình đều kiểm định trên cùng {target_folds} cửa sổ thời gian.",
        }
    return {
        "all_comparable": False,
        "reference_folds": target_folds,
        "non_comparable_models": diff_models,
        "note": (
            f"Cảnh báo: {', '.join(diff_models)} có số cửa sổ kiểm định khác chuẩn {target_folds} folds "
            "(thường do yêu cầu độ dài huấn luyện tối thiểu khác nhau)."
        ),
    }


def _build_selection_rationale(entry: Dict[str, Any], runner_up: Optional[Dict[str, Any]]) -> str:
    scores = entry.get("selection_scores") or {}
    parts = [
        f"Mô hình {entry['model_name']} được khuyến nghị vì đạt điểm tổng hợp cao nhất "
        f"({entry.get('composite_score', 0):.3f}, càng thấp càng tốt)."
    ]
    metric_bits = []
    if entry.get("wape") is not None:
        metric_bits.append(f"WAPE = {entry['wape']:.2f}%")
    if entry.get("rmse") is not None:
        metric_bits.append(f"RMSE = {entry['rmse']:,.2f}")
    if entry.get("mae") is not None:
        metric_bits.append(f"MAE = {entry['mae']:,.2f}")
    if entry.get("smape") is not None:
        metric_bits.append(f"sMAPE = {entry['smape']:.2f}%")
    if metric_bits:
        parts.append("Chỉ số kiểm định: " + ", ".join(metric_bits) + ".")

    if scores:
        parts.append(
            "Điểm 5 tiêu chí (0–100): "
            f"Accuracy {scores.get('accuracy', 0):.0f}, "
            f"Stability {scores.get('stability', 0):.0f}, "
            f"Complexity {scores.get('complexity', 0):.0f}, "
            f"Suitability {scores.get('data_suitability', 0):.0f}, "
            f"Consistency {scores.get('forecast_consistency', 0):.0f}."
        )
    if runner_up is not None and runner_up.get("wape") is not None and entry.get("wape") is not None:
        diff_w = runner_up["wape"] - entry["wape"]
        if diff_w > 0:
            parts.append(
                f"So với hạng 2 ({runner_up['model_name']}), mô hình giảm {diff_w:.2f} điểm % WAPE và cân bằng tốt hơn giữa độ chính xác & độ ổn định."
            )
    return " ".join(parts)


def rank_evaluated_models(
    evaluations: List[Dict[str, Any]],
    *,
    future_by_model: Optional[Dict[str, Sequence[float]]] = None,
    historical_values: Optional[Sequence[float]] = None,
    has_negatives: bool = False,
    has_strong_seasonality: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """Assign 5-dimension scores, composite_score (lower is better), rank_order, and rationale."""
    successful = [e for e in evaluations if e.get("status") == "SUCCESS" and e.get("rmse") is not None]
    if not successful:
        for e in evaluations:
            e["composite_score"] = None
            e["rank_order"] = None
            e["is_recommended"] = False
            e["selection_scores"] = {}
            e["selection_rationale"] = ""
        return evaluations

    wape_norm = _min_max_norm([e.get("wape") for e in successful])
    rmse_norm = _min_max_norm([e.get("rmse") for e in successful])
    smape_norm = _min_max_norm([e.get("smape") for e in successful])
    stab_norm = _min_max_norm([e.get("stability_score") for e in successful])
    has_stability = any(e.get("stability_score") is not None for e in successful)
    has_smape = any(e.get("smape") is not None for e in successful)

    for idx, entry in enumerate(successful):
        # 1. Accuracy (0..100, higher is better)
        if has_smape:
            acc_loss = 0.45 * wape_norm[idx] + 0.35 * rmse_norm[idx] + 0.20 * smape_norm[idx]
        else:
            acc_loss = 0.55 * wape_norm[idx] + 0.45 * rmse_norm[idx]
        acc_score = round((1.0 - acc_loss) * 100.0, 1)

        # 2. Stability (0..100)
        if has_stability and entry.get("stability_score") is not None:
            stab_score = round((1.0 - stab_norm[idx]) * 100.0, 1)
        else:
            stab_score = 70.0  # neutral when only 1 holdout window

        # 3. Complexity / Parsimony (0..100)
        comp_score = MODEL_SIMPLICITY_SCORE.get(str(entry.get("model_id", "")), 60.0)

        # 4. Data Suitability (0..100)
        suit_score = compute_data_suitability_score(
            str(entry.get("model_id", "")),
            int(entry.get("train_months") or 0),
            has_negatives=has_negatives,
            has_strong_seasonality=has_strong_seasonality,
        )

        # 5. Forecast Consistency (0..100)
        preds = (future_by_model or {}).get(str(entry.get("model_id", "")), [])
        cons_score, cons_warns = compute_consistency_score(preds, historical_values or [])
        if cons_warns:
            existing_w = list(entry.get("warnings") or [])
            for w in cons_warns:
                if w not in existing_w:
                    existing_w.append(w)
            entry["warnings"] = existing_w

        scores_5d = {
            "accuracy": acc_score,
            "stability": stab_score,
            "complexity": comp_score,
            "data_suitability": suit_score,
            "forecast_consistency": cons_score,
        }
        weighted_quality = sum(scores_5d[k] * SELECTION_WEIGHTS[k] for k in SELECTION_WEIGHTS)
        # Preserve convention: composite_score lower = better (0.000 = perfect 100)
        entry["composite_score"] = round(1.0 - (weighted_quality / 100.0), 4)
        entry["selection_scores"] = scores_5d

    ordered = sorted(
        successful,
        key=lambda e: (
            e["composite_score"] if e["composite_score"] is not None else 999.0,
            e.get("rmse") if e.get("rmse") is not None else float("inf"),
        ),
    )
    runner_up = ordered[1] if len(ordered) >= 2 else None
    for rank_idx, entry in enumerate(ordered, start=1):
        entry["rank_order"] = rank_idx
        entry["is_recommended"] = rank_idx == 1
        entry["selection_rationale"] = _build_selection_rationale(entry, runner_up if rank_idx == 1 else None)

    for e in evaluations:
        if e not in successful:
            e["composite_score"] = None
            e["rank_order"] = None
            e["is_recommended"] = False
            e["selection_scores"] = {}
            e["selection_rationale"] = ""

    return sorted(
        evaluations,
        key=lambda e: (
            0 if e.get("rank_order") is not None else 1,
            e.get("rank_order") or 999,
            str(e.get("model_name", "")),
        ),
    )

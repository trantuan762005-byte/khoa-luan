"""Monthly Net Revenue time series construction & missing-month diagnostics (Phase 5).

Guarantees:
    - Uses Net Revenue excluding cancelled invoices (reuses Phase 4 masks).
    - Strictly sorted chronologically with zero duplicate months.
    - Distinguishes missing calendar months (no data records) from explicit
      zero-transaction months (records exist whose Net Revenue nets to 0).
    - NEVER silently fills missing months with 0 without explicit user selection.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from src.analytics.data_access import split_revenue_masks

GAP_STRATEGIES: Dict[str, str] = {
    "keep_missing": "Giữ nguyên tháng thiếu (Cảnh báo & tạm dừng nếu có khoảng trống)",
    "zero_confirmed": "Điền 0 — Đã xác nhận cửa hàng không phát sinh doanh thu",
    "linear_interp": "Nội suy tuyến tính (Linear Interpolation) cho tháng thiếu dữ liệu",
    "ffill": "Lặp giá trị tháng liền trước (Forward Fill)",
}


@dataclass
class MonthlySeriesResult:
    """Prepared monthly Net Revenue series accompanied by data quality diagnostics."""

    series_df: Any  # columns: MonthStart, Period, NetRevenue, RecordCount, IsMissing, IsZeroTransaction, WasFilled, FillMethod
    raw_month_count: int = 0
    total_calendar_months: int = 0
    missing_months: List[str] = field(default_factory=list)
    zero_transaction_months: List[str] = field(default_factory=list)
    duplicate_month_keys_resolved: int = 0
    has_zeros: bool = False
    has_negatives: bool = False
    gap_strategy: str = "keep_missing"
    date_start: Optional[str] = None
    date_end: Optional[str] = None
    ready_for_forecasting: bool = False
    readiness_warnings: List[str] = field(default_factory=list)

    def summary_dict(self) -> Dict[str, Any]:
        return {
            "raw_month_count": self.raw_month_count,
            "total_calendar_months": self.total_calendar_months,
            "missing_months": list(self.missing_months),
            "zero_transaction_months": list(self.zero_transaction_months),
            "has_zeros": self.has_zeros,
            "has_negatives": self.has_negatives,
            "gap_strategy": self.gap_strategy,
            "date_start": self.date_start,
            "date_end": self.date_end,
            "ready_for_forecasting": self.ready_for_forecasting,
            "readiness_warnings": list(self.readiness_warnings),
        }


def build_monthly_revenue_series(
    processed_df: Any,
    gap_strategy: str = "keep_missing",
) -> MonthlySeriesResult:
    """Aggregate Net Revenue monthly with strict chronological order and gap transparency."""
    import pandas as pd

    if gap_strategy not in GAP_STRATEGIES:
        raise ValueError(f"Unsupported gap_strategy: {gap_strategy}")

    empty_df = pd.DataFrame(
        columns=[
            "MonthStart",
            "Period",
            "NetRevenue",
            "RecordCount",
            "IsMissing",
            "IsZeroTransaction",
            "WasFilled",
            "FillMethod",
        ]
    )
    if processed_df is None or len(processed_df) == 0 or "InvoiceDate" not in processed_df.columns:
        return MonthlySeriesResult(
            series_df=empty_df,
            gap_strategy=gap_strategy,
            ready_for_forecasting=False,
            readiness_warnings=["Không có dữ liệu hợp lệ có cột InvoiceDate để tổng hợp theo tháng."],
        )

    work = processed_df[processed_df["InvoiceDate"].notna()].copy()
    if len(work) == 0:
        return MonthlySeriesResult(
            series_df=empty_df,
            gap_strategy=gap_strategy,
            ready_for_forecasting=False,
            readiness_warnings=["Toàn bộ dòng dữ liệu thiếu InvoiceDate hợp lệ."],
        )

    sale_mask, return_mask, cancelled_mask = split_revenue_masks(work)
    work = work.assign(__is_sale=sale_mask, __is_return=return_mask, __is_cancelled=cancelled_mask)
    work = work.loc[~work["__is_cancelled"]].copy()
    if len(work) == 0:
        return MonthlySeriesResult(
            series_df=empty_df,
            gap_strategy=gap_strategy,
            ready_for_forecasting=False,
            readiness_warnings=["Tất cả giao dịch đều là đơn hủy nên không có doanh thu để dự báo."],
        )

    work["__net"] = (
        work["LineRevenue"].where(work["__is_sale"], 0.0).clip(lower=0.0)
        - work["LineRevenue"].where(work["__is_return"], 0.0).abs()
    )
    work["MonthStart"] = pd.to_datetime(work["InvoiceDate"]).dt.to_period("M").dt.to_timestamp()

    grouped = (
        work.groupby("MonthStart", as_index=False, sort=True)
        .agg(NetRevenue=("__net", "sum"), RecordCount=("__net", "count"))
        .sort_values("MonthStart")
        .reset_index(drop=True)
    )
    # Guarantee zero duplicate months
    dup_count = int(grouped["MonthStart"].duplicated().sum())
    if dup_count > 0:
        grouped = (
            grouped.groupby("MonthStart", as_index=False, sort=True)
            .agg(NetRevenue=("NetRevenue", "sum"), RecordCount=("RecordCount", "sum"))
        )

    full_idx = pd.date_range(
        start=grouped["MonthStart"].min(),
        end=grouped["MonthStart"].max(),
        freq="MS",
    )
    merged = pd.DataFrame({"MonthStart": full_idx}).merge(grouped, on="MonthStart", how="left")
    merged["Period"] = merged["MonthStart"].dt.strftime("%Y-%m")
    merged["IsMissing"] = merged["RecordCount"].isna()
    merged["RecordCount"] = merged["RecordCount"].fillna(0).astype(int)
    merged["IsZeroTransaction"] = (~merged["IsMissing"]) & (merged["NetRevenue"].fillna(0.0) == 0.0)
    merged["WasFilled"] = False
    merged["FillMethod"] = "ACTUAL"

    missing_months = merged.loc[merged["IsMissing"], "Period"].tolist()
    zero_tx_months = merged.loc[merged["IsZeroTransaction"], "Period"].tolist()

    # Apply ONLY explicit user-selected gap strategy (never silent zero fill!)
    if missing_months:
        if gap_strategy == "zero_confirmed":
            merged.loc[merged["IsMissing"], "NetRevenue"] = 0.0
            merged.loc[merged["IsMissing"], "WasFilled"] = True
            merged.loc[merged["IsMissing"], "FillMethod"] = "ZERO_CONFIRMED"
        elif gap_strategy == "linear_interp":
            merged["NetRevenue"] = merged["NetRevenue"].interpolate(method="linear").bfill().ffill()
            merged.loc[merged["IsMissing"], "WasFilled"] = True
            merged.loc[merged["IsMissing"], "FillMethod"] = "LINEAR_INTERP"
        elif gap_strategy == "ffill":
            merged["NetRevenue"] = merged["NetRevenue"].ffill().bfill()
            merged.loc[merged["IsMissing"], "WasFilled"] = True
            merged.loc[merged["IsMissing"], "FillMethod"] = "FFILL"
        # keep_missing leaves NaN intentionally!

    merged["NetRevenue"] = merged["NetRevenue"].round(2)

    warnings: List[str] = []
    unresolved_gaps = bool(merged["NetRevenue"].isna().any())
    if missing_months:
        if unresolved_gaps:
            warnings.append(
                f"Phát hiện {len(missing_months)} tháng bị thiếu dữ liệu ({', '.join(missing_months[:6])}). "
                "Hệ thống KHÔNG tự điền 0 — hãy chọn phương án xử lý có căn cứ trước khi huấn luyện."
            )
        else:
            warnings.append(
                f"Đã xử lý {len(missing_months)} tháng thiếu dữ liệu ({', '.join(missing_months[:6])}) "
                f"theo phương pháp '{gap_strategy}'."
            )

    if zero_tx_months:
        warnings.append(
            f"Có {len(zero_tx_months)} tháng có giao dịch nhưng Net Revenue = 0 "
            f"({', '.join(zero_tx_months[:6])}). Chỉ số MAPE sẽ hiển thị N/A để tránh chia cho 0."
        )

    valid_vals = merged["NetRevenue"].dropna()
    has_zeros = bool((valid_vals == 0).any())
    has_negatives = bool((valid_vals < 0).any())
    n_total = len(merged)

    if has_negatives:
        warnings.append(
            "Có tháng có Net Revenue âm (giá trị hoàn trả vượt doanh thu bán). "
            "Các biến thể Holt-Winters nhân tính (multiplicative) sẽ tự động chuyển sang cộng tính (additive)."
        )

    if n_total < 6:
        warnings.append(
            f"Chuỗi chỉ có {n_total} tháng (< 6 tháng tối thiểu). Không đủ dữ liệu để dự báo đáng tin cậy."
        )
    elif n_total < 12:
        warnings.append(
            f"Chuỗi có {n_total} tháng: chỉ phù hợp Naive, Moving Average, SES. "
            "Cần ≥ 12 tháng cho Holt's Linear / ARIMA và ≥ 24 tháng cho Holt-Winters / SARIMA."
        )
    elif n_total < 24:
        warnings.append(
            f"Chuỗi có {n_total} tháng (< 24 tháng): Holt-Winters và SARIMA (mùa vụ s=12) chưa đủ 2 chu kỳ để ước lượng đáng tin cậy."
        )

    ready = (not unresolved_gaps) and (n_total >= 6)
    return MonthlySeriesResult(
        series_df=merged,
        raw_month_count=int(len(grouped)),
        total_calendar_months=n_total,
        missing_months=missing_months,
        zero_transaction_months=zero_tx_months,
        duplicate_month_keys_resolved=dup_count,
        has_zeros=has_zeros,
        has_negatives=has_negatives,
        gap_strategy=gap_strategy,
        date_start=str(merged["Period"].iloc[0]),
        date_end=str(merged["Period"].iloc[-1]),
        ready_for_forecasting=ready,
        readiness_warnings=warnings,
    )

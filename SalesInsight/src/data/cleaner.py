"""Auditable Data Cleaner operating strictly on a copy of Raw Data (Phase 3)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from config import REQUIRED_COLUMNS
from src.data.models import CleaningConfig, CleaningLogEntry


def _coerce_numeric_series(series: Any, *, strip_currency: bool = False) -> Any:
    import pandas as pd

    cleaned = series.astype(str).str.strip()
    if strip_currency:
        for symbol in ("$", "€", "£", "₫"):
            cleaned = cleaned.str.replace(symbol, "", regex=False)
    cleaned = cleaned.str.replace(",", "", regex=False).str.strip()
    return pd.to_numeric(cleaned, errors="coerce")


def clean_canonical_dataframe(
    mapped_raw_df: Any,
    config: CleaningConfig,
) -> Tuple[Any, List[CleaningLogEntry], Dict[str, Any]]:
    """Apply explicit cleaning rules to a deep copy of mapped raw data.

    Returns:
        (cleaned_df, cleaning_log, before_after_summary)

    Guarantees:
        - mapped_raw_df is NEVER mutated in place.
        - Outliers are NEVER auto-deleted unless config.outlier_strategy == 'drop_with_log'.
    """
    import pandas as pd

    config.validate()
    df = mapped_raw_df.copy(deep=True)
    before_rows = int(len(df))
    log: List[CleaningLogEntry] = []

    # 1. Trim whitespace on object/string columns
    if config.trim_whitespace:
        trimmed_cells = 0
        for col in df.columns:
            if df[col].dtype == object or str(df[col].dtype) == "string":
                before_s = df[col]
                after_s = before_s.where(before_s.isna(), before_s.astype(str).str.strip())
                changed = int(((before_s.notna()) & (before_s.astype(str) != after_s.astype(str))).sum())
                trimmed_cells += changed
                df[col] = after_s.replace("", pd.NA)
        if trimmed_cells > 0:
            log.append(
                CleaningLogEntry(
                    step="Standardize",
                    rule="trim_whitespace",
                    rows_affected=trimmed_cells,
                    action="CLEAN",
                    note="Chuẩn hóa khoảng trắng đầu/cuối trên các ô văn bản.",
                )
            )

    # 2. Exact duplicate handling
    if config.duplicate_strategy == "drop_exact":
        dup_count = int(df.duplicated(keep="first").sum())
        if dup_count > 0:
            df = df.drop_duplicates(keep="first").reset_index(drop=True)
            log.append(
                CleaningLogEntry(
                    step="Deduplicate",
                    rule="drop_exact",
                    rows_affected=dup_count,
                    action="DROP",
                    note="Loại bỏ bản ghi trùng lặp hoàn toàn (giữ bản đầu tiên).",
                )
            )
    else:
        dup_count = int(df.duplicated(keep="first").sum())
        if dup_count > 0:
            log.append(
                CleaningLogEntry(
                    step="Deduplicate",
                    rule="keep_all",
                    rows_affected=dup_count,
                    action="FLAG",
                    note="Giữ nguyên bản ghi trùng lặp theo cấu hình người dùng.",
                )
            )

    # 3. Standardize InvoiceDate & handle invalid dates
    if "InvoiceDate" in df.columns:
        parsed_dates = pd.to_datetime(df["InvoiceDate"], errors="coerce")
        invalid_mask = parsed_dates.isna()
        invalid_count = int(invalid_mask.sum())
        df["InvoiceDate"] = parsed_dates
        if invalid_count > 0:
            if config.invalid_date_strategy == "drop":
                df = df.loc[~invalid_mask].reset_index(drop=True)
                log.append(
                    CleaningLogEntry(
                        step="Date Normalization",
                        rule="invalid_date=drop",
                        rows_affected=invalid_count,
                        action="DROP",
                        note="Loại bỏ dòng có ngày giao dịch NULL hoặc không hợp lệ.",
                    )
                )
            else:
                log.append(
                    CleaningLogEntry(
                        step="Date Normalization",
                        rule="invalid_date=keep_nat",
                        rows_affected=invalid_count,
                        action="FLAG",
                        note="Giữ dòng có ngày không hợp lệ dưới dạng NaT.",
                    )
                )

    # 4. Coerce numeric columns (Quantity, UnitPrice)
    if "Quantity" in df.columns:
        df["Quantity"] = _coerce_numeric_series(df["Quantity"], strip_currency=False)
    if "UnitPrice" in df.columns:
        df["UnitPrice"] = _coerce_numeric_series(df["UnitPrice"], strip_currency=True)

    # 5. NULL handling on required fields vs optional text fields
    req_present = [c for c in REQUIRED_COLUMNS if c in df.columns]
    if req_present:
        null_req_mask = df[req_present].isna().any(axis=1)
        null_req_count = int(null_req_mask.sum())
        if null_req_count > 0:
            if config.null_strategy == "drop_required":
                df = df.loc[~null_req_mask].reset_index(drop=True)
                log.append(
                    CleaningLogEntry(
                        step="Missing Values",
                        rule="null_strategy=drop_required",
                        rows_affected=null_req_count,
                        action="DROP",
                        note="Loại bỏ dòng thiếu trường bắt buộc (sau chuẩn hóa kiểu dữ liệu).",
                    )
                )
            else:
                log.append(
                    CleaningLogEntry(
                        step="Missing Values",
                        rule="null_strategy=keep_and_flag",
                        rows_affected=null_req_count,
                        action="FLAG",
                        note="Giữ nguyên dòng thiếu giá trị bắt buộc theo cấu hình.",
                    )
                )

    # Fill optional categorical/text columns safely
    for opt_col in ("Category", "Country", "StockCode"):
        if opt_col in df.columns:
            missing_opt = df[opt_col].isna() | (df[opt_col].astype(str).str.strip() == "")
            miss_n = int(missing_opt.sum())
            if miss_n > 0:
                df.loc[missing_opt, opt_col] = config.fill_optional_text
                log.append(
                    CleaningLogEntry(
                        step="Missing Values",
                        rule=f"fill_{opt_col.lower()}",
                        rows_affected=miss_n,
                        action="FILL",
                        note=f"Gán giá trị '{config.fill_optional_text}' cho ô trống tại {opt_col}.",
                    )
                )

    # 6. Classify cancelled invoices & return transactions explicitly
    if "InvoiceNo" in df.columns:
        df["IsCancelled"] = (
            df["InvoiceNo"].fillna("").astype(str).str.strip().str.upper().str.startswith("C")
        )
    else:
        df["IsCancelled"] = False

    if "Quantity" in df.columns:
        df["IsReturn"] = df["IsCancelled"] | (df["Quantity"].fillna(0) < 0)
    else:
        df["IsReturn"] = df["IsCancelled"]

    df["RecordStatus"] = "VALID_SALE"
    df.loc[df["IsReturn"], "RecordStatus"] = "RETURN"
    df.loc[df["IsCancelled"], "RecordStatus"] = "CANCELLED"

    cancel_or_return_mask = df["IsReturn"] | df["IsCancelled"]
    cr_count = int(cancel_or_return_mask.sum())
    if cr_count > 0:
        if config.revenue_mode == "NET":
            log.append(
                CleaningLogEntry(
                    step="Cancelled & Returns",
                    rule="revenue_mode=NET",
                    rows_affected=cr_count,
                    action="FLAG",
                    note="Giữ lại đơn hủy/hoàn trả (giá trị âm) để phản ánh doanh thu thuần.",
                )
            )
        else:
            df = df.loc[~cancel_or_return_mask].reset_index(drop=True)
            log.append(
                CleaningLogEntry(
                    step="Cancelled & Returns",
                    rule=f"revenue_mode={config.revenue_mode}",
                    rows_affected=cr_count,
                    action="DROP",
                    note=(
                        "Loại bỏ đơn hủy/hoàn trả để chỉ tính doanh thu bán gộp."
                        if config.revenue_mode == "GROSS"
                        else "Tách bỏ đơn hủy/hoàn trả khỏi tập dữ liệu phân tích và ghi nhật ký."
                    ),
                )
            )

    # 7. Negative UnitPrice handling
    if "UnitPrice" in df.columns:
        neg_price_mask = df["UnitPrice"].notna() & (df["UnitPrice"] < 0)
        neg_price_count = int(neg_price_mask.sum())
        if neg_price_count > 0:
            if config.negative_price_strategy == "drop":
                df = df.loc[~neg_price_mask].reset_index(drop=True)
                log.append(
                    CleaningLogEntry(
                        step="UnitPrice Check",
                        rule="negative_price=drop",
                        rows_affected=neg_price_count,
                        action="DROP",
                        note="Loại bỏ dòng có đơn giá âm.",
                    )
                )
            else:
                df.loc[neg_price_mask, "RecordStatus"] = "NEGATIVE_PRICE_WARNING"
                log.append(
                    CleaningLogEntry(
                        step="UnitPrice Check",
                        rule="negative_price=flag_only",
                        rows_affected=neg_price_count,
                        action="FLAG",
                        note="Gắn cờ cảnh báo NEGATIVE_PRICE_WARNING (không xóa).",
                    )
                )

    # 8. Outlier detection & explicit handling (NEVER auto-deleted!)
    df["IsOutlier"] = False
    outlier_total = 0
    for col_name in ("Quantity", "UnitPrice"):
        if col_name not in df.columns:
            continue
        pos = df[col_name].dropna()
        pos = pos[pos > 0]
        if len(pos) < 8:
            continue
        q1 = float(pos.quantile(0.25))
        q3 = float(pos.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lower = max(0.0, q1 - config.iqr_multiplier * iqr)
        upper = q3 + config.iqr_multiplier * iqr
        mask = df[col_name].notna() & (df[col_name] > 0) & ((df[col_name] < lower) | (df[col_name] > upper))
        n_out = int(mask.sum())
        if n_out == 0:
            continue
        outlier_total += n_out
        if config.outlier_strategy == "flag_only":
            df.loc[mask, "IsOutlier"] = True
            log.append(
                CleaningLogEntry(
                    step="Outlier Handling",
                    rule=f"flag_only ({col_name})",
                    rows_affected=n_out,
                    action="FLAG",
                    note=f"Đánh dấu IsOutlier=True (ngưỡng IQR [{lower:.2f}, {upper:.2f}]); KHÔNG xóa dữ liệu.",
                )
            )
        elif config.outlier_strategy == "winsorize":
            df.loc[mask, "IsOutlier"] = True
            df.loc[mask, col_name] = df.loc[mask, col_name].clip(lower=lower, upper=upper)
            log.append(
                CleaningLogEntry(
                    step="Outlier Handling",
                    rule=f"winsorize ({col_name})",
                    rows_affected=n_out,
                    action="WINSORIZE",
                    note=f"Giới hạn giá trị ngoại lai về [{lower:.2f}, {upper:.2f}].",
                )
            )
        elif config.outlier_strategy == "drop_with_log":
            df = df.loc[~mask].reset_index(drop=True)
            log.append(
                CleaningLogEntry(
                    step="Outlier Handling",
                    rule=f"drop_with_log ({col_name})",
                    rows_affected=n_out,
                    action="DROP",
                    note=f"Loại bỏ ngoại lai ngoài [{lower:.2f}, {upper:.2f}] theo cấu hình người dùng.",
                )
            )

    after_rows = int(len(df))
    dropped_rows = max(0, before_rows - after_rows)
    flagged_rows = int(
        (df["IsOutlier"] | df["IsReturn"] | df["IsCancelled"]).sum()
    ) if after_rows > 0 else 0

    summary: Dict[str, Any] = {
        "before_rows": before_rows,
        "after_rows": after_rows,
        "dropped_rows": dropped_rows,
        "retention_pct": round((after_rows / before_rows) * 100.0, 2) if before_rows > 0 else 0.0,
        "flagged_rows": flagged_rows,
        "outlier_hits": outlier_total,
        "rules_applied": len(log),
    }

    return df, log, summary

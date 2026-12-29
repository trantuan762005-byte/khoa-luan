"""Comprehensive Data Quality Validator for SalesInsight (Phase 3).

Performs all 8 required checks across mapped canonical columns:
1. Missing Values (NULL / blank)
2. Duplicate Records (exact full-row duplicates)
3. Invalid Dates (unparseable InvoiceDate & future-date sanity check)
4. Negative Quantity (distinguishing cancelled/return vs anomalous negative)
5. Negative UnitPrice (and zero-price informational check)
6. Invalid Data Types (non-numeric Quantity / UnitPrice)
7. Outliers (IQR fence on Quantity & UnitPrice — flagged, never deleted)
8. Invalid Invoice Records (cancelled 'C' prefix, missing InvoiceNo, zero Quantity)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from config import OPTIONAL_COLUMNS, REQUIRED_COLUMNS
from src.data.models import (
    SEVERITY_CRITICAL,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    ValidationIssue,
    ValidationReport,
)


def _pct(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round((count / total) * 100.0, 2)


def _sample_values(series: Any, limit: int = 5) -> List[str]:
    samples: List[str] = []
    for val in series.head(limit).tolist():
        text = str(val).strip()
        if len(text) > 80:
            text = text[:77] + "..."
        samples.append(text)
    return samples


def _row_examples(df: Any, mask: Any, cols: List[str], limit: int = 5) -> List[str]:
    subset = df.loc[mask, [c for c in cols if c in df.columns]].head(limit)
    out: List[str] = []
    for idx, row in subset.iterrows():
        pairs = [f"{c}={row[c]}" for c in subset.columns]
        out.append(f"Row {idx + 1}: " + ", ".join(pairs))
    return out


def validate_canonical_dataframe(df: Any, *, iqr_multiplier: float = 1.5) -> ValidationReport:
    """Validate a canonically mapped raw DataFrame and return a ValidationReport."""
    import pandas as pd

    total_rows = int(len(df))
    total_columns = int(len(df.columns))
    issues: List[ValidationIssue] = []

    if total_rows == 0:
        issues.append(
            ValidationIssue(
                code="EMPTY_DATASET",
                name="Dataset rỗng",
                severity=SEVERITY_CRITICAL,
                column="(all)",
                affected_count=0,
                affected_pct=100.0,
                examples=[],
                recommendation="Vui lòng tải lên tệp chứa ít nhất một bản ghi giao dịch hợp lệ.",
            )
        )
        return ValidationReport(
            total_rows=0,
            total_columns=total_columns,
            quality_score=0.0,
            issues=issues,
            column_profiles=[],
        )

    # Check missing required columns immediately
    missing_req_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_req_cols:
        issues.append(
            ValidationIssue(
                code="MISSING_REQUIRED_SCHEMA",
                name="Thiếu cột bắt buộc sau ánh xạ",
                severity=SEVERITY_CRITICAL,
                column=", ".join(missing_req_cols),
                affected_count=total_rows,
                affected_pct=100.0,
                examples=[f"Cột thiếu: {', '.join(missing_req_cols)}"],
                recommendation="Quay lại bước Column Mapping và ánh xạ đầy đủ 4 cột bắt buộc.",
            )
        )

    # Column profiles (non-null, unique, dtype hint)
    column_profiles: List[Dict[str, Any]] = []
    for col in df.columns:
        s = df[col]
        is_blank = s.isna() | (s.astype(str).str.strip() == "")
        null_count = int(is_blank.sum())
        non_null_s = s.loc[~is_blank].astype(str).str.strip()
        column_profiles.append(
            {
                "column": col,
                "null_count": null_count,
                "null_pct": _pct(null_count, total_rows),
                "unique_count": int(non_null_s.nunique()),
                "sample": ", ".join(non_null_s.head(2).tolist()),
            }
        )

    # 1. Missing Values check (required = CRITICAL, optional = WARNING/INFO)
    for col in df.columns:
        s = df[col]
        missing_mask = s.isna() | (s.astype(str).str.strip() == "")
        miss_count = int(missing_mask.sum())
        if miss_count > 0:
            is_required = col in REQUIRED_COLUMNS
            severity = SEVERITY_CRITICAL if is_required else (
                SEVERITY_WARNING if col in ("InvoiceNo", "Category", "Country") else SEVERITY_INFO
            )
            issues.append(
                ValidationIssue(
                    code=f"MISSING_{col.upper()}",
                    name=f"Giá trị NULL / trống tại cột {col}",
                    severity=severity,
                    column=col,
                    affected_count=miss_count,
                    affected_pct=_pct(miss_count, total_rows),
                    examples=_row_examples(df, missing_mask, [col, "InvoiceNo", "Product"]),
                    recommendation=(
                        "Loại bỏ hoặc bổ sung giá trị gốc trước khi phân tích."
                        if is_required
                        else "Có thể giữ lại và gán nhãn 'Unknown' trong bước Cleaning."
                    ),
                )
            )

    # 2. Duplicate Records check (exact row duplicates)
    dup_mask = df.duplicated(keep=False)
    dup_excess_mask = df.duplicated(keep="first")
    dup_excess_count = int(dup_excess_mask.sum())
    if dup_excess_count > 0:
        issues.append(
            ValidationIssue(
                code="DUPLICATE_RECORDS",
                name="Bản ghi trùng lặp hoàn toàn (Exact Duplicates)",
                severity=SEVERITY_WARNING,
                column="(all)",
                affected_count=dup_excess_count,
                affected_pct=_pct(dup_excess_count, total_rows),
                examples=_row_examples(df, dup_mask, ["InvoiceNo", "InvoiceDate", "Product", "Quantity", "UnitPrice"]),
                recommendation="Kiểm tra xem là lỗi xuất lặp hay nhiều dòng hợp lệ; chọn 'drop_exact' nếu cần loại bỏ bản thừa.",
            )
        )

    # 3. Invalid Dates check
    if "InvoiceDate" in df.columns:
        raw_date = df["InvoiceDate"]
        non_empty_date = raw_date.notna() & (raw_date.astype(str).str.strip() != "")
        parsed_date = pd.to_datetime(raw_date, errors="coerce")
        invalid_date_mask = non_empty_date & parsed_date.isna()
        invalid_date_count = int(invalid_date_mask.sum())
        if invalid_date_count > 0:
            issues.append(
                ValidationIssue(
                    code="INVALID_DATE",
                    name="Ngày giao dịch không hợp lệ (Invalid InvoiceDate)",
                    severity=SEVERITY_CRITICAL,
                    column="InvoiceDate",
                    affected_count=invalid_date_count,
                    affected_pct=_pct(invalid_date_count, total_rows),
                    examples=_sample_values(raw_date.loc[invalid_date_mask]),
                    recommendation="Loại bỏ dòng sai ngày hoặc chuẩn hóa định dạng nguồn (YYYY-MM-DD).",
                )
            )

        # Future dates informational/warning check
        now_naive = pd.Timestamp(datetime.now(timezone.utc).replace(tzinfo=None))
        future_mask = parsed_date.notna() & (parsed_date > now_naive + pd.Timedelta(days=1))
        future_count = int(future_mask.sum())
        if future_count > 0:
            issues.append(
                ValidationIssue(
                    code="FUTURE_DATE",
                    name="Ngày giao dịch nằm trong tương lai",
                    severity=SEVERITY_WARNING,
                    column="InvoiceDate",
                    affected_count=future_count,
                    affected_pct=_pct(future_count, total_rows),
                    examples=_sample_values(raw_date.loc[future_mask]),
                    recommendation="Kiểm tra lại định dạng ngày/tháng (DD/MM vs MM/DD) trong tệp nguồn.",
                )
            )

    # Helper to detect invalid numeric data types
    qty_num = None
    price_num = None
    if "Quantity" in df.columns:
        raw_qty = df["Quantity"]
        non_empty_qty = raw_qty.notna() & (raw_qty.astype(str).str.strip() != "")
        qty_num = pd.to_numeric(raw_qty.astype(str).str.replace(",", "", regex=False).str.strip(), errors="coerce")
        bad_qty_mask = non_empty_qty & qty_num.isna()
        bad_qty_count = int(bad_qty_mask.sum())
        if bad_qty_count > 0:
            issues.append(
                ValidationIssue(
                    code="INVALID_DTYPE_QUANTITY",
                    name="Sai kiểu dữ liệu số tại Quantity",
                    severity=SEVERITY_CRITICAL,
                    column="Quantity",
                    affected_count=bad_qty_count,
                    affected_pct=_pct(bad_qty_count, total_rows),
                    examples=_sample_values(raw_qty.loc[bad_qty_mask]),
                    recommendation="Sửa ký tự văn bản/ký hiệu trong cột Quantity hoặc loại bỏ dòng lỗi.",
                )
            )

    if "UnitPrice" in df.columns:
        raw_price = df["UnitPrice"]
        non_empty_price = raw_price.notna() & (raw_price.astype(str).str.strip() != "")
        cleaned_price_str = (
            raw_price.astype(str)
            .str.replace("$", "", regex=False)
            .str.replace("€", "", regex=False)
            .str.replace("£", "", regex=False)
            .str.replace(",", "", regex=False)
            .str.strip()
        )
        price_num = pd.to_numeric(cleaned_price_str, errors="coerce")
        bad_price_mask = non_empty_price & price_num.isna()
        bad_price_count = int(bad_price_mask.sum())
        if bad_price_count > 0:
            issues.append(
                ValidationIssue(
                    code="INVALID_DTYPE_UNITPRICE",
                    name="Sai kiểu dữ liệu số tại UnitPrice",
                    severity=SEVERITY_CRITICAL,
                    column="UnitPrice",
                    affected_count=bad_price_count,
                    affected_pct=_pct(bad_price_count, total_rows),
                    examples=_sample_values(raw_price.loc[bad_price_mask]),
                    recommendation="Loại bỏ ký tự tiền tệ không chuẩn hoặc sửa giá trị lỗi trong tệp nguồn.",
                )
            )

    # 8a. Cancelled invoices check (InvoiceNo starting with 'C')
    is_cancelled_mask = pd.Series(False, index=df.index)
    if "InvoiceNo" in df.columns:
        inv_str = df["InvoiceNo"].fillna("").astype(str).str.strip()
        is_cancelled_mask = inv_str.str.upper().str.startswith("C")
        cancelled_count = int(is_cancelled_mask.sum())
        if cancelled_count > 0:
            issues.append(
                ValidationIssue(
                    code="CANCELLED_INVOICES",
                    name="Đơn hàng hủy (InvoiceNo bắt đầu bằng 'C')",
                    severity=SEVERITY_INFO,
                    column="InvoiceNo",
                    affected_count=cancelled_count,
                    affected_pct=_pct(cancelled_count, total_rows),
                    examples=_row_examples(df, is_cancelled_mask, ["InvoiceNo", "Product", "Quantity", "UnitPrice"]),
                    recommendation="Chọn rõ chế độ Revenue Mode (NET / GROSS / EXCLUDE_AND_LOG) ở bước Cleaning.",
                )
            )

    # 4. Negative Quantity check
    if qty_num is not None:
        neg_qty_mask = qty_num.notna() & (qty_num < 0)
        neg_qty_count = int(neg_qty_mask.sum())
        if neg_qty_count > 0:
            non_cancel_neg = neg_qty_mask & ~is_cancelled_mask
            examples = _row_examples(df, neg_qty_mask, ["InvoiceNo", "Product", "Quantity", "UnitPrice"])
            issues.append(
                ValidationIssue(
                    code="NEGATIVE_QUANTITY",
                    name="Số lượng âm (Quantity < 0 — hoàn trả / điều chỉnh)",
                    severity=SEVERITY_WARNING,
                    column="Quantity",
                    affected_count=neg_qty_count,
                    affected_pct=_pct(neg_qty_count, total_rows),
                    examples=examples,
                    recommendation=(
                        f"Có {int(non_cancel_neg.sum())} dòng âm không có tiền tố 'C'. "
                        "Phân loại IsReturn=True và chọn chế độ NET / GROSS / EXCLUDE_AND_LOG."
                    ),
                )
            )

        zero_qty_mask = qty_num.notna() & (qty_num == 0)
        zero_qty_count = int(zero_qty_mask.sum())
        if zero_qty_count > 0:
            issues.append(
                ValidationIssue(
                    code="ZERO_QUANTITY",
                    name="Bản ghi hóa đơn có Quantity bằng 0",
                    severity=SEVERITY_WARNING,
                    column="Quantity",
                    affected_count=zero_qty_count,
                    affected_pct=_pct(zero_qty_count, total_rows),
                    examples=_row_examples(df, zero_qty_mask, ["InvoiceNo", "Product", "Quantity", "UnitPrice"]),
                    recommendation="Xác minh xem có phải dòng ghi chú kỹ thuật hoặc hủy sai định dạng.",
                )
            )

    # 5. Negative & Zero UnitPrice check
    if price_num is not None:
        neg_price_mask = price_num.notna() & (price_num < 0)
        neg_price_count = int(neg_price_mask.sum())
        if neg_price_count > 0:
            issues.append(
                ValidationIssue(
                    code="NEGATIVE_UNITPRICE",
                    name="Đơn giá âm (UnitPrice < 0)",
                    severity=SEVERITY_CRITICAL,
                    column="UnitPrice",
                    affected_count=neg_price_count,
                    affected_pct=_pct(neg_price_count, total_rows),
                    examples=_row_examples(df, neg_price_mask, ["InvoiceNo", "Product", "Quantity", "UnitPrice"]),
                    recommendation="Đơn giá âm thường là lỗi nhập liệu hoặc bút toán điều chỉnh; cần kiểm tra trước khi loại bỏ.",
                )
            )

        zero_price_mask = price_num.notna() & (price_num == 0)
        zero_price_count = int(zero_price_mask.sum())
        if zero_price_count > 0:
            issues.append(
                ValidationIssue(
                    code="ZERO_UNITPRICE",
                    name="Đơn giá bằng 0 (hàng tặng / khuyến mãi / thiếu giá)",
                    severity=SEVERITY_INFO,
                    column="UnitPrice",
                    affected_count=zero_price_count,
                    affected_pct=_pct(zero_price_count, total_rows),
                    examples=_row_examples(df, zero_price_mask, ["InvoiceNo", "Product", "Quantity", "UnitPrice"]),
                    recommendation="Kiểm tra xem là chương trình quà tặng hợp lệ hay thiếu giá bán.",
                )
            )

    # 7. Outliers check via IQR (on positive values; NEVER auto-deleted!)
    for col_name, num_series in (("Quantity", qty_num), ("UnitPrice", price_num)):
        if num_series is None:
            continue
        pos = num_series.dropna()
        pos = pos[pos > 0]
        if len(pos) < 8:
            continue
        q1 = float(pos.quantile(0.25))
        q3 = float(pos.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lower = q1 - iqr_multiplier * iqr
        upper = q3 + iqr_multiplier * iqr
        outlier_mask = num_series.notna() & (num_series > 0) & ((num_series < lower) | (num_series > upper))
        out_count = int(outlier_mask.sum())
        if out_count > 0:
            issues.append(
                ValidationIssue(
                    code=f"OUTLIER_{col_name.upper()}",
                    name=f"Giá trị bất thường (IQR Outlier) tại {col_name}",
                    severity=SEVERITY_INFO,
                    column=col_name,
                    affected_count=out_count,
                    affected_pct=_pct(out_count, total_rows),
                    examples=_row_examples(df, outlier_mask, ["InvoiceNo", "Product", col_name]),
                    recommendation=(
                        f"Ngưỡng IQR [{lower:.2f}, {upper:.2f}]. KHÔNG tự động xóa; "
                        "có thể là đơn bán buôn hợp lệ — mặc định chỉ gắn cờ IsOutlier."
                    ),
                )
            )

    # 8b. Check optional columns absent note (transparent capability awareness)
    absent_opts = [c for c in OPTIONAL_COLUMNS if c not in df.columns]
    if absent_opts:
        issues.append(
            ValidationIssue(
                code="ABSENT_OPTIONAL_COLUMNS",
                name="Một số trường tùy chọn chưa có trong dataset",
                severity=SEVERITY_INFO,
                column=", ".join(absent_opts),
                affected_count=0,
                affected_pct=0.0,
                examples=[f"Chưa ánh xạ: {', '.join(absent_opts)}"],
                recommendation="Hệ thống vẫn hoạt động bình thường; các phân tích phụ thuộc cột thiếu sẽ tự động ẩn.",
            )
        )

    # Weighted quality score (0 - 100)
    penalty = 0.0
    for issue in issues:
        if issue.severity == SEVERITY_CRITICAL:
            penalty += min(30.0, 5.0 + issue.affected_pct * 0.8)
        elif issue.severity == SEVERITY_WARNING:
            penalty += min(15.0, 1.5 + issue.affected_pct * 0.35)
        elif issue.code.startswith("OUTLIER_"):
            penalty += min(5.0, issue.affected_pct * 0.1)
    quality_score = round(max(0.0, min(100.0, 100.0 - penalty)), 2)

    # Sort issues: CRITICAL -> WARNING -> INFO, then by affected_count descending
    severity_rank = {SEVERITY_CRITICAL: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}
    issues.sort(key=lambda i: (severity_rank.get(i.severity, 9), -i.affected_count))

    return ValidationReport(
        total_rows=total_rows,
        total_columns=total_columns,
        quality_score=quality_score,
        issues=issues,
        column_profiles=column_profiles,
    )

"""File inspection and CSV / Excel loading utilities for SalesInsight (Phase 3)."""

from __future__ import annotations

import codecs
import csv
import hashlib
import io
import zipfile
from pathlib import Path
from typing import Any, List, Optional, Tuple

from config import MAX_UPLOAD_MB, SUPPORTED_UPLOAD_EXTENSIONS
from src.data.models import FileInspectionResult

CANDIDATE_ENCODINGS: Tuple[str, ...] = ("utf-8-sig", "utf-8", "cp1258", "cp1252", "latin-1")
CANDIDATE_DELIMITERS: Tuple[str, ...] = (",", ";", "\t", "|")


class DataLoadError(ValueError):
    """Raised when an uploaded file fails format, size, encoding, or parsing checks."""


def compute_bytes_hash(data: bytes) -> str:
    """Compute SHA-256 hex digest prefix for immutable dataset fingerprinting."""
    return hashlib.sha256(data).hexdigest()[:24]


def get_file_extension(file_name: str) -> str:
    """Return lowercase extension without leading dot."""
    return Path(file_name).suffix.lower().lstrip(".")


def validate_upload_file(file_name: str, data: bytes) -> str:
    """Validate supported extension, non-empty payload, and maximum file size.

    Returns the normalized lowercase extension ('csv', 'xlsx', or 'xls').
    """
    ext = get_file_extension(file_name)
    if ext not in SUPPORTED_UPLOAD_EXTENSIONS:
        allowed = ", ".join(f".{e}" for e in SUPPORTED_UPLOAD_EXTENSIONS)
        raise DataLoadError(
            f"Định dạng file '.{ext or 'unknown'}' không được hỗ trợ. Vui lòng chọn file: {allowed}."
        )
    if not data:
        raise DataLoadError("Tệp tải lên đang rỗng (0 byte). Vui lòng chọn tệp có dữ liệu.")
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise DataLoadError(
            f"Dung lượng tệp vượt quá giới hạn cho phép ({MAX_UPLOAD_MB} MB)."
        )
    return ext


def detect_csv_encoding(data: bytes) -> str:
    """Detect probable CSV text encoding without external dependencies.

    Handles UTF-8 BOM, UTF-8, Windows Vietnamese (cp1258), cp1252, and latin-1 fallback.
    """
    if data.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"

    sample = data[:65536]
    # Strict UTF-8 check first (covers ASCII & standard Unicode)
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass

    # Fallback scoring across single-byte encodings
    best_encoding = "latin-1"
    best_bad_chars = float("inf")
    for enc in ("cp1258", "cp1252", "latin-1"):
        try:
            decoded = sample.decode(enc)
            # Penalize unexpected control characters (excluding \r, \n, \t)
            bad = sum(1 for ch in decoded if ord(ch) < 32 and ch not in "\r\n\t")
            if bad < best_bad_chars:
                best_bad_chars = bad
                best_encoding = enc
        except UnicodeDecodeError:
            continue
    return best_encoding


def detect_csv_delimiter(sample_text: str) -> str:
    """Detect the most consistent delimiter among comma, semicolon, tab, and pipe."""
    lines = [ln for ln in sample_text.splitlines() if ln.strip()][:30]
    if not lines:
        return ","

    # Try stdlib csv.Sniffer first
    sniffer_choice: Optional[str] = None
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines), delimiters="".join(CANDIDATE_DELIMITERS))
        if dialect.delimiter in CANDIDATE_DELIMITERS:
            sniffer_choice = dialect.delimiter
    except csv.Error:
        sniffer_choice = None

    # Score candidate delimiters by consistency of parsed field count across lines
    best_delim = sniffer_choice or ","
    best_score = -1.0
    for delim in CANDIDATE_DELIMITERS:
        counts: List[int] = []
        for ln in lines:
            try:
                parsed = next(csv.reader([ln], delimiter=delim))
                counts.append(len(parsed))
            except csv.Error:
                counts.append(0)
        if not counts or max(counts) <= 1:
            continue
        header_cols = counts[0]
        if header_cols <= 1:
            continue
        matching_rows = sum(1 for c in counts if c == header_cols)
        consistency = matching_rows / len(counts)
        score = consistency * 100.0 + min(header_cols, 30) * 0.5
        if delim == sniffer_choice:
            score += 5.0
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def list_excel_sheets(data: bytes, ext: str) -> List[str]:
    """List worksheet names from an XLSX or XLS byte payload."""
    if ext == "xlsx":
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            try:
                return list(wb.sheetnames)
            finally:
                wb.close()
        except ImportError as exc:
            raise DataLoadError(
                "Thiếu thư viện 'openpyxl' để đọc tệp Excel .xlsx. Hãy chạy: pip install openpyxl"
            ) from exc
        except (zipfile.BadZipFile, Exception) as exc:
            raise DataLoadError(f"Tệp Excel .xlsx bị lỗi hoặc không đọc được: {exc}") from exc

    if ext == "xls":
        try:
            import xlrd  # type: ignore

            wb = xlrd.open_workbook(file_contents=data, on_demand=True)
            return list(wb.sheet_names())
        except ImportError as exc:
            raise DataLoadError(
                "Để đọc định dạng Excel cũ (.xls), vui lòng cài đặt thư viện 'xlrd' "
                "(pip install xlrd>=2.0.1) hoặc chuyển tệp sang .xlsx / .csv."
            ) from exc
        except Exception as exc:
            raise DataLoadError(f"Tệp Excel .xls bị lỗi hoặc không đọc được: {exc}") from exc

    raise DataLoadError(f"Không hỗ trợ liệt kê sheet cho định dạng '.{ext}'.")


def load_dataset_bytes(
    file_name: str,
    data: bytes,
    *,
    encoding_override: Optional[str] = None,
    delimiter_override: Optional[str] = None,
    sheet_name: Optional[str] = None,
) -> Tuple[Any, FileInspectionResult]:
    """Load CSV, XLSX, or XLS bytes into a raw Pandas DataFrame + FileInspectionResult.

    All values are loaded with dtype=str first for CSV/object preservation where
    appropriate so downstream validation catches invalid dates/types accurately.
    """
    ext = validate_upload_file(file_name, data)
    content_hash = compute_bytes_hash(data)

    try:
        import pandas as pd
    except ImportError as exc:
        raise DataLoadError(
            "Thiếu thư viện 'pandas'. Vui lòng chạy: pip install -r requirements.txt"
        ) from exc

    if ext == "csv":
        encoding = encoding_override or detect_csv_encoding(data)
        try:
            decoded_sample = data[:65536].decode(encoding, errors="replace")
        except LookupError as exc:
            raise DataLoadError(f"Bảng mã encoding không hợp lệ: {encoding}") from exc

        delimiter = delimiter_override or detect_csv_delimiter(decoded_sample)
        try:
            df = pd.read_csv(
                io.BytesIO(data),
                encoding=encoding,
                sep=delimiter,
                dtype=str,
                keep_default_na=True,
                na_values=["", "NA", "N/A", "null", "NULL", "None", "nan", "NaN"],
            )
        except pd.errors.EmptyDataError as exc:
            raise DataLoadError("Tệp CSV rỗng hoặc không chứa dòng tiêu đề hợp lệ.") from exc
        except UnicodeDecodeError as exc:
            raise DataLoadError(
                f"Không thể giải mã tệp CSV bằng encoding '{encoding}'. Hãy thử chọn encoding khác."
            ) from exc
        except Exception as exc:
            raise DataLoadError(f"Lỗi khi đọc tệp CSV: {exc}") from exc

        # Clean stray whitespace from headers
        df.columns = [str(c).strip() for c in df.columns]
        if len(df.columns) == 0:
            raise DataLoadError("Không tìm thấy cột dữ liệu nào trong tệp CSV.")
        if df.empty:
            raise DataLoadError("Tệp CSV chỉ có dòng tiêu đề, không có bản ghi dữ liệu nào.")

        inspection = FileInspectionResult(
            file_name=file_name,
            file_type="CSV",
            file_size_bytes=len(data),
            row_count=int(len(df)),
            column_count=int(len(df.columns)),
            columns=list(df.columns),
            encoding=encoding,
            delimiter=delimiter,
            content_hash=content_hash,
        )
        return df, inspection

    # Excel path (.xlsx / .xls)
    sheet_names = list_excel_sheets(data, ext)
    if not sheet_names:
        raise DataLoadError("Tệp Excel không chứa sheet nào.")
    chosen_sheet = sheet_name if sheet_name in sheet_names else sheet_names[0]
    engine = "openpyxl" if ext == "xlsx" else "xlrd"

    try:
        df = pd.read_excel(
            io.BytesIO(data),
            sheet_name=chosen_sheet,
            engine=engine,
            dtype=str,
            keep_default_na=True,
            na_values=["", "NA", "N/A", "null", "NULL", "None", "nan", "NaN"],
        )
    except Exception as exc:
        raise DataLoadError(
            f"Lỗi khi đọc sheet '{chosen_sheet}' từ tệp Excel: {exc}"
        ) from exc

    df.columns = [str(c).strip() for c in df.columns]
    if len(df.columns) == 0 or df.empty:
        raise DataLoadError(f"Sheet '{chosen_sheet}' không có bản ghi dữ liệu nào.")

    inspection = FileInspectionResult(
        file_name=file_name,
        file_type=ext.upper(),
        file_size_bytes=len(data),
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        columns=list(df.columns),
        sheet_names=sheet_names,
        selected_sheet=chosen_sheet,
        content_hash=content_hash,
    )
    return df, inspection


def load_csv_path(file_path: Path, **kwargs: Any) -> Tuple[Any, FileInspectionResult]:
    """Convenience helper to load a local CSV/Excel file from disk."""
    data = file_path.read_bytes()
    return load_dataset_bytes(file_path.name, data, **kwargs)

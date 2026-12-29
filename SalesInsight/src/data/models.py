"""Pure-Python domain models for Data Management, Validation, Cleaning, and ETL."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

SEVERITY_CRITICAL = "CRITICAL"
SEVERITY_WARNING = "WARNING"
SEVERITY_INFO = "INFO"

VALID_SEVERITIES = (SEVERITY_CRITICAL, SEVERITY_WARNING, SEVERITY_INFO)

REVENUE_MODES = {
    "NET": "Net Revenue — Giữ giao dịch trả hàng / hủy âm",
    "GROSS": "Gross Sales Only — Chỉ tính giao dịch bán dương",
    "EXCLUDE_AND_LOG": "Exclude & Log — Tách đơn hủy/hoàn trả ra khỏi phân tích",
}

NULL_STRATEGIES = {
    "drop_required": "Loại bỏ dòng thiếu trường bắt buộc (InvoiceDate/Product/Quantity/UnitPrice)",
    "keep_and_flag": "Giữ lại và gắn cờ (không xóa dữ liệu thiếu)",
}

DUPLICATE_STRATEGIES = {
    "keep_all": "Giữ nguyên toàn bộ bản ghi trùng (chỉ cảnh báo)",
    "drop_exact": "Loại bỏ bản ghi trùng lặp hoàn toàn (giữ bản ghi đầu tiên)",
}

INVALID_DATE_STRATEGIES = {
    "drop": "Loại bỏ dòng có ngày giao dịch không hợp lệ",
    "keep_nat": "Giữ nguyên và gán NULL (cảnh báo trong báo cáo)",
}

NEGATIVE_PRICE_STRATEGIES = {
    "flag_only": "Chỉ gắn cờ cảnh báo (không tự động xóa)",
    "drop": "Loại bỏ dòng có UnitPrice âm",
}

OUTLIER_STRATEGIES = {
    "flag_only": "Chỉ đánh dấu IsOutlier & cảnh báo (Không tự xóa — Khuyến nghị)",
    "winsorize": "Giới hạn ngưỡng theo IQR (Winsorize)",
    "drop_with_log": "Loại bỏ kèm nhật ký kiểm toán",
}


@dataclass
class FileInspectionResult:
    """Technical metadata gathered when inspecting an uploaded CSV/Excel file."""

    file_name: str
    file_type: str
    file_size_bytes: int
    row_count: int
    column_count: int
    columns: List[str] = field(default_factory=list)
    encoding: Optional[str] = None
    delimiter: Optional[str] = None
    sheet_names: List[str] = field(default_factory=list)
    selected_sheet: Optional[str] = None
    content_hash: str = ""

    @property
    def file_size_human(self) -> str:
        size = float(self.file_size_bytes)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
            size /= 1024
        return f"{self.file_size_bytes} B"

    def to_dict(self) -> Dict[str, Any]:
        return {**asdict(self), "file_size_human": self.file_size_human}


@dataclass
class ValidationIssue:
    """Single categorized data quality finding with concrete examples."""

    code: str
    name: str
    severity: str  # CRITICAL | WARNING | INFO
    column: str
    affected_count: int
    affected_pct: float
    examples: List[str] = field(default_factory=list)
    recommendation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationReport:
    """Aggregated data quality assessment across all validation checks."""

    total_rows: int
    total_columns: int
    quality_score: float
    issues: List[ValidationIssue] = field(default_factory=list)
    column_profiles: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def critical_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == SEVERITY_CRITICAL)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == SEVERITY_WARNING)

    @property
    def info_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == SEVERITY_INFO)

    @property
    def has_critical_errors(self) -> bool:
        return self.critical_count > 0

    def issues_by_severity(self, severity: str) -> List[ValidationIssue]:
        return [i for i in self.issues if i.severity == severity]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_rows": self.total_rows,
            "total_columns": self.total_columns,
            "quality_score": self.quality_score,
            "critical_count": self.critical_count,
            "warning_count": self.warning_count,
            "info_count": self.info_count,
            "issues": [i.to_dict() for i in self.issues],
            "column_profiles": self.column_profiles,
        }


@dataclass
class CleaningConfig:
    """Explicit user-selected cleaning rules (never auto-deletes outliers)."""

    revenue_mode: str = "NET"  # NET | GROSS | EXCLUDE_AND_LOG
    null_strategy: str = "drop_required"  # drop_required | keep_and_flag
    fill_optional_text: str = "Unknown"
    duplicate_strategy: str = "drop_exact"  # keep_all | drop_exact
    invalid_date_strategy: str = "drop"  # drop | keep_nat
    negative_price_strategy: str = "flag_only"  # flag_only | drop
    outlier_strategy: str = "flag_only"  # flag_only | winsorize | drop_with_log
    iqr_multiplier: float = 1.5
    trim_whitespace: bool = True

    def validate(self) -> None:
        if self.revenue_mode not in REVENUE_MODES:
            raise ValueError(f"Unsupported revenue_mode: {self.revenue_mode}")
        if self.null_strategy not in NULL_STRATEGIES:
            raise ValueError(f"Unsupported null_strategy: {self.null_strategy}")
        if self.duplicate_strategy not in DUPLICATE_STRATEGIES:
            raise ValueError(f"Unsupported duplicate_strategy: {self.duplicate_strategy}")
        if self.invalid_date_strategy not in INVALID_DATE_STRATEGIES:
            raise ValueError(f"Unsupported invalid_date_strategy: {self.invalid_date_strategy}")
        if self.negative_price_strategy not in NEGATIVE_PRICE_STRATEGIES:
            raise ValueError(f"Unsupported negative_price_strategy: {self.negative_price_strategy}")
        if self.outlier_strategy not in OUTLIER_STRATEGIES:
            raise ValueError(f"Unsupported outlier_strategy: {self.outlier_strategy}")
        if self.iqr_multiplier <= 0:
            raise ValueError("iqr_multiplier must be positive.")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CleaningConfig":
        allowed = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        cfg = cls(**allowed)
        cfg.validate()
        return cfg


@dataclass
class CleaningLogEntry:
    """Single auditable rule application executed during data cleaning."""

    step: str
    rule: str
    rows_affected: int
    action: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ETLRunRecord:
    """Immutable audit record stored for every ETL execution (success or failure)."""

    processing_id: str
    dataset_id: str
    status: str  # SUCCESS | FAILED
    started_at: str
    finished_at: str
    duration_ms: int
    input_rows: int
    output_rows: int
    dropped_rows: int
    warning_rows: int
    rules_json: str
    mapping_json: str
    quality_score: Optional[float] = None
    error_message: Optional[str] = None
    log_json: str = "[]"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DatasetRecord:
    """Persisted metadata record representing an independent dataset."""

    dataset_id: str
    dataset_name: str
    source_file_name: str
    file_type: str
    file_size_bytes: int
    encoding: Optional[str]
    delimiter: Optional[str]
    selected_sheet: Optional[str]
    storage_mode: str  # local | sql_server
    raw_path: str
    processed_path: Optional[str]
    content_hash: str
    raw_row_count: int
    clean_row_count: int
    column_count: int
    quality_score: Optional[float]
    revenue_mode: str
    date_start: Optional[str]
    date_end: Optional[str]
    month_count: int
    has_category: bool
    has_region: bool
    has_customer: bool
    has_invoice_no: bool
    has_stock_code: bool
    column_mapping_json: str
    cleaning_config_json: str
    created_at: str
    updated_at: str
    latest_processing_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

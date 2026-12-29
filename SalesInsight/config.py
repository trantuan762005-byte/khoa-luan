"""Central configuration and design tokens for SalesInsight (Phase 3)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

# Base directories
BASE_DIR: Path = Path(__file__).resolve().parent
ASSETS_DIR: Path = BASE_DIR / "assets"
DATA_DIR: Path = BASE_DIR / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
SAMPLE_DATA_DIR: Path = DATA_DIR / "sample"
SAMPLE_DATA_PATH: Path = SAMPLE_DATA_DIR / "sample_retail_sales.csv"
LOCAL_DB_PATH: Path = DATA_DIR / "salesinsight_local.db"
LOGO_PATH: Path = ASSETS_DIR / "logo.svg"
STYLES_PATH: Path = ASSETS_DIR / "styles.css"

# Storage mode ("local" | "sql_server")
STORAGE_MODE: str = os.getenv("SALESINSIGHT_STORAGE_MODE", "local").strip().lower()
MAX_UPLOAD_MB: int = int(os.getenv("SALESINSIGHT_MAX_UPLOAD_MB", "200"))

# Application metadata
APP_NAME: str = "SalesInsight"
APP_TAGLINE: str = "Retail Sales Analytics & Forecasting Platform"
APP_VERSION: str = "1.0.0-final"
CURRENT_PHASE: str = "Hoàn thiện (Phases 1–10)"

# Design tokens (Modern SaaS / BI Light Theme)
COLORS: Dict[str, str] = {
    "navy": "#0F172A",
    "navy_soft": "#1E293B",
    "royal_blue": "#2563EB",
    "royal_blue_hover": "#1D4ED8",
    "royal_blue_soft": "#EFF6FF",
    "royal_blue_border": "#BFDBFE",
    "growth_green": "#16A34A",
    "growth_green_soft": "#F0FDF4",
    "alert_orange": "#EA580C",
    "alert_orange_soft": "#FFF7ED",
    "danger_red": "#DC2626",
    "danger_red_soft": "#FEF2F2",
    "bg_canvas": "#F8FAFC",
    "bg_surface": "#FFFFFF",
    "bg_subtle": "#F1F5F9",
    "border": "#E2E8F0",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
}

TYPOGRAPHY: Dict[str, str] = {
    "font_primary": "'Be Vietnam Pro', 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    "font_numeric": "'Inter', 'Be Vietnam Pro', sans-serif",
}

# Canonical schema constants (Phase 3: 9 canonical fields)
REQUIRED_COLUMNS: List[str] = ["InvoiceDate", "Quantity", "UnitPrice", "Product"]
OPTIONAL_COLUMNS: List[str] = ["InvoiceNo", "StockCode", "Category", "CustomerID", "Country"]
CANONICAL_COLUMNS: List[str] = [
    "InvoiceNo",
    "InvoiceDate",
    "StockCode",
    "Product",
    "Category",
    "Quantity",
    "UnitPrice",
    "CustomerID",
    "Country",
]
COLUMN_LABELS: Dict[str, str] = {
    "InvoiceNo": "InvoiceNo (Mã hóa đơn)",
    "InvoiceDate": "InvoiceDate (Ngày giao dịch) *",
    "StockCode": "StockCode (Mã SKU)",
    "Product": "Product (Tên sản phẩm) *",
    "Category": "Category (Danh mục)",
    "Quantity": "Quantity (Số lượng) *",
    "UnitPrice": "UnitPrice (Đơn giá) *",
    "CustomerID": "CustomerID (Mã khách hàng)",
    "Country": "Country / Region (Quốc gia / Khu vực)",
}
SUPPORTED_UPLOAD_EXTENSIONS: List[str] = ["csv", "xlsx", "xls"]

# Smart alias dictionary for auto-mapping heterogeneous retail datasets
COLUMN_MAPPING_ALIASES: Dict[str, List[str]] = {
    "InvoiceNo": [
        "invoiceno", "invoice_no", "invoice", "invoicenumber", "orderid", "order_id",
        "order_no", "ordernumber", "transactionid", "transaction_id", "billno", "ma_don",
        "madonhang", "so_hoa_don", "hoadon", "receipt_no",
    ],
    "InvoiceDate": [
        "invoicedate", "invoice_date", "orderdate", "order_date", "date", "transaction_date",
        "sale_date", "saledate", "datetime", "timestamp", "created_at", "ngay_giao_dich",
        "ngay_ban", "ngaymua", "ngay",
    ],
    "StockCode": [
        "stockcode", "stock_code", "sku", "product_code", "productcode", "item_code",
        "itemcode", "product_id", "productid", "ma_sp", "masanpham", "ma_hang",
    ],
    "Product": [
        "product", "description", "productname", "product_name", "item", "item_name",
        "itemname", "sku_name", "ten_san_pham", "tensanpham", "ten_hang", "san_pham",
    ],
    "Category": [
        "category", "product_category", "productcategory", "sub_category", "subcategory",
        "department", "group", "product_line", "danh_muc", "nhom_hang", "loai_san_pham",
    ],
    "Quantity": [
        "quantity", "qty", "units", "units_sold", "amount_qty", "count", "num_items",
        "so_luong", "soluong", "sl",
    ],
    "UnitPrice": [
        "unitprice", "unit_price", "price", "item_price", "sale_price", "selling_price",
        "price_per_unit", "rate", "don_gia", "dongia", "gia_ban", "gia",
    ],
    "CustomerID": [
        "customerid", "customer_id", "cust_id", "client_id", "buyer_id", "user_id",
        "member_id", "ma_kh", "makhachhang", "khach_hang", "customer",
    ],
    "Country": [
        "country", "region", "area", "territory", "market", "city", "state", "location",
        "province", "khu_vuc", "quoc_gia", "tinh_thanh", "chi_nhanh",
    ],
}

# Forecasting metadata constants
FORECAST_MODELS: List[Dict[str, str]] = [
    {
        "id": "naive",
        "name": "Naive Forecast",
        "requirement": "Tối thiểu 6 tháng dữ liệu",
        "min_months": "6",
        "category": "Baseline",
    },
    {
        "id": "moving_average",
        "name": "Moving Average",
        "requirement": "Tối thiểu 6 tháng dữ liệu",
        "min_months": "6",
        "category": "Baseline",
    },
    {
        "id": "ses",
        "name": "Simple Exponential Smoothing (SES)",
        "requirement": "Tối thiểu 6 tháng dữ liệu",
        "min_months": "6",
        "category": "Exponential Smoothing",
    },
    {
        "id": "holt_linear",
        "name": "Holt's Linear Trend",
        "requirement": "Tối thiểu 12 tháng dữ liệu",
        "min_months": "12",
        "category": "Exponential Smoothing",
    },
    {
        "id": "holt_winters",
        "name": "Holt-Winters Exponential Smoothing",
        "requirement": "Tối thiểu 24 tháng dữ liệu (mùa vụ s=12)",
        "min_months": "24",
        "category": "Seasonal",
    },
    {
        "id": "arima",
        "name": "ARIMA",
        "requirement": "Tối thiểu 12 tháng dữ liệu",
        "min_months": "12",
        "category": "Statistical",
    },
    {
        "id": "sarima",
        "name": "SARIMA",
        "requirement": "Tối thiểu 24 tháng dữ liệu & có tính mùa vụ",
        "min_months": "24",
        "category": "Seasonal",
    },
]

VALIDATION_METHODS: List[Tuple[str, str]] = [
    ("rolling_origin", "Rolling Forecasting Origin (Khuyến nghị)"),
    ("expanding_window", "Expanding Window"),
    ("time_series_split", "Time Series Holdout Split"),
]

# Report sections (aligned with 11-section executive PDF in Phase 8)
REPORT_SECTIONS: List[Dict[str, str]] = [
    {
        "id": "cover",
        "title": "1. Cover Page",
        "description": "Trang bìa báo cáo, thông tin dataset, khoảng thời gian, người lập và ghi chú quản lý.",
    },
    {
        "id": "executive_summary",
        "title": "2. Executive Summary",
        "description": "Tóm tắt chỉ số doanh thu chính, biến động kỳ gần nhất và thông điệp điều hành.",
    },
    {
        "id": "dataset_overview",
        "title": "3. Dataset Overview",
        "description": "Cấu trúc, số dòng thô/sạch, số tháng và các trường mở rộng có sẵn trong dữ liệu.",
    },
    {
        "id": "data_quality",
        "title": "4. Data Quality",
        "description": "Kết quả kiểm định chất lượng, điểm ETL và số lượng dòng bị loại/cảnh báo.",
    },
    {
        "id": "sales_performance",
        "title": "5. Sales Performance",
        "description": "Hiệu quả đơn hàng, sản lượng bán ra, AOV, doanh thu trung bình ngày và đơn hủy.",
    },
    {
        "id": "revenue_analysis",
        "title": "6. Revenue Analysis",
        "description": "Biểu đồ xu hướng doanh thu thuần theo tháng và bảng biến động chi tiết.",
    },
    {
        "id": "product_category",
        "title": "7. Product and Category Analysis",
        "description": "Top 10 sản phẩm và cơ cấu doanh thu theo danh mục (nếu dữ liệu có trường Category).",
    },
    {
        "id": "revenue_forecast",
        "title": "8. Revenue Forecast",
        "description": "Dự báo doanh thu theo tháng, khoảng tin cậy và biểu đồ kết quả mô hình khuyến nghị.",
    },
    {
        "id": "model_evaluation",
        "title": "9. Model Evaluation",
        "description": "Bảng so sánh MAE, RMSE, WAPE, MAPE, sMAPE và xếp hạng đa tiêu chí.",
    },
    {
        "id": "business_insights",
        "title": "10. Business Insights",
        "description": "Nhận định kinh doanh tự động kèm bằng chứng số liệu xác nhận từ dữ liệu thực.",
    },
    {
        "id": "recommendations",
        "title": "11. Recommendations",
        "description": "Danh mục đề xuất hành động quản trị rút ra từ nhận định kinh doanh.",
    },
]


@dataclass(frozen=True)
class PageSpec:
    """Declarative navigation entry for SalesInsight."""

    id: str
    module_number: str
    title: str
    nav_label: str
    icon: str
    page_path: str
    description: str
    phase_ready: str
    phase_logic: str


PAGES: List[PageSpec] = [
    PageSpec(
        id="home",
        module_number="00",
        title="SalesInsight Workspace",
        nav_label="Trang chủ",
        icon="🏠",
        page_path="app.py",
        description="Trung tâm điều hướng, trạng thái dữ liệu và lộ trình phát triển 7 module phân tích.",
        phase_ready="Giai đoạn 2",
        phase_logic="Giai đoạn 3 (DM & ETL sẵn sàng)",
    ),
    PageSpec(
        id="overview",
        module_number="01",
        title="Overview Dashboard",
        nav_label="Overview Dashboard",
        icon="📊",
        page_path="pages/1_Overview.py",
        description="Tổng quan tình hình kinh doanh với KPI cốt lõi, xu hướng doanh thu và bộ lọc đa chiều.",
        phase_ready="Giai đoạn 4",
        phase_logic="Hoàn thành Giai đoạn 4",
    ),
    PageSpec(
        id="data_management",
        module_number="02",
        title="Data Management",
        nav_label="Data Management",
        icon="🗂️",
        page_path="pages/2_Data_Management.py",
        description="Tải dữ liệu CSV/Excel, ánh xạ cột, kiểm định chất lượng và làm sạch dữ liệu minh bạch.",
        phase_ready="Giai đoạn 3",
        phase_logic="Hoàn thành Giai đoạn 3",
    ),
    PageSpec(
        id="sales_analytics",
        module_number="03",
        title="Sales Analytics",
        nav_label="Sales Analytics",
        icon="📈",
        page_path="pages/3_Sales_Analytics.py",
        description="Phân tích chuyên sâu theo doanh thu, sản phẩm, danh mục, khu vực, tháng/quý và khách hàng.",
        phase_ready="Giai đoạn 4",
        phase_logic="Hoàn thành Giai đoạn 4",
    ),
    PageSpec(
        id="forecasting",
        module_number="04",
        title="Revenue Forecasting",
        nav_label="Revenue Forecasting",
        icon="🔮",
        page_path="pages/4_Forecasting.py",
        description="Dự báo doanh thu theo tháng bằng 7 mô hình chuỗi thời gian và khoảng tin cậy khoa học.",
        phase_ready="Giai đoạn 5",
        phase_logic="Hoàn thành Giai đoạn 5",
    ),
    PageSpec(
        id="model_evaluation",
        module_number="05",
        title="Model Evaluation",
        nav_label="Model Evaluation",
        icon="🎯",
        page_path="pages/5_Model_Evaluation.py",
        description="Đánh giá hiệu suất mô hình theo MAE, RMSE, WAPE, MAPE, sMAPE và xếp hạng đa tiêu chí.",
        phase_ready="Giai đoạn 6",
        phase_logic="Hoàn thành Giai đoạn 6",
    ),
    PageSpec(
        id="business_insights",
        module_number="06",
        title="Business Insights",
        nav_label="Business Insights",
        icon="💡",
        page_path="pages/6_Business_Insights.py",
        description="Tổng hợp nhận định kinh doanh có bằng chứng số liệu và gợi ý hành động tương ứng.",
        phase_ready="Giai đoạn 7",
        phase_logic="Hoàn thành Giai đoạn 7",
    ),
    PageSpec(
        id="reports",
        module_number="07",
        title="Reports & Export",
        nav_label="Reports & Export",
        icon="📄",
        page_path="pages/7_Reports.py",
        description="Tạo báo cáo quản trị hoàn chỉnh và xuất định dạng PDF, Excel, CSV cùng lịch sử phân tích.",
        phase_ready="Giai đoạn 8",
        phase_logic="Hoàn thành Giai đoạn 8",
    ),
]

PAGE_MAP: Dict[str, PageSpec] = {page.id: page for page in PAGES}

# SalesInsight — Database Schema & ERD (Phase 9)

Hệ thống hỗ trợ song song **Local Mode** (SQLite + CSV cục bộ, mặc định) và **SQL Server Mode** (Microsoft SQL Server + SQLAlchemy 2.0 + PyODBC).

## 1. Sơ đồ quan hệ thực thể (ERD)

```mermaid
erDiagram
    Datasets ||--o{ SalesTransactions : contains
    Datasets ||--o{ ETLHistory : audits
    Datasets ||--o{ ModelEvaluations : evaluates
    Datasets ||--o{ ForecastResults : forecasts
    Datasets ||--o{ AnalysisHistory : logs
    Categories ||--o{ Products : classifies
    Products ||--o{ SalesTransactions : sold_in
    Customers ||--o{ SalesTransactions : places
    ModelEvaluations ||--o{ ForecastResults : produces

    Datasets {
        nvarchar dataset_id PK
        nvarchar dataset_name
        nvarchar source_file_name
        nvarchar content_hash
        int raw_row_count
        int clean_row_count
        float quality_score
        nvarchar revenue_mode
    }
    Categories {
        int category_id PK
        nvarchar category_name UK
    }
    Products {
        int product_id PK
        nvarchar stock_code
        nvarchar product_name
        int category_id FK
    }
    Customers {
        int customer_id PK
        nvarchar external_customer_id UK
        nvarchar country
    }
    SalesTransactions {
        bigint transaction_id PK
        nvarchar dataset_id FK
        nvarchar invoice_no
        datetime2 invoice_date
        int product_id FK
        int customer_id FK
        nvarchar country
        float quantity
        float unit_price
        float line_revenue
        bit is_cancelled
        bit is_return
        bit is_outlier
        nvarchar year_month
    }
    ETLHistory {
        nvarchar processing_id PK
        nvarchar dataset_id FK
        nvarchar status
        int input_rows
        int output_rows
        int dropped_rows
        float quality_score
    }
    ModelEvaluations {
        int eval_id PK
        nvarchar run_id
        nvarchar dataset_id FK
        nvarchar model_id
        float mae
        float rmse
        float wape
        float mape
        float smape
        float bias
        int rank_order
        bit is_recommended
    }
    ForecastResults {
        bigint forecast_id PK
        nvarchar run_id
        nvarchar dataset_id FK
        int eval_id FK
        nvarchar model_id
        nvarchar target_period
        float actual_revenue
        float predicted_revenue
        float lower_bound
        float upper_bound
        bit is_holdout
    }
    AnalysisHistory {
        nvarchar history_id PK
        nvarchar dataset_id FK
        nvarchar action_type
        nvarchar export_format
        nvarchar summary
        nvarchar created_at
    }
    SchemaMigrations {
        varchar version PK
        nvarchar description
        varchar checksum
        varchar applied_at
    }
```

## 2. Danh mục bảng & chỉ mục hiệu năng

| Bảng | Vai trò | Khóa chính | Khóa ngoại / Ràng buộc | Index chính |
|---|---|---|---|---|
| `Datasets` | Metadata độc lập từng dataset | `dataset_id` | CHECK `quality_score` 0–100, `revenue_mode` | `content_hash`, `updated_at DESC` |
| `Categories` | Danh mục sản phẩm chuẩn hóa | `category_id` (INT IDENTITY) | UNIQUE `category_name` | `category_name` |
| `Products` | Danh mục SKU/Sản phẩm | `product_id` (INT IDENTITY) | FK → `Categories`, UNIQUE(`stock_code`, `product_name`) | `product_name`, `category_id` |
| `Customers` | Hồ sơ khách hàng định danh | `customer_id` (INT IDENTITY) | UNIQUE `external_customer_id` | `country` |
| `SalesTransactions` | Sự kiện bán hàng đã làm sạch | `transaction_id` (BIGINT IDENTITY) | FK → `Datasets` (CASCADE), `Products`, `Customers` | `(dataset_id, invoice_date)`, `(dataset_id, year_month)`, `(dataset_id, product_id)`, `(dataset_id, country)`, `invoice_no` |
| `ETLHistory` | Nhật ký kiểm toán các lần chạy ETL | `processing_id` | FK → `Datasets` (CASCADE), CHECK `status` | `(dataset_id, started_at DESC)` |
| `ModelEvaluations` | Kết quả kiểm định & xếp hạng 5 chiều | `eval_id` (INT IDENTITY) | FK → `Datasets` (CASCADE) | `(dataset_id, run_id)`, `run_id` |
| `ForecastResults` | Điểm dự báo holdout & tương lai | `forecast_id` (BIGINT IDENTITY) | FK → `Datasets` (CASCADE), `ModelEvaluations` | `(dataset_id, run_id, target_period)` |
| `AnalysisHistory` | Lịch sử ETL, dự báo, xuất PDF/Excel/CSV | `history_id` | FK → `Datasets` (CASCADE) | `(dataset_id, created_at DESC)`, `action_type` |
| `SchemaMigrations` | Kiểm soát phiên bản schema không mất dữ liệu | `version` | — | PK |

## 3. Tệp SQL & Migration đi kèm

- `sql/001_schema_sqlserver.sql` — DDL tạo đầy đủ 10 bảng (idempotent).
- `sql/002_migrations_v2.sql` — Migration cộng thêm (không xóa bảng/dữ liệu) bổ sung cột Phase 6 (`smape`, `bias`, `selection_scores_json`, `selection_rationale`).
- `sql/003_queries_verification.sql` — Truy vấn đối soát kế toán `Gross Revenue - Return Value = Net Revenue` (loại trừ đơn hủy).

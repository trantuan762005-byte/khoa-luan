# SalesInsight — Kiến trúc hệ thống (System Architecture)

SalesInsight áp dụng kiến trúc phân tầng rõ ràng kết hợp **Repository Pattern** và **Service Layer** nhằm tách biệt hoàn toàn giao diện Streamlit khỏi logic nghiệp vụ, thuật toán dự báo và truy vấn cơ sở dữ liệu.

## 1. Sơ đồ 4 tầng

```text
┌────────────────────────────────────────────────────────────────────────┐
│  1. PRESENTATION LAYER (Streamlit UI)                                  │
│  app.py  |  pages/1_Overview.py ... pages/7_Reports.py                 │
│  src/ui/state.py (Session State)  |  src/ui/components.py (Design)     │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ calls pure services (zero raw SQL)
┌───────────────────────────────────▼────────────────────────────────────┐
│  2. SERVICE & DOMAIN LAYER                                             │
│  • src/data/       (Loader, Mapping, Validator, Cleaner, ETL Pipeline) │
│  • src/analytics/  (KPI, Revenue, Product/Category/Region, Charts)     │
│  • src/forecasting/(Series, EDA, 7 Models, Evaluation, Pipeline)       │
│  • src/insights/   (Evidence-based Business Insights Engine)           │
│  • src/reports/    (ReportContext, PDF ReportLab, Excel, UTF-8-SIG CSV)│
│  • src/database/service.py (DatabaseService façade)                    │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ Repository Contract
┌───────────────────────────────────▼────────────────────────────────────┐
│  3. DATA ACCESS & REPOSITORY LAYER                                     │
│  • BaseDatasetRepository (abstract contract)                           │
│  • LocalDatasetRepository     (SQLite + immutable raw/processed CSV)   │
│  • SQLServerDatasetRepository (SQLAlchemy 2.0 + PyODBC, ORM batching)  │
│  • ForecastStore & ReportHistoryStore                                  │
│  • LocalMigrationRunner & SQLServerMigrationRunner (additive)          │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│  4. STORAGE LAYER                                                      │
│  • Local Mode: data/salesinsight_local.db + data/raw + data/processed  │
│  • SQL Server Mode: Microsoft SQL Server (9 tables + SchemaMigrations) │
└────────────────────────────────────────────────────────────────────────┘
```

## 2. Nguyên tắc thiết kế cốt lõi

1. **Raw Data Immutability:** Tệp tải lên gốc không bao giờ bị ghi đè bởi bước làm sạch; mỗi phiên ETL tạo `processing_id` và lưu nhật ký quy tắc riêng biệt.
2. **Accounting Consistency:** Toàn bộ KPI, biểu đồ, dự báo và báo cáo PDF/Excel/CSV dùng chung một quy tắc duy nhất: loại trừ hóa đơn hủy (`IsCancelled` / `InvoiceNo` bắt đầu bằng `'C'`), bảo toàn `Gross Revenue - Return Value = Net Revenue`.
3. **Zero Fabricated Data:** Mọi màn hình có trạng thái `Empty` / `Loading` / `Error` trung thực khi chưa có dữ liệu hoặc thiếu cột mở rộng (`Category`, `Country`, `CustomerID`).
4. **Security-by-Default:** Không hardcode mật khẩu; sử dụng `.env` (gitignored) + `.env.example`; xây dựng chuỗi kết nối qua `URL.create()`; kiểm tra đầu vào bằng `src/database/validation.py` trước khi ghi DB; truy vấn SQLAlchemy tham số hóa hoàn toàn.

# SalesInsight — Retail Sales Analytics & Forecasting Platform

Nền tảng phân tích doanh thu bán lẻ, dự báo chuỗi thời gian, đánh giá mô hình khoa học, sinh nhận định kinh doanh có bằng chứng và xuất báo cáo điều hành (**Phases 1–10** — phục vụ khóa luận tốt nghiệp đại học).

## Tính năng chính (7 Module)

1. **Overview Dashboard (`pages/1_Overview.py`):** KPI thực tế (`Gross Revenue`, `Return Value`, `Net Revenue`, `Orders`, `Products Sold`, `AOV`, `Growth`), biểu đồ xu hướng và bộ lọc đồng bộ.
2. **Data Management (`pages/2_Data_Management.py`):** Tải CSV/Excel, ánh xạ cột linh hoạt, kiểm định chất lượng, làm sạch minh bạch, ETL Pipeline, panel kiểm tra kết nối DB & chạy Migration an toàn.
3. **Sales Analytics (`pages/3_Sales_Analytics.py`):** Doanh thu Ngày/Tuần/Tháng/Quý/Năm, MoM/QoQ/YoY, Top sản phẩm, danh mục, khu vực và khách hàng.
4. **Revenue Forecasting (`pages/4_Forecasting.py`):** Chuỗi thời gian tháng (không tự điền `0`), EDA (ADF, Decomposition, ACF/PACF), 7 mô hình (Naive, Moving Average, SES, Holt Linear, Holt-Winters, ARIMA, SARIMA) & kiểm định chống rò rỉ dữ liệu.
5. **Model Evaluation (`pages/5_Model_Evaluation.py`):** MAE, RMSE, WAPE, MAPE (tự tắt khi `0`/âm), sMAPE, Bias, kiểm tra tính công bằng, xếp hạng 5 chiều kèm lý do lựa chọn và lịch sử đánh giá.
6. **Business Insights (`pages/6_Business_Insights.py`):** Nhận định tự động phân tách rõ bằng chứng xác nhận, giả thuyết cần kiểm chứng và đề xuất hành động.
7. **Reports & Export (`pages/7_Reports.py`):** Xem trước trực tiếp và xuất **PDF 11 phần** (ReportLab), **Excel 8 sheet** (OpenPyXL), **4 file CSV UTF-8-SIG** kèm lịch sử xuất báo cáo.

## Cài đặt & chạy nhanh

```bash
cd SalesInsight
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # Mặc định Local Mode (SQLite + CSV)
pytest -v                       # Chạy kiểm thử tự động
streamlit run app.py            # Mở http://localhost:8501
```

## Chế độ cơ sở dữ liệu

- **Local Mode (mặc định):** SQLite (`data/salesinsight_local.db`) + tệp raw/processed cục bộ — chạy ngay không cần SQL Server.
- **SQL Server Mode:** Đặt `SALESINSIGHT_STORAGE_MODE=sql_server` và cấu hình biến môi trường trong `.env` (dựa trên `.env.example`). Có sẵn script `sql/001_schema_sqlserver.sql`, `sql/002_migrations_v2.sql` và `sql/003_queries_verification.sql`.

## Cấu trúc thư mục

```text
SalesInsight/
├── app.py                        # Điểm vào & trang chủ điều hướng
├── config.py                     # Cấu hình tập trung, design tokens & danh sách trang
├── requirements.txt              # Danh sách thư viện Python (Phases 2–10)
├── .env.example                  # Mẫu cấu hình môi trường (không chứa mật khẩu thật)
├── .gitignore                    # Chặn .env, *.db, raw/processed uploads
├── data/sample/                  # Bộ dữ liệu mẫu CSV
├── docs/                         # Tài liệu khóa luận (ERD, Architecture, Methodology, User Guide, Deployment)
├── sql/                          # T-SQL schema, migration cộng thêm & truy vấn đối soát
├── pages/                        # 7 module Streamlit
├── src/
│   ├── ui/                       # Session state & reusable design components
│   ├── data/                     # Loader, mapping, validator, cleaner, ETL pipeline
│   ├── analytics/                # KPI, time/dimension analytics, Plotly charts
│   ├── forecasting/              # Monthly series, EDA, 7 models, 5D evaluation, pipeline
│   ├── insights/                 # Evidence-based business insights engine
│   ├── reports/                  # ReportContext, PDF, Excel, CSV UTF-8-SIG, history
│   └── database/                 # Connection, ORM models, validation, migrations, repos, service
└── tests/                        # Pytest suite (test_phase3 .. test_phase10)
```

## Tài liệu chi tiết

- [Database ERD & Data Dictionary](docs/DATABASE_ERD.md)
- [Kiến trúc hệ thống](docs/ARCHITECTURE.md)
- [Phương pháp luận dự báo & đánh giá](docs/FORECASTING_METHODOLOGY.md)
- [Hướng dẫn sử dụng](docs/USER_GUIDE.md)
- [Kiểm thử, bảo mật & triển khai](docs/TESTING_AND_DEPLOYMENT.md)

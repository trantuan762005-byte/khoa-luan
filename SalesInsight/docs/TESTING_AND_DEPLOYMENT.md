# SalesInsight — Kiểm thử, Bảo mật & Triển khai (Phase 10)

## 1. Hướng dẫn cài đặt & triển khai trên máy cá nhân

### Yêu cầu môi trường
- Python **3.10+** (khuyến nghị Python 3.11)
- Trình duyệt hiện đại (Chrome / Edge / Firefox)
- *(Tùy chọn cho SQL Server Mode)*: Microsoft SQL Server 2019/2022 hoặc SQL Server Express + **Microsoft ODBC Driver 17/18 for SQL Server**

### Các bước cài đặt nhanh (Local Mode — mặc định)
```bash
cd SalesInsight

# 1. Tạo môi trường ảo
python -m venv .venv

# 2. Kích hoạt môi trường ảo
# Windows (PowerShell/CMD):
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 3. Cài đặt toàn bộ thư viện
pip install --upgrade pip
pip install -r requirements.txt

# 4. (Tùy chọn) Tạo tệp cấu hình môi trường
cp .env.example .env

# 5. Chạy toàn bộ bộ kiểm thử
pytest -v

# 6. Khởi chạy ứng dụng web Streamlit
streamlit run app.py
```
Truy cập `http://localhost:8501`.

### Kích hoạt SQL Server Mode (tùy chọn)
1. Mở SQL Server Management Studio (SSMS) và tạo database `SalesInsightDB`.
2. Chạy script `sql/001_schema_sqlserver.sql` (hoặc để ứng dụng tự khởi tạo an toàn khi bấm **Chạy Migration an toàn**).
3. Chỉnh tệp `.env` (tuyệt đối không commit lên Git):
   ```env
   SALESINSIGHT_STORAGE_MODE=sql_server
   SQLSERVER_HOST=localhost
   SQLSERVER_PORT=1433
   SQLSERVER_DB=SalesInsightDB
   SQLSERVER_USER=your_sql_login
   SQLSERVER_PASSWORD=your_strong_password
   SQLSERVER_DRIVER=ODBC Driver 17 for SQL Server
   SQLSERVER_ENCRYPT=true
   SQLSERVER_TRUST_CERT=true
   ```
4. Khởi chạy lại `streamlit run app.py`, vào **Data Management → Cơ sở dữ liệu & Schema Migration → Kiểm tra kết nối**.

## 2. Danh mục bộ kiểm thử (Test Suite)

| Tệp kiểm thử | Phạm vi kiểm tra |
|---|---|
| `tests/test_phase3_etl.py` | Tải CSV/Excel, encoding, mapping, validation, cleaning, ETL & LocalRepository |
| `tests/test_phase4_analytics.py` | KPI thực, đối soát `Gross - Return = Net`, loại trừ đơn hủy, MoM/QoQ/YoY, chiều phân tích |
| `tests/test_phase5_forecasting.py` | Chuỗi thời gian tháng, tháng thiếu, chia fold chống leakage, 7 mô hình & ForecastStore |
| `tests/test_phase6_evaluation.py` | MAE/RMSE/WAPE/MAPE/sMAPE/Bias, biên `0`/âm, xếp hạng 5 chiều, di trú schema SQLite |
| `tests/test_phase7_insights.py` | Tăng/giảm/`CRITICAL`/`WARNING`, thiếu dữ liệu (`NEUTRAL`), cảnh báo dự báo âm & WAPE > 25% |
| `tests/test_phase8_reports.py` | 4 file CSV UTF-8-SIG tiếng Việt, ReportHistoryStore, Excel 8 sheet & PDF 11 phần |
| `tests/test_phase9_database.py` | SQLServerConfig che mật khẩu, `.env` loader, input validation, Migration idempotent, DatabaseService |
| `tests/test_phase10_e2e.py` | Điều hướng, duy nhất widget key, quét bảo mật, xử lý lỗi upload, luồng E2E từ sample CSV |

## 3. Báo cáo kiểm chứng trung thực

- **Đã kiểm chứng trực tiếp trong môi trường container (Python 3.11.2 stdlib):** biên dịch cú pháp (`py_compile`) toàn bộ mã nguồn, tính duy nhất của toàn bộ static widget keys, điều hướng `config.PAGES`, quét bảo mật cơ bản, các bài kiểm thử thuần Python cho Phase 6, 7, 8 (CSV & history), 9 (config masking, validation, migrations SQLite, `DatabaseService`), và 10 (error handling upload & sample CSV inspection).
- **Cần chạy bổ sung trên máy cá nhân có đủ thư viện & SQL Server:**
  - `pytest -v` cho các test phụ thuộc `pandas`, `numpy`, `plotly`, `openpyxl`, `reportlab`, `statsmodels`, `scikit-learn`.
  - Kết nối thực tế tới Microsoft SQL Server bằng `sql/001_schema_sqlserver.sql` + `test_sqlserver_repository_optional_integration`.
  - Chụp ảnh màn hình (Screenshots) 7 module phục vụ báo cáo khóa luận sau khi chạy `streamlit run app.py`.
  - Đẩy mã nguồn lên GitHub Repository cá nhân (đã có sẵn `.gitignore` chặn `.env`, DB cục bộ và tệp tải lên).

## 4. Đánh giá hiệu năng & khuyến nghị mở rộng dataset lớn

- **Bulk insert theo lô 1,000 dòng** trong `SQLServerDatasetRepository.save_processed_dataset`.
- **Composite indexes** trên `(dataset_id, invoice_date)`, `(dataset_id, year_month)`, `(dataset_id, product_id)`, `(dataset_id, country)`.
- **Giới hạn hiển thị/xuất hợp lý** (20,000 dòng đầu cho sheet Raw/Processed Excel để tránh treo RAM/file quá nặng).
- **Tối ưu tiếp theo nếu > 500k dòng:** Chuyển sang lưu Processed Data định dạng Parquet (`pyarrow`) và dùng `st.cache_data` theo `data_hash` / `filter_signature`.

## 5. Checklist bảo mật đã áp dụng

- [x] Không hardcode mật khẩu/API key trong mã nguồn.
- [x] Cung cấp `.env.example` và chặn `.env`, `*.db`, `data/raw/`, `data/processed/` trong `.gitignore`.
- [x] Che mật khẩu (`********`) trong `safe_summary()` và lọc mật khẩu khỏi thông báo lỗi kết nối.
- [x] Sử dụng SQLAlchemy `URL.create()` và truy vấn tham số hóa hoàn toàn.
- [x] Kiểm tra hợp lệ `dataset_id`, `processing_id`, `quality_score`, giao dịch và `action_type` trước khi ghi DB.
- [x] Kiểm tra định dạng/kích thước file tải lên và giới hạn đường dẫn lưu trữ trong `RAW_DATA_DIR`/`PROCESSED_DATA_DIR`.
- [x] Escape XML (`xml.sax.saxutils.escape`) cho văn bản động đưa vào ReportLab `Paragraph`.

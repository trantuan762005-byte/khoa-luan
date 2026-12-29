# SalesInsight — Hướng dẫn sử dụng (User Guide)

## Quy trình chuẩn End-to-End qua 7 Module

### Bước 1 — Module 02: Data Management (`pages/2_Data_Management.py`)
1. Mở expander **Cơ sở dữ liệu & Schema Migration** để kiểm tra chế độ (`local` hoặc `sql_server`), test kết nối và chạy migration an toàn nếu cần.
2. Tải tệp CSV/Excel (`.csv`, `.xlsx`, `.xls`) hoặc nạp bộ dữ liệu mẫu (`data/sample/sample_retail_sales.csv`).
3. Kiểm tra **ánh xạ cột (Column Mapping)** — bắt buộc 4 cột `InvoiceDate`, `Product`, `Quantity`, `UnitPrice`; tùy chọn `InvoiceNo`, `StockCode`, `Category`, `CustomerID`, `Country`.
4. Xem báo cáo kiểm định chất lượng (Validation) và chọn quy tắc làm sạch (mặc định chỉ gắn cờ ngoại lai `flag_only`, không tự ý xóa).
5. Nhấn **Chạy ETL Pipeline & Lưu bộ dữ liệu** để tạo bản sạch và kích hoạt dataset.

### Bước 2 — Module 01: Overview Dashboard (`pages/1_Overview.py`)
- Xem tổng quan KPI thực (`Gross Revenue`, `Return Value`, `Net Revenue`, `Orders`, `Products Sold`, `AOV`, `Growth`), xu hướng doanh thu và lọc đồng bộ theo ngày/danh mục/khu vực/sản phẩm.

### Bước 3 — Module 03: Sales Analytics (`pages/3_Sales_Analytics.py`)
- Khám phá doanh thu theo Ngày/Tuần/Tháng/Quý/Năm, so sánh MoM/QoQ/YoY (khi đủ dữ liệu), Top 10 sản phẩm, danh mục, khu vực và khách hàng.

### Bước 4 — Module 04: Revenue Forecasting (`pages/4_Forecasting.py`)
- Kiểm tra tính toàn vẹn chuỗi thời gian tháng và kết quả EDA (ADF, Decomposition, ACF/PACF).
- Chọn `horizon` (mặc định 3 tháng), phương pháp kiểm định (`rolling_origin`, `expanding_window`, `time_series_split`), các mô hình phù hợp và chạy huấn luyện.

### Bước 5 — Module 05: Model Evaluation (`pages/5_Model_Evaluation.py`)
- Xem định nghĩa chỉ số, cảnh báo công bằng giữa các mô hình, bảng điểm 5 tiêu chí, lý do chọn mô hình khuyến nghị, 5 biểu đồ đối chiếu (Actual vs Predicted, Residual, Error Distribution, Metrics, 5D Score), tải CSV chỉ số và tra cứu lịch sử chạy.

### Bước 6 — Module 06: Business Insights (`pages/6_Business_Insights.py`)
- Lọc nhận định theo nhóm (`REVENUE`, `PRODUCT`, `CATEGORY`, `FORECAST`) và mức độ (`POSITIVE`, `WARNING`, `CRITICAL`, `NEUTRAL`).
- Mỗi thẻ phân tách rõ: **Bằng chứng xác nhận**, **Giả thuyết cần kiểm chứng**, và **Hành động đề xuất**.

### Bước 7 — Module 07: Reports & Export (`pages/7_Reports.py`)
- Chọn dataset, khoảng thời gian, tích chọn các mục **PDF (11 phần)** hoặc **Excel (8 sheet)**, điền người lập/ghi chú quản lý.
- Xem trước trực tiếp toàn bộ bảng số liệu, sau đó tải **PDF (ReportLab)**, **Excel (OpenPyXL)** hoặc **4 file CSV UTF-8-SIG** (tự ghi vào lịch sử xuất báo cáo).

## Mẹo hiển thị tiếng Việt trong PDF
Đặt tệp font TTF hỗ trợ tiếng Việt (ví dụ `BeVietnamPro-Regular.ttf` hoặc `DejaVuSans.ttf`) vào thư mục `SalesInsight/assets/fonts/` nếu máy chủ chưa có sẵn font hệ thống.

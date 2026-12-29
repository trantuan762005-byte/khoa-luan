# SalesInsight — Phương pháp luận Dự báo & Đánh giá Mô hình

## 1. Chuẩn bị chuỗi thời gian (Time Series Preparation)

- Đầu vào lấy từ **Processed Data**, tổng hợp `Net Revenue` theo từng tháng (`MonthStart`).
- Sắp xếp tăng dần theo thời gian, không trùng lặp tháng.
- **Chính sách tháng thiếu minh bạch:** Phân biệt rõ tháng không có giao dịch và tháng bị thiếu dữ liệu; **không tự động điền `0`** khi chưa xác định nguyên nhân (hỗ trợ người dùng chọn chiến lược xử lý rõ ràng).

## 2. Phân tích khám phá chuỗi thời gian (EDA)

- Biểu đồ chuỗi thời gian gốc, xu hướng (Trend), tính mùa vụ (Seasonality) và phân phối doanh thu tháng.
- Kiểm định tính dừng **ADF (Augmented Dickey-Fuller Test)**.
- Phân rã mùa vụ (**Seasonal Decomposition**) khi đủ số chu kỳ.
- Phân tích tự tương quan **ACF / PACF** kèm diễn giải ngôn ngữ dễ hiểu.

## 3. Bảy mô hình dự báo triển khai thực tế

| Mô hình | Nhóm | Điều kiện tối thiểu | Ghi chú |
|---|---|---|---|
| Naive Forecast | Baseline | ≥ 6 tháng | Dự báo bằng giá trị kỳ gần nhất |
| Moving Average | Baseline | ≥ 6 tháng | Trung bình trượt `k` tháng gần nhất |
| Simple Exponential Smoothing (SES) | Exponential Smoothing | ≥ 6 tháng | Phù hợp chuỗi không xu hướng mạnh |
| Holt's Linear Trend | Exponential Smoothing | ≥ 12 tháng | Bắt kịp xu hướng tăng/giảm |
| Holt-Winters | Seasonal | ≥ 24 tháng (`s=12`) | Xu hướng + mùa vụ năm |
| ARIMA | Statistical | ≥ 12 tháng | Tự hồi quy tích hợp trung bình trượt |
| SARIMA | Seasonal | ≥ 24 tháng (`s=12`) | ARIMA kết hợp mùa vụ chu kỳ 12 tháng |

Mỗi mô hình tự kiểm tra điều kiện áp dụng (`SUCCESS` / `SKIPPED` kèm lý do rõ ràng), bắt lỗi hội tụ an toàn và sinh khoảng tin cậy (Prediction Interval).

## 4. Chiến lược kiểm định chống rò rỉ dữ liệu (Leakage-Free Validation)

- **Rolling Forecasting Origin** (khuyến nghị)
- **Expanding Window**
- **Time Series Holdout Split**

Dữ liệu tương lai tuyệt đối không được dùng trong tập huấn luyện ở bất kỳ fold nào.

## 5. Bộ chỉ số đánh giá & xử lý ngoại lệ

- **MAE** = `mean(|y_t - ŷ_t|)`
- **RMSE** = `sqrt(mean((y_t - ŷ_t)²))`
- **WAPE** = `sum(|y_t - ŷ_t|) / sum(|y_t|) × 100` → trả `N/A` nếu `sum(|y_t|) == 0`.
- **MAPE** = `mean(|(y_t - ŷ_t) / y_t|) × 100` → tự động **tắt (`N/A`)** nếu bất kỳ `y_t == 0` hoặc `y_t < 0` (do hoàn trả).
- **sMAPE** = `mean(2|y_t - ŷ_t| / (|y_t| + |ŷ_t|)) × 100` → xử lý `(0, 0)` bằng `0%`.
- **Bias** = `mean(y_t - ŷ_t)` (dương: dự báo thấp hơn thực tế; âm: dự báo cao hơn thực tế).

## 6. Xếp hạng & lựa chọn mô hình đa tiêu chí (5 chiều)

Tất cả tiêu chí quy đổi về thang **0–100 (càng cao càng tốt)** trước khi gộp thành `composite_score` (càng thấp càng tốt):

| Tiêu chí | Trọng số | Cách đánh giá |
|---|---:|---|
| Accuracy | **40%** | Kết hợp chuẩn hóa WAPE, RMSE và sMAPE |
| Stability | **20%** | Độ ổn định WAPE qua các cửa sổ kiểm định |
| Data Suitability | **15%** | Độ phù hợp với độ dài chuỗi, mùa vụ và dấu dữ liệu |
| Forecast Consistency | **13%** | Phạt dự báo âm bất thường, vọt > 2.5× đỉnh lịch sử hoặc dao động quá lớn |
| Complexity (Parsimony) | **12%** | Ưu tiên mô hình gọn nhẹ, dễ diễn giải khi độ chính xác tương đương |

Hệ thống kiểm tra **tính công bằng (Comparability)** để cảnh báo nếu có mô hình chạy trên số fold khác chuẩn, đồng thời xuất đoạn giải thích lựa chọn (`selection_rationale`) hoàn toàn từ số liệu thực.

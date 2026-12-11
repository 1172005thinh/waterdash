# Bảng truy xuất số liệu và trạng thái xác minh

Ngày khảo sát: 11/12/2026. Bảng này là ghi chú kiểm soát nội bộ dùng để rà soát báo cáo; các thông số cấu hình được phân biệt với kết quả đo.

| Nội dung | Giá trị | Đơn vị | Nguồn | Trạng thái xác minh |
|---|---:|---|---|---|
| Kích thước `weekly.csv` | 28,632,561 | byte | `data/raw/weekly.csv`; file stat | Đã kiểm tra tại workspace |
| MD5 `weekly.csv` | `e5359de0f0ba74b9e684b74205b6ad97` | checksum | `Get-FileHash`; `data/README.md` | Khớp |
| Số điểm quan trắc | 149 | site | `data/README.md`; `metrics.json` | Được tài liệu và artifact hỗ trợ |
| Số dòng nguồn đầy đủ | 217,751 | row | `data/README.md` | Tài liệu project; không tự tính lại trong lượt này |
| Giai đoạn dữ liệu | 2007-10-29 – 2018-12-24 | ngày | `data/README.md`; artifact metrics | Được tài liệu/artifact hỗ trợ |
| ML input rows | 54,697 | row | `ml/artifacts/metrics.json` | Artifact thực nghiệm hiện có |
| ML supervised examples | 49,148 | example | `ml/artifacts/metrics.json` | Artifact thực nghiệm hiện có |
| Tập test mô hình | 8,984 | example | `metrics.json` → `test.selected_model.n` | Đã đọc metrics |
| Mẫu so sánh với persistence | 8,946 | example | `metrics.json` → common model/persistence | Đã đọc metrics |
| MAE mô hình trên mẫu so sánh | 0.5793075 | mg/L | `metrics.json` → `selected_model_where_persistence_available.mae` | Đã đọc metrics |
| MAE persistence baseline | 0.5889112 | mg/L | `metrics.json` → `persistence_baseline.mae` | Đã đọc metrics |
| RMSE mô hình trên mẫu so sánh | 1.0521141 | mg/L | `metrics.json` → `selected_model_where_persistence_available.rmse` | Đã đọc metrics |
| RMSE persistence baseline | 1.0843273 | mg/L | `metrics.json` → `persistence_baseline.rmse` | Đã đọc metrics |
| Model test R², mẫu so sánh | 0.8393597 | không đơn vị | `metrics.json` → `selected_model_where_persistence_available.r2` | Đã đọc metrics |
| Persistence test R² | 0.8293723 | không đơn vị | `metrics.json` → `persistence_baseline.r2` | Đã đọc metrics |
| Model horizon | 7 | ngày | `metrics.json`; `ml/forecasting.py` | Artifact hiện có |
| Tập test đến | 2018-12-24 | ngày | `metrics.json` → `split_dates.test_end` | Artifact hiện có |
| Forecast artifact output rows | 149 | row | `ml/artifacts/forecasts.csv` | Đếm dòng CSV tại workspace |
| Giá trị nội suy | 28,065 | cell | `docs/imputation.md` | Báo cáo của pipeline; không chạy ETL lại |
| Tỷ lệ ô trống được điền | 37.0 | % | `docs/imputation.md` | Báo cáo của pipeline |
| Ngưỡng khoảng nội suy | ≤ 4 | tuần | `backend/app/domain/imputation.py`; `docs/imputation.md` | Mã và tài liệu đồng nhất |
| Nginx API rate | 20 | request/giây/IP | `deploy/nginx/default.conf` | Thông số cấu hình; không phải tải đã đo |
| Nginx burst | 40 | request | `deploy/nginx/default.conf` | Thông số cấu hình; không phải tải đã đo |
| Nginx upstream timeout | 60 | giây | `deploy/nginx/default.conf` | Thông số cấu hình |
| Public host port | 8080 → 80 | TCP port | `deploy/docker-compose.yml` | Thông số cấu hình |
| API internal port | 8000 | TCP port | `deploy/docker-compose.yml`; `deploy/docker/Dockerfile` | Thông số cấu hình |
| Docker API base | Python 3.11 slim | image tag | `deploy/docker/Dockerfile` | Thông số cấu hình |
| Web image | nginx:1.27-alpine | image tag | `deploy/docker-compose.yml` | Thông số cấu hình |
| CPU/RAM host | Chưa có số liệu | — | Không thấy trong workspace | Unverified; không đưa giá trị cụ thể vào báo cáo |
| API latency / throughput | Chưa đo | ms / req/s | Không thấy benchmark hoặc log | Unverified; không suy đoán |
| Concurrent users / error rate | Chưa đo | user / % | Không thấy load test | Unverified |
| Cost / availability | Chưa có số liệu thực tế | USD / % | Không có hóa đơn/monitoring | Unverified |
| AWS resources | Chưa triển khai | — | `docs/ROADMAP.md` A2–A18 todo; không có Terraform | Designed / Planned |
| CI/CD | Chưa có workflow | — | ROADMAP B7 todo; không có `.github/workflows` | Planned |
| Docker Compose syntax | Hợp lệ | — | `docker compose -f deploy/docker-compose.yml config --quiet` | Kiểm tra thành công; chưa khởi chạy container |
| Pytest | Không chạy trong lượt này | — | Có source trong `tests/`, không có log gần đây | Chưa xác minh kết quả pass |
| Triển khai hungthinhcloud | Chưa xác minh | — | Thiếu OS, URL/endpoint, log hoặc ảnh triển khai | Unverified |
| Giấy phép dataset | Chưa nêu trên Figshare theo `data/README.md` | — | Ghi chú dataset, kiểm tra API ngày 2026-12-10 theo repo | Cần xác nhận trước khi công khai |

Không đưa vào báo cáo số CPU, RAM, latency, throughput, số người dùng đồng thời, chi phí AWS, availability hay error rate vì không có kết quả đo trong workspace. Các con số rate-limit/port/image là cấu hình, không được diễn giải thành hiệu năng thực tế.

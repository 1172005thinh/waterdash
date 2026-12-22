# Bảng truy xuất số liệu và trạng thái xác minh

Ngày khảo sát: 22/12/2026 (cập nhật sau merge commit `dbc0412` / PR #8 `feat/postgres-parquet-vnwqi-admin`). Bảng này là ghi chú kiểm soát nội bộ dùng để rà soát báo cáo; các thông số cấu hình được phân biệt với kết quả đo.

| Nội dung | Giá trị | Đơn vị | Nguồn | Trạng thái xác minh |
|---|---:|---|---|---|
| Tập dữ liệu mặc định (VN) | `vn-hcmc-2013-2024` | dataset | `backend/app/domain/dataset.py`; Zenodo `10.5281/zenodo.23800911` | Đã tải và xác minh |
| Dung lượng gói Zenodo HCMC | 365,014 | byte | `data/raw/vn_hcmc_2013_2024/CWPI_HCMC_2013-2024_data.zip` | Đã kiểm tra tại workspace |
| MD5 `CWPI_HCMC_2013-2024_data.zip` | `86b9b2659d579707ceeb73ba2ff6381d` | checksum | `Get-FileHash`; `backend/app/domain/dataset.py` | Khớp |
| MD5 `data_CWPI.csv` | `f2e550396390a5f79a84250d62d6e8b2` | checksum | Output ETL `load_vn_hcmc` (22/12/2026) | Đã kiểm tra khi chạy ETL |
| Số trạm quan trắc HCMC | 47 | trạm | `load_vn_hcmc`; `GET /api/v1/overview` | Đã chạy thực nghiệm |
| Số bản ghi đo HCMC | 25,536 | row | `load_vn_hcmc` (`25,406` `ok`, `130` `suspect`, `0` `invalid`) | Đã chạy thực nghiệm |
| Giai đoạn dữ liệu HCMC | 2013-01-01 – 2024-12-01 | ngày (tháng) | `load_vn_hcmc`; 7 chỉ báo (`pH`, `DO`, `COD`, `NH4N`, `NO2N`, `TSS`, `Coliform`) | Đã chạy thực nghiệm |
| Tỷ lệ đạt mức trung bình trở lên (`vn_wqi`, HCMC) | 80.9 | % | `GET /api/v1/overview` (`very_good=6`, `good=12`, `medium=20`, `poor=9`) | Đã kiểm tra qua API |
| Phân vùng Parquet HCMC | 12 | file | `/data/parquet/dataset_id=vn-hcmc-2013-2024/year=2013..2024` | Đã tạo khi chạy ETL |
| Giấy phép tập dữ liệu HCMC | `CC-BY-4.0` | license | Zenodo record `23800911`; `dataset.py` | Đã xác nhận (giữ trích dẫn BREM) |
| Kích thước `weekly.csv` (CNEMC) | 28,632,561 | byte | `data/raw/weekly.csv`; file stat | Đã kiểm tra tại workspace |
| MD5 `weekly.csv` (CNEMC) | `e5359de0f0ba74b9e684b74205b6ad97` | checksum | `Get-FileHash`; `data/README.md` | Khớp |
| Số điểm quan trắc CNEMC | 149 | site | `load_weekly` (22/12/2026); `data/README.md`; `metrics.json` | Đã chạy thực nghiệm |
| Số bản ghi đo CNEMC | 217,751 | row | `load_weekly` (`217,490` `ok`, `248` `suspect`, `13` `invalid`) | Đã chạy thực nghiệm |
| Giá trị nội suy CNEMC | 28,065 | cell | `load_weekly` (`CODMn=7006`, `DO=7048`, `NH4N=7046`, `pH=6965`); `docs/imputation.md` | Đã chạy thực nghiệm |
| Tỷ lệ ô trống được điền (CNEMC) | 37.0 | % | `docs/imputation.md` | Tài liệu thực nghiệm nội suy |
| Ngưỡng khoảng nội suy | <= 4 | tuần | `backend/app/domain/imputation.py`; `docs/imputation.md` | Mã và tài liệu đồng nhất |
| Phân vùng Parquet CNEMC | 13 | file | `load_weekly` (`12` năm `2007..2018` + `imputed.parquet`) | Đã tạo khi chạy ETL |
| Giai đoạn dữ liệu CNEMC | 2007-10-29 – 2018-12-24 | ngày | `data/README.md`; `load_weekly`; artifact metrics | Đã chạy thực nghiệm |
| ML input rows / supervised examples | 54,697 / 49,148 | row / example | `ml/artifacts/metrics.json` | Artifact thực nghiệm hiện có |
| Tập test mô hình / mẫu so sánh | 8,984 / 8,946 | example | `metrics.json` → `test` | Đã đọc metrics |
| MAE mô hình vs persistence (mẫu so sánh) | 0.5793 vs 0.5889 | mg/L | `metrics.json` → `selected_model_where_persistence_available` / `persistence_baseline` | Đã đọc metrics |
| RMSE mô hình vs persistence (mẫu so sánh) | 1.0521 vs 1.0843 | mg/L | `metrics.json` → `test` | Đã đọc metrics |
| R² mô hình vs persistence (mẫu so sánh) | 0.8394 vs 0.8294 | không đơn vị | `metrics.json` → `test` | Đã đọc metrics |
| Model horizon & forecast rows | 7 ngày / 149 rows | ngày / row | `metrics.json`; `load_weekly` (`gradient_boosting_residual`, chỉ `CODMn`) | Đã chạy thực nghiệm |
| Giấy phép tập dữ liệu CNEMC | Chưa nêu trên Figshare | — | `data/README.md`; `dataset.py` (kiểm tra 10/12/2026) | Cần xác nhận trước khi công khai |
| CSDL chính & phân vùng | PostgreSQL 16 (`postgres:16-alpine`), 9 bảng (7 bảng gắn `dataset_id`, 2 bảng toàn cục `cleaning_rule_sets` & `app_settings`), 22 phân vùng | table / partition | `backend/app/db.py` (`measurements_y2007`..`y2027` + `measurements_default`) | Đã kiểm chứng trên container |
| Pool kết nối PostgreSQL | `pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800` | config | `backend/app/db.py` | Thông số cấu hình |
| Apache Parquet data lake | Hive `dataset_id=<id>/year=<YYYY>/measurements.parquet` (nén Snappy) | format | `backend/app/domain/parquet_store.py`; `pyarrow` | Đã tạo & kiểm chứng cục bộ |
| Tiêu chuẩn đánh giá | `VN_WQI` (QĐ 1460/QĐ-TCMT), `AWQI` (QCVN 08:2023/BTNMT), `GB 3838-2002` | standard | `backend/app/domain/standards/` | Implemented & tested |
| Endpoint Admin & giới hạn upload | 10 endpoint `/api/v1/admin/*`; max upload `25` MB (Nginx `30m`) | endpoint / MB | `backend/app/api/v1/routers/admin.py`; `auth.py`; `default.conf` | Kiểm chứng `401`/`200` cục bộ |
| Bản đồ nền giao diện | Esri World Topo Map + nhãn Biển Đông / Hoàng Sa / Trường Sa | basemap | `web/js/views/overview.js` | Đã xác minh trong mã & UI |
| Kiểm thử `pytest` trên PostgreSQL 16 | 205 passed, 5 warnings (0 failed, 10.13s) | test | `docker compose --profile test run --rm test pytest -q` (22/12/2026) | Kiểm chứng trực tiếp |
| Kiểm tra tĩnh `ruff check` | All checks passed | lint | `docker compose --profile test run --rm test ruff check backend tests/backend` | Kiểm chứng trực tiếp |
| Cú pháp & chạy thử Docker Compose | Hợp lệ; `postgres` + `api` + `web` healthy trên `:8080`; `/health`, `/config`, `/dataset`, `/overview` (`80.9%`), `/admin/ping` (`401`/`200`) | stack | `docker compose config --quiet`; `up -d`; smoke test `:8080` (22/12/2026) | Kiểm chứng cục bộ |
| Nginx rate limit / timeout / ports | 20 r/s/IP, burst 40, nodelay; 60s; `web :8080→:80`, `api :8000` nội bộ | config | `deploy/nginx/default.conf`; `deploy/docker-compose.yml` | Thông số cấu hình; chưa đo tải |
| CPU/RAM, latency, throughput, error rate, chi phí thực | Chưa có số liệu đo | — | Không có benchmark/monitoring trong workspace | Chưa đo; dự toán Ch. 6 lấy từ `docs/aws/cost.md` (AWS Pricing Calculator) |
| Hạ tầng AWS (RDS PG16, S3 Parquet, Glue/Athena, CloudFront, ECS, SageMaker) | Đặc tả thiết kế & kế hoạch demo | — | `docs/aws/{architecture,rds-parquet-migration,handoff-deploy-guide,cost}.md`; `ROADMAP.md` (`A2`–`A18` todo) | Designed / Planned (chưa có Terraform/log AWS trong repo) |
| CI/CD | Chưa có workflow | — | `docs/ROADMAP.md` `B7` todo; không có `.github/workflows` | Planned |

Ghi chú phạm vi: Báo cáo dùng cấu trúc 7 chương chuẩn theo `temp/report/latex/` (PDF-only, đã xóa `appendix.tex`, giữ nguyên `.docx` của `main`). Không đưa vào báo cáo số CPU, RAM, latency, throughput, availability hay hóa đơn AWS thực tế. Các thông số cấu hình và dự toán AWS Pricing Calculator được phân biệt với kết quả đo thực nghiệm.

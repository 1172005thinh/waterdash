# Đưa phần ML của waterdash lên Amazon SageMaker

Tài liệu này trả lời câu hỏi: phần AI/ML đã làm trong repo nên chạy ở đâu trên AWS, và chạy như thế nào.
Kiến trúc chung xem ở [`architecture.md`](architecture.md). Các bước thực hiện là Task 5–11 trong
[`deployment-plan.md`](deployment-plan.md).

## 1. Hiện trạng trong repo

| Phần | Code | Làm gì | Đầu ra |
|---|---|---|---|
| Làm sạch | `backend/app/domain/indicators.py` | Gắn cờ `ok` / `suspect` / `invalid` theo ngưỡng vật lý | Cột `quality_flag` trong SQLite |
| Imputation | `backend/app/domain/imputation.py`, `imputation_eval.py`, `backend/scripts/impute.py` | So sánh `locf` / `linear` / `seasonal` bằng masked evaluation, rồi điền gap ≤ 4 tuần | Bảng `imputed_values`, `imputation_eval` |
| Dự báo | `ml/forecasting.py`, `ml/train.py`, `ml/predict.py` | Features trễ 4 tuần của CODMn/NH4N/DO/pH + toạ độ + mùa. Chọn giữa `random_forest`, `hist_gradient_boosting`, `gradient_boosting_residual` theo MAE validation. So với baseline persistence trên tập test theo thời gian | `codmn_weekly.joblib`, `metrics.json`, `forecasts.csv` |

Vài điểm quan trọng khi đưa lên cloud:

- Dữ liệu nhỏ: 28.6 MB, khoảng 30 nghìn mẫu supervised. Train mất vài phút trên CPU, **không cần GPU**.
- Artifact là dict `joblib` (`model`, `fallback_model`, `prediction_strategy`, `feature_columns`, `indicator`, …).
  File này **phụ thuộc version scikit-learn**: nơi train và nơi dự báo phải cùng version.
- Muốn dự báo phải có **toàn bộ lịch sử gần đây của trạm** (lag 1–4 tuần), qua `build_forecast_frame`.
  Vì vậy không gửi được một request đơn lẻ kiểu "giá trị hôm nay → dự báo"; cần bước dựng features trước.
- Dự báo chạy **mỗi tuần một lần cho 149 trạm**, nên đây là bài toán **batch**, không phải real-time.

## 2. Kết luận: dùng gì trên AWS

| Nhu cầu | Chọn | Không chọn | Lý do |
|---|---|---|---|
| Train định kỳ, có lịch sử | **SageMaker Training job** (Spot) | EC2 tự quản; train trong container API | Trả tiền theo giây chạy. Log, metric, artifact tự lưu S3 |
| Chuỗi bước có điều kiện | **SageMaker Pipelines** | Chỉ dùng Step Functions | DAG ML trực quan, lưu lineage, cache step, tham số hoá |
| Quản lý version model | **SageMaker Model Registry** | Đặt tên file trong S3 | Có metric, trạng thái duyệt, truy vết model ↔ dự báo |
| Dự báo hằng tuần | **Batch Transform** | Real-time endpoint | Chỉ trả tiền vài phút mỗi tuần. Endpoint chạy 24/7 tốn ~80–100 USD/tháng |
| Dự báo theo yêu cầu (tuỳ chọn) | **Serverless Inference** | Real-time endpoint | Scale về 0 khi không dùng |
| ETL + imputation | **SageMaker Processing** (bước `Publish`) | Glue ETL (Spark) | Dùng lại nguyên code Python/pandas. Dữ liệu nhỏ, Spark là thừa |
| Môi trường làm việc | Laptop + SageMaker Python SDK | SageMaker Studio domain | Studio không bắt buộc. Có thể mở Studio để chụp màn hình Pipeline/Registry |

Những thứ **cố ý không dùng** và lý do (nên ghi vào báo cáo):

- **Model Monitor:** dữ liệu là lịch sử, không có traffic inference thật nên không có drift để giám sát.
  Thay bằng cổng chất lượng "phải thắng baseline" mỗi lần train.
- **Autopilot / Canvas:** pipeline features đã do nhóm tự thiết kế và đánh giá. AutoML làm mất phần giải thích.
- **GPU / distributed training:** dữ liệu quá nhỏ.

## 3. Container: một image cho mọi nơi (BYOC)

Dockerfile `deploy/docker/Dockerfile` có hai target dùng chung stage `base`
(`python:3.11-slim` + `pip install -r backend/requirements.txt`):

| Target | Dùng ở | Lệnh |
|---|---|---|
| `api` | ECS Fargate | `uvicorn backend.app.main:app --port 8000` |
| `ml` | SageMaker Processing / Training / Batch Transform / Serverless | `sagemaker-entrypoint.sh`: `serve` thì chạy `uvicorn ml.sagemaker.serve:app --port 8080`, lệnh khác thì `exec` nguyên văn |

Quy ước container của SageMaker mà image `ml` tuân theo:

- **Training:** dữ liệu ở `/opt/ml/input/data/train/`. Model ghi vào `/opt/ml/model/`; SageMaker tự nén
  thành `model.tar.gz` lên S3. Lệnh chạy đặt qua `container_entry_point=["python","-m","ml.sagemaker.train_entry"]`.
  Các biến `SM_CHANNEL_TRAIN`, `SM_MODEL_DIR` chỉ có khi image cài sagemaker-training-toolkit. Image BYOC của
  repo không cài toolkit này, nên code dùng thẳng các đường dẫn `/opt/ml/...` làm mặc định.
- **Spot:** `use_spot_instances=True` kèm `max_run=1800`, `max_wait=3600`. SageMaker bắt buộc `max_wait ≥ max_run`.
- **Inference:** SageMaker chạy `docker run <image> serve`. Container phải trả lời `GET /ping` và
  `POST /invocations` ở cổng **8080**. Model được giải nén vào `/opt/ml/model/`.
- **Processing:** input/output ở `/opt/ml/processing/...`; SageMaker tự đồng bộ với S3.

## 4. Pipeline `waterdash-weekly`

```mermaid
flowchart LR
  I[("s3 raw/weekly/weekly.csv")] --> F["BuildFeatures<br/>Processing"]
  I --> T["Train<br/>Training job (Spot)"]
  T --> E["Evaluate<br/>Processing"]
  E --> G{"GateOnBaseline"}
  G -- "model_mae < persistence_mae" --> M["CreateModel<br/>ModelStep"]
  M --> R["RegisterModel<br/>Model Registry"]
  M --> B["BatchForecast<br/>Batch Transform"]
  F --> B
  B --> P["Publish<br/>Processing"]
  I --> P
  P --> S[("s3 sqlite/staging/&lt;exec-id&gt;/<br/>waterdash.sqlite3, alerts.json")]
  G -- "false" --> X["FailStep<br/>ModelBelowBaseline"]
```

| Step | Loại | Code (module) | Input | Output |
|---|---|---|---|---|
| `BuildFeatures` | Processing, image `ml` | `ml.sagemaker.forecast_io` (`build_latest_features`, `write_transform_input`) | `weekly.csv` | `transform_input.csv`: không header, 5 cột định danh + `feature_columns()` |
| `Train` | Training, image `ml`, `ml.m5.large`, Spot | `ml.sagemaker.train_entry` (bọc `train_and_evaluate`) | `weekly.csv` | `model.tar.gz` (`codmn_weekly.joblib`, `metrics.json`) |
| `Evaluate` | Processing | `ml.sagemaker.evaluate` | `model.tar.gz` | `evaluation.json` (`PropertyFile`) |
| `GateOnBaseline` | Condition (`ConditionLessThan`) | — | `forecast.model_mae`, `forecast.persistence_mae` | nhánh if/else |
| `CreateModel` | ModelStep (`model.create()`) | — | image + `model.tar.gz` | SageMaker Model, cần cho Batch Transform |
| `RegisterModel` | ModelStep (`model.register()`) | — | model + `evaluation.json` | Model package trong group `waterdash-codmn-weekly`, trạng thái `Approved` |
| `BatchForecast` | Transform, 1 × `ml.m5.large`, `content_type="text/csv"` | `ml.sagemaker.serve` | `transform_input.csv` | `transform_input.csv.out` (mỗi dòng input + cột dự báo) |
| `Publish` | Processing | `backend.scripts.publish --transform-output` (gọi `read_transform_output`, rồi `write_forecasts` của B4) | `weekly.csv` + `transform_input.csv.out` | `waterdash.sqlite3` (đã `integrity_check`) + `alerts.json` |

Tham số pipeline: `InputCsvUri`, `Indicator` (mặc định `CODMn`; đổi sang `NH4N`/`DO`/`pH` khi làm M3),
`InstanceType` (mặc định `ml.m5.large`).

### 4.1 Metric training

`train_entry` in các dòng `metric validation_mae=…`, `metric test_mae=…`, `metric persistence_mae=…`.
Estimator khai báo metric definitions:

```python
metric_definitions=[
    {"Name": "validation_mae", "Regex": r"metric validation_mae=([0-9.]+)"},
    {"Name": "test_mae", "Regex": r"metric test_mae=([0-9.]+)"},
    {"Name": "persistence_mae", "Regex": r"metric persistence_mae=([0-9.]+)"},
]
```

Nhờ vậy metric hiện trong console Training job và CloudWatch, so sánh được giữa các lần chạy.

### 4.2 Cổng chất lượng và Model Registry

`evaluate` lấy từ `metrics.json` của chính `train_and_evaluate`:

- `model_mae = test.selected_model_where_persistence_available.mae`
- `persistence_mae = test.persistence_baseline.mae`
- `beats_baseline = model_mae < persistence_mae` (bằng nhau thì **không** qua). Step `GateOnBaseline` dùng
  `ConditionLessThan(model_mae, persistence_mae)`, cùng logic với `beats_baseline`; còn `beats_baseline` được ghi vào báo cáo.

Chỉ model thắng baseline mới được đăng ký và dùng để dự báo. Đây là câu trả lời có số liệu cho câu hỏi
"model có tốt hơn cách đơn giản nhất không?" (ROADMAP M1).

Chế độ duyệt: mặc định `Approved` tự động sau khi qua cổng. Có thể đổi sang `PendingManualApproval`;
khi giảng viên/nhóm bấm duyệt trong console, EventBridge (`SageMaker Model Package State Change`)
kích hoạt Step Functions chạy BatchForecast + Publish. Phương án này cho thấy rõ quy trình con người duyệt.

### 4.3 Định dạng Batch Transform

- Input: CSV **không header**, mỗi dòng có `site_id, source_date, forecast_date, indicator, last_target_value`
  rồi tới các cột `feature_columns()` theo đúng thứ tự. Ô thiếu để trống (model có `SimpleImputer`).
- `input_filter="$[5:]"` chỉ gửi phần features vào model. `join_source="Input"` ghép dự báo vào cuối dòng gốc,
  nên vẫn biết dự báo thuộc trạm nào.
- `read_transform_output` chuyển về đúng schema của `ml.predict`:
  `monitoring_location_id, last_observation_date, forecast_date, indicator, last_target_value, predicted_value`.
  Bảng `forecasts` (task B4) nạp schema này, nên chạy local hay trên AWS đều cho cùng một kết quả.
- `forecast_date` có thể là ngày trong quá khứ với trạm đã ngừng báo cáo; giữ nguyên để UI cảnh báo.

### 4.4 Imputation nằm ở đâu

Imputation đã được thiết kế như một bước của ETL, kèm masked evaluation chọn phương pháp
(xem [`docs/imputation.md`](../imputation.md)). Trên AWS, bước này chạy **bên trong `Publish`**
(SageMaker Processing): cùng code, cùng kết quả. Bảng `imputation_eval` vẫn được phục vụ qua
`GET /api/v1/imputation`. Trong pipeline, nó có log và thời gian chạy riêng để đưa vào báo cáo.

ROADMAP M2 (train trên dữ liệu đã làm sạch/điền khuyết hay không) có thể làm thành tham số pipeline sau này,
khi ML teammate quyết định.

## 5. Mở rộng tuỳ chọn

| Mở rộng | Cần gì | Giá trị |
|---|---|---|
| **Serverless Inference endpoint** từ model đã đăng ký | `serve.py` đã đáp ứng `/ping`, `/invocations` | Demo "dự báo theo yêu cầu", scale về 0 |
| **Automatic Model Tuning** (HPO) cho `hist_gradient_boosting` | ML teammate cho phép truyền hyperparameter vào `make_models` (hiện đang cố định) | So sánh tuning tự động với cấu hình tay |
| **Nhiều chỉ số** (M3) | Chạy pipeline với `Indicator=NH4N/DO/pH` (ParallelStep hoặc nhiều execution) | Dự báo được lớp chất lượng tổng thể |
| **SageMaker Experiments** | Ghi run từ `train_entry` | Bảng so sánh các lần train |

## 6. Kiểm thử trước khi tốn tiền

1. Unit test cho `ml/sagemaker/*` chạy bằng pytest, không cần AWS (Task 5–8).
2. Chạy container local:
   - `docker run waterdash-ml python -m ml.sagemaker.train_entry ...`
   - `docker run -p 8080:8080 waterdash-ml serve`
3. `python deploy/aws/sagemaker/pipeline.py --local --start`: **SageMaker Local Mode** (`LocalPipelineSession`)
   chạy DAG bằng Docker trên máy, nên lỗi cấu hình lộ ra trước khi lên AWS. Local Mode không hỗ trợ đăng ký vào
   Model Registry, nên bản local bỏ step `RegisterModel` (`register=False`).
4. Cuối cùng mới chạy trên AWS.

## 7. Chi phí ML (ước tính, ap-southeast-1)

| Hạng mục | Mỗi lần chạy pipeline | Ghi chú |
|---|---|---|
| Processing × 3 + Training (Spot) + Transform, mỗi bước ~3–10 phút `ml.m5.large` | ≈ 0.05–0.15 USD | Spot giảm tới ~70% phần training |
| S3 artifact | < 0.01 USD | |
| Model Registry, Pipelines | 0 | Chỉ trả tiền cho job |
| Serverless Inference (tuỳ chọn) | theo lượt gọi | Không tốn tiền khi không gọi |

Chạy hằng tuần thì tốn khoảng **< 1 USD/tháng**. Không để real-time endpoint chạy liên tục. Chi tiết: [`cost.md`](cost.md).

## 8. Thay đổi code cần làm (tóm tắt)

| File mới | Chủ sở hữu | Task |
|---|---|---|
| `ml/sagemaker/train_entry.py`, `serve.py`, `forecast_io.py`, `evaluate.py` | ML teammate review | 5–8 |
| `backend/scripts/publish.py` | Backend | 9 |
| `deploy/docker/Dockerfile`, `sagemaker-entrypoint.sh` | Backend / Lead | 1 |
| `deploy/aws/sagemaker/pipeline.py` | Lead | 10 |

`ml/forecasting.py`, `ml/train.py`, `ml/predict.py` **không đổi**. Mọi adapter chỉ gọi lại
`load_weekly_panel`, `build_forecast_frame`, `feature_columns`, `predict_with_strategy`, `train_and_evaluate`.

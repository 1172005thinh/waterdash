# waterdash trên AWS — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Đưa waterdash (FastAPI + SQLite + pipeline ML scikit-learn) lên AWS theo kiến trúc cloud-native, có autoscaling, pipeline ML trên SageMaker, bảo mật, giám sát, backup/DR. Phần nâng cao có streaming (dữ liệu replay) và kiểm thử tải để chứng minh khả năng scale.

**Architecture:** Web tĩnh nằm trên S3 + CloudFront. Đường `/api/*` đi qua API Gateway HTTP API (JWT Cognito), qua VPC Link tới ALB nội bộ rồi tới ECS Fargate. SQLite là *artifact chỉ đọc* trong S3, được mỗi task tải về khi khởi động, nên API stateless và scale ngang được. Pipeline dữ liệu + ML do Step Functions điều phối (EventBridge Scheduler kích hoạt), gồm SageMaker Pipeline (features → train → evaluate → gate → register → batch transform → publish). Backup dùng S3 versioning + CRR, AWS Backup và ECR replication.

**Tech Stack:** Terraform ≥ 1.11 (`hashicorp/aws ~> 6.0`), Docker, Python 3.11, FastAPI, scikit-learn, SageMaker Python SDK v2 (`sagemaker>=2.232,<3`), AWS CLI v2, GitHub Actions (OIDC), Locust.

**Spec:** [`docs/aws/architecture.md`](architecture.md) (kiến trúc). Tài liệu đi kèm: [`ml-sagemaker.md`](ml-sagemaker.md), [`backup-dr.md`](backup-dr.md), [`cost.md`](cost.md).

## Global Constraints

- Region chính `ap-southeast-1` (Singapore); region DR `ap-southeast-2` (Sydney).
- ACM certificate và WAF Web ACL dùng cho CloudFront **phải tạo ở `us-east-1`** (scope `CLOUDFRONT`).
- Mọi resource gắn tag `Project=waterdash`, `Env=dev`, `ManagedBy=terraform`. Tên resource có prefix `waterdash-dev-`.
- Image Python: `python:3.11-slim`. Cùng một `requirements` cho API, training và serving, để file `joblib` load được ở mọi nơi (scikit-learn phải cùng version).
- SQLite vẫn là dữ liệu dẫn xuất, chỉ đọc. API không bao giờ ghi DB. DB mới chỉ được "promote" sau khi qua `PRAGMA integrity_check`.
- Không gọi dự báo CODMn là "WQI" ở bất kỳ tên field, metric, alarm hay UI nào.
- Không có access key dài hạn: CI dùng GitHub OIDC; ECS, Lambda và SageMaker dùng IAM role least-privilege.
- Không commit `*.tfvars`, `terraform.tfstate*`, `.terraform/`, cert IoT (`*.pem` đã bị ignore). Commit `terraform.tfvars.example`.
- Commit theo `[TYPE] summary` (xem `AGENTS.md`), không thêm dòng attribution của AI.
- Budget alarm: báo khi chi phí thực tế > 20 USD/tháng và khi dự báo > 40 USD/tháng.
- Thay đổi `.gitignore` và thêm dependency hạ tầng (`sagemaker`, `boto3`, `locust`, `awsiotsdk`) cần Lead đồng ý (theo `AGENTS.md`). Các dependency này nằm trong `deploy/aws/requirements*.txt`, **không** nằm trong `backend/requirements.txt`.

## Review Focus

1. **SQLite trong S3 bị thiếu hoặc hỏng khi task khởi động.**
   - File thiếu: `fetch-db` fail, container `api` không chạy.
   - File hỏng: `s3 cp` vẫn thành công, nhưng `/api/v1/health` trả `503`, nên task mới không qua health check ALB. Task cũ vẫn phục vụ (`minimumHealthyPercent=100`).
   - **Circuit breaker không cứu được trường hợp này**: rollback chỉ quay về task definition cũ, mà task definition cũ vẫn tải cùng key `sqlite/current/`. Vì vậy Step Functions phải khôi phục version S3 trước đó khi rollout thất bại (Task 11).
   - Phòng ngừa từ gốc: bước Publish từ chối DB không qua `integrity_check` → test `test_publish_rejects_corrupt_db` (Task 9).
2. **Model không thắng baseline persistence.** Pipeline phải dừng ở `GateOnBaseline` (FailStep), không register, không batch transform; dashboard giữ dự báo cũ → test `test_evaluate_equal_mae_does_not_beat_baseline` (Task 8).
3. **Sai thứ tự cột hoặc dòng header khi gọi Batch Transform** sẽ cho dự báo sai mà không báo lỗi → test `test_invocations_rejects_wrong_column_count` (Task 6) và `test_transform_input_has_no_header_and_feature_order` (Task 7).
4. **Trạm có quan sát cuối đã cũ**: `forecast_date` có thể là ngày trong quá khứ. Phải giữ nguyên `last_observation_date` và `forecast_date` qua vòng Batch Transform → test `test_read_transform_output_keeps_dates` (Task 7).
5. **Quên tắt tài nguyên tính tiền theo giờ** (Kinesis, SageMaker endpoint, NAT, ALB) → cost runaway. Budget alarm + checklist `make`-less teardown ở Task 12, bước kiểm tra cuối mỗi buổi demo.

---

## Phase 0 — Tài liệu thiết kế (làm ngay, chưa cần tài khoản AWS)

### Task 0.1: Kiến trúc tổng thể

**Files:**
- Create: `docs/aws/README.md`, `docs/aws/architecture.md`

- [ ] **Step 1:** Viết `architecture.md`, gồm:
  - sơ đồ tổng thể (Mermaid);
  - 3 luồng: request người dùng, refresh dữ liệu/ML, streaming;
  - mạng (VPC, 2 AZ);
  - bảo mật;
  - chiến lược scale;
  - observability;
  - bảng quyết định kiến trúc (ADR) kèm phương án bị loại;
  - bảng "service ↔ lý do dùng".
- [ ] **Step 2:** Viết `README.md` làm mục lục, tóm tắt các phase.
- [ ] **Step 3: Verify.** Chạy script kiểm tra link tương đối (mọi `](...)` trỏ tới file có thật) và kiểm tra cú pháp Mermaid bằng cách render. Kết quả mong đợi: 0 link hỏng, mọi diagram render được.

### Task 0.2: ML trên SageMaker

**Files:** Create: `docs/aws/ml-sagemaker.md`

- [ ] **Step 1:** Mô tả hiện trạng `ml/` và cách ánh xạ sang SageMaker:
  - image tuỳ biến (BYOC);
  - Training job + metric definitions;
  - Model Registry + gate theo baseline;
  - Batch Transform;
  - tuỳ chọn Serverless Inference;
  - chỗ đặt imputation;
  - local mode;
  - chi phí.
- [ ] **Step 2: Verify.** Mọi tên hàm được nhắc tới (`train_and_evaluate`, `build_forecast_frame`, `predict_with_strategy`, `feature_columns`, `load_weekly_panel`) đều tồn tại trong `ml/forecasting.py` (`grep`).

### Task 0.3: Backup & DR

**Files:** Create: `docs/aws/backup-dr.md`

- [ ] **Step 1:** Phân loại dữ liệu (nguồn / dẫn xuất / có thể tái tạo), RPO/RTO cho từng loại, các cơ chế (versioning, lifecycle, CRR, AWS Backup + Vault Lock governance, DynamoDB PITR, ECR replication, Terraform state), runbook diễn tập khôi phục.

### Task 0.4: Chi phí

**Files:** Create: `docs/aws/cost.md`

- [ ] **Step 1:** Bảng ước tính theo phase, chế độ "luôn bật" và "chỉ bật khi demo", các mẹo giảm chi phí, checklist teardown.

### Task 0.5: Liên kết vào repo

**Files:** Modify: `docs/ROADMAP.md`, `AGENTS.md` (repo map), `README.md`

- [ ] **Step 1:** Thêm mục "Cloud (AWS)" vào ROADMAP, gồm task `A1`…`A18` trỏ về plan này. Thêm `docs/aws/` vào repo map. Thêm 1 dòng link trong README.
- [ ] **Step 2: Verify** link như Task 0.1.
- [ ] **Step 3: Commit.** `git add docs/aws docs/ROADMAP.md AGENTS.md README.md`, rồi `git commit -m "[DOCS] add AWS architecture, SageMaker, backup/DR and deployment plan"`.

---

## Phase 1 — Container hoá và chạy API trên AWS

**Điều kiện:** đã đăng nhập AWS CLI (`aws sts get-caller-identity` OK), đã cài Terraform ≥ 1.11 và Docker. Nếu dùng **AWS Academy Learner Lab**: không tạo được IAM role mới (phải dùng `LabRole`), một số service (Cognito, GuardDuty, Backup cross-region…) có thể bị chặn. Hãy kiểm tra trước và đánh dấu task bị ảnh hưởng.

### Task 1 (A1): Dockerfile đa target (`api`, `ml`)

**Files:**
- Create: `deploy/docker/Dockerfile`, `deploy/docker/sagemaker-entrypoint.sh`, `.dockerignore`

**Interfaces:**
- Produces:
  - image target `api`: chạy `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`, user non-root, `HEALTHCHECK` gọi `/api/v1/health` bằng `python -c` (slim không có curl);
  - image target `ml`: `ENTRYPOINT ["sagemaker-entrypoint.sh"]`, tham số `serve` thì chạy `uvicorn ml.sagemaker.serve:app --host 0.0.0.0 --port 8080`, tham số khác thì `exec "$@"`.
- Hai target dùng chung stage `base` (cùng `pip install -r backend/requirements.txt`).

- [ ] **Step 1:** Viết Dockerfile. `.dockerignore` loại `.venv`, `data/raw`, `ml/artifacts`, `.git`, `tests`, `web`.
- [ ] **Step 2: Verify api.** Chạy `docker build -f deploy/docker/Dockerfile --target api -t waterdash-api .` rồi `docker run --rm -p 8000:8000 -v ${PWD}/data:/data -e WATERDASH_DB_PATH=/data/waterdash.sqlite3 waterdash-api`. Mong đợi: `curl localhost:8000/api/v1/health` trả `{"status":"ok",...}`.
- [ ] **Step 3: Verify ml.** Chạy `docker build ... --target ml -t waterdash-ml .`. Mong đợi: `docker run --rm waterdash-ml python -c "import sklearn; print(sklearn.__version__)"` in ra đúng version với image api.
- [ ] **Step 4: Commit** `[FEAT] add multi-target Dockerfile for API and SageMaker` (đánh dấu B6 một phần trong ROADMAP).

### Task 2 (A2): Terraform nền tảng — state, network, storage, ECR

**Files:**
- Create:
  - `deploy/aws/terraform/bootstrap/main.tf` (bucket state, versioning, SSE);
  - `deploy/aws/terraform/envs/dev/{main.tf,variables.tf,outputs.tf,backend.tf,terraform.tfvars.example}`;
  - `deploy/aws/terraform/modules/network/` (VPC `10.20.0.0/16`, 2 AZ, 2 public + 2 private subnet, S3 gateway endpoint, biến `enable_nat_gateway` mặc định `false`);
  - `deploy/aws/terraform/modules/storage/` (bucket `data`, `ml`, `web`, `logs`; Block Public Access; SSE-KMS bằng 1 CMK `alias/waterdash`; versioning bật cho `data`, `ml`);
  - `deploy/aws/terraform/modules/ecr/` (repo `waterdash-api`, `waterdash-ml`; scan on push; tag immutable; lifecycle giữ 10 image).
- Modify: `.gitignore` (thêm `.terraform/`, `*.tfstate*`, `*.tfvars`, giữ `!*.tfvars.example`). **Cần Lead duyệt.**

**Interfaces — Produces (outputs):** `vpc_id`, `public_subnet_ids`, `private_subnet_ids`, `data_bucket`, `ml_bucket`, `web_bucket`, `logs_bucket`, `kms_key_arn`, `ecr_api_url`, `ecr_ml_url`.

**Biến env dev cố định:**
- `enable_compute` (bool, mặc định `true`) bật/tắt mọi tài nguyên **tính tiền theo giờ**: module `ecs_api` (ALB, ECS, public IP), VPC Link + HTTP API, WAF Web ACL (`us-east-1`), `enable_nat_gateway`, và Kinesis/IoT rule của module `streaming`.
- Tài nguyên lưu trữ (S3, ECR, KMS, Cognito, DynamoDB, vault backup) **không** phụ thuộc biến này.
- Tắt sau buổi làm việc: `terraform apply -var enable_compute=false`. `terraform destroy` toàn bộ chỉ chạy khi kết thúc môn (xem `backup-dr.md` mục 6).

Backend state: S3 với `use_lockfile = true` (GA từ Terraform 1.11; ở 1.10 còn experimental). Không cần DynamoDB lock.

- [ ] **Step 1:** Viết bootstrap, `apply` một lần.
- [ ] **Step 2:** Viết các module và env dev.
- [ ] **Step 3: Verify.** `terraform -chdir=deploy/aws/terraform/envs/dev fmt -check -recursive && terraform -chdir=deploy/aws/terraform/envs/dev validate`, rồi `plan` không lỗi, rồi `apply`.
- [ ] **Step 4: Verify.** `aws s3api get-bucket-versioning --bucket <data_bucket>` trả `Enabled`. Push 2 image lên ECR bằng `aws ecr get-login-password | docker login ...`, rồi `docker push`.
- [ ] **Step 5: Seed dữ liệu.** Chạy ETL local, `aws s3 cp data/raw/weekly.csv s3://<data_bucket>/raw/weekly/weekly.csv`, `aws s3 cp data/waterdash.sqlite3 s3://<data_bucket>/sqlite/current/waterdash.sqlite3`.
- [ ] **Step 6: Commit** `[FEAT] add Terraform foundation: state, VPC, S3, KMS, ECR`.

### Task 3 (A3): ECS Fargate + ALB nội bộ + autoscaling

**Files:** Create: `deploy/aws/terraform/modules/ecs_api/`

**Interfaces:**
- Consumes: outputs Task 2.
- Produces: `alb_listener_arn`, `alb_security_group_id`, `ecs_cluster_name`, `ecs_service_name`.

Quyết định cố định:
- **ALB:** internal, listener HTTP:80. Target group kiểu `ip`, health check `/api/v1/health`.
- **Task:** 0.25 vCPU / 0.5 GB. Ephemeral volume `db` mount vào `/data`.
  - Container `fetch-db` (`public.ecr.aws/aws-cli/aws-cli`, `essential=false`): `s3 cp s3://<data_bucket>/sqlite/current/waterdash.sqlite3 /data/waterdash.sqlite3`.
  - Container `api` có `dependsOn fetch-db condition=SUCCESS`, env:
    - `WATERDASH_DB_PATH=/data/waterdash.sqlite3`
    - `WATERDASH_ENABLE_DOCS=true` (tắt khi nộp bài nếu muốn)
    - `WATERDASH_CORS_ORIGINS=[]`
- **Task role:** chỉ `s3:GetObject` trên `sqlite/current/*` và `kms:Decrypt`.
- **Service:** desired 2, trải 2 AZ, `deployment_circuit_breaker { enable = true, rollback = true }`, Container Insights bật.
- **Autoscaling:** min 2, max 6; target tracking CPU 50% và `ALBRequestCountPerTarget` = 100.
- **Mạng:**
  - Chế độ tiết kiệm (mặc định): task chạy ở public subnet, `assign_public_ip=true`, SG chỉ cho phép inbound từ SG của ALB.
  - Chế độ chuẩn (`enable_nat_gateway=true`): private subnet.

- [ ] **Step 1:** Viết module. `apply`.
- [ ] **Step 2: Verify.** `aws ecs describe-services ...` trả `runningCount = 2`. Từ CloudShell trong VPC (hoặc tạm thời gắn listener public), `curl http://<alb>/api/v1/health` → `200`.
- [ ] **Step 3: Verify Review Focus #1.** Upload một file rác vào `sqlite/current/`, gọi `aws ecs update-service --force-new-deployment`. Mong đợi:
  - task mới có `/api/v1/health` = `503` và bị ALB đánh dấu unhealthy;
  - task cũ vẫn phục vụ, `curl health` qua ALB vẫn `200`;
  - deployment kết thúc với `rolloutState=FAILED`.

  Sau đó khôi phục version trước bằng `aws s3api copy-object ... ?versionId=<cũ>` rồi deploy lại. Bước khôi phục này được tự động hoá ở Task 11 (`RestorePreviousDb`).
- [ ] **Step 4: Commit** `[FEAT] run API on ECS Fargate behind internal ALB with autoscaling`.

### Task 4 (A4): Edge — S3 web, CloudFront, API Gateway, Cognito, WAF

**Files:** Create: `deploy/aws/terraform/modules/edge/`, `deploy/aws/terraform/modules/auth/`

**Interfaces:**
- Consumes: `alb_listener_arn`, `private_subnet_ids`, `web_bucket`.
- Produces: `cloudfront_domain`, `cognito_user_pool_id`, `cognito_client_id`, `cognito_domain`, `http_api_id`.

Quyết định cố định:
- **Cognito User Pool:** tắt self sign-up (admin tạo tài khoản cho giảng viên/sinh viên), group `lecturers`, `students`. App client public, không secret, OAuth code + PKCE. Callback `https://<cloudfront_domain>/callback`. Managed login domain `waterdash-dev-<suffix>`.
- **API Gateway HTTP API:**
  - JWT authorizer (issuer `https://cognito-idp.ap-southeast-1.amazonaws.com/<pool_id>`, audience `<client_id>`);
  - route `GET /api/{proxy+}` (auth) và `GET /api/v1/health` (không auth) → VPC Link → ALB listener;
  - default throttling: burst 100, rate 50 req/s;
  - access log ra CloudWatch.
- **CloudFront:**
  - origin S3 `web` qua OAC (default behavior, cache tối ưu);
  - origin API Gateway cho `/api/*` (TTL tối đa 60 s, cache key gồm header `Authorization` và query string; dữ liệu là lịch sử nên cache an toàn);
  - HTTPS redirect.
- **WAF (`us-east-1`):** `AWSManagedRulesCommonRuleSet`, `AWSManagedRulesKnownBadInputsRuleSet`, rate-based rule 1000 req / 5 phút / IP.
- **Tên miền riêng (tuỳ chọn):** Route 53 hosted zone + ACM ở `us-east-1`.

- [ ] **Step 1:** Viết 2 module. `apply`. Tạo 1 user test bằng `aws cognito-idp admin-create-user`.
- [ ] **Step 2: Verify.**
  - `curl https://<cloudfront_domain>/api/v1/health` → `200`.
  - `curl https://<cloudfront_domain>/api/v1/sites` không token → `401`.
  - Có token (lấy qua managed login) → `200`.
- [ ] **Step 3:** Ghi vào ROADMAP F1: API client phải gắn `Authorization: Bearer <access_token>` và xử lý `401` bằng cách redirect sang managed login.
- [ ] **Step 4: Commit** `[FEAT] add CloudFront, API Gateway JWT auth, Cognito and WAF`.

---

## Phase 2 — Pipeline dữ liệu và ML trên SageMaker

**Phối hợp:**
- Phase này cần **B4** (bảng `forecasts`). B4 phải cung cấp `write_forecasts(conn, forecasts_df) -> int`, nhận đúng schema output của `ml.predict` (`monitoring_location_id, last_observation_date, forecast_date, indicator, last_target_value, predicted_value`); xem Task 9.
- Phase này cần **B3** (alerts). B3 phải cung cấp `compute_alerts(conn) -> list[dict]`; Task 9 dùng nó để ghi `alerts.json`.
- Code trong `ml/sagemaker/` là adapter; **không sửa `ml/forecasting.py`**. Báo ML teammate trước khi merge.

### Task 5 (A5): Entry point training

**Files:**
- Create: `ml/sagemaker/__init__.py`, `ml/sagemaker/train_entry.py`
- Test: `tests/ml/test_sagemaker_train_entry.py` (không có `__init__.py`)

**Interfaces — Produces:**
- `run_training(data_dir: Path, model_dir: Path, output_dir: Path, indicator: str = "CODMn", seed: int = 42) -> dict`:
  - đọc `data_dir / "weekly.csv"`;
  - gọi `train_and_evaluate(output_dir=model_dir)` (ghi `codmn_weekly.joblib` + `metrics.json` vào `model_dir`);
  - copy `metrics.json` sang `output_dir`;
  - in các dòng `metric validation_mae=<x>`, `metric test_mae=<x>`, `metric persistence_mae=<x>` (để SageMaker metric definitions bắt bằng regex `metric test_mae=([0-9.]+)`), trong đó:
    - `validation_mae` = `result["validation"][result["selected_model"]]["mae"]`;
    - `test_mae` = `result["test"]["selected_model_where_persistence_available"]["mae"]`;
    - `persistence_mae` = `result["test"]["persistence_baseline"]["mae"]`.
- `main()` dùng đường dẫn mặc định `/opt/ml/input/data/train`, `/opt/ml/model`, `/opt/ml/output/data`. Chỉ ghi đè nếu có env `SM_CHANNEL_TRAIN`, `SM_MODEL_DIR`, `SM_OUTPUT_DATA_DIR`: các biến `SM_*` do sagemaker-training-toolkit đặt, mà image BYOC `python:3.11-slim` **không có** toolkit này. Đọc thêm CLI `--indicator`, `--seed` (truyền qua `container_arguments`).

- [ ] **Step 1: Test.** Ghi một `weekly.csv` tổng hợp **≥ 14 tuần liên tiếp** cho 3 site (dùng `tests/backend/sample_data.py::write_csv` + sinh thêm dòng). `split_chronologically` cần ≥ 10 ngày dự báo khác nhau; N tuần chỉ cho N − 1 ngày dự báo.

```python
def test_run_training_writes_model_and_metrics(tmp_path, capsys):
    result = run_training(data_dir, tmp_path / "model", tmp_path / "out")
    assert (tmp_path / "model" / "codmn_weekly.joblib").is_file()
    assert (tmp_path / "out" / "metrics.json").is_file()
    assert "metric test_mae=" in capsys.readouterr().out
    assert result["target_indicator"] == "CODMn"
```

- [ ] **Step 2:** `.venv\Scripts\python.exe -m pytest tests/ml/test_sagemaker_train_entry.py -q`. Mong đợi: FAIL (module chưa có).
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Chạy lại test → PASS. `ruff check ml/sagemaker tests/ml` sạch.
- [ ] **Step 5: Commit** `[FEAT] add SageMaker training entry point for the CODMn model`.

### Task 6 (A6): Serving container cho Batch Transform / Serverless

**Files:**
- Create: `ml/sagemaker/serve.py`
- Test: `tests/ml/test_sagemaker_serve.py`

**Interfaces — Produces:**
- `load_artifact(model_dir: Path) -> dict`: load file `*_weekly.joblib` duy nhất. Không có hoặc có hơn 1 file thì `FileNotFoundError` / `ValueError`.
- `predict_csv(artifact: dict, body: str) -> str`:
  - mỗi dòng CSV không header có đúng `len(feature_columns())` giá trị, ô rỗng thành `NaN`;
  - gọi `predict_with_strategy`;
  - trả 1 số mỗi dòng.
- `create_app(model_dir: Path) -> FastAPI`:
  - `GET /ping` → `200`;
  - `POST /invocations` (`text/csv`) → `text/csv`;
  - sai số cột → `400` với body lỗi theo envelope của repo.
- `app = create_app(Path(os.environ.get("SM_MODEL_DIR", "/opt/ml/model")))`, khởi tạo lười trong lifespan để import không cần file model.

- [ ] **Step 1: Test.** Dùng artifact giả: `{"model": DummyRegressor(strategy="constant", constant=3.0).fit(X, y), "fallback_model": None, "prediction_strategy": "direct", "indicator": "CODMn", "feature_columns": feature_columns()}` dump vào `tmp_path/codmn_weekly.joblib`.

```python
def test_ping_ok(client): assert client.get("/ping").status_code == 200
def test_invocations_returns_one_prediction_per_row(client):
    body = "\n".join([",".join(["1"] * len(feature_columns()))] * 2)
    r = client.post("/invocations", content=body, headers={"Content-Type": "text/csv"})
    assert r.status_code == 200 and r.text.strip().splitlines() == ["3.0", "3.0"]
def test_invocations_rejects_wrong_column_count(client):
    r = client.post("/invocations", content="1,2", headers={"Content-Type": "text/csv"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_csv"
```

- [ ] **Step 2:** Chạy test → FAIL. **Step 3:** Implement. **Step 4:** Test → PASS.
- [ ] **Step 5: Verify container.**
  - `docker run --rm -p 8080:8080 -v <dir chứa model>:/opt/ml/model waterdash-ml serve`
  - rồi `curl localhost:8080/ping` → `200`.
- [ ] **Step 6: Commit** `[FEAT] add SageMaker-compatible inference server for forecasts`.

### Task 7 (A7): Định dạng vào/ra của Batch Transform

**Files:**
- Create: `ml/sagemaker/forecast_io.py`
- Test: `tests/ml/test_sagemaker_forecast_io.py`

**Interfaces — Produces:**
- `ID_COLUMNS = ("site_id", "source_date", "forecast_date", "indicator", "last_target_value")`.
- `build_latest_features(data_path: Path, indicator: str = "CODMn") -> pd.DataFrame`: gọi `load_weekly_panel` + `build_forecast_frame`, thêm cột `indicator`.
- `write_transform_input(frame: pd.DataFrame, path: Path) -> None`: CSV **không header**, ngày dạng `YYYY-MM-DD`, thứ tự cột là `ID_COLUMNS` rồi `feature_columns()`. Ở TransformStep dùng `input_filter="$[5:]"` và `join_source="Input"`.
- `read_transform_output(path: Path) -> pd.DataFrame`: mỗi dòng là input + 1 cột dự báo cuối. Trả về đúng schema `ml.predict` (`monitoring_location_id, last_observation_date, forecast_date, indicator, last_target_value, predicted_value`).

- [ ] **Step 1: Test.**

```python
def test_transform_input_has_no_header_and_feature_order(tmp_path): ...
    first = (tmp_path / "in.csv").read_text().splitlines()[0].split(",")
    assert len(first) == 5 + len(feature_columns()) and first[0] == "1"   # site id, not "site_id"
def test_read_transform_output_keeps_dates(tmp_path): ...
    out = read_transform_output(joined_csv)
    assert list(out.columns) == ["monitoring_location_id", "last_observation_date", "forecast_date",
                                 "indicator", "last_target_value", "predicted_value"]
    assert out.loc[0, "forecast_date"] == "2016-05-23"   # stale site: past date preserved
```

- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `[FEAT] add batch transform input/output helpers for forecasts`.

### Task 8 (A8): Bước evaluate và gate theo baseline

**Files:**
- Create: `ml/sagemaker/evaluate.py`
- Test: `tests/ml/test_sagemaker_evaluate.py`

**Interfaces — Produces:**
- `evaluate(metrics: dict) -> dict` trả `{"forecast": {"model_mae": float, "persistence_mae": float, "beats_baseline": bool}}`.
  - Lấy `metrics["test"]["selected_model_where_persistence_available"]["mae"]` và `metrics["test"]["persistence_baseline"]["mae"]`.
  - `beats_baseline` là `model_mae < persistence_mae` (bằng nhau thì không thắng).
- `main()`:
  - đọc `/opt/ml/processing/model/model.tar.gz`, giải nén `metrics.json`;
  - ghi `/opt/ml/processing/evaluation/evaluation.json`.

- [ ] **Step 1: Test.** `test_evaluate_beats_baseline_when_lower_mae`, `test_evaluate_equal_mae_does_not_beat_baseline`, `test_main_reads_metrics_from_model_tarball` (tạo tar trong `tmp_path`, truyền đường dẫn qua tham số).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `[FEAT] add model evaluation step gating on the persistence baseline`.

### Task 9 (A9): Bước Publish (ETL + forecasts + alerts → SQLite staging)

**Files:**
- Create: `backend/scripts/publish.py`
- Test: `tests/backend/test_publish.py`

**Interfaces:**
- Consumes:
  - `run_etl(csv_path, db_path, impute=True)` (đã có, `backend/scripts/load_weekly.py`; không có tham số forecasts);
  - `read_transform_output(path) -> pd.DataFrame` (Task 7);
  - **hợp đồng với B4** (chủ task B4 phải cung cấp): `write_forecasts(conn: sqlite3.Connection, forecasts: pd.DataFrame) -> int` trong `backend/scripts/load_weekly.py`, nhận DataFrame theo schema của `ml.predict`, trả số dòng đã ghi vào bảng `forecasts`;
  - **hợp đồng với B3**: `compute_alerts(conn: sqlite3.Connection) -> list[dict]` trong `backend/app/services/alerts.py`, mỗi alert có `site_id`, `date`, `indicator`, `class`, `reason`.
- Produces: `publish(csv_path: Path, transform_output: Path | None, out_dir: Path) -> Path`:
  - `run_etl(csv_path, out_dir/"waterdash.sqlite3")`;
  - nếu có `transform_output`: `read_transform_output` rồi `write_forecasts`;
  - chạy `PRAGMA integrity_check`; bắt `sqlite3.DatabaseError` (file không phải SQLite sẽ ném lỗi này chứ không trả giá trị) và kết quả khác `ok`, đổi cả hai thành `RuntimeError`;
  - kiểm tra `sites`, `measurements` có > 0 dòng, sai thì `RuntimeError`;
  - ghi `out_dir/alerts.json` từ `compute_alerts` (list rỗng nếu không có alert).
- CLI `python -m backend.scripts.publish --csv ... --transform-output ... --out ...` (`--transform-output` là file `transform_input.csv.out` của Batch Transform).

- [ ] **Step 1: Test.** Dùng `tests/backend/sample_data.py`. `test_publish_builds_db_and_alerts`, `test_publish_loads_forecasts_from_transform_output` (file transform output tự viết 2 dòng → bảng `forecasts` có 2 dòng), `test_publish_rejects_corrupt_db` (monkeypatch `run_etl` để ghi file rác vào đường dẫn DB → `RuntimeError`, không phải `sqlite3.DatabaseError`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `[FEAT] add publish step that validates the SQLite artifact`.

### Task 10 (A10): Định nghĩa SageMaker Pipeline

**Files:**
- Create: `deploy/aws/sagemaker/pipeline.py`, `deploy/aws/requirements.txt` (`sagemaker>=2.232,<3`, `boto3`)
- Create (Terraform): `deploy/aws/terraform/modules/ml_pipeline/` (SageMaker execution role, Model Package Group `waterdash-codmn-weekly`)

**Interfaces — Produces:**
- `build_pipeline(session, role_arn: str, image_uri: str, data_bucket: str, ml_bucket: str, register: bool = True) -> Pipeline`, tên `waterdash-weekly`.
- Tham số: `InputCsvUri`, `Indicator` (mặc định `CODMn`), `InstanceType` (mặc định `ml.m5.large`).
- Các step theo thứ tự:
  1. `BuildFeatures` (Processing, image `ml`) → `transform_input.csv`.
  2. `Train`: `Estimator(image_uri, container_entry_point=["python","-m","ml.sagemaker.train_entry"], container_arguments=["--indicator", Indicator])`, metric definitions `validation_mae|test_mae|persistence_mae`, `use_spot_instances=True`, `max_run=1800`, `max_wait=3600` (SageMaker bắt buộc `max_wait ≥ max_run`; mặc định `max_run` là 86 400 s nên phải đặt rõ).
  3. `Evaluate` (Processing, `PropertyFile` tên `EvaluationReport` → `evaluation.json`).
  4. `GateOnBaseline`: `ConditionLessThan(left=JsonGet(EvaluationReport, "forecast.model_mae"), right=JsonGet(EvaluationReport, "forecast.persistence_mae"))`. So sánh trực tiếp hai số thực, không phụ thuộc cách JsonGet xử lý boolean; cùng logic với `beats_baseline`.
     - nhánh **if**:
       - `CreateModel`: `ModelStep(step_args=Model(image_uri, model_data=Train.properties.ModelArtifacts.S3ModelArtifacts).create(instance_type=InstanceType))`. **Bắt buộc**: TransformStep cần tên một SageMaker *Model*, còn `RegisterModel` chỉ tạo *model package*;
       - `RegisterModel` (chỉ khi `register=True`; model package group trên, `approval_status="Approved"`, `model_metrics` từ `evaluation.json`);
       - `BatchForecast` (TransformStep dùng `CreateModel.properties.ModelName`, `ml.m5.large` ×1, `content_type="text/csv"`, `split_type="Line"`, `assemble_with="Line"`, `accept="text/csv"`, `input_filter="$[5:]"`, `join_source="Input"`);
       - `Publish` (Processing, image `ml`, chạy `backend.scripts.publish --transform-output ...`, output `s3://<data_bucket>/sqlite/staging/<ExecutionId>/`);
     - nhánh **else**: `FailStep("ModelBelowBaseline")`.
- `main()`:
  - `--local` thì dùng `LocalPipelineSession` (cần Docker) và `register=False`: Local Mode chỉ hỗ trợ các step Processing, Training, Transform, Model (create), Condition, Fail; **không hỗ trợ đăng ký vào Model Registry**;
  - mặc định `pipeline.upsert(role_arn)`;
  - `--start` thì `pipeline.start()`.

- [ ] **Step 1:** Implement. Ghi vào `ml-sagemaker.md` bảng step → input → output.
- [ ] **Step 2: Verify local.**
  - `py -m pip install -r deploy/aws/requirements.txt`
  - `python deploy/aws/sagemaker/pipeline.py --local --start`
  - Mong đợi: mọi step (trừ `RegisterModel`, đã bỏ ở local) `Succeeded`, có file `waterdash.sqlite3` trong output local.
- [ ] **Step 3: Verify AWS.**
  - `python deploy/aws/sagemaker/pipeline.py --start`.
  - Console SageMaker → Pipelines: DAG xanh.
  - Model Registry có version mới kèm metrics.
  - `aws s3 ls s3://<data_bucket>/sqlite/staging/` có thư mục mới.
- [ ] **Step 4: Commit** `[FEAT] add SageMaker pipeline: features, train, gate, register, batch forecast, publish`.

### Task 11 (A11): Điều phối — Step Functions, EventBridge Scheduler, Lambda, SNS

**Files:**
- Create:
  - `deploy/aws/lambdas/ingest_dataset/handler.py`
  - `deploy/aws/lambdas/notify_alerts/handler.py`
  - `deploy/aws/terraform/modules/orchestration/` (state machine ASL bằng `templatefile`, scheduler, 2 Lambda, 2 SNS topic `alerts`, `ops`, DynamoDB `waterdash-dev-subscriptions` PK `email`, bật PITR)
- Test: `tests/aws/test_ingest_dataset.py`, `tests/aws/test_notify_alerts.py`

**Interfaces — Produces:**
- `download_to_s3(url: str, md5: str, bucket: str, key: str, s3_client, opener=urllib.request.urlopen) -> dict`:
  - trả `{"status": "skipped"|"uploaded", "md5": str}`;
  - bỏ qua nếu object đã có metadata `md5` trùng;
  - md5 sai thì `RuntimeError` và không upload.
  - Hằng số URL/md5 lấy từ `backend.app.domain.dataset.WEEKLY_FILE`, đóng gói file này vào zip Lambda.
- `format_alert_message(alerts: list[dict]) -> str | None`: `None` khi list rỗng, không bao giờ dùng chữ "WQI".
- **State machine `waterdash-dev-refresh`:**
  1. `IngestDataset` (Lambda)
  2. `StartPipeline` (`aws-sdk:sagemaker:startPipelineExecution`)
  3. vòng `Wait 60s` → `DescribePipelineExecution` → `Choice`:
     - `Executing` → quay lại `Wait`;
     - `Succeeded` → `PromoteDb`;
     - khác → `NotifyOps` rồi `Fail`.
  4. `RecordCurrentVersion` (`aws-sdk:s3:headObject` trên `sqlite/current/waterdash.sqlite3`, lưu `VersionId` vào `$.previousDbVersion`)
  5. `PromoteDb` (`aws-sdk:s3:copyObject` staging → `sqlite/current/waterdash.sqlite3`)
  6. `RedeployApi` (`aws-sdk:ecs:updateService`, `ForceNewDeployment=true`)
  7. vòng `Wait 30s` → `DescribeServices` → `Choice` theo `rolloutState` của deployment `PRIMARY`:
     - `IN_PROGRESS` → quay lại `Wait` (tối đa 20 vòng);
     - `COMPLETED` → `NotifyAlerts`;
     - `FAILED` → `RestorePreviousDb` (`copyObject` với `CopySource` `...?versionId=$.previousDbVersion`) → `RedeployApi` lần nữa → `NotifyOps` → `Fail`.
  8. `NotifyAlerts` (Lambda đọc `alerts.json` → SNS `alerts`)
  9. Mọi state có `Catch` → `NotifyOps`.
- **Scheduler:** `cron(0 2 ? * MON *)`, timezone `Asia/Ho_Chi_Minh`.

- [ ] **Step 1: Test** (dùng fake `s3_client` tự viết, không thêm `moto`): `test_skips_when_md5_matches`, `test_rejects_checksum_mismatch`, `test_format_alert_message_none_when_empty`, `test_format_alert_message_mentions_site_and_indicator`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Terraform `apply`. Đăng ký email vào SNS `alerts` (xác nhận qua mail).
- [ ] **Step 6: Verify.**
  - `aws stepfunctions start-execution --state-machine-arn ...` → `SUCCEEDED`.
  - ECS có deployment mới.
  - Thử nhánh lỗi: sửa tạm `staging` thành file rác rồi chạy từ `PromoteDb` (dùng input có sẵn `previousDbVersion`). Mong đợi: execution `FAILED`, `sqlite/current/` trở về version cũ, `curl health` → `200`, nhận email `ops`.
  - Nhận email alert (nếu có).
  - Ảnh chụp graph execution để đưa vào báo cáo.
- [ ] **Step 7: Commit** `[FEAT] orchestrate weekly refresh with Step Functions and EventBridge Scheduler`.

---

## Phase 3 — Vận hành, bảo mật, CI/CD

### Task 12 (A12): Observability và kiểm soát chi phí

**Files:** Create: `deploy/aws/terraform/modules/observability/`

Quyết định cố định:
- **Dashboard `waterdash-dev`:**
  - CloudFront requests và cache hit rate;
  - API GW 4xx/5xx/latency;
  - ALB `TargetResponseTime` p95 và `RequestCountPerTarget`;
  - ECS CPU/memory/`RunningTaskCount`;
  - Step Functions `ExecutionsFailed`;
  - SageMaker pipeline failures;
  - Kinesis `IteratorAge` (Phase 5).
- **Alarm** (→ SNS `ops`):
  - ALB 5xx > 5 trong 5 phút;
  - p95 > 1 s;
  - `RunningTaskCount < 2`;
  - `ExecutionsFailed ≥ 1`.
- **Tracing:** X-Ray bật cho Lambda và Step Functions. HTTP API không hỗ trợ X-Ray; dùng access log của API Gateway.
- **Audit:** CloudTrail trail (management events) → bucket `logs`.
- **Log retention:** 14 ngày.
- **Chi phí:** AWS Budgets theo Global Constraints; Cost allocation tag `Project`.

- [ ] **Step 1:** Implement, `apply`.
- [ ] **Step 2: Verify.** `aws cloudwatch set-alarm-state --alarm-name <5xx> --state-value ALARM --state-reason test` → nhận email ops.
- [ ] **Step 3: Verify Review Focus #5.** Chạy thử checklist teardown trong `cost.md` một lần: `terraform apply -var enable_compute=false` (env dev, và env `dr` nếu đã dựng), rồi `aws sagemaker list-endpoints` rỗng. Mong đợi:
  - không còn ALB, NAT, Kinesis stream, Web ACL ở `us-east-1`;
  - S3, ECR, Cognito còn nguyên;
  - `apply -var enable_compute=true` dựng lại được và `curl health` → `200`;
  - Budget forecast giảm.
- [ ] **Step 4: Commit** `[FEAT] add CloudWatch dashboard, alarms, tracing, CloudTrail and budgets`.

### Task 13 (A13): Hardening bảo mật

**Files:**
- Create: `deploy/aws/terraform/modules/security/` (GuardDuty detector, Security Hub tuỳ chọn, IAM Access Analyzer)
- Create: `docs/aws/security-checklist.md`

- [ ] **Step 1:** Implement. Rà soát IAM policy: không có `"*"` trên `Action` + `Resource` cùng lúc, trừ những chỗ AWS bắt buộc.
- [ ] **Step 2: Verify.** Access Analyzer không còn finding public ngoài CloudFront. `checkov -d deploy/aws/terraform` (nếu Lead đồng ý cài) không còn lỗi HIGH chưa giải thích.
- [ ] **Step 3: Commit** `[FEAT] enable GuardDuty and Access Analyzer; document security checklist`.

### Task 14 (A14): CI/CD với GitHub Actions + OIDC

**Phụ thuộc:** B7 (Lead quyết định un-ignore `.github/workflows/`).

**Files:**
- Create: `.github/workflows/ci.yml` (ruff + pytest trên PR — chính là B7)
- Create: `.github/workflows/deploy.yml` (push `main`: build 2 image → ECR với tag `git sha` → `terraform apply` → `aws s3 sync web/ s3://<web_bucket>` + CloudFront invalidation → `python deploy/aws/sagemaker/pipeline.py` upsert)
- Create (Terraform): `deploy/aws/terraform/modules/cicd/` (OIDC provider `token.actions.githubusercontent.com`, role chỉ tin `repo:1172005thinh/waterdash:ref:refs/heads/main`)

- [ ] **Step 1:** Implement.
- [ ] **Step 2: Verify.** PR thử: `ci` xanh. Merge thì `deploy` xanh, ECS chạy image tag mới (`aws ecs describe-task-definition`).
- [ ] **Step 3: Commit** `[CI] add CI and OIDC-based deploy workflows`.

---

## Phase 4 — Backup và Disaster Recovery

### Task 15 (A15): Backup và DR

**Files:**
- Create: `deploy/aws/terraform/modules/backup/`
- Create: `docs/aws/runbooks/restore-drill.md`

Quyết định cố định (chi tiết và lý do ở [`backup-dr.md`](backup-dr.md)):
- **Lifecycle S3:**
  - `data`, `ml`: noncurrent version → Glacier Instant Retrieval sau 30 ngày, xoá sau 180 ngày;
  - `logs`: → Glacier sau 30 ngày, xoá sau 365 ngày.
- **CRR:** `data` (prefix `raw/`, `sqlite/current/`) và `ml` (toàn bộ) sang bucket ở `ap-southeast-2`, có KMS key riêng ở region DR.
  CRR **chỉ sao chép object ghi sau khi bật rule**. Object đã seed ở Task 2 phải được sao chép bằng **S3 Batch Replication**
  (một job lúc tạo rule) hoặc upload lại.
- **AWS Backup:**
  - vault `waterdash-dev-vault`, **Vault Lock chế độ governance** (không dùng compliance: không xoá được, gây tốn tiền sau khi kết thúc môn);
  - plan `daily`: 02:00 ICT, giữ 35 ngày, copy sang vault ở `ap-southeast-2` giữ 35 ngày;
  - resource: bucket `data`, `ml`, bảng DynamoDB.
- **DynamoDB:** PITR bật (đã có ở Task 11).
- **ECR:** replication rule sang `ap-southeast-2`.
- **Terraform state:** bucket versioning (Task 2) + CRR.

- [ ] **Step 1:** Implement, `apply`. Chạy S3 Batch Replication cho object có sẵn (hoặc upload lại `raw/weekly/weekly.csv` và `sqlite/current/waterdash.sqlite3`).
- [ ] **Step 2: Verify.**
  - `aws backup start-backup-job` thủ công cho bucket `data` → `COMPLETED`.
  - `aws s3api head-object` ở bucket DR có `ReplicationStatus=REPLICA`.
- [ ] **Step 3: Diễn tập khôi phục** (ghi thời gian thực tế làm RTO đo được):
  1. xoá `sqlite/current/waterdash.sqlite3`, khôi phục bằng version trước;
  2. restore bảng DynamoDB bằng PITR sang bảng mới;
  3. restore bucket `data` từ recovery point AWS Backup sang bucket mới;
  4. (tuỳ chọn) `terraform apply` env `dr` ở `ap-southeast-2` dùng image ECR đã replicate và dữ liệu CRR, rồi `curl health` → `200`.
- [ ] **Step 4: Commit** `[FEAT] add backups, cross-region replication and restore runbook`.

---

## Phase 5 — Nâng cao: streaming, data lake analytics, kiểm thử tải

### Task 16 (A16): Streaming bằng dữ liệu replay

**Files:**
- Create:
  - `deploy/aws/streaming/replay_producer.py`
  - `deploy/aws/streaming/requirements.txt` (`awsiotsdk`)
  - `deploy/aws/lambdas/stream_consumer/handler.py`
  - `deploy/aws/lambdas/live_sites/handler.py`
  - `deploy/aws/terraform/modules/streaming/`
- Test: `tests/aws/test_replay_producer.py`, `tests/aws/test_stream_consumer.py`

**Interfaces — Produces:**
- `build_messages(weekly_csv: Path, start: date, end: date, multiplier: int = 1) -> Iterator[tuple[str, dict]]`:
  - gom 4 chỉ số của một site-tuần thành **một** message;
  - topic `waterdash/sites/{site_id}/weekly`;
  - payload `{"site_id","date","values":{"CODMn":…, "NH4N":…, "DO":…, "pH":…}, "replayed": true}`;
  - `multiplier > 1` nhân bản site với id `"{site_id}-v{k}"` (k = 1..multiplier-1) để kiểm thử tải.
- CLI: `--weeks-per-second`, `--multiplier`, `--target iot|kinesis` (mặc định `iot`), `--connections` (mặc định `ceil(rate/100)`), `--endpoint`, `--cert`, `--key`, `--ca`, `--stream-name`.
  - `--target iot`: mở `--connections` kết nối MQTT với client ID `waterdash-replay-{i}`, mỗi kết nối **≤ 100 publish/giây** (hard limit của IoT Core), chia message vòng tròn.
  - `--target kinesis`: dùng `boto3` `PutRecords` (≤ 500 bản ghi mỗi lần gọi), partition key `site_id`. Dùng cho kiểm thử tải.
- `plan_connections(rate_per_second: float, per_connection_limit: int = 100) -> int` = `ceil(rate / limit)`, tối thiểu 1.
- `classify_reading(payload: dict) -> dict`:
  - với mỗi chỉ số, trả `quality_flag` qua `INDICATORS[code].quality_flag(value)` và `exceeds_class_iii: bool` theo `class_limits[2]` (DO: thấp hơn là xấu; pH: ngoài 6–9);
  - khi B1 merge thì thay bằng hàm phân lớp của B1.
- **Consumer:**
  - ghi DynamoDB `waterdash-dev-latest` (PK `site_id`, `ConditionExpression` chỉ ghi khi `date` mới hơn);
  - có chỉ số vượt lớp III thì publish SNS `alerts`.
- `live_sites` Lambda: route API Gateway `GET /api/v1/live/sites` (JWT), trả `{"data":[...], "meta":{"replayed": true}}`.
- **Hạ tầng:**
  - IoT Core thing group + policy chỉ cho phép publish `waterdash/sites/*`;
  - IoT rule `SELECT * FROM 'waterdash/sites/+/weekly'` → Kinesis `waterdash-dev-readings` (provisioned 1 shard, partition key `${topic(3)}`);
  - Lambda event source batch 100, `parallelization_factor` 2, `bisect_on_function_error`, DLQ SQS;
  - Firehose (nguồn Kinesis) → `s3://<data_bucket>/raw/stream/!{timestamp:yyyy/MM/dd}/` GZIP.

- [ ] **Step 1: Test.** `test_build_messages_groups_four_indicators`, `test_multiplier_clones_sites`, `test_plan_connections_respects_100_per_second` (`plan_connections(745) == 8`, `plan_connections(50) == 1`), `test_classify_flags_low_do_as_exceeding_class_iii`, `test_classify_ph_outside_6_9`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** `apply`. Tạo cert thiết bị bằng `aws iot create-keys-and-certificate --set-as-active`, lưu ngoài repo.
- [ ] **Step 6: Verify.** `python deploy/aws/streaming/replay_producer.py --target iot --weeks-per-second 0.5 --multiplier 1` (≈ 75 msg/s, 1 kết nối). Mong đợi:
  - DynamoDB có 149 item;
  - `GET /api/v1/live/sites` → `200`;
  - S3 `raw/stream/` có object;
  - UI phải ghi rõ "dữ liệu phát lại (replay)".
- [ ] **Step 7: Commit** `[FEAT] add replayed IoT streaming path with Kinesis, Lambda and DynamoDB`.

### Task 17 (A17): Data lake analytics — Glue Data Catalog + Athena

**Files:**
- Create: `deploy/aws/terraform/modules/analytics/` (Glue database `waterdash_dev`, bảng `weekly_raw` (CSV, `OpenCSVSerDe`, `skip.header.line.count=1`), bảng `stream_readings` (JSON), Athena workgroup giới hạn 1 GB/truy vấn, 3 named query)
- Create: `docs/aws/athena-queries.md`

Ba named query: số site báo cáo theo năm; trung bình CODMn theo năm; số tuần thiếu dữ liệu theo site.

- [ ] **Step 1:** Implement, `apply`.
- [ ] **Step 2: Verify.** Chạy 3 named query.
  - Query 1 phải ra 149 site khi tính trên toàn bộ dữ liệu (`COUNT(DISTINCT "MonitoringLocationIdentifier")`).
  - Khoảng ngày là 2007-10-29 → 2018-12-24.
- [ ] **Step 3: Commit** `[FEAT] add Glue catalog and Athena workgroup over the data lake`.

### Task 18 (A18): Kiểm thử tải và bằng chứng scale

**Files:**
- Create: `deploy/aws/loadtest/locustfile.py`, `deploy/aws/loadtest/requirements.txt` (`locust`)
- Create: `docs/aws/scaling-evidence.md`

**Interfaces:** Locust user lấy token từ env `WATERDASH_TOKEN`, gọi với trọng số:
- `/api/v1/sites` ×3
- `/api/v1/sites/{id}/measurements` ×5 (id ngẫu nhiên trong 149)
- `/api/v1/dataset` ×1
- `/api/v1/imputation` ×1

- [ ] **Step 0: Chuẩn bị.** Trong thời gian test:
  - đặt rule rate-based của WAF sang chế độ `Count` (hoặc thêm IP máy chạy Locust vào IP-set được miễn); nếu không, 1000 req/5 phút/IP (~3.3 rps) sẽ chặn Locust;
  - nâng throttling HTTP API qua biến Terraform (ví dụ rate 500, burst 1000) và **ghi rõ mức throttle đã test** trong `scaling-evidence.md`;
  - test xong thì trả cả hai về giá trị cũ.
- [ ] **Step 1: API scale.** Chạy `locust -f deploy/aws/loadtest/locustfile.py --headless -u 50 -r 5 -t 10m --host https://<cloudfront_domain>`, rồi `-u 300`, rồi `-u 1000`.
  - Ghi lại: p50/p95, lỗi, `RunningTaskCount` (2 → N), CloudFront cache hit.
  - Chạy lại một lần với TTL `/api/*` = 0 để so sánh.
- [ ] **Step 2: Streaming scale.** Dùng `--target kinesis --weeks-per-second 5`, lần lượt `--multiplier 1, 10, 100`. Lưu lượng là 745 / 7 450 / 74 500 bản ghi/giây; số shard cần là `ceil(lưu lượng / 1000)` = 1 / 8 / 75.
  - Với 1 shard, ghi `WriteProvisionedThroughputExceeded` và `IteratorAge`.
  - Tăng dần `aws kinesis update-shard-count --scaling-type UNIFORM_SCALING --target-shard-count` 2 → 4 → 8 (mỗi lần tối đa gấp đôi), hoặc chuyển on-demand, rồi đo lại.
  - Multiplier 100 cần ~75 shard, vượt quy mô demo: chỉ chạy khi dùng on-demand, trong thời gian ngắn.
- [ ] **Step 3: Chịu lỗi.** `aws ecs stop-task` một task giữa lúc tải → không có lỗi 5xx kéo dài quá thời gian health check. Ghi kết quả.
- [ ] **Step 4:** Điền `scaling-evidence.md`: bảng tải ↔ latency ↔ số task ↔ chi phí, kèm ảnh dashboard.
- [ ] **Step 5: Commit** `[DOCS] record load-test and scaling evidence`.

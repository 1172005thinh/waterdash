# Kiến trúc waterdash trên AWS

Tài liệu này là **spec** cho việc triển khai waterdash lên AWS. Kế hoạch thực hiện từng
bước nằm ở [`deployment-plan.md`](deployment-plan.md). Tài liệu đi kèm:
[`ml-sagemaker.md`](ml-sagemaker.md), [`backup-dr.md`](backup-dr.md), [`cost.md`](cost.md).

## 1. Bối cảnh và mục tiêu

**Ứng dụng hiện có** (nhánh `main`):

| Thành phần | Hiện trạng | Ghi chú |
|---|---|---|
| Dữ liệu | `weekly.csv` (Figshare, 28.6 MB), 149 trạm CNEMC, 2007-10-29 → 2018-12-24, 4 chỉ số CODMn, NH4N, DO, pH | Dữ liệu **lịch sử, tĩnh**. Không có cột WQI |
| ETL + imputation | `backend/scripts/load_weekly.py`: làm sạch → điền khuyết (gap ≤ 4 tuần, `linear`) → SQLite, swap atomic, ~15–30 s | DB là dữ liệu **dẫn xuất**, dựng lại được bất cứ lúc nào |
| API | FastAPI, mở SQLite **chỉ đọc**, `GET /api/v1/...`, có `/health` | Stateless nếu có sẵn file DB |
| ML | `ml/train.py`, `ml/predict.py`: dự báo **CODMn** 1 tuần tới (RF / HistGB / GB residual, so với baseline persistence), artifact `joblib` | Chưa được API phục vụ (task B4) |
| Web | `web/` chưa có (F1–F6) | Static HTML/JS |

**Mục tiêu khi lên AWS**, sắp theo mức quan trọng với bài tập lớn:

1. **Scale được và chứng minh được bằng số liệu**: API scale ngang, đường streaming scale theo shard.
2. **Sẵn sàng cao**: chạy trên 2 Availability Zone, tự phục hồi khi task lỗi, deploy không downtime.
3. **MLOps**: train, đánh giá, đăng ký và dự báo theo lịch trên SageMaker, có cổng chất lượng so với baseline.
4. **Bảo mật nhiều lớp**: WAF, xác thực Cognito, IAM least-privilege, mã hoá KMS, audit.
5. **Backup và DR** với RPO/RTO rõ ràng, có diễn tập khôi phục.
6. **Tự động hoá**: Terraform (IaC) và CI/CD qua GitHub OIDC.
7. **Chi phí kiểm soát được**: budget alarm, tắt được toàn bộ bằng một lệnh.

Phương án self-host trên `hungthinhcloud` (docker-compose + nginx) vẫn giữ nguyên. AWS là
phương án triển khai thứ hai, dùng **cùng image Docker**.

## 2. Sơ đồ tổng thể

Sơ đồ vẽ bằng bộ icon chính thức AWS Architecture Icons (thư viện `aws4` của draw.io).
File nguồn chỉnh sửa được: [diagrams/waterdash-aws.drawio](diagrams/waterdash-aws.drawio)
(mở bằng draw.io / diagrams.net, 4 trang). Ảnh PNG bên dưới xuất từ file đó; sửa sơ đồ
thì xuất lại ảnh cùng tên.

Quy ước theo hướng dẫn vẽ sơ đồ của AWS:

- Icon dịch vụ giữ nguyên hình và màu theo nhóm (Compute cam, Storage xanh lá, Database
  tím hồng, Networking tím, Security đỏ, Integration/Management hồng, ML xanh ngọc).
- Tên dịch vụ đầy đủ đặt dưới icon ("Amazon S3", "AWS Lambda").
- Nhóm lồng nhau đúng thứ bậc: AWS Cloud → Region → VPC → Availability Zone (nét đứt)
  → subnet (public xanh lá, private xanh ngọc); Auto Scaling group vắt qua 2 AZ.
- Người dùng và hệ thống ngoài (Figshare, GitHub Actions) nằm ngoài khung AWS Cloud.
- Luồng chính đi trái → phải, mũi tên vuông góc; nét đứt cho luồng phụ (DNS, pull
  image, kiểm JWT); số tròn đen là bước, giải thích trong chú thích "Các bước".

**Sơ đồ toàn cảnh (một trang)**: phục vụ người dùng, pipeline dữ liệu và ML, streaming,
backup/DR trong cùng một hình. Dùng hình này khi trình bày; ba hình sau là bản chi tiết
từng phần.

![Sơ đồ toàn cảnh waterdash trên AWS](diagrams/00-full-architecture.png)

![Kiến trúc tổng thể: luồng phục vụ người dùng](diagrams/01-overview.png)

![Pipeline dữ liệu, ML và streaming](diagrams/02-data-ml-streaming.png)

Sơ đồ backup và DR (trang 3) nằm ở [backup-dr.md](backup-dr.md#4-chiến-lược-dr).

Bản Mermaid dưới đây là sơ đồ logic dạng text (render trực tiếp trên GitHub, dễ diff
khi review):

```mermaid
flowchart LR
  user(["Sinh viên / Giảng viên<br/>trình duyệt"])

  subgraph EDGE["Edge (global)"]
    r53["Route 53<br/>(tuỳ chọn)"]
    waf["AWS WAF"]
    cf["CloudFront<br/>+ ACM TLS"]
  end

  subgraph AUTH["Xác thực"]
    cog["Cognito User Pool<br/>managed login"]
  end

  subgraph REGION["Region ap-southeast-1"]
    s3web[("S3 web<br/>HTML/JS tĩnh")]
    apigw["API Gateway HTTP API<br/>JWT authorizer, throttling"]

    subgraph VPC["VPC 10.20.0.0/16 — 2 AZ"]
      vpclink["VPC Link"]
      alb["ALB nội bộ"]
      subgraph ECS["ECS Fargate service (2–6 task)"]
        t1["task AZ-a<br/>fetch-db → FastAPI"]
        t2["task AZ-b<br/>fetch-db → FastAPI"]
      end
    end

    subgraph LAKE["S3 data lake (KMS, versioning)"]
      raw[("raw/weekly<br/>raw/stream")]
      sqlite[("sqlite/current<br/>sqlite/staging")]
      mlb[("ml bucket<br/>model, pipeline artifacts")]
    end

    subgraph ML["SageMaker"]
      pipe["Pipeline waterdash-weekly<br/>features → train → evaluate → gate"]
      reg["Model Registry"]
      bt["Batch Transform"]
    end

    subgraph ORCH["Điều phối"]
      sched["EventBridge Scheduler<br/>thứ Hai 02:00"]
      sfn["Step Functions<br/>waterdash-refresh"]
      ling["Lambda ingest-dataset"]
      lnot["Lambda notify-alerts"]
      sns["SNS alerts / ops"]
    end

    subgraph STREAM["Streaming (nâng cao, dữ liệu replay)"]
      iot["IoT Core MQTT"]
      kds["Kinesis Data Streams"]
      lcons["Lambda stream-consumer"]
      ddb[("DynamoDB latest,<br/>subscriptions")]
      fh["Data Firehose"]
      llive["Lambda live-sites"]
    end

    subgraph ANALYTICS["Analytics"]
      glue["Glue Data Catalog"]
      athena["Athena"]
    end

    ecr[("ECR<br/>waterdash-api, waterdash-ml")]
  end

  subgraph OPS["Vận hành & bảo mật"]
    cw["CloudWatch<br/>logs, metrics, alarms, dashboard"]
    xray["X-Ray"]
    trail["CloudTrail"]
    gd["GuardDuty"]
    bud["Budgets"]
  end

  subgraph DR["Region DR ap-southeast-2"]
    bkp["AWS Backup vault (copy)"]
    crr[("S3 replica")]
    ecrr[("ECR replica")]
  end

  gh["GitHub Actions<br/>(OIDC)"]
  producer["Replay producer<br/>(laptop / CloudShell)"]
  figshare["Figshare<br/>weekly.csv"]

  user --> r53 --> cf
  waf -. bảo vệ .- cf
  user -. đăng nhập .-> cog
  cf -->|"/"| s3web
  cf -->|"/api/*"| apigw
  apigw -. verify JWT .- cog
  apigw --> vpclink --> alb --> t1 & t2
  apigw -->|"/api/v1/live/*"| llive --> ddb
  t1 & t2 -->|"khởi động: tải DB"| sqlite

  sched --> sfn
  sfn --> ling -->|md5| raw
  ling -. tải .-> figshare
  sfn --> pipe
  pipe --> reg
  pipe --> bt
  pipe -->|"publish"| sqlite
  pipe --- mlb
  raw --> pipe
  sfn -->|"promote + redeploy"| ECS
  sfn --> lnot --> sns

  producer --> iot --> kds --> lcons --> ddb
  lcons --> sns
  kds --> fh --> raw
  raw --- glue --- athena

  gh -->|"image"| ecr
  ecr --> ECS
  ecr --> ML

  LAKE -. "CRR" .-> crr
  ddb -. "AWS Backup" .-> bkp
  LAKE -. "AWS Backup" .-> bkp
  ecr -. "replication" .-> ecrr
```

Để đưa vào báo cáo: render diagram trên GitHub hoặc <https://mermaid.live>, rồi export PNG/SVG.

## 3. Thành phần theo lớp

| Lớp | Service | Vai trò trong waterdash | Vì sao chọn | Phase |
|---|---|---|---|---|
| Edge | **CloudFront** + **ACM** | Một domain HTTPS cho cả web tĩnh và `/api/*`. Cache response GET (dữ liệu lịch sử, TTL ≤ 60 s) | Giảm tải backend, latency thấp, TLS miễn phí | 1 |
| Edge | **AWS WAF** | Managed rules (OWASP, bad inputs) + rate limit theo IP | Chặn bot và abuse trước khi tốn tiền compute | 1 |
| Edge | **Route 53** | Tên miền riêng (tuỳ chọn) | Có thể dùng domain `*.cloudfront.net` mặc định | 1 |
| Web | **S3** (bucket `web`) qua **OAC** | Host HTML/JS tĩnh (`web/`) | Không cần server cho frontend | 1 |
| Auth | **Cognito User Pool** | Tài khoản giảng viên/sinh viên, admin tạo (tắt self sign-up), OAuth code + PKCE | README yêu cầu dashboard *private*. Không phải viết code auth | 1 |
| API | **API Gateway HTTP API** | JWT authorizer, throttling, access log, route `/api/v1/live/*` sang Lambda | Xác thực ở edge, backend FastAPI không cần sửa | 1 |
| API | **VPC Link** + **ALB nội bộ** | Đưa request vào VPC, cân bằng tải giữa các task | ALB không lộ ra Internet | 1 |
| Compute | **ECS Fargate** + **Application Auto Scaling** | Chạy FastAPI, 2–6 task trên 2 AZ, scale theo CPU và request/target | Không quản lý server. Container giống hệt bản self-host | 1 |
| Compute | **ECR** | Lưu image `waterdash-api`, `waterdash-ml`. Scan on push, tag immutable | Cùng một image cho ECS và SageMaker | 1 |
| Network | **VPC** 2 AZ, SG, **S3 Gateway Endpoint** | Cô lập mạng, truy cập S3 không qua Internet | Endpoint gateway miễn phí | 1 |
| Storage | **S3** data lake (`data`, `ml`, `logs`) + **KMS** | `raw/`, `sqlite/current`, `sqlite/staging`, artifact model, log | Bền 11 số 9, versioning, lifecycle, CRR | 1 |
| ML | **SageMaker Pipelines**, **Training**, **Processing** | Dựng features, train, evaluate, publish SQLite | MLOps có thể lặp lại, lưu lịch sử chạy | 2 |
| ML | **SageMaker Model Registry** | Lưu từng version model kèm metric, trạng thái duyệt | Truy vết: model nào sinh ra dự báo nào | 2 |
| ML | **SageMaker Batch Transform** (+ Serverless Inference tuỳ chọn) | Dự báo CODMn tuần tới cho 149 trạm | Dự báo theo lô hằng tuần. Không cần endpoint chạy 24/7 | 2 |
| Điều phối | **EventBridge Scheduler** → **Step Functions** | Refresh hằng tuần: ingest → pipeline → promote DB → redeploy → alert | Workflow có retry, catch, có graph trực quan để demo | 2 |
| Điều phối | **Lambda** (`ingest-dataset`, `notify-alerts`) | Tải + kiểm md5 `weekly.csv`. Gửi cảnh báo | Tác vụ ngắn, trả tiền theo lần chạy | 2 |
| Thông báo | **SNS** (`alerts`, `ops`) | Email cảnh báo chất lượng nước (vượt lớp III) và cảnh báo vận hành | Fan-out đơn giản | 2 |
| Dữ liệu người dùng | **DynamoDB** (`subscriptions`, `latest`) | Danh sách đăng ký nhận alert. Giá trị mới nhất từ stream | Serverless, on-demand, có PITR | 2/5 |
| Streaming | **IoT Core** → **Kinesis Data Streams** → **Lambda** → **DynamoDB**; **Data Firehose** → S3 | Phát lại (replay) dữ liệu lịch sử như cảm biến thời gian thực | Minh hoạ scale theo shard/partition. **Luôn ghi rõ là replay** | 5 |
| Analytics | **Glue Data Catalog** + **Athena** | SQL trên `raw/weekly` và `raw/stream` | Truy vấn ad-hoc, trả tiền theo dữ liệu quét | 5 |
| Giám sát | **CloudWatch** (Logs, Metrics, Alarms, Dashboard, Container Insights), **X-Ray** | Quan sát toàn hệ thống. Tracing X-Ray cho Lambda và Step Functions (HTTP API không hỗ trợ X-Ray; dùng access log) | Bằng chứng scale/HA cho báo cáo | 3 |
| Audit/Bảo mật | **CloudTrail**, **GuardDuty**, **IAM Access Analyzer** | Ghi lại mọi API call, phát hiện bất thường, kiểm tra quyền public | Thực hành bảo mật chuẩn | 3 |
| Chi phí | **AWS Budgets**, cost allocation tags | Cảnh báo khi vượt ngân sách | Tài khoản sinh viên | 3 |
| CI/CD | **GitHub Actions** + **IAM OIDC** | Lint/test trên PR. Build → ECR → Terraform → deploy trên `main` | Không lưu access key dài hạn | 3 |
| Backup/DR | **AWS Backup** (+ Vault Lock governance), **S3 CRR**, **ECR replication**, **DynamoDB PITR** | Bản sao hằng ngày, sao chép sang region DR | RPO/RTO đo được. Xem [`backup-dr.md`](backup-dr.md) | 4 |
| IaC | **Terraform** (state trên S3, `use_lockfile`) | Toàn bộ hạ tầng là code, dựng/xoá bằng một lệnh | Tái lập được, dựng lại được ở region DR | 1 |

## 4. Luồng xử lý

### 4.1 Người dùng xem dashboard

```mermaid
sequenceDiagram
  autonumber
  actor U as Người dùng
  participant CF as CloudFront + WAF
  participant S3 as S3 web
  participant CG as Cognito
  participant GW as API Gateway (JWT)
  participant ALB as ALB nội bộ
  participant API as FastAPI (ECS)
  U->>CF: GET /
  CF->>S3: (cache miss) index.html, app.js
  U->>CG: đăng nhập (managed login, PKCE)
  CG-->>U: access token
  U->>CF: GET /api/v1/sites (Authorization: Bearer)
  alt có trong cache (≤ 60 s)
    CF-->>U: 200 (cache hit)
  else
    CF->>GW: forward
    GW->>GW: kiểm JWT, throttling
    GW->>ALB: VPC Link
    ALB->>API: task khoẻ nhất
    API->>API: đọc SQLite local (chỉ đọc)
    API-->>U: 200 JSON
  end
```

Lúc khởi động, mỗi task ECS chạy container phụ `fetch-db` để tải
`s3://<data>/sqlite/current/waterdash.sqlite3` vào volume tạm. Container `api` chỉ chạy khi bước này
thành công. Vì vậy mọi task giống nhau và không có trạng thái riêng, nên thêm task là scale được ngay.

### 4.2 Refresh dữ liệu và ML hằng tuần

```mermaid
flowchart TB
  A["EventBridge Scheduler<br/>cron(0 2 ? * MON *) Asia/Ho_Chi_Minh"] --> B["Step Functions: waterdash-refresh"]
  B --> C["Lambda ingest-dataset<br/>tải weekly.csv, kiểm md5 → s3 raw/weekly"]
  C --> D["SageMaker Pipeline waterdash-weekly"]
  subgraph P["SageMaker Pipeline"]
    D1["BuildFeatures (Processing)"] --> D2["Train (Training job, Spot)"]
    D2 --> D3["Evaluate (Processing) → evaluation.json"]
    D3 --> D4{"GateOnBaseline:<br/>MAE model < MAE persistence?"}
    D4 -- có --> D5["CreateModel + RegisterModel (Model Registry)"]
    D5 --> D6["BatchForecast (Batch Transform)"]
    D6 --> D7["Publish (Processing): ETL + imputation + forecasts<br/>→ integrity_check → sqlite/staging/&lt;id&gt;"]
    D4 -- không --> DF["FailStep ModelBelowBaseline"]
  end
  D --> D1
  D7 --> E["PromoteDb: copy staging → sqlite/current"]
  E --> F["RedeployApi: ECS force new deployment (rolling)"]
  F --> G["Lambda notify-alerts → SNS alerts (email)"]
  DF --> H["SNS ops: báo lỗi, giữ DB và dự báo cũ"]
```

Nguyên tắc: **dữ liệu chỉ được promote khi mọi bước thành công**. Nếu model kém hơn baseline
hoặc DB không qua `integrity_check`, dashboard giữ nguyên phiên bản trước. Mỗi phiên bản DB đều còn
trong S3 (versioning), nên rollback chỉ là copy lại một version cũ.

Trước khi promote, Step Functions ghi lại `VersionId` hiện tại. Sau khi redeploy, nó theo dõi `rolloutState`
của ECS; nếu `FAILED` thì tự copy version cũ về `sqlite/current/` và deploy lại. Bước này cần thiết vì
circuit breaker của ECS chỉ quay về task definition cũ, mà task definition cũ vẫn tải cùng key S3 (xem mục 8).

### 4.3 Streaming replay (nâng cao)

```mermaid
flowchart LR
  P["replay_producer.py<br/>--weeks-per-second, --multiplier"] -->|"MQTT/TLS, X.509<br/>waterdash/sites/{id}/weekly"| I["IoT Core<br/>Rule SQL"]
  I -->|"partition key = site_id"| K["Kinesis Data Streams<br/>1 → N shard"]
  K --> L["Lambda stream-consumer<br/>làm sạch + so ngưỡng lớp III"]
  L --> D[("DynamoDB latest<br/>ghi có điều kiện: date mới hơn")]
  L -->|"vượt lớp III"| S["SNS alerts"]
  K --> F["Data Firehose"] --> R[("S3 raw/stream/yyyy/MM/dd")]
  R --> G["Glue Catalog"] --> A["Athena"]
  D --> LV["Lambda live-sites"] --> GW["API Gateway<br/>GET /api/v1/live/sites"]
```

Bộ dữ liệu không có cảm biến thật. Producer **phát lại** dữ liệu lịch sử với tốc độ tăng tốc, và có
thể nhân bản trạm (`--multiplier 100` → 14 900 trạm ảo) để kiểm thử tải. UI và báo cáo phải ghi rõ "dữ liệu phát lại".

Lưu lượng = `số trạm × multiplier × tuần/giây` message/giây; ví dụ 149 × 1 × 5 = 745 msg/s.
- **IoT Core giới hạn 100 publish/giây cho mỗi kết nối MQTT** (hard limit). Producer phải chia tải ra
  `ceil(lưu lượng / 100)` kết nối (`--connections`, mỗi kết nối một client ID). Khi demo chức năng thì giữ
  tốc độ thấp (0.5 tuần/giây ≈ 75 msg/s, 1 kết nối).
- Để kiểm thử tải ở mức lớn, producer có chế độ `--target kinesis`, ghi thẳng vào Kinesis bằng `PutRecords`
  (bỏ qua IoT Core). Như vậy đo đúng khả năng scale của Kinesis/Lambda/DynamoDB.

## 5. Mạng

```mermaid
flowchart TB
  subgraph VPC["VPC 10.20.0.0/16"]
    subgraph AZA["AZ ap-southeast-1a"]
      pubA["public 10.20.0.0/24"]
      prvA["private 10.20.10.0/24"]
    end
    subgraph AZB["AZ ap-southeast-1b"]
      pubB["public 10.20.1.0/24"]
      prvB["private 10.20.11.0/24"]
    end
    s3ep["S3 Gateway Endpoint"]
  end
  igw["Internet Gateway"] --- pubA & pubB
```

| Chế độ | ALB | ECS task | Ra Internet (pull image, Figshare) | Chi phí thêm |
|---|---|---|---|---|
| **Tiết kiệm** (mặc định khi học) | internal, ở private subnet | public subnet, public IP, SG chỉ nhận từ SG của ALB | Internet Gateway | ~0.005 USD/giờ mỗi public IPv4 |
| **Chuẩn production** (`enable_nat_gateway=true`) | internal, ở private subnet | private subnet | NAT Gateway (hoặc interface endpoint ECR/Logs) | ~45 USD/tháng cho NAT |

Trong báo cáo nên trình bày cả hai chế độ, nói rõ đánh đổi bảo mật và chi phí, và lý do chọn chế độ tiết kiệm khi làm bài.

Security group:
- `sg-alb` chỉ nhận cổng 80 từ VPC Link.
- `sg-api` chỉ nhận cổng 8000 từ `sg-alb`.
- Không có SG nào mở `0.0.0.0/0` inbound.

## 6. Bảo mật (defense in depth)

| Lớp | Biện pháp |
|---|---|
| Edge | WAF managed rules + rate limit. Chỉ HTTPS (TLS 1.2+). S3 web chỉ đọc được qua CloudFront OAC |
| Danh tính | Cognito: tắt self sign-up, password policy, (tuỳ chọn) MFA. API Gateway kiểm JWT (`iss`, `exp`, và `aud` hoặc `client_id`: access token của Cognito mang `client_id`) |
| Ứng dụng | API chỉ có `GET`. SQLite mở chỉ đọc. SQL tham số hoá (sẵn có). Error envelope không lộ stack trace |
| Mạng | ALB nội bộ, SG theo chuỗi, S3 qua gateway endpoint |
| Dữ liệu | SSE-KMS (CMK `alias/waterdash`), Block Public Access, bucket policy bắt buộc TLS (`aws:SecureTransport`) |
| IAM | Mỗi thành phần một role. Task role ECS chỉ `GetObject` trên `sqlite/current/*`. SageMaker role chỉ đọc/ghi prefix của mình. CI dùng OIDC, chỉ tin nhánh `main` |
| Phát hiện | CloudTrail, GuardDuty, IAM Access Analyzer, alarm CloudWatch → SNS `ops` |
| Chuỗi cung ứng | ECR scan on push, tag immutable, image build từ CI |
| Bí mật | Ứng dụng hiện không có secret. Cert thiết bị IoT lưu ngoài repo (`*.pem` đã bị ignore). Nếu sau này có secret thì dùng Secrets Manager |

## 7. Chiến lược scale

| Thành phần | Cơ chế scale | Giới hạn / nút thắt | Cách chứng minh |
|---|---|---|---|
| CloudFront | Toàn cầu, tự động | — | Cache hit ratio khi chạy load test (có/không cache) |
| API Gateway | Tự động. Throttle 50 rps / burst 100 (bảo vệ backend) | Quota tài khoản 10 000 rps | Đếm 429 khi vượt throttle |
| ECS Fargate | Target tracking: CPU 50%, `ALBRequestCountPerTarget` 100; min 2, max 6 | Mỗi task đọc SQLite local, không có lock tranh chấp vì chỉ đọc | `RunningTaskCount` 2 → N khi Locust tăng 50 → 1000 user |
| SQLite | Mỗi task một bản copy chỉ đọc, nhân bản vô hạn | Ghi chỉ xảy ra ở pipeline (offline) | — |
| SageMaker | Instance count/type là tham số pipeline. Training dùng Spot | Dữ liệu nhỏ, 1 × `ml.m5.large` là đủ | Thời gian chạy từng step trong Pipeline |
| Step Functions | Serverless | — | — |
| IoT Core | Thêm kết nối MQTT | **100 publish/s mỗi kết nối** (hard limit) | Producer chia `--connections`. Tải lớn thì ghi thẳng Kinesis |
| Kinesis | Shard: 1 MB/s hoặc 1000 bản ghi/s mỗi shard ghi vào. Số shard cần = `ceil(trạm × multiplier × tuần/giây / 1000)`. Partition key `site_id` | Hot partition nếu key lệch. `update-shard-count` mỗi lần tối đa gấp đôi | `WriteProvisionedThroughputExceeded` với 1 shard → tăng dần 1 → 2 → 4 → 8 (hoặc on-demand) → hết |
| Lambda consumer | Concurrency = shard × `parallelization_factor` | Reserved concurrency nếu cần | `IteratorAge` về ~0 sau khi tăng shard |
| DynamoDB | On-demand | Partition nóng | `ThrottledRequests` = 0 |

Kịch bản đo và mẫu bảng kết quả: Task 18 trong [`deployment-plan.md`](deployment-plan.md).

## 8. Sẵn sàng cao và chịu lỗi

- ECS: tối thiểu 2 task ở 2 AZ. ALB health check `/api/v1/health` loại task lỗi. ECS tự thay task chết.
- Deploy rolling với **circuit breaker + rollback**: image lỗi thì tự quay về task definition trước. Task cũ
  vẫn phục vụ cho tới khi task mới khoẻ (`minimumHealthyPercent=100`).
- **DB lỗi** không được circuit breaker xử lý (cùng key S3). Task mới có `/health` = `503`, rollout `FAILED`, và
  Step Functions khôi phục version DB trước (mục 4.2).
- CloudFront cache giúp dashboard vẫn trả dữ liệu trong thời gian ngắn khi backend gặp sự cố.
- Pipeline lỗi không ảnh hưởng dashboard đang chạy (xem 4.2).
- Streaming: Lambda `bisect_on_function_error`, DLQ SQS cho bản ghi lỗi. Kinesis giữ dữ liệu 24 giờ để xử lý lại.
- DR liên region: xem [`backup-dr.md`](backup-dr.md).

## 9. Giám sát (observability)

- **Logs:** ECS (awslogs), Lambda, API Gateway access log, Step Functions; giữ 14 ngày.
- **Metrics/Dashboard `waterdash-dev`:** CloudFront, API GW, ALB p95, ECS CPU/memory/số task, Step Functions, SageMaker, Kinesis `IteratorAge`, DynamoDB throttles.
- **Alarm → SNS `ops`:**
  - ALB 5xx;
  - p95 > 1 s;
  - task < 2;
  - Step Functions fail;
  - Budget.
- **Tracing:** X-Ray cho Lambda và Step Functions. API Gateway **HTTP API không hỗ trợ X-Ray** (chỉ REST API có), nên phía API dựa vào access log của API Gateway và log/metric của ALB, ECS.
- **ML:** metric training (`validation_mae`, `test_mae`, `persistence_mae`) bắt từ log bằng metric definitions, lưu kèm từng version trong Model Registry.

## 10. Quyết định kiến trúc (ADR)

| # | Quyết định | Phương án đã cân nhắc | Lý do chọn |
|---|---|---|---|
| 1 | **Giữ SQLite**, đóng gói như artifact chỉ đọc trong S3 | RDS/Aurora PostgreSQL; EFS mount chung | Dữ liệu tĩnh, API chỉ đọc. Không cần DB server (tiết kiệm ~15–30 USD/tháng). Scale ngang vô hạn. Đúng thiết kế sẵn có của repo (DB dẫn xuất, swap atomic). EFS thêm độ trễ và rủi ro lock SQLite qua NFS |
| 2 | **ECS Fargate** cho API | Lambda + Mangum; EC2 Auto Scaling; App Runner; EKS | Dùng lại nguyên image Docker. Không cold start. Autoscaling và ALB là nội dung cốt lõi của môn học. EKS quá nặng cho 1 service. App Runner ít điểm cấu hình để trình bày |
| 3 | **SageMaker Pipelines + Batch Transform** cho ML | Chạy `ml.predict` trong container ETL; real-time endpoint | Dự báo theo tuần nên batch là đủ và rẻ. Pipelines cho lịch sử chạy, gate chất lượng, Model Registry. Real-time endpoint tính tiền 24/7 |
| 4 | **Một image chung** cho API, training, serving (target `api`/`ml`) | Container framework SKLearn của SageMaker | Đảm bảo cùng version scikit-learn, nên `joblib` load được. Container SKLearn dựng sẵn có thể cũ hơn `scikit-learn>=1.5` mà repo yêu cầu |
| 5 | **API Gateway HTTP API + Cognito JWT** đứng trước ALB | ALB `authenticate-cognito`; tự viết auth trong FastAPI | Không phải sửa backend. Có throttling. Tách được route `live/*` sang Lambda |
| 6 | **Step Functions** điều phối, **EventBridge Scheduler** kích hoạt | Cron trong container; chỉ dùng SageMaker Pipeline | Workflow gồm cả Lambda, S3, ECS, SNS ngoài SageMaker. Có retry/catch, graph trực quan |
| 7 | **Streaming là replay**, tách khỏi luồng chính | Bỏ qua streaming; dùng IoT Analytics | Dữ liệu gốc là lịch sử. Replay minh hoạ kiến trúc IoT/scale mà không bịa dữ liệu. IoT Analytics đã hết hỗ trợ (12/2025). Timestream LiveAnalytics không nhận khách hàng mới |
| 8 | **Terraform** | CDK, CloudFormation, ClickOps | Phổ biến, đọc được, `plan` cho thấy thay đổi trước khi `apply`. Dựng lại được ở region DR |
| 9 | Region **ap-southeast-1** | us-east-1 | Gần Việt Nam (latency thấp khi demo). Đủ service cần dùng |

## 11. Ranh giới trung thực (bắt buộc giữ khi trình bày)

- Dữ liệu là lịch sử 2007-10-29 → 2018-12-24. "Tuần hiện tại" là `data_end`, không phải ngày hôm nay.
- Model dự báo **CODMn**, **không phải WQI**. Chất lượng nước hiển thị theo lớp GB 3838-2002.
- Giá trị điền khuyết luôn được đánh dấu `is_imputed`. Streaming luôn ghi là "phát lại".
- Figshare không ghi license: luôn hiển thị trích dẫn, xác nhận license trước khi mở public.

# Hướng dẫn bàn giao & Deploy bản nâng cấp lên AWS (`waterdash-dev`)

Tài liệu này dành riêng cho thành viên phụ trách hạ tầng **`aws-sam`** (stack `waterdash-dev`, region `ap-southeast-1`) để deploy bản nâng cấp theo 3 góp ý của giảng viên từ nhánh **`feat/postgres-parquet-vnwqi-admin`**:

1. **Chuyển Database từ SQLite sang Amazon RDS PostgreSQL 16 + S3 Apache Parquet** (native yearly `PARTITION BY RANGE (date)` trên bảng `measurements`, tự động mirror Hive-partitioned Snappy Parquet lên S3 `waterdash-dev-databucket` cho Glue/Athena).
2. **Tiêu chuẩn Việt Nam `VN_WQI` (QĐ 1460/QĐ-TCMT) & `AWQI` (QCVN 08:2023/BTNMT)** kèm bộ dữ liệu Việt Nam thật mặc định: **47 trạm sông – kênh phía Bắc TP.HCM (lưu vực Sài Gòn – Đồng Nai, 2013–2024)** từ Zenodo (`10.5281/zenodo.23800911`, giấy phép `CC-BY-4.0`).
3. **Trang Admin (`/api/v1/admin/*` + `#/admin`)** upload CSV tùy ý, tự định nghĩa luật làm sạch, tải CSV/Parquet sạch và nạp đa tập dữ liệu trực tiếp vào RDS + S3 Parquet (bảo vệ bằng `WATERDASH_ADMIN_TOKEN`).

---

## 1. Cảnh báo quan trọng trước khi merge code

> [!WARNING]
> **Xung đột với nhánh `feat/live-replay-layer` (Luồng 3 nối vào Luồng 1):**
> Nhánh nâng cấp này có chỉnh sửa 4 file frontend: `web/js/api.js`, `web/js/views/overview.js`, `web/js/i18n.js`, `web/css/app.css`.
> Khi merge với nhánh `feat/live-replay-layer` (bản 19.12), hãy **giữ lại** phần gọi `/api/v1/live/sites` và vòng vẽ lớp `Live (phát lại)` trong `overview.js`, đồng thời giữ nguyên lớp nền bản đồ **Esri World Topo Map** + nhãn **Quần đảo Hoàng Sa / Trường Sa (Việt Nam)** (đã thay thế OpenStreetMap cũ vì OSM hiện chữ tiếng Trung ở Biển Đông).

---

## 2. Biến môi trường mới cho ECS Task (`api` và `refresh`)

Thêm các biến sau vào `ContainerDefinitions` của task `waterdash-dev-api` và `waterdash-dev-refresh` (nên lấy `WATERDASH_DATABASE_URL` và `WATERDASH_ADMIN_TOKEN` qua `Secrets` từ **AWS Secrets Manager**):

| Biến môi trường | Bắt buộc trên AWS | Giá trị mẫu | Ghi chú |
|---|---|---|---|
| `WATERDASH_DATABASE_URL` | **Có** | `postgresql+psycopg://waterdash:<pass>@<rds-endpoint>:5432/waterdash?sslmode=require` | Thay thế hoàn toàn container `fetch-db` kéo SQLite |
| `WATERDASH_ADMIN_TOKEN` | **Có** | *(chuỗi bí mật dài ≥ 24 ký tự)* | Nếu bỏ trống, toàn bộ `/api/v1/admin/*` tự khóa (trả `503`) |
| `WATERDASH_PARQUET_DIR` | Có | `/tmp/parquet` | Thư mục đệm cục bộ trong container trước khi đẩy lên S3 |
| `WATERDASH_PARQUET_S3_BUCKET` | **Rất nên có** | `!Ref DataBucket` (`waterdash-dev-databucket-...`) | Tự động đẩy file Parquet chuẩn Hive lên S3 mỗi khi ETL hoặc Admin ingest |
| `WATERDASH_PARQUET_S3_PREFIX` | Tùy chọn | `parquet` | Đường dẫn gốc trên S3: `s3://<bucket>/parquet/dataset_id=.../year=.../measurements.parquet` |
| `WATERDASH_DEFAULT_STANDARD` | Có | `vn_wqi` | Tiêu chuẩn mặc định (`vn_wqi` \| `awqi` \| `gb3838`) |
| `WATERDASH_MAX_UPLOAD_MB` | Tùy chọn | `25` | Giới hạn dung lượng file CSV upload trên trang Admin |

**Quyền IAM cho TaskRole của `api` và `refresh`:**
Đảm bảo `TaskRole` đã có quyền trên `DataBucket` cho prefix `parquet/*`:
- `s3:ListBucket` trên `arn:aws:s3:::<DataBucket>` (với prefix `parquet/*`)
- `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject` trên `arn:aws:s3:::<DataBucket>/parquet/*`

---

## 3. Thêm Add-on RDS PostgreSQL 16 + Glue/Athena Parquet (`aws-sam`)

Tạo file add-on mới (ví dụ `addons/06-rds-postgres-parquet.yaml`) theo đúng cơ chế `merge_addons.py` của stack `waterdash-dev`:

```yaml
Resources:
  PostgresSecret:
    Type: AWS::SecretsManager::Secret
    Properties:
      Name: !Sub "${AWS::StackName}/rds-postgres"
      GenerateSecretString:
        SecretStringTemplate: '{"username":"waterdash"}'
        GenerateStringKey: password
        ExcludeCharacters: '"@/\\:?#[]=&%+'
        PasswordLength: 24

  AdminTokenSecret:
    Type: AWS::SecretsManager::Secret
    Properties:
      Name: !Sub "${AWS::StackName}/admin-token"
      GenerateSecretString:
        ExcludePunctuation: true
        PasswordLength: 32

  DbSubnetGroup:
    Type: AWS::RDS::DBSubnetGroup
    Properties:
      DBSubnetGroupDescription: Subnets for Waterdash PostgreSQL 16
      SubnetIds:
        - !Ref PublicSubnetA   # đổi tên Ref theo subnet trong template.yaml của nhóm
        - !Ref PublicSubnetB

  PostgresSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: Allow PostgreSQL 5432 only from Waterdash ECS tasks
      VpcId: !Ref Vpc
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: 5432
          ToPort: 5432
          SourceSecurityGroupId: !Ref TaskSecurityGroup  # đổi Ref theo SG của ECS task

  WaterdashPostgres:
    Type: AWS::RDS::DBInstance
    Properties:
      DBInstanceIdentifier: !Sub "${AWS::StackName}-pg16"
      Engine: postgres
      EngineVersion: "16.4"
      DBInstanceClass: db.t4g.micro
      AllocatedStorage: 20
      StorageType: gp3
      StorageEncrypted: true
      DBName: waterdash
      MasterUsername: waterdash
      MasterUserPassword: !Sub "{{resolve:secretsmanager:${PostgresSecret}:SecretString:password}}"
      VPCSecurityGroups:
        - !Ref PostgresSecurityGroup
      DBSubnetGroupName: !Ref DbSubnetGroup
      PubliclyAccessible: false
      BackupRetentionPeriod: 7
      DeletionProtection: false

  # AWS Glue Database & External Table trỏ thẳng vào Parquet trên S3 DataBucket cho Athena
  WaterdashParquetDatabase:
    Type: AWS::Glue::Database
    Properties:
      CatalogId: !Ref AWS::AccountId
      DatabaseInput:
        Name: waterdash_lake

  WaterdashParquetTable:
    Type: AWS::Glue::Table
    Properties:
      CatalogId: !Ref AWS::AccountId
      DatabaseName: !Ref WaterdashParquetDatabase
      TableInput:
        Name: measurements_parquet
        TableType: EXTERNAL_TABLE
        Parameters:
          classification: parquet
          parquet.compression: SNAPPY
        PartitionKeys:
          - Name: dataset_id
            Type: string
          - Name: year
            Type: string
        StorageDescriptor:
          Location: !Sub "s3://${DataBucket}/parquet/"
          InputFormat: org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat
          OutputFormat: org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat
          SerdeInfo:
            SerializationLibrary: org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe
          Columns:
            - Name: site_id
              Type: string
            - Name: date
              Type: string
            - Name: indicator
              Type: string
            - Name: value
              Type: double
            - Name: raw_value
              Type: double
            - Name: quality_flag
              Type: string

Outputs:
  PostgresEndpoint:
    Value: !GetAtt WaterdashPostgres.Endpoint.Address
```

> [!NOTE]
> `backend/app/db.py` tự chạy `CREATE TABLE IF NOT EXISTS measurements (...) PARTITION BY RANGE (date)` cùng các partition `measurements_y2007`..`measurements_y2027` + `measurements_default` ngay khi chạy ETL hoặc Admin write lần đầu — **không cần chạy migration SQL thủ công**.

---

## 4. Cập nhật CloudFront Distribution (BẮT BUỘC cho trang Admin!)

> [!IMPORTANT]
> Nếu không cập nhật CloudFront, trang Admin (`POST`/`PUT`/`DELETE` kèm header `X-Admin-Token`) sẽ bị CloudFront chặn **403/405** hoặc mất header xác thực (**401**), và dashboard sẽ bị cache **60 giây** khi vừa đổi tiêu chuẩn `VN_WQI`/`AWQI` hoặc vừa nạp dataset mới.

Trong `DistributionConfig.CacheBehaviors` của `template.yaml`, đảm bảo thứ tự ưu tiên **từ cụ thể đến tổng quát**:

1. **`/api/v1/live/*`** *(giữ nguyên behavior Luồng 3 của bạn)*
2. **`/api/v1/admin/*`** *(THÊM MỚI — đặt **trước** `/api/*`)*:
   ```yaml
   - PathPattern: /api/v1/admin/*
     TargetOriginId: AlbOrigin
     ViewerProtocolPolicy: redirect-to-https
     AllowedMethods: [GET, HEAD, OPTIONS, PUT, POST, PATCH, DELETE]
     CachedMethods: [GET, HEAD]
     # Managed-CachingDisabled
     CachePolicyId: 4135ea2d-6df8-44a3-9df3-4b5a84be39ad
     # Managed-AllViewerExceptHostHeader (giữ nguyên X-Admin-Token, Content-Type multipart, query)
     OriginRequestPolicyId: b689b0a8-53d0-40ab-baf2-68738e2966ac
   ```
3. **`/api/*`**:
   - Đảm bảo `CachePolicy` **forward tất cả query strings** (`dataset_id`, `standard`, `default_temp_c`, `allow_partial`, `indicator`, `start`, `end`, `include_imputed`, `min_lon`, ...).
   - Khuyến nghị đổi `/api/*` sang `CachingDisabled` (hoặc TTL ≤ 5 giây) để khi Admin nạp dataset mới / đổi mặc định trong `PUT /api/v1/admin/config`, người dùng F5 thấy kết quả mới **ngay lập tức**.

---

## 5. Cập nhật Luồng 2 (`waterdash-dev-refresh`) & Bỏ container `fetch-db`

- **Container `api`:** Không còn cần init-container `fetch-db` tải `waterdash.sqlite3` từ S3 (và container `api` cũng đã cài sẵn `psycopg[binary]`, `pyarrow`, `boto3` qua `backend/requirements.txt`).
- **Job `refresh`:** Thay bước chạy `load_weekly` + `PRAGMA integrity_check` + copy `sqlite/staging → current` thành:
  ```bash
  # Nạp bộ dữ liệu chính thức TP.HCM 2013–2024 (tự tải từ Zenodo nếu chưa có, md5 checked)
  python -m backend.scripts.load_vn_hcmc --download
  ```
  *(Nếu muốn nạp thêm bộ `cnemc-weekly` làm dataset phụ thứ 2 để giữ phần dự báo ML `CODMn`, chạy thêm `python -m backend.scripts.load_weekly` — lưu ý `load_weekly` không ghi đè `active_dataset_id` của `vn-hcmc-2013-2024`.)*

---

## 6. Trình tự Deploy từng bước

1. **Pull code mới & merge sạch với `feat/live-replay-layer`** (giữ lớp Live + giữ bản đồ Esri World Topo + Hoàng Sa/Trường Sa).
2. **Build & push Docker image mới lên ECR** (lưu ý `requirements.txt` có thêm `sqlalchemy`, `psycopg[binary]`, `pyarrow`, `python-multipart`, `boto3`):
   ```powershell
   .\scripts\push-image.ps1 -Tag v4
   ```
3. **Merge add-on RDS + cập nhật CloudFront trong `template.yaml` rồi deploy SAM:**
   ```powershell
   sam validate --lint
   sam build -t template.full.yaml
   sam deploy --no-execute-changeset   # kiểm tra change set trước
   sam deploy
   ```
4. **Chạy ETL lần đầu nạp dữ liệu TP.HCM 2013–2024 vào RDS PostgreSQL 16 + S3 Parquet** (từ CloudShell hoặc chạy 1 lần ECS RunTask `waterdash-dev-refresh` với lệnh `python -m backend.scripts.load_vn_hcmc --download`).
5. **Upload giao diện `web/` mới lên S3 và invalidate CloudFront:**
   ```powershell
   .\scripts\upload-web.ps1
   ```
6. **Cập nhật partition cho Amazon Athena** (chạy 1 lần trong Athena Console sau khi ETL xong):
   ```sql
   MSCK REPAIR TABLE waterdash_lake.measurements_parquet;

   SELECT dataset_id, year, COUNT(*) AS rows
   FROM waterdash_lake.measurements_parquet
   GROUP BY dataset_id, year
   ORDER BY dataset_id, year;
   ```

---

## 7. Checklist kiểm tra (Smoke Test) sau khi deploy

Thay `https://<cloudfront-domain>` và `<ADMIN_TOKEN>` bằng giá trị thật của stack:

```bash
# 1. Health + kiểm tra đã nối PostgreSQL thật & mặc định VN_WQI
curl -s https://<cloudfront-domain>/api/v1/health
# Kỳ vọng: {"status":"ok","database":"ok"}

curl -s https://<cloudfront-domain>/api/v1/config
# Kỳ vọng: "active_dataset_id":"vn-hcmc-2013-2024", "active_standard":"vn_wqi", "database_backend":"postgresql"

# 2. Kiểm tra dữ liệu 47 trạm TP.HCM + Parquet S3 sẵn sàng
curl -s https://<cloudfront-domain>/api/v1/overview
# Kỳ vọng: "total_sites":47, "as_of":"2024-12-01", "pct_acceptable":80.9

curl -s https://<cloudfront-domain>/api/v1/dataset
# Kỳ vọng: "doi":"10.5281/zenodo.23800911", "parquet_available":true

# 3. Kiểm tra bảo mật Admin qua CloudFront (401 khi thiếu token, 200 khi đúng token)
curl -i https://<cloudfront-domain>/api/v1/admin/ping
curl -i -H "X-Admin-Token: <ADMIN_TOKEN>" https://<cloudfront-domain>/api/v1/admin/ping
```

Mở trình duyệt tại `https://<cloudfront-domain>`:
- Trang Tổng quan tự zoom vào **47 trạm sông Sài Gòn – Đồng Nai (Bắc TP.HCM)** với thang màu **VN_WQI**, bản đồ nền **Esri World Topo** (thu nhỏ ra Biển Đông thấy rõ **Quần đảo Hoàng Sa / Trường Sa (Việt Nam)**).
- Vào **Settings** đổi sang **AWQI (QCVN 08:2023)** → điểm và màu trạm cập nhật ngay.
- Vào **Chi tiết trạm** bấm tải cả **CSV** và **Parquet**.
- Vào **Admin** (`#/admin`) nhập token → thử tải lên `data/samples/vn_rivers_sample.csv` → chạy **Inspect → Preview → Export Parquet → Ingest**.

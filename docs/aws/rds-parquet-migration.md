# Di chuyển lưu trữ từ SQLite sang Amazon RDS PostgreSQL 16 + S3 Apache Parquet

Tài liệu này mô tả kiến trúc nâng cấp **Phương án A (Cloud-Native Hybrid)** cho `waterdash` nhằm giải quyết hạn chế của SQLite trong bối cảnh Cloud Computing & Big Data:

1. **Serving / OLTP (Dashboard + Admin CRUD):** **Amazon RDS for PostgreSQL 16** (hoặc `postgres:16-alpine` khi chạy Docker Compose) với bảng `measurements` phân vùng native theo năm (`PARTITION BY RANGE (date)` từ `2007` đến `2027` + `DEFAULT`) và đa tập dữ liệu (`dataset_id`).
2. **Analytics / Data Lake:** **Apache Parquet** nén **Snappy** phân vùng theo chuẩn Hive (`dataset_id=<id>/year=<YYYY>/measurements.parquet`), đồng bộ lên **Amazon S3** để truy vấn trực tiếp bằng **AWS Glue Data Catalog** và **Amazon Athena** hoặc nạp vào **SageMaker** / **Spark**.

---

## 1. Luồng dữ liệu

```mermaid
flowchart LR
    Admin[Admin Web UI\nCSV Upload + Rules] -->|POST /api/v1/admin/datasets/ingest\nX-Admin-Token| API[FastAPI Backend\nSQLAlchemy 2.0 Core]
    ETL[Batch ETL\nbackend.scripts.load_weekly] --> API_DB[(Amazon RDS\nPostgreSQL 16\nRANGE Partitioned)]
    API --> API_DB
    API --> PQ[(S3 / Volume\nHive-Partitioned Parquet\nSnappy)]
    ETL --> PQ
    PQ --> Glue[AWS Glue Crawler\n& Data Catalog]
    Glue --> Athena[Amazon Athena\nServerless SQL Analytics]
    PQ --> SM[Amazon SageMaker\nML Training / Batch Forecast]
```

---

## 2. Cấu hình môi trường (`WATERDASH_*`)

| Biến môi trường | Ý nghĩa | Giá trị mẫu trên AWS |
|---|---|---|
| `WATERDASH_DATABASE_URL` | Chuỗi kết nối SQLAlchemy 2.0 (`psycopg` v3) | `postgresql+psycopg://waterdash:<secret>@<rds-endpoint>:5432/waterdash?sslmode=require` |
| `WATERDASH_PARQUET_DIR` | Thư mục cục bộ / EFS xuất Parquet (sau đó sync lên S3) | `/data/parquet` |
| `WATERDASH_ADMIN_TOKEN` | Token bảo vệ nhóm API `/api/v1/admin/*` (lấy từ Secrets Manager) | *(lưu trong AWS Secrets Manager)* |
| `WATERDASH_MAX_UPLOAD_MB` | Giới hạn dung lượng file CSV upload (MB) | `25` |
| `WATERDASH_DEFAULT_STANDARD` | Tiêu chuẩn đánh giá mặc định (`vn_wqi`, `awqi`, `gb3838`) | `vn_wqi` |

---

## 3. AWS SAM / CloudFormation Snippet (Amazon RDS PostgreSQL 16)

Khi triển khai bằng AWS SAM (`aws-sam/template.yaml`), thêm resource RDS PostgreSQL (Free Tier `db.t4g.micro` hoặc Multi-AZ `db.t4g.small` cho production) và truyền `WATERDASH_DATABASE_URL` vào Lambda / ECS Task thông qua Secrets Manager:

```yaml
Resources:
  WaterdashDBSecret:
    Type: AWS::SecretsManager::Secret
    Properties:
      Name: waterdash/rds-postgres
      GenerateSecretString:
        SecretStringTemplate: '{"username":"waterdash"}'
        GenerateStringKey: password
        ExcludePunctuation: true
        PasswordLength: 24

  WaterdashPostgresDB:
    Type: AWS::RDS::DBInstance
    Properties:
      DBInstanceIdentifier: waterdash-pg16
      Engine: postgres
      EngineVersion: "16.4"
      DBInstanceClass: db.t4g.micro
      AllocatedStorage: 20
      StorageType: gp3
      StorageEncrypted: true
      DBName: waterdash
      MasterUsername: waterdash
      MasterUserPassword: "{{resolve:secretsmanager:waterdash/rds-postgres:SecretString:password}}"
      PubliclyAccessible: false
      BackupRetentionPeriod: 7
      DeletionProtection: false
```

> [!IMPORTANT]
> Khi chạy Lambda kết nối RDS PostgreSQL với concurrency cao, đặt thêm **Amazon RDS Proxy** phía trước RDS để quản lý connection pool ổn định.

---

## 4. Amazon Athena / AWS Glue DDL cho lớp Apache Parquet

Mọi dataset nạp qua ETL (`load_weekly.py`) hoặc trang **Admin** đều được xuất thành cấu trúc Hive partition:

```text
s3://<waterdash-data-bucket>/parquet/
├── dataset_id=cnemc-weekly/
│   ├── year=2007/measurements.parquet
│   ├── ...
│   ├── year=2018/measurements.parquet
│   └── imputed.parquet
└── dataset_id=vn-rivers-demo/
    └── year=2025/measurements.parquet
```

Đồng bộ từ Docker volume / EC2 lên S3:

```bash
aws s3 sync data/parquet/ s3://<waterdash-data-bucket>/parquet/ --delete
```

Tạo bảng ngoài trên **Amazon Athena**:

```sql
CREATE EXTERNAL TABLE IF NOT EXISTS waterdash.measurements_parquet (
    site_id       STRING,
    date          STRING,
    indicator     STRING,
    value         DOUBLE,
    raw_value     DOUBLE,
    quality_flag  STRING
)
PARTITIONED BY (
    dataset_id    STRING,
    year          STRING
)
STORED AS PARQUET
LOCATION 's3://<waterdash-data-bucket>/parquet/'
TBLPROPERTIES ('parquet.compression'='SNAPPY');

-- Tự động nhận diện toàn bộ phân vùng dataset_id=.../year=...
MSCK REPAIR TABLE waterdash.measurements_parquet;
```

Ví dụ truy vấn phân tích Big Data trên Athena (chỉ quét đúng phân vùng năm và cột cần thiết):

```sql
SELECT dataset_id, indicator, quality_flag, COUNT(*) AS n_rows, ROUND(AVG(value), 3) AS avg_val
FROM waterdash.measurements_parquet
WHERE dataset_id = 'vn-rivers-demo' AND year = '2025'
GROUP BY dataset_id, indicator, quality_flag
ORDER BY indicator, quality_flag;
```

---

## 5. So sánh nhanh: SQLite (trước) vs PostgreSQL + Parquet (sau)

| Tiêu chí | SQLite (trước) | PostgreSQL 16 + Apache Parquet (hiện tại) |
|---|---|---|
| Ghi đồng thời (Admin upload + User xem) | File lock toàn DB | MVCC row-level locking + Connection Pool |
| Mở rộng theo thời gian (Big Data) | 1 file đơn | Native `PARTITION BY RANGE (date)` theo năm + Hive-partitioned Parquet |
| Lưu trữ đám mây & HA | Khó scale ngang | Amazon RDS Multi-AZ + S3 11 số 9 durability |
| Truy vấn phân tích / ML | Đọc toàn bảng row-store | Columnar Parquet (Snappy) đọc trực tiếp bởi Athena, Spark, SageMaker |
| Xuất dữ liệu cho nghiên cứu | Chỉ CSV | CSV + Snappy Apache Parquet (`/measurements.parquet` & `/admin/cleaning/export`) |

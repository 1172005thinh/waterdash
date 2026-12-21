# waterdash trên AWS — tổng quan

Thiết kế và kế hoạch triển khai waterdash lên AWS, song song với phương án self-host trên
`hungthinhcloud`. Hai phương án dùng chung image Docker.

| Tài liệu | Nội dung |
|---|---|
| [diagrams/](diagrams/) | Sơ đồ AWS bằng icon chính thức: `waterdash-aws.drawio` (nguồn, 4 trang: toàn cảnh + 3 trang chi tiết) và ảnh PNG xuất từ đó |
| [architecture.md](architecture.md) | Kiến trúc tổng thể (sơ đồ), luồng xử lý, mạng, bảo mật, scale, HA, giám sát, quyết định kiến trúc |
| [rds-parquet-migration.md](rds-parquet-migration.md) | Di chuyển DB sang Amazon RDS PostgreSQL 16 (RANGE partitioning) + S3 Apache Parquet + Glue/Athena DDL |
| [handoff-deploy-guide.md](handoff-deploy-guide.md) | **Hướng dẫn bàn giao deploy lên AWS (`waterdash-dev`)**: add-on RDS PG16, CloudFront `/api/v1/admin/*`, S3 Parquet sync, smoke test |
| [ml-sagemaker.md](ml-sagemaker.md) | Đưa phần ML (`ml/`) và imputation lên SageMaker: pipeline, registry, batch transform |
| [backup-dr.md](backup-dr.md) | Backup, khôi phục, DR liên region, RPO/RTO, diễn tập |
| [cost.md](cost.md) | Ước tính chi phí, cách giảm chi phí, checklist tắt tài nguyên |
| [deployment-plan.md](deployment-plan.md) | Kế hoạch thực hiện từng task (Phase 0–5), lệnh kiểm tra, commit |

## Lộ trình

| Phase | Nội dung | Service chính | Kết quả để demo |
|---|---|---|---|
| 0 | Tài liệu thiết kế (đã xong) | — | Sơ đồ, mô tả |
| 1 | Container hoá, chạy API và web | ECR, ECS Fargate, ALB, VPC, S3, KMS, CloudFront, API Gateway, Cognito, WAF, Terraform | Dashboard HTTPS có đăng nhập, 2 task trên 2 AZ |
| 2 | Pipeline dữ liệu + ML | SageMaker Pipelines/Training/Registry/Batch Transform, Step Functions, EventBridge Scheduler, Lambda, SNS, DynamoDB | Refresh hằng tuần tự động, dự báo CODMn, email cảnh báo |
| 3 | Vận hành, bảo mật, CI/CD | CloudWatch, X-Ray, CloudTrail, GuardDuty, Access Analyzer, Budgets, GitHub OIDC | Dashboard giám sát, alarm, deploy tự động |
| 4 | Backup & DR | AWS Backup (Vault Lock), S3 CRR, ECR replication, DynamoDB PITR | Biên bản diễn tập khôi phục, RTO đo được |
| 5 | Nâng cao | IoT Core, Kinesis, Firehose, Lambda, DynamoDB, Glue, Athena, Locust | Bảng tải ↔ latency ↔ số task ↔ chi phí. Scale Kinesis theo shard |

Thứ tự ưu tiên khi thời gian ít: **1 → 2 → 3 → 4 → 5**. Mỗi phase đứng riêng được và demo được.

## Phụ thuộc vào ROADMAP

- **B4** (bảng `forecasts`) và **B3** (alerts) cần có trước Phase 2.
- **B6** (Dockerfile) được Task 1 làm luôn.
- **B7** (CI) được Task 14 làm luôn.
- **F1**: API client phải gắn token Cognito khi chạy trên AWS.

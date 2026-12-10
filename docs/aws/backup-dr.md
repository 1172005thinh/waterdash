# Backup và Disaster Recovery

Thiết kế backup/DR cho waterdash trên AWS. Kiến trúc chung ở [`architecture.md`](architecture.md),
phần triển khai là Task 15 trong [`deployment-plan.md`](deployment-plan.md).

Ý chính: **không phải mọi thứ đều cần backup như nhau**. SQLite và dự báo là dữ liệu dẫn xuất, dựng lại được
từ dữ liệu nguồn. Dữ liệu nguồn, dữ liệu người dùng và cấu hình mới là thứ phải bảo vệ chặt.

## 1. Phân loại dữ liệu

| Tài sản | Lưu ở | Loại | Tái tạo được? | Cơ chế bảo vệ | RPO | RTO |
|---|---|---|---|---|---|---|
| `raw/weekly/weekly.csv` | S3 `data` | Nguồn (có bản gốc trên Figshare) | Có (tải lại, kiểm md5) | Versioning + CRR + AWS Backup daily | ~15 phút (CRR) | 15 phút |
| `raw/stream/` (replay) | S3 `data` | Nguồn của luồng streaming | Có (chạy replay lại) | Versioning + CRR | ~15 phút | 30 phút |
| `sqlite/current/waterdash.sqlite3` | S3 `data` | **Dẫn xuất** | Có (pipeline ~10–15 phút) | Versioning: rollback = copy version cũ | 1 tuần (bản publish trước) | **5 phút** |
| Model `model.tar.gz`, `metrics.json` | S3 `ml` | Dẫn xuất (seed 42, tái lập được) | Có (train lại) | Versioning + CRR + AWS Backup daily | 24 giờ | 15 phút |
| Model Registry (metadata) | SageMaker | Cấu hình | Có (đăng ký lại từ artifact S3) | Không có backup native. Đăng ký lại bằng script | — | 30 phút |
| DynamoDB `subscriptions` | DynamoDB | **Dữ liệu người dùng** | **Không** | PITR 35 ngày + AWS Backup daily, copy sang DR | ~5 phút (PITR) | 30 phút |
| DynamoDB `latest` | DynamoDB | Dẫn xuất từ stream | Có (replay) | PITR (rẻ, bật luôn) | ~5 phút | 30 phút |
| Người dùng Cognito | Cognito | Danh tính | Một phần | **AWS Backup không hỗ trợ Cognito.** Export danh sách user (không có mật khẩu) ra S3 hằng tuần. Khôi phục = tạo lại user + bắt đổi mật khẩu | 1 tuần | 1 giờ |
| Image `waterdash-api`, `waterdash-ml` | ECR | Build từ git | Có (CI build lại) | ECR replication sang region DR, tag immutable | 0 | 10 phút |
| Code, Terraform | GitHub | Nguồn | — | Git (GitHub + bản clone của mỗi thành viên) | 0 | — |
| Terraform state | S3 state bucket | Cấu hình | Khó (phải `import` lại) | Versioning + CRR | 0 | 15 phút |
| CloudTrail, access log | S3 `logs` | Audit | Không | Lifecycle → Glacier, bật log file validation | — | — |
| Cert thiết bị IoT | Ngoài repo | Bí mật | Có (cấp lại) | Không backup. Thu hồi và cấp lại | — | 10 phút |

## 2. Kịch bản sự cố và cách xử lý

| Kịch bản | Phát hiện | Xử lý | Mất dữ liệu |
|---|---|---|---|
| Publish DB lỗi, dashboard sai | `/health` = 503 ở task mới, rollout `FAILED` (circuit breaker *không* đủ vì cùng key S3) | Step Functions tự copy version trước của `sqlite/current/…`, rồi `update-service --force-new-deployment` (làm tay: Bài 1) | Không |
| Deploy image lỗi | Circuit breaker | Tự rollback về task definition trước | Không |
| Một task hoặc một AZ chết | ALB health check | ECS tự thay task; task ở AZ còn lại vẫn phục vụ | Không |
| Xoá nhầm object S3 | CloudTrail | Xoá "delete marker" hoặc copy version cũ | Không |
| Xoá nhầm bảng DynamoDB / ghi sai | — | PITR restore sang bảng mới, đổi tên trong cấu hình Lambda | ≤ 5 phút |
| Lộ credential, kẻ tấn công xoá dữ liệu | GuardDuty, CloudTrail | Recovery point trong vault có **Vault Lock** không xoá được trước hạn. Restore từ vault (cả bản copy ở DR) | ≤ 24 giờ |
| Mất cả region ap-southeast-1 | Health check Route 53 / thủ công | DR "backup & restore" sang ap-southeast-2 (mục 4) | ≤ 15 phút (S3), ≤ 24 giờ (backup) |

## 3. Cơ chế

### 3.1 S3

- **Versioning** bật cho `data`, `ml`, state bucket. Mỗi lần publish DB tạo một version mới, thành lịch sử rollback miễn phí.
- **Lifecycle:**
  - `data`, `ml`: noncurrent version chuyển Glacier Instant Retrieval sau 30 ngày, xoá sau 180 ngày;
  - `logs`: chuyển Glacier sau 30 ngày, xoá sau 365 ngày;
  - `sqlite/staging/`: xoá sau 14 ngày.
- **Cross-Region Replication (CRR)** sang `ap-southeast-2` (CRR chỉ sao chép object mới; object có trước khi
  bật rule cần **S3 Batch Replication** hoặc upload lại):
  - quy tắc cho `data` (prefix `raw/`, `sqlite/current/`), toàn bộ `ml`, và state bucket;
  - bucket đích dùng KMS key ở region DR;
  - (tuỳ chọn) Replication Time Control nếu cần SLA 15 phút, tốn thêm phí.
- **Block Public Access** + bucket policy bắt buộc TLS.

### 3.2 AWS Backup

- **Vault** `waterdash-dev-vault`, mã hoá bằng KMS.
- **Vault Lock chế độ *governance***: chặn xoá recovery point trước hạn với người dùng thường; người có quyền đặc biệt vẫn gỡ được.
  **Không dùng chế độ *compliance*** cho bài tập lớn: sau thời gian cooling-off thì *không ai* (kể cả root)
  xoá được recovery point trước hạn, nên tài khoản tiếp tục phát sinh phí sau khi môn học kết thúc.
- **Backup plan `daily`:**

  | Thuộc tính | Giá trị |
  |---|---|
  | Lịch | `cron(0 19 * * ? *)` UTC = 02:00 giờ Việt Nam |
  | Giữ | 35 ngày |
  | Copy | sang vault `waterdash-dr-vault` ở `ap-southeast-2`, giữ 35 ngày |
  | Resource | bucket `data`, `ml` (AWS Backup cho S3 yêu cầu versioning), bảng DynamoDB `subscriptions`, `latest` |

- **Backup audit (tuỳ chọn):** AWS Backup Audit Manager với framework kiểm tra "resource có được backup không"
  sẽ sinh báo cáo tuân thủ, dùng được làm bằng chứng trong báo cáo.

### 3.3 DynamoDB

- **PITR** bật cho cả hai bảng: khôi phục về bất kỳ giây nào trong 35 ngày.
- AWS Backup daily giữ bản dài hạn hơn và có bản copy liên region.

### 3.4 ECR, cấu hình, danh tính

- ECR replication rule sang `ap-southeast-2` cho cả 2 repository. Tag immutable để image không bị ghi đè.
- Terraform: toàn bộ hạ tầng là code. Env `dr` (cùng module, khác `region` và tên bucket) dựng lại được trong vài phút.
- Cognito: script (hoặc Lambda hằng tuần) chạy `aws cognito-idp list-users`, xuất `username, email, groups` ra
  `s3://<data>/backup/cognito/users-YYYY-MM-DD.json`. Không thể xuất mật khẩu; khi khôi phục, user đặt lại mật khẩu.

## 4. Chiến lược DR

![Backup và disaster recovery](diagrams/03-backup-dr.png)

Nguồn: trang 3-Backup-DR của [diagrams/waterdash-aws.drawio](diagrams/waterdash-aws.drawio).

| Chiến lược | RTO | RPO | Chi phí thường trực | Chọn? |
|---|---|---|---|---|
| **Backup & Restore** | giờ | phút – giờ | Gần như 0 (chỉ lưu trữ) | **Chọn** |
| Pilot Light | 10–30 phút | phút | Thấp (DB/replica luôn bật) | Có thể nâng cấp |
| Warm Standby | phút | giây – phút | Trung bình (một bản thu nhỏ luôn chạy) | Không |
| Multi-site active/active | gần 0 | gần 0 | Cao (gấp đôi) | Không |

**Lý do chọn Backup & Restore:** dịch vụ phục vụ học tập, dữ liệu lịch sử không đổi, không có ràng buộc SLA.
Thêm vào đó, nhờ CRR và ECR replication, dữ liệu và image **đã có sẵn ở region DR**. Vì vậy khôi phục chỉ còn là
`terraform apply` env `dr`. Cách này nằm giữa Backup & Restore và Pilot Light, với chi phí thường trực chỉ là lưu trữ.

**Mục tiêu:** RTO ≤ 1 giờ, RPO ≤ 15 phút cho dữ liệu nguồn (CRR), ≤ 24 giờ cho dữ liệu chỉ có trong AWS Backup.

## 5. Runbook diễn tập khôi phục

Ghi thời gian bắt đầu/kết thúc của từng bài; **RTO đo được** là bằng chứng cho báo cáo.
Các lệnh dưới đây là khung; thay `<...>` bằng output Terraform.

### Bài 1 — Rollback SQLite (mục tiêu ≤ 5 phút)

```powershell
aws s3api list-object-versions --bucket <data_bucket> --prefix sqlite/current/waterdash.sqlite3 --max-items 5
aws s3api copy-object --bucket <data_bucket> --key sqlite/current/waterdash.sqlite3 --copy-source "<data_bucket>/sqlite/current/waterdash.sqlite3?versionId=<version_cu>"
aws ecs update-service --cluster <ecs_cluster_name> --service <ecs_service_name> --force-new-deployment
```

Kết quả mong đợi: `GET /api/v1/dataset` trả `loaded_at` của bản cũ.

### Bài 2 — DynamoDB PITR (mục tiêu ≤ 30 phút)

```powershell
aws dynamodb restore-table-to-point-in-time --source-table-name waterdash-dev-subscriptions --target-table-name waterdash-dev-subscriptions-restored --use-latest-restorable-time
aws dynamodb wait table-exists --table-name waterdash-dev-subscriptions-restored
```

Kết quả mong đợi: số item bằng bảng gốc (`aws dynamodb scan --select COUNT`).

### Bài 3 — Khôi phục bucket từ AWS Backup (mục tiêu ≤ 1 giờ)

```powershell
aws backup list-recovery-points-by-backup-vault --backup-vault-name waterdash-dev-vault
aws backup get-recovery-point-restore-metadata --backup-vault-name waterdash-dev-vault --recovery-point-arn <arn>
aws backup start-restore-job --recovery-point-arn <arn> --iam-role-arn <backup_role_arn> --metadata file://restore-metadata.json
aws backup describe-restore-job --restore-job-id <id>
```

`restore-metadata.json` lấy từ lệnh `get-recovery-point-restore-metadata`, đổi bucket đích sang một bucket mới.

### Bài 4 — DR sang ap-southeast-2 (tuỳ chọn, mục tiêu ≤ 1 giờ)

1. `terraform -chdir=deploy/aws/terraform/envs/dr apply` (dùng image ECR đã replicate, bucket replica).
2. Kiểm tra `curl https://<cloudfront_dr>/api/v1/health` → `200`, `GET /api/v1/dataset` đúng `data_end` 2018-12-24.
3. (Nếu có Route 53) chuyển record sang CloudFront DR, đo thời gian.
4. `terraform destroy` env `dr` sau khi chụp bằng chứng.

### Bảng ghi kết quả (đưa vào báo cáo)

| Bài | Bắt đầu | Kết thúc | RTO đo được | Mất dữ liệu | Ghi chú |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |

## 6. Khi kết thúc môn học

1. Xoá recovery point (Vault Lock governance cho phép role quản trị xoá).
2. Xoá vault ở cả hai region.
3. `terraform destroy` env `dev` và `dr`.
4. Làm rỗng rồi xoá bucket, kể cả mọi version. **Đây là thao tác không thể hoàn tác**, làm sau khi đã lưu bằng chứng cần thiết.
5. Kiểm tra Cost Explorer vài ngày sau để chắc không còn chi phí.

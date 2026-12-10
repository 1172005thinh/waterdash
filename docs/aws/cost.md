# Chi phí và cách kiểm soát

Các số dưới đây là **ước tính** cho region `ap-southeast-1`, lập tháng 12/2026 từ bảng giá công khai.
Hãy kiểm tra lại bằng [AWS Pricing Calculator](https://calculator.aws/) trước khi triển khai.
Một tháng tính là 730 giờ.

## 1. Ước tính theo hạng mục

| Hạng mục | Cấu hình | Luôn bật (USD/tháng) | Ghi chú |
|---|---|---|---|
| ECS Fargate | 2 task × 0.25 vCPU / 0.5 GB | ~22 | Tăng tạm thời khi autoscale |
| Public IPv4 | 2 task (chế độ tiết kiệm) | ~7 | 0.005 USD/giờ mỗi IP |
| ALB | 1 ALB nội bộ | ~20 | Tính theo giờ + LCU |
| NAT Gateway | chỉ ở chế độ chuẩn | (~45) | Không dùng ở chế độ tiết kiệm |
| API Gateway HTTP API | < 1 triệu request | ~1 | |
| CloudFront | < 1 TB, < 10 triệu request | ~0 | Nằm trong free tier vĩnh viễn |
| WAF | 1 Web ACL + 3 rule | ~8 | Chỉ cần bật lúc demo/nộp bài |
| S3 (data, ml, web, logs) + CRR | vài GB | ~1 | |
| KMS | 2 CMK (chính + DR) | ~2 | |
| Cognito | < 10 000 MAU | ~0 | |
| SageMaker (pipeline hằng tuần) | Processing/Training Spot/Transform `ml.m5.large` | < 1 | Không dùng real-time endpoint |
| Step Functions, Lambda, EventBridge, SNS | vài nghìn lần/tháng | ~0 | Trong free tier |
| DynamoDB on-demand | vài nghìn item | ~0 | |
| CloudWatch | 1 dashboard, ~8 alarm, log 14 ngày | ~5 | |
| CloudTrail | 1 trail management events | ~0 | Chỉ tốn phí lưu S3 |
| GuardDuty | | 0 → ~2 | 30 ngày dùng thử miễn phí |
| AWS Backup + copy liên region | vài GB | ~1 | |
| ECR + replication | ~2 GB image | ~0.5 | |
| **Tổng Phase 1–4, chế độ tiết kiệm** | | **~65–70** | |
| Kinesis Data Streams (Phase 5) | 1 shard provisioned | +~13 | On-demand ~35/tháng. **Chỉ bật khi demo** |
| IoT Core, Firehose, Athena (Phase 5) | lưu lượng demo | +~1 | |

Phần lớn chi phí là **tài nguyên tính theo giờ**: Fargate, ALB, public IP, WAF, Kinesis, NAT. Phần còn lại
gần như bằng 0 với lưu lượng của bài tập lớn.

## 2. Chiến lược "chỉ bật khi cần"

| Chế độ | Khi nào | Chi phí ước tính |
|---|---|---|
| **Luôn bật** | Giai đoạn demo cho giảng viên truy cập tự do | ~65–70 USD/tháng |
| **Bật khi làm việc** | Phát triển, mỗi tuần vài buổi (~40 giờ/tháng) | ~15–20 USD/tháng (phí cố định WAF, KMS, dashboard + ~0.07 USD/giờ compute) |
| **Tắt hẳn** | Giữa các đợt | ~1–3 USD/tháng (S3, KMS, backup) |

Gợi ý:

- Giữ lại các tài nguyên rẻ và tạo lâu: state bucket, S3 data/ml, ECR, Cognito, KMS.
- Tắt các tài nguyên tính theo giờ bằng `terraform apply -var enable_compute=false` (biến định nghĩa ở Task 2).
  Không `terraform destroy` toàn bộ env giữa các buổi: lệnh này sẽ xoá luôn S3/ECR/Cognito, hoặc fail vì bucket,
  ECR, vault backup còn dữ liệu.
- Training dùng **Spot** (`use_spot_instances=True`). Có thể chạy một task Fargate trên **Fargate Spot**.
- Tài khoản mới có credit Free Tier; tài khoản AWS Academy có credit riêng và giới hạn service. Kiểm tra số dư trước mỗi phase.

## 3. Cảnh báo chi phí (bắt buộc làm trước Phase 1)

1. **AWS Budgets:** ngân sách 20 USD/tháng, báo email khi chi phí thực tế vượt 80%/100% và khi dự báo vượt 40 USD.
2. **Cost allocation tag** `Project=waterdash` để lọc trong Cost Explorer.
3. Kiểm tra Cost Explorer sau mỗi buổi làm việc.

## 4. Checklist tắt tài nguyên sau mỗi buổi làm việc / demo

```powershell
terraform -chdir=deploy/aws/terraform/envs/dev apply -var enable_compute=false
aws sagemaker list-endpoints --region ap-southeast-1
aws wafv2 list-web-acls --scope CLOUDFRONT --region us-east-1
```

- Lệnh 1 xoá ALB, ECS service, public IP, VPC Link/HTTP API, NAT (nếu có), Kinesis và WAF Web ACL. S3, ECR, Cognito, KMS, DynamoDB giữ nguyên.
- Nếu đã dựng env `dr`, chạy lệnh 1 cho `envs/dr` nữa.
- Lệnh 2 phải trả về danh sách rỗng. Nếu có endpoint, xoá bằng `aws sagemaker delete-endpoint`.
- Lệnh 3 không còn Web ACL của waterdash. WAF cho CloudFront nằm ở `us-east-1`, nên dễ bị sót khi xem console ở Singapore.
- Kiểm tra trong console không còn: NAT Gateway, Elastic IP chưa gắn, Kinesis stream, SageMaker endpoint, ALB.
- Xoá hẳn mọi thứ khi kết thúc môn: theo [`backup-dr.md`](backup-dr.md) mục 6.

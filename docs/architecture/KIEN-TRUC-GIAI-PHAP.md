# Kiến trúc giải pháp

Các quyết định dưới đây đã được chấp nhận. Chi tiết lý do gốc nằm ở [ADR 0001](../adr/0001-control-plane.md) và [ADR 0002](../adr/0002-two-databases.md).

## Bài toán

Nhiều tổ chức dùng chung một nền video, nhưng dữ liệu camera, ghi hình và hóa đơn của tổ chức này không được đọc bởi tổ chức khác. Đội vận hành nền tảng cần tạo tenant và gán người quản trị mà không nhận quyền xem video.

## Lựa chọn

| Quyết định | Cách làm | Hệ quả |
| --- | --- | --- |
| Tách quyền nền tảng và quyền tenant | Hai console, hai API, hai audience OIDC (`platform-api`, `tenant-api`) | Token của console này bị API kia từ chối. |
| Hai database | CommonDB giữ danh tính nền tảng, tenant, site, gói cước và outbox. TenantDB giữ membership, camera, media, policy, usage, hóa đơn. | Không join xuyên database. Đồng bộ bằng sự kiện có id, gửi lại được. |
| Video không đi qua API Python | MediaMTX và FFmpeg chuyển luồng. API chỉ cấp quyền và metadata. | API không giải mã toàn bộ kênh. |
| Mật khẩu ở Keycloak | Database lưu subject, username, email, trạng thái. | Mất database không lộ mật khẩu. Đăng nhập vẫn kiểm tra trạng thái trước khi trả token cho trình duyệt. |
| Trạng thái tenant manager sang TenantDB bằng outbox | Loại sự kiện `account.status` | Provisioner là tiến trình duy nhất ghi membership manager từ phía nền tảng. |
| Địa chỉ console là cấu hình | Chuỗi `tenant_console_base`, có hoặc không có `{slug}` | Đổi domain không cần sửa code. DNS và TLS do người vận hành trỏ. |

## Luồng tạo tenant

1. Platform API ghi tenant, site và một hàng outbox `site.provision` trong một transaction CommonDB.
2. Dispatcher đọc CommonDB và POST sang provisioner riêng, kèm secret.
3. Provisioner ghi inbox TenantDB. Trùng event id thì bỏ qua.
4. Site và tenant chỉ thành `active` sau sự kiện kích hoạt. Trước đó Tenant Console không mở tenant đó.

Đổi gói cước dùng cùng đường với loại `subscription.change`.

## Những gì cố ý không làm

Không có giao dịch phân tán giữa hai Postgres. Mất acknowledgement sau khi TenantDB đã ghi thì gửi lại cùng event id. Không shard database theo tenant trong bản này. Redis chỉ giới hạn phát hành route ngắn hạn, không phải nguồn sự thật.

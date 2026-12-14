# Yêu cầu — nền tảng video đa tenant

Tài liệu này mô tả yêu cầu của bản đang chạy (v0.4 và phần quản lý tài khoản đã gắn vào console). Mục tiêu vận hành chi tiết nằm ở [SLO](../SLO.md). Sơ đồ dữ liệu nằm ở [thiết kế database](../database/DATABASE_DESIGN.md).

## Tác nhân

| Tác nhân | Console | Việc được làm |
| --- | --- | --- |
| Platform manager | Platform, cổng 5174 | Tạo và đổi trạng thái platform manager, platform operator, tenant manager. Gán tenant cho operator. Sửa địa chỉ Tenant Console và danh sách mạng được phép tạo platform manager. Provision tenant mới. |
| Platform operator | Platform, cổng 5174 | Chỉ thấy tenant manager của tenant được gán. Bật, tắt hoặc khóa họ. Không tạo, không xóa. |
| Tenant manager | Tenant, cổng 5173 | Tạo operator, viewer, billing cho các site mình đang giữ. Đổi trạng thái những người đó. Không tạo tenant manager khác và không đổi trạng thái của chính mình. |
| Tenant operator | Tenant | Xem và điều khiển camera, live, playback, cảnh báo trong site được cấp. |
| Tenant viewer | Tenant | Xem video và tình trạng camera trong site được cấp. |
| Tenant billing | Tenant | Xem usage và hóa đơn của các site được cấp. Không xem video. |

Một người chỉ thuộc một console. Platform manager không đăng nhập Tenant Console. Tenant user không đăng nhập Platform Console.

## Yêu cầu chức năng

1. Đăng nhập bằng username hoặc email kèm mật khẩu. Mật khẩu chỉ nằm ở Keycloak. CommonDB và TenantDB lưu username, email, trạng thái và subject.
2. Trạng thái tài khoản: 1 Active, 2 Inactive, 3 Blocked, −1 Deleted. Giao diện hiện chữ, không hiện số. Chỉ trạng thái Active đăng nhập được. Username đã xóa vẫn được giữ chỗ.
3. Không ai đổi trạng thái của chính mình.
4. Tạo tài khoản thì hệ thống sinh mật khẩu một lần. Nếu có `SMTP_HOST` thì gửi email. Nếu không, hiện mật khẩu một lần trên màn hình và không ghi log.
5. Email là bắt buộc khi tạo tài khoản, vì hồ sơ Keycloak yêu cầu email, tên và họ.
6. Platform manager chỉ tạo hoặc sửa platform manager, và chỉ sửa danh sách mạng, khi địa chỉ gọi API nằm trong `platform_ip_allowlist`. Danh sách trống thì không tạo được platform manager. Mạng local và dải private được nạp sẵn cho máy dev.
7. Địa chỉ Tenant Console là một chuỗi cấu hình. Có `{slug}` thì thay đúng chỗ đó. Không có thì gắn `/t/{slug}`. Mặc định `http://127.0.0.1:5173`.
8. Tenant Console đọc `/t/{slug}` và chọn đúng tenant đang Active của người đăng nhập.
9. Khi tạo member, tenant manager chọn site bằng ô tick. Member chỉ mở được các site đó.
10. Tạo tenant vẫn đi qua outbox CommonDB rồi provisioner ghi TenantDB. Tenant chỉ dùng được sau khi kích hoạt.

## Yêu cầu phi chức năng

Các con số dưới đây là mục tiêu thiết kế trong [SLO](../SLO.md), chưa phải kết quả đo trên production.

| Tín hiệu | Mục tiêu ban đầu |
| --- | --- |
| API điều khiển | 99,9% theo tháng |
| Khung hình đầu tiên phát được | p95 dưới 3 giây trên mạng và trình duyệt được hỗ trợ |
| Đo usage | p99 trễ đối soát dưới 15 phút |
| Video ghi | 99,999% segment đã xác nhận còn truy cập được |

Bản Compose một máy là môi trường tích hợp, không phải bằng chứng cho 100 tenant hay hàng trăm nghìn camera. Xem [dung lượng](../CAPACITY_AND_PRICING.md).

## Ngoài phạm vi hiện tại

Thanh toán thật, chia database theo từng tenant, DNS và chứng chỉ cho domain riêng, cùng Alertmanager, chưa nằm trong sản phẩm. Domain mới chỉ là chuỗi địa chỉ do operator trỏ về Tenant Console.

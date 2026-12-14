# Phân tích nghiệp vụ

Đối chiếu với [yêu cầu](../requirements/YEU-CAU.md). Quy tắc dữ liệu đầy đủ nằm ở [thiết kế database](../database/DATABASE_DESIGN.md).

## Ca sử dụng chính

### Đăng nhập

1. Người dùng mở đúng console và gửi username hoặc email cùng mật khẩu.
2. API của console đó tìm tài khoản trong database của chính nó, và chỉ nhận một dòng khớp.
3. Trạng thái phải là Active. API gọi Keycloak để kiểm tra mật khẩu, rồi kiểm tra subject trên token trùng subject đã lưu.
4. Trình duyệt giữ access token và refresh token. Access token sống 3600 giây trên realm local. Refresh diễn ra khoảng 60 giây trước khi hết hạn.

Kết quả khi thất bại:

| Tình huống | Console | Thông báo |
| --- | --- | --- |
| Không có tài khoản bên này | Platform | No platform account uses that username or email. Tenant users sign in on the Tenant Console. |
| Không có tài khoản bên này | Tenant | No tenant account uses that username or email. Platform users sign in on the Platform Console. |
| Có tài khoản nhưng không Active | Cả hai | This account is inactive, blocked, or deleted, so it cannot sign in. |
| Sai mật khẩu | Cả hai | That password does not match this username. |
| Keycloak không trả lời được | Cả hai | Sign-in is unavailable. Try again in a moment. |

Username `viewer` là tài khoản tenant. Đăng nhập username đó ở Platform Console ra thông báo “không có tài khoản platform”, dù mật khẩu trong file realm là đúng.

### Tạo và đổi trạng thái

Platform manager tạo platform manager hoặc operator trong CommonDB, đồng thời tạo user Keycloak với thuộc tính `console=platform`. Tạo hoặc sửa platform manager, và mọi thay đổi danh sách mạng, còn bị chặn theo IP. Các thao tác operator và tenant manager không bị chặn IP.

Tạo tenant manager ghi `tenant_manager_profiles` rồi đẩy sự kiện outbox `account.status`. Provisioner ghi membership vai trò manager trên TenantDB. Đổi trạng thái sau đó cũng đi theo sự kiện này, vì không tiến trình nào mở cả hai database.

Tenant manager tạo operator, viewer hoặc billing trực tiếp trên TenantDB, rồi cấp site đã tick. Xóa là `status = -1`, không xóa hàng. User Keycloak bị tắt khi trạng thái khác Active. Nếu tắt Keycloak thất bại, database vẫn là chỗ chặn đăng nhập.

### Địa chỉ tenant

`console_url(base, slug)` trong `backend/platform/api/v1/accounts.py`:

- `https://{slug}.example.com` với slug `demo-a` thành `https://demo-a.example.com`.
- `http://127.0.0.1:5173` thành `http://127.0.0.1:5173/t/demo-a`.

Tenant Console, khi đã đăng nhập, thay địa chỉ trình duyệt bằng `/t/{slug}` của tenant đang chọn.

### Site trên form member

Ô “Sites this person can open” là danh sách site mà tenant manager đang giữ. Mỗi ô tick là một site member mới được xem camera. “Demo site”, “File publisher fixtures” và “Restricted demo site” là tên site mẫu của tenant `demo-a`, không phải một màn hình riêng. Site restricted dùng để chứng minh từ chối trong cùng tenant.

## Quy tắc phân tích đã chốt

- Mật khẩu không bao giờ ghi vào Postgres.
- Username toàn cục là duy nhất trên Keycloak. Mẫu `^[a-z][a-z0-9._-]{1,62}$`. Slug tenant `^[a-z0-9][a-z0-9-]{2,62}$`.
- Xóa mềm giữ username. Không tạo lại đúng username đó khi bản ghi chưa ở trạng thái xóa.
- Thông báo trên giao diện tách màu: lỗi đỏ, cảnh báo vàng, thành công xanh, thông tin xanh dương. Mã request nằm ở dòng phụ, không nằm trong câu chính.

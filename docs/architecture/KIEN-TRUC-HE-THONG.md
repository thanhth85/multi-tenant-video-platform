# Kiến trúc hệ thống

Bản đồ triển khai local. Biến môi trường và Compose nằm ở [môi trường và Docker](../deploy/ENVIRONMENTS_AND_DOCKER.md). Sơ đồ logic cũng có ở [README](../../README.md).

## Tiến trình và cổng trên máy dev

| Tiến trình | Cổng trên máy | Database |
| --- | --- | --- |
| Platform Console | 127.0.0.1:5174 | Không. Gọi Platform API qua proxy `/api`. |
| Tenant Console | 127.0.0.1:5173 | Không. Gọi Tenant API qua proxy `/api`. |
| Platform API | 127.0.0.1:8001 | CommonDB bằng login `platform_api` |
| Tenant API | 127.0.0.1:8002 | TenantDB bằng login `tenant_api` |
| Keycloak | 127.0.0.1:8080 | Realm `orbro-platform`. Issuer token là `http://127.0.0.1:8080/realms/orbro-platform`. |
| Dispatcher, provisioner, media API | Chỉ trong mạng Compose | Mỗi tiến trình một database, không tiến trình nào mở cả hai. |
| PostgreSQL CommonDB và TenantDB | Không xuất cổng ra máy host | Volume riêng, mật khẩu riêng. |
| MediaMTX, MinIO, Redis, Prometheus | Trong Compose | Redis và object storage không giữ quyền tài khoản. |

`localhost:8080` trên máy này có thể đụng Apache đang nghe IPv6. Console và Keycloak dùng `127.0.0.1`.

## Đường đi một request có đăng nhập

1. Trình duyệt POST `/api/v1/platform/login` hoặc `/api/v1/tenant/login`. Không gửi mật khẩu thẳng tới Keycloak.
2. API tìm tài khoản bằng hàm security definer (`platform_account_for_login` hoặc `tenant_account_for_login`), vì role ứng dụng không được SELECT bảng.
3. API gọi token endpoint nội bộ `http://keycloak:8080`. Token phát ra vẫn mang issuer `http://127.0.0.1:8080/...` để trình duyệt và API kiểm được.
4. Request sau đó gửi `Authorization: Bearer`. API kiểm issuer, audience và hạn dùng. `platform_role()` và membership tenant đều yêu cầu `status = 1`.

## Đường đi video

Camera hoặc file mẫu đi vào gateway FFmpeg, tới MediaMTX. Trình duyệt Tenant Console phát bằng WHEP/WebRTC. Recorder ghi segment lên MinIO và metadata vào TenantDB. Platform Console không có đường video.

## Dữ liệu tài khoản

| Việc | Nơi ghi |
| --- | --- |
| Platform manager, operator, trạng thái, email | `platform_users` trên CommonDB |
| Mạng được phép sửa platform manager | `platform_ip_allowlist` |
| Địa chỉ Tenant Console | `platform_settings.tenant_console_base` |
| Hồ sơ tenant manager phía nền tảng | `tenant_manager_profiles` |
| Membership tenant, gồm manager sau khi provision | `tenant_memberships` trên TenantDB |
| Mật khẩu và thuộc tính `console` | Keycloak |

Bootstrap và seed local nằm ở `database/commondb`, `database/tenantdb` và `database/seeds/dev`. Chạy lại schema không xóa volume. Lệnh Compose phải kèm project `compose` và `--env-file` của repo.

# Test case

Ca dưới đây mô tả kết quả mong đợi của bản hiện tại. Ca tự động hóa được ghi ở cột Script. Cách chạy nằm ở [hướng dẫn test](HUONG-DAN-TEST.md).

Mật khẩu mẫu nằm trong `infra/compose/keycloak/orbro-platform-realm.json`, mỗi username một giá trị. Không ghi mật khẩu vào log khi chạy ca.

| Mã | Vai trò | Bước | Kết quả mong đợi | Script |
| --- | --- | --- | --- | --- |
| TC-LOGIN-01 | Platform manager | Ở http://127.0.0.1:5174 đăng nhập `platform` hoặc `platform@example.com` với mật khẩu fixture. | Vào Platform Console. Token issuer là `http://127.0.0.1:8080/realms/orbro-platform`, audience `platform-api`. | Tay, sau Compose |
| TC-LOGIN-02 | Tenant manager | Ở http://127.0.0.1:5173 đăng nhập `alice` hoặc `alice@example.com`. | Vào tenant `demo-a`, URL thành `/t/demo-a`. | Tay |
| TC-LOGIN-03 | Tenant viewer | Đăng nhập `viewer` ở Platform Console. | HTTP 401. Câu báo: không có tài khoản platform, hãy sang Tenant Console. Banner đỏ. | `tests/unit/test_accounts.py` cho câu chữ; tay cho màu |
| TC-LOGIN-04 | Platform manager | Đăng nhập `platform` ở Tenant Console. | HTTP 401. Câu báo: không có tài khoản tenant, hãy sang Platform Console. Banner đỏ. | `tests/unit/test_accounts.py` |
| TC-LOGIN-05 | Platform manager | Đúng username `platform`, sai mật khẩu. | HTTP 401. “That password does not match this username.” Banner đỏ. Mã request nằm dòng phụ. | `tests/unit/test_accounts.py` cho câu chữ |
| TC-LOGIN-06 | Tài khoản không Active | Đặt status 2, 3 hoặc −1 rồi đăng nhập. | HTTP 403. Không cấp token. | `tests/unit/test_accounts.py` |
| TC-URL-01 | Cấu hình | Base `http://127.0.0.1:5173`, slug `demo-a`. | `http://127.0.0.1:5173/t/demo-a` | `tests/unit/test_accounts.py` |
| TC-URL-02 | Cấu hình | Base `https://{slug}.example.com`, slug `demo-a`. | `https://demo-a.example.com` | `tests/unit/test_accounts.py` |
| TC-NOTICE-01 | Giao diện | Các câu lỗi đăng nhập, “Tick at least one site…”, “Saved.”, “Copy the password”. | Lần lượt đỏ, đỏ, xanh lá, vàng. | `tests/unit/test_accounts.py` |
| TC-ACCT-01 | Platform manager | Tạo platform manager từ máy có IP trong allowlist. | Có mật khẩu một lần. Hàng CommonDB status Active. User Keycloak bật. | Tay |
| TC-ACCT-02 | Platform manager | Xóa hết mạng rồi tạo platform manager. | HTTP 403, thông báo kèm IP nhìn thấy. | Tay |
| TC-ACCT-03 | Platform operator | Mở Accounts khi chỉ được gán `demo-a`. | Thấy tenant manager của `demo-a`. Không thấy nút tạo hoặc xóa. Đổi được Active, Inactive, Blocked. | Tay |
| TC-MEMBER-01 | Tenant manager `alice` | Members, tick “Demo site”, tạo `billing-hanoi`. | Member role billing, chỉ site đã tick. Mật khẩu hiện một lần. | Tay |
| TC-MEMBER-02 | Tenant manager | Không tick site rồi bấm tạo. | “Tick at least one site this person can open.” Banner đỏ. | `tests/unit/test_accounts.py` cho màu câu chữ |
| TC-MEMBER-03 | Tenant manager | Đổi trạng thái của chính mình. | HTTP 422. Không đổi. | Tay |
| TC-PROV-01 | Platform manager | Provision tenant khi provisioner đang tắt, rồi bật lại. | Operation ở provisioning hoặc failed, chưa có membership active. Sau khi bật, một lần áp inbox và tenant active. | `tests/integration/provision_tenant.py` và [cổng hai database](../DEPLOYMENT_TEST_PLAN.md) |
| TC-SEC-01 | `tenant_api` | Chạy script RLS trong container tenant-api. | Không đọc tenant khác. Hết transaction thì mất `app.tenant_id`. | `tests/security/check_rls.py` |
| TC-SEC-02 | `platform_api` | Chạy script quyền trong container platform-api. | EXECUTE hàm, không SELECT bảng camera. | `tests/security/check_platform_db.py` |

Ca cổng A–E (bảo mật liên tenant, billing, mất nguồn, đa node, tải lớn) vẫn ở [kế hoạch nghiệm thu](../DEPLOYMENT_TEST_PLAN.md). Chúng cần môi trường lớn hơn Compose một máy.

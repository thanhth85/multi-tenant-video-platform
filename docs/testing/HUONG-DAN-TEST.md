# Hướng dẫn test

Chạy từ thư mục gốc repo. Python 3.12 và gói trong `backend/requirements.txt`. Danh mục script cũ nằm ở [tests/README.md](../../tests/README.md).

## Không cần Docker

Các script này không mở Postgres hay Keycloak. Mỗi script in một dòng `PASS` và thoát 0.

```bash
python tests/unit/test_accounts.py
python tests/unit/test_control_plane.py
python tests/unit/test_consoles.py
python tests/unit/test_role_boundaries.py
python tests/unit/test_phase_cde.py
python tests/unit/test_provisioning.py
python tests/unit/test_new_features.py
python tests/unit/test_import_boundaries.py
python tests/unit/test_generated_client.py
python tests/contract/test_api.py
```

`test_accounts.py` kiểm tra câu đăng nhập, hàm ghép URL tenant, và màu thông báo đọc từ `frontend/src/shared/ui/Notice.tsx` cùng class trong `frontend/src/styles.css`.

Build giao diện, khi Node đủ cho Vite 7:

```bash
cd frontend
npm ci
npm run build:platform
npm run build:tenant
```

Node 18 trên một số máy dev không đạt yêu cầu Vite 7. Khi đó vẫn chạy được `npx tsc -b` trong `frontend/` để bắt lỗi TypeScript.

## Có Compose

Docker Desktop trên máy này dùng socket `unix:///Users/trinhthanh/.docker/run/docker.sock` khi `/var/run/docker.sock` không có. Mở Docker trước nếu socket chưa tồn tại.

```bash
export DOCKER_HOST=unix:///Users/trinhthanh/.docker/run/docker.sock
docker compose --env-file .env -f infra/compose/compose.yaml -p compose up -d --build
```

Đợi `common-bootstrap`, `tenant-bootstrap`, `common-seed`, `tenant-seed` thoát 0.

Quyền database, chạy bằng login của từng service, không dùng user postgres cho khẳng định GRANT:

```bash
docker compose --env-file .env -f infra/compose/compose.yaml -p compose exec platform-api python tests/security/check_platform_db.py
docker compose --env-file .env -f infra/compose/compose.yaml -p compose exec tenant-api python tests/security/check_rls.py
docker compose --env-file .env -f infra/compose/compose.yaml -p compose exec tenant-provisioner python tests/security/check_provisioner_db.py
```

Image backend chỉ copy ba script security đó. Các script integration chạy trên máy host, với token lấy từ đăng nhập thật:

- Platform: `POST http://127.0.0.1:8001/api/v1/platform/login` body `{"login","password"}`.
- Tenant: `POST http://127.0.0.1:8002/api/v1/tenant/login`.

Không in token hay mật khẩu. Kiểm tra issuer bằng cách giải phần payload giữa hai dấu chấm và chỉ đọc `iss` cùng `aud`.

Ca tay TC-LOGIN-01 đến TC-MEMBER-03 nằm ở [test case](TEST-CASES.md). Mở console bằng `http://127.0.0.1:5174` và `http://127.0.0.1:5173`, không dùng `localhost:8080`.

## Khi một ca fail

Unit test fail thì sửa code hoặc kỳ vọng trong script rồi chạy lại đúng file. Bootstrap SQL fail thì đọc log container bootstrap, sửa file trong `database/`, chạy lại service bootstrap. Không dùng `docker compose down -v` trừ khi cố ý xóa dữ liệu local.

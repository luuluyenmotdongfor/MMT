# MMT - Parental Control

Đồ án môn Mạng máy tính: hệ thống quản lý thời gian, ứng dụng và truy cập web
trên máy Windows của trẻ, với dashboard web cho phụ huynh.

**Mốc hiện tại: M1 — khung server HTTP chạy được.** Có `GET /`, `GET /health`
và tài liệu API tự sinh. Chưa có agent, dashboard phụ huynh, bộ đếm, đăng nhập,
chặn ứng dụng hoặc lọc web. Đây chưa phải sản phẩm parental control hoàn chỉnh.

Đã qua 5/5 kiểm tra HTTP trên Linux / Python 3.12.14 và trên máy Windows của
người dùng / Python 3.13.13 ngày 03/11/2026. Chi tiết ở
[docs/VERIFICATION_M1.md](docs/VERIFICATION_M1.md).

## Chạy trên Windows

Cần Python 3.11 trở lên; khuyến nghị Python 3.12. Mở PowerShell tại thư mục repo:

```powershell
.\setup.cmd
.\run_server.cmd
```

Chỉ chạy lệnh thứ hai khi cài đặt thành công. Script tạo môi trường `.venv`
và cài các phiên bản trong `requirements-lock.txt`. Không cần activate môi trường.

- Thông tin server: <http://127.0.0.1:8000/>
- Kiểm tra server: <http://127.0.0.1:8000/health>
- Thử API bằng Swagger UI: <http://127.0.0.1:8000/docs>

Giữ terminal server mở. Dừng bằng `Ctrl+C`. Cửa sổ server tự tải lại khi sửa code.
Swagger UI mặc định cần Internet để tải JavaScript/CSS từ CDN; `/health` vẫn
hoạt động khi không có Internet sau khi đã cài xong thư viện.

Mở một PowerShell thứ hai tại repo để kiểm tra HTTP:

```powershell
.\.venv\Scripts\python.exe scripts\check_server.py
```

Kết quả mong đợi: năm dòng `PASS` và `M1 HTTP smoke check passed (5 checks).`

## Cách chạy thủ công / Linux

```bash
python scripts/setup_env.py
.venv/bin/python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Trên Windows, thay `.venv/bin/python` bằng `.\.venv\Scripts\python.exe`.
M1 chỉ lắng nghe trên máy hiện tại. Chưa dùng bản này để công khai trên Internet.

## Tài liệu

| File | Mục đích |
|---|---|
| [MASTER_PROMPT.md](MASTER_PROMPT.md) | Bàn giao sang tài khoản hoặc trợ lý mới |
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | Trạng thái, bằng chứng kiểm thử, bước tiếp theo |
| [docs/SETUP_WINDOWS.md](docs/SETUP_WINDOWS.md) | Cài đặt, chạy, xử lý lỗi và commit |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc hiện tại và hướng phát triển |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Chức năng đọc được từ ảnh và các điểm cần xác nhận |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Các mốc phát triển đề xuất |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Nhật ký thay đổi |

Mỗi khi hoàn thành một mốc, cập nhật tài liệu cùng code. Khi đổi tài khoản,
gửi `MASTER_PROMPT.md` và cho trợ lý mới đọc repo hiện tại.

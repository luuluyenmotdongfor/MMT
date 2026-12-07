# Đồng Hành · OpenGuard Kids

Đồ án Mạng máy tính giúp phụ huynh và trẻ cùng quản lý thời gian dùng máy Windows. Bắt đầu bằng bản demo trên một máy để theo dõi được cả hai phía của một yêu cầu.

| Muốn tìm hiểu | Đọc ở đâu |
|---|---|
| 1. Repo được sắp xếp thế nào, chạy và debug từ đâu? | README này |
| 2. Client và server chạy trên máy nào, trao đổi qua cổng nào? | [Mô hình client–server và triển khai](docs/CLIENT_SERVER.md) |
| 3. Tính năng dùng kỹ thuật gì, sửa file nào, kiểm tra thế nào? | [Bản đồ tính năng](docs/TINH_NANG.md) |

## Chạy thử từ gốc repo

Trên Windows, mở PowerShell ở thư mục có `setup.cmd`, dùng Python 3.12. Lệnh đầu tạo môi trường `.venv` và cài các phiên bản trong `requirements-lock.txt`. Lệnh sau mở hai trang trên trình duyệt.

```powershell
.\setup.cmd
.\run_demo.cmd
```

1. Mở `http://127.0.0.1:8000/dashboard` và tạo tài khoản phụ huynh. Chọn thêm thiết bị để tạo hồ sơ và nhận mã ghép.
2. Mở `http://127.0.0.1:8765/`, đọc thông báo và nhập mã. Bật bộ đếm demo, gửi yêu cầu **Xin thêm 5 phút**.
3. Quay lại mục **Yêu cầu** bên phụ huynh để duyệt. Trở lại trang của con, kiểm tra phút được cộng. Nhấn Ctrl+C trong terminal để kết thúc.

**Nếu nâng cấp từ checkout cũ** có dữ liệu ở `MMT/data/`, dừng launcher cũ, sao lưu rồi chép nguyên thư mục đó về `data/` ở gốc mới trước khi khởi động. Giữ cả `secrets/` và `tls/` để đọc lại dữ liệu bằng đúng tài khoản Windows. Tạo lại `.venv` bằng `setup.cmd`. Bản checkout mới có thể bắt đầu trực tiếp bằng hai lệnh trên.

## Bản đồ thư mục

| Đường dẫn | Công dụng và điểm bắt đầu |
|---|---|
| [server/](server/) | Điều phối cả gia đình. Bắt đầu ở [main.py](server/main.py) để tìm route xử lý yêu cầu từ trang phụ huynh hoặc agent. |
| [agent/](agent/) | Chạy trên máy con. [main.py](agent/main.py) nhận yêu cầu cục bộ và chạy vòng đồng bộ. [core.py](agent/core.py) giữ trạng thái, bộ đếm và hàng đợi. Thư mục `catalog/` chứa bảng tên miền. |
| [dashboard/](dashboard/) | Giao diện duy nhất. `parent.html` và `parent.js` cho phụ huynh, `child.html` và `child.js` cho trẻ. `parent_rules.js`, `parent_web.js`, `parent_family.js`, `parent_audit.js` theo từng màn hình. `child_options.html` là mẫu chọn hồ sơ, `common.js` gọi API, `app.css` định kiểu. HTMX và giấy phép nằm trong `vendor/`. |
| [shared/](shared/) | Mã Python dùng chung. `common.py` quản lý kết nối SQLite và ngày theo giờ Việt Nam. `rules.py`, `family.py`, `web.py` mô tả luật. `policy.py` ký và kiểm tra chính sách, `events.py` định nghĩa sự kiện, `crypto.py` bảo vệ dữ liệu, `retention.py` dọn dữ liệu quá hạn. |
| [scripts/](scripts/) | Công cụ vận hành. `setup_env.py` cài môi trường, `run_demo.py` điều phối các chế độ chạy, `run_server.py` chạy riêng server phát triển, `verify.py` gọi các bộ test. `create_certificate.py`, `runtime_keys.py`, `manage_service.py` và `uninstall_authorized.py` phục vụ cài đặt. `create_user.py`, `seed_demo.py`, `backup_data.py` quản lý dữ liệu. `check_server.py`, `check_windows_activity.py`, `dns_query.py`, `benchmark_m4.py` chẩn đoán và đo. |
| [tests/](tests/) | `test_*.py` kiểm tra logic và hồi quy. [integration/](tests/integration/) chứa kịch bản nhiều thành phần, đặt tên theo nghiệp vụ. `check_ui.cjs` kiểm tra logic JavaScript bằng DOM mô phỏng. |
| [docs/](docs/) và [demo/](demo/) | Tài liệu kỹ thuật, báo cáo nộp môn, tệp quyền riêng tư/bảo mật/khai báo AI, ảnh và số đo trong `docs/evidence/`. Video trình diễn ở [demo/video.mp4](demo/video.mp4). Đề gốc là [motadoan.pdf](motadoan.pdf). |

Các tệp `.cmd` là lối vào cho Windows. `run_server.cmd` chỉ mở server phát triển. `run_windows.cmd` dùng service đã cài trên cùng máy. `run_lan.cmd` chạy với HTTPS trong LAN và service đã cài. Cách chạy tách hai máy nằm trong [hướng dẫn triển khai](docs/CLIENT_SERVER.md). `requirements.txt` liệt kê phụ thuộc trực tiếp, `requirements-lock.txt` chốt phiên bản cài đặt.

## Debug từ triệu chứng

| Quan sát | Kiểm tra đầu tiên | Mở mã ở đâu |
|---|---|---|
| Trang phụ huynh không tải | Mở `http://127.0.0.1:8000/health` trong demo rồi xem terminal của launcher. | [scripts/run_demo.py](scripts/run_demo.py), [server/main.py](server/main.py) |
| Trang con chạy nhưng phụ huynh chưa thấy yêu cầu | Mở `http://127.0.0.1:8765/api/state` trên máy con. Xem `paired`, `online`, `transport` và trạng thái yêu cầu. | [dashboard/child.js](dashboard/child.js) → [agent/main.py](agent/main.py) → [agent/core.py](agent/core.py) → [server/main.py](server/main.py) |
| Server đã nhận luật nhưng máy chưa áp dụng | So sánh `policy_version`, xem trạng thái WebSocket và lần heartbeat. Với chế độ Windows, kiểm tra thêm biểu tượng tray. | [server/policies.py](server/policies.py), [agent/push.py](agent/push.py), [agent/tray_gate.py](agent/tray_gate.py) |
| Muốn tái hiện lỗi đăng ký máy mà không đụng dữ liệu demo | Chạy riêng kịch bản `pairing` bên dưới. Nó tạo SQLite tạm và mở cổng loopback riêng. | [tests/integration/pairing.py](tests/integration/pairing.py) |

```powershell
.\.venv\Scripts\python.exe scripts\verify.py --fast
.\.venv\Scripts\python.exe -m tests.integration.pairing
.\.venv\Scripts\python.exe scripts\verify.py
```

Lệnh đầu chạy nhóm unittest và kiểm tra UI nếu có Node.js. Lệnh cuối chạy thêm tất cả kịch bản tích hợp.

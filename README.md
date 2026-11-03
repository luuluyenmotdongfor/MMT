# MMT · Đồng Hành

Đồ án Mạng máy tính: quản lý thời gian dùng máy Windows của trẻ, với giao diện
web cho phụ huynh. **Bản hiện tại: 0.2.0 — demo kết nối hai tiến trình.**

Có thể thao tác thật: tạo mật khẩu phụ huynh, ghép đôi thiết bị, xem online/offline,
đặt số phút mỗi ngày, chạy bộ đếm demo, xin thêm giờ, duyệt/từ chối, xem báo cáo
7 ngày. Dữ liệu được lưu trong SQLite; agent giữ giới hạn và hàng đợi khi mất
kết nối server. Không có dữ liệu mẫu giả làm số liệu thực.

**Bộ đếm hiện tại được bật/tắt bằng nút trên giao diện. Chưa đo ứng dụng Windows,
khóa máy, chặn app hoặc lọc web.** Agent chạy trong phiên người dùng, chưa phải
Windows Service. Chỉ chạy trên máy hiện tại qua HTTP loopback.

## Chạy trên Windows — một cửa sổ PowerShell

Tại thư mục dự án (ví dụ `C:\Users\Lenovo\Projects\MMT`):

```powershell
.\setup.cmd
.\run_demo.cmd
```

Nếu đã cài và chạy thành công M1 thì **bỏ qua setup**: M2 không thêm thư viện.
Dừng server cũ bằng Ctrl+C trước khi chạy demo. Nếu hỏi `Terminate batch job
(Y/N)?`, nhập `Y` rồi Enter, đợi dòng `PS ...>` xuất hiện.

`run_demo.cmd` khởi động cả server và agent, rồi tự mở hai trang:

| Trang | Địa chỉ | Thao tác |
|---|---|---|
| Phụ huynh | http://127.0.0.1:8000/dashboard | Tạo mật khẩu, thêm thiết bị, lấy mã ghép đôi |
| Của con | http://127.0.0.1:8765 | Nhập mã, bấm Bắt đầu demo, gửi yêu cầu |

1. Ở trang phụ huynh, tạo mật khẩu riêng từ 8 ký tự và nhớ mật khẩu.
2. Bấm **Thêm thiết bị**, nhập tên → lấy mã 8 ký tự.
3. Sang trang của con, nhập mã → **Ghép đôi** → **Bắt đầu demo**.
4. Con gửi yêu cầu thêm 20 phút. Phụ huynh vào **Yêu cầu** → **Duyệt**.
5. Khoảng 5 giây sau, con nhận thêm thời gian. Thử **Đổi giới hạn** và **Báo cáo**.

Giữ cửa sổ PowerShell mở. Ctrl+C dừng cả hai tiến trình. Đóng tab trình duyệt
không dừng agent hoặc đồng hồ đang chạy. Lần chạy sau dữ liệu còn nguyên;
đồng hồ khởi động ở trạng thái tạm dừng.

## Kiểm tra tự động

Không cần tự mở server hoặc agent; lệnh đầu tự tạo bản chạy riêng với dữ liệu
tạm, không đụng database demo của cậu:

```powershell
.\.venv\Scripts\python.exe scripts\check_m2.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Kết quả mong đợi: `M2 integration passed (11 groups).` và `Ran 6 tests ... OK`.
Bộ kiểm tra M1 vẫn dùng được: `python scripts/check_server.py` khi server đang chạy.
M1 đã được người dùng xác nhận 5/5 trên Windows/Python 3.13.13; M2 cần xác nhận
lại trên máy Windows của người dùng. Kết quả máy build ở `docs/PROJECT_STATUS.md`.

## Cấu trúc để nhóm đọc code

| Thư mục / file | Vai trò |
|---|---|
| `server/main.py`, `server/database.py`, `server/security.py` | API, dữ liệu và xác thực phụ huynh/thiết bị |
| `agent/core.py`, `agent/main.py` | Bộ đếm demo, cache, hàng đợi, heartbeat, API giao diện con |
| `web/` | Hai giao diện HTML/CSS/JavaScript, không cần npm hoặc CDN |
| `mmt_common.py` | SQLite helper, băm token, ngày theo UTC+7 |
| `scripts/run_demo.py` | Khởi động/dừng hai tiến trình bằng một lệnh |
| `scripts/check_m2.py`, `tests/` | Kiểm tra giao tiếp thật và các trường hợp của bộ đếm |
| `data/` | Tự sinh khi chạy; chứa dữ liệu và thông tin ghép đôi; không đưa lên Git |

Tài liệu ngắn: [kịch bản demo và kiến thức mạng](docs/M2_DEMO.md),
[trạng thái](docs/PROJECT_STATUS.md), [kiến trúc](docs/ARCHITECTURE.md),
[yêu cầu từ ảnh](docs/REQUIREMENTS.md), [roadmap](docs/ROADMAP.md).
`MASTER_PROMPT.md` chưa cập nhật M2 theo yêu cầu của người dùng; sẽ chốt cuối buổi.

Trên Linux/macOS: `python scripts/setup_env.py`, rồi
`.venv/bin/python scripts/run_demo.py`. Hai tiến trình và HTTP chạy đa nền tảng;
điều này chưa chứng minh các chức năng Windows Service/khóa máy.

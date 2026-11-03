# Kiến trúc MMT

## Hiện tại: M1

Một tiến trình Uvicorn phục vụ ứng dụng FastAPI trên `127.0.0.1:8000`.
Trình duyệt hoặc `scripts/check_server.py` đóng vai trò HTTP client.

| File | Trách nhiệm |
|---|---|
| `server/__init__.py` | Phiên bản server |
| `server/main.py` | Tạo ứng dụng, route HTTP và schema phản hồi health |
| `scripts/setup_env.py` | Tạo môi trường và cài phụ thuộc đã khóa phiên bản |
| `scripts/check_server.py` | Kiểm tra dịch vụ đang chạy qua HTTP thật |
| `setup.cmd`, `run_server.cmd` | Điểm chạy thuận tiện trên Windows |

Chưa có database, agent thật, thông tin trẻ hoặc lệnh quản lý máy.

## Kiến trúc mục tiêu đọc từ ảnh

1. **Agent trên Windows 10/11**: service áp dụng chính sách, đếm thời gian,
   kiểm soát ứng dụng, DNS proxy cục bộ và cache SQLite.
2. **Giao diện trẻ trong phiên người dùng**: thời gian còn lại, lý do bị chặn,
   yêu cầu thêm giờ, thông báo công khai và màn hình minh bạch.
3. **Server**: xác thực, ghép đôi/quản lý thiết bị, phát hành chính sách,
   nhận sự kiện, chuyển lệnh, báo cáo và nhật ký thao tác.
4. **Dashboard phụ huynh**: web sử dụng được bằng điện thoại, cấu hình hạn mức,
   lịch, danh sách app/tên miền, duyệt yêu cầu và xem báo cáo.

Trong ảnh: Python + pywin32/psutil ở agent; FastAPI + Uvicorn; SQLite + SQLAlchemy
ở server; dashboard có thể dùng Jinja2 + HTMX hoặc React. Đây là hướng trong tài
liệu minh họa, chưa đủ bằng chứng rằng mọi thư viện đều bắt buộc.

## Giao tiếp dự kiến

| Kênh | Vai trò | Hiện trạng |
|---|---|---|
| HTTPS | Đăng nhập, ghép đôi, chính sách, sự kiện và báo cáo | M1 mới có HTTP loopback |
| WebSocket bảo mật | Chuyển lệnh/cập nhật cần phản hồi nhanh | Chưa có |
| Heartbeat | Agent báo trạng thái định kỳ, trong ảnh là 60 giây | Chưa có |
| Named pipe hoặc HTTP loopback có token | UI trẻ giao tiếp với service | Chưa có |
| DNS proxy `127.0.0.1:53` | Lọc tên miền theo chính sách | Chưa có |

WebSocket không đồng nghĩa với việc tự viết bằng API socket TCP/UDP.
Nếu thầy yêu cầu socket trực tiếp, phải xác định phạm vi rồi điều chỉnh kênh
giao tiếp; không được khẳng định FastAPI đã đáp ứng yêu cầu đó.

## Các quyết định và giới hạn

- M1 dùng Python/FastAPI vì khớp hướng trong ảnh và tiện học từng phần.
- Dùng một server, HTTP trên loopback để kiểm tra nền tảng trước.
- Chưa chốt frontend framework, thuật toán tính idle hoặc thiết kế giao thức agent.
- Service và UI là hai vai trò khác nhau; khi triển khai Windows phải xử lý
  riêng phiên người dùng và quyền service, không giả định service hiện UI trực tiếp.
- Mất mạng: mục tiêu agent vẫn thực thi quy tắc lưu cục bộ và gửi lại sự kiện
  sau khi nối lại. Cần ID sự kiện/lệnh và xử lý lặp; hiện chưa triển khai.
- Lọc DNS là lọc tên miền, không mặc nhiên đọc hay phân loại từng trang/video
  bên trong một tên miền. Mục tiêu không giải mã HTTPS hoặc lưu từng URL.
- Chưa kiểm chứng agent chống bị tắt/gỡ. Không được gọi sản phẩm là khó vượt qua
  hoặc sẵn sàng dùng thực tế chỉ vì UI có nút bật/tắt.

## Tài liệu kỹ thuật

- FastAPI: https://fastapi.tiangolo.com/tutorial/first-steps/
- Python venv: https://docs.python.org/3/library/venv.html
- Python socket: https://docs.python.org/3/howto/sockets.html
- FastAPI WebSocket: https://fastapi.tiangolo.com/advanced/websockets/
- Windows service/UI: https://learn.microsoft.com/en-us/windows/win32/services/interactive-services

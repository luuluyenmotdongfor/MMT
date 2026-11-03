# Kiến trúc MMT 0.2.0

## Hiện tại

Hai tiến trình Uvicorn độc lập, kết nối qua HTTP/JSON trên loopback:

| Thành phần | Địa chỉ / file | Trách nhiệm |
|---|---|---|
| Server | `127.0.0.1:8000`, `server/` | Auth, ghép đôi, policy, heartbeat, yêu cầu, báo cáo |
| Agent | `127.0.0.1:8765`, `agent/` | Bộ đếm demo, cache SQLite, outbox, đồng bộ, API UI con |
| Dashboard phụ huynh | `/dashboard`, `web/parent.*` | Cấu hình, duyệt yêu cầu, xem thiết bị/báo cáo |
| UI con | `/` trên agent, `web/child.*` | Xem giờ, bật/tắt demo, gửi yêu cầu |
| Lưu trữ server | `data/server.sqlite3` | Account/session, thiết bị, pairing, usage, allowance, requests |
| Lưu trữ agent | `data/agent.sqlite3` | Identity/token, policy, usage, hàng đợi yêu cầu |
| Launcher | `scripts/run_demo.py` | Khởi động/dừng hai tiến trình cùng nhau |

Agent gửi heartbeat mỗi 5 giây. Dashboard lấy số liệu mỗi 2 giây; UI con lấy
trạng thái local mỗi giây. Phụ huynh chỉ ghi policy lên server, agent nhận ở
heartbeat kế tiếp. Hai tab không trao đổi trực tiếp với nhau.

SQLite dùng WAL, foreign key và transaction. Dùng thư viện `sqlite3` sẵn trong
Python để giữ bản demo ít phụ thuộc; SQLAlchemy trong ảnh là hướng tham khảo,
chưa xác nhận bắt buộc. Frontend thuần HTML/CSS/JS, không build npm hoặc CDN.

## Các điểm đáng học trong code

- Session phụ huynh: random token trong cookie HttpOnly/SameSite Strict; server
  lưu hash và thời hạn. POST/PUT của phụ huynh kiểm tra CSRF và Origin.
- Token agent: sinh ngẫu nhiên, lưu local trước khi enroll, server chỉ lưu hash.
  Mã pairing một lần có TTL; retry cùng enrollment ID/token lấy lại cùng thiết bị.
- Usage gửi tổng ngày; server `MAX(old,new)` chống cộng trùng khi retry. Demo tin
  số liệu từ agent đã xác thực; chưa chống sửa đồng hồ hoặc sửa DB trên máy con.
- Request UUID + transaction duyệt/cộng giờ đảm bảo retry không thưởng hai lần.
- Mất server: cache policy, usage và outbox còn ở agent. Có mạng lại tự đồng bộ;
  request quá ngày hết hạn, phút thưởng không chuyển sang ngày mới.

Xem `M2_DEMO.md` để đọc luồng thao tác, bảng endpoint và cách chạy kiểm tra.

## Mục tiêu tiếp theo từ đề minh họa

Child Windows 10/11 chạy service quản lý policy, thời gian, app và DNS; UI nằm
trong phiên người dùng, giao tiếp có xác thực với service. Server quản lý thiết
bị qua HTTPS, dùng WebSocket cho lệnh gấp. Phụ huynh dùng trình duyệt điện thoại.

Hiện M2 chỉ là user-session agent và demo counter trên một máy. HTTP chưa có
TLS, chưa dùng WebSocket hoặc gọi socket TCP/UDP trực tiếp, chưa có Windows
Service, app controller hay DNS proxy. Không đọc tin nhắn, chụp màn hình hoặc
thực thi shell từ xa. Khi làm enforcement phải kiểm tra ranh giới service/UI,
quyền Windows, thao tác gỡ và khôi phục cấu hình.

Tài liệu chính thức tham khảo:
- https://fastapi.tiangolo.com/advanced/response-cookies/
- https://docs.python.org/3/library/sqlite3.html
- https://docs.python.org/3/howto/sockets.html
- https://fastapi.tiangolo.com/advanced/websockets/
- https://learn.microsoft.com/en-us/windows/win32/services/interactive-services

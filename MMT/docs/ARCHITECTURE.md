# Kiến trúc 0.6.0

> Tài liệu của mốc trước. Kết quả hiện tại, tệp nộp và phần còn thiếu được cập nhật trong [biên bản đối chiếu](NGHIEM_THU.md).

Child là **máy Windows 10/11**. Parent dùng trình duyệt máy tính/điện thoại.
Agent hiện chạy trong phiên người dùng; Windows Service trong ảnh đề bài chưa có.

```mermaid
flowchart TD
  P["Dashboard phụ huynh"] -->|"HTTPS / cookie + CSRF"| S["FastAPI server"]
  S --- DB["SQLite server"]
  A["Agent Windows"] -->|"HTTPS heartbeat / bearer"| S
  S -->|"WSS: báo cần đồng bộ"| A
  A --- C["SQLite cache + outbox"]
  U["UI con: HTTP loopback"] -->|"CSRF local"| A
  A --> N["Popup Tk + thao tác Windows"]
  A --> D["DNS proxy UDP/TCP"]
  D --> R["Upstream DNS"]
```

Chạy một máy mặc định dùng HTTP/WS loopback 8000, không cần chứng chỉ.
Chế độ LAN dùng HTTPS/WSS ở 8443; UI con luôn chỉ ở 127.0.0.1:8765.
Server/Uvicorn một worker để PushHub và rate limit trong bộ nhớ nhất quán.
Frontend thuần HTML/CSS/JS; không cần Node/npm để sử dụng sản phẩm.

## Thành phần và file chính

| Thành phần | File | Trách nhiệm |
|---|---|---|
| Server/API | server/main.py | Auth, thiết bị, policy, heartbeat, requests, reports, audit API |
| Database | server/database.py, mmt_common.py | SQLite WAL/FK, BEGIN IMMEDIATE, additive migration |
| Policy app | server/apps.py, mmt_rules.py | Quota/lịch, inventory và số liệu theo device + hash |
| Policy gia đình | mmt_family.py, server/family.py | Preset, quota nhóm, ngoại lệ tạm, app grants |
| Kênh báo nhanh | server/push.py, agent/push.py | WebSocket có auth, reconnect; không giữ dữ liệu duy nhất ở WS |
| Bộ đếm | agent/activity.py, agent/windows_activity.py | WTS + last input; bỏ idle/lock/sleep/gap |
| Agent/cache | agent/core.py | Token, policy, tổng giờ, outbox, HTTP sync, báo cáo local |
| Lấy mẫu app | agent/apps.py, agent/windows_apps.py | Executable/path/hash/PID/creation time, foreground usage |
| Điều khiển | agent/enforcement.py, server/control.py | Warning/TTL/ACK, recheck, durable outcome, audit |
| Thông báo | agent/notice.py | Tk process riêng; stdin/stdout, heartbeat và nút hoãn |
| DNS | mmt_web.py, agent/dns_proxy.py | Rule domain, wire parsing, socket UDP/TCP, không query history |
| Vòng đời | agent/main.py, scripts/run_demo.py | Tick 1 giây, sync 5 giây/wakeup, cleanup, khởi động/dừng tiến trình |
| Retention | mmt_retention.py | Dọn dữ liệu 30 ngày lịch lúc start và mỗi giờ |
| TLS | scripts/create_certificate.py | CA lab + leaf certificate có SAN, không giữ CA private key |
| UI | web/parent*.js, web/child.js, các HTML/CSS | Cấu hình và hiển thị dữ liệu thật |

## Giao tiếp và tính nhất quán

1. Phụ huynh tạo mã ghép đôi 8 hex, TTL 10 phút. Agent lưu token ngẫu nhiên và
   enrollment UUID trước khi gửi; retry cùng ID/token trả cùng thiết bị.
2. Server lưu hash token; agent dùng Authorization: Bearer. Parent dùng cookie
   HttpOnly/SameSite Strict, TTL 12h; Secure khi HTTPS, CSRF + kiểm tra Origin.
3. Agent gửi tổng giờ từng ngày. Server upsert MAX(old,new), không cộng delta
   mỗi lần nhận. Request UUID duy nhất; duyệt và cấp thời gian trong transaction.
4. WebSocket chỉ gửi sync/keepalive. Nhận sync thì agent gọi heartbeat HTTP lấy
   snapshot chính sách/commands. Mất WS vẫn heartbeat 5 giây; reconnect 1–30 giây.
   Thay đổi parent đánh thức các agent đang kết nối; dữ liệu trả vẫn theo token.
5. Dashboard poll 2 giây, child poll 1 giây. Online = heartbeat thành công trong 15 giây.
   Có WS không đồng nghĩa mọi command đã được Windows thực thi.
6. Agent/server lưu usage 30 ngày lịch. Catalog giới hạn 100 hash/device;
   heartbeat tối đa 30 tổng ngày và 3000 app-day rows. Các báo cáo UI xem 7 ngày.
7. Offline dùng policy cache và usage/outbox local. Grant/bonus/suspend hết hạn
   theo UTC+7, không chờ mạng. Request quá ngày chuyển expired.
8. Dọn DELETE logic mỗi giờ/lúc start; không xóa cấu hình/danh tính/catalog.
   Backup nằm ngoài retention; không tuyên bố xóa an toàn ở mức ổ đĩa.

## Thời gian và thứ tự thực thi

- Ngày UTC+7, Monday=0; khoảng lịch gồm đầu, không gồm cuối; hỗ trợ qua đêm.
- Tổng máy đo active; app chỉ cộng khoảng active cùng app foreground.
- Tạm dừng 15 phút: không cộng giờ và không thực thi tự động, không ép rời máy.
- Bỏ quota hôm nay: vẫn đo usage; bỏ quota máy/app/nhóm, giữ block và lịch.
- App grant: bỏ block/lịch/quota riêng + quota nhóm của đúng hash đó, đến
  deadline duyệt hoặc hết ngày; quota/lịch chung của máy vẫn áp dụng.
- Ưu tiên auto: quota máy (nếu bật), lịch máy, rồi app/group. App được bảo vệ
  không bị đóng dù nhóm có quota 0. DNS là luồng độc lập, không bị ngoại lệ giờ tắt.
- Lệnh khóa phụ huynh chỉ nhận khi online/control_ready; TTL 120 giây, nhắc 30 giây.
  Một cảnh báo xử lý một thao tác. Popup phải ACK hiển thị mới bắt đầu đếm.
- Ghi requested trước native call; quan sát WTS/process mới ghi locked/closed.
  Crash sau requested → unconfirmed, không replay hành động.
- Bản lab có hoãn local và cooldown 10 phút, không chống can thiệp.

## Bảo mật và ranh giới

Tạo account lần đầu chỉ loopback. Parent writes đòi session + CSRF. Agent token
không cho sửa policy parent; dữ liệu và grants theo device. WebSocket không
nhận token trong URL/cookie và từ chối Origin của browser. TLS client kiểm tra CA
và hostname; không có verify=False. Mật khẩu PBKDF2-HMAC-SHA256 với 600.000 vòng.

Không có remote shell hoặc PID/path tùy ý từ server. Agent chỉ đóng process đã
quan sát và kiểm tra lại danh tính/quyền/critical state. Đây là đóng app sau khi
khởi chạy, không phải chặn thực thi kernel. Chưa Authenticode/Service/anti-bypass.

Server giữ hash credential; agent phải giữ bearer token để kết nối. Database và
backup có thông tin riêng, không đưa Git/ZIP. App path có thể chứa tên user Windows.
Không gửi tiêu đề tài liệu, nội dung app, ảnh, keylog hay lịch sử URL. DNS đếm tổng
kết quả; upstream vẫn nhận câu hỏi domain được chuyển tiếp như DNS thông thường.

## Đọc thêm

- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- [Python Socket HOWTO](https://docs.python.org/3/howto/sockets.html)
- [SQLite](https://docs.python.org/3/library/sqlite3.html)
- [Windows interactive services](https://learn.microsoft.com/en-us/windows/win32/services/interactive-services)
- NETWORK_DNS.md mô tả DNS/TLS; FAMILY_RULES.md giải thích ưu tiên rule.

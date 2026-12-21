# Client và server chạy ở đâu?

Hệ thống có **ba thành phần logic**. Bản demo chạy hai tiến trình Python trên cùng máy và mở hai trang trình duyệt. Khi triển khai Windows, phần agent tách thành service và tray để vừa giữ được quyền của hệ thống, vừa hiển thị thông báo trong phiên của trẻ.

| Thành phần | Chạy ở đâu | Trách nhiệm và điểm vào |
|---|---|---|
| Server điều phối | Máy chủ của gia đình/nhóm. Có thể dùng cùng máy Windows trong lab. | Uvicorn chạy FastAPI tại [server/main.py](../server/main.py). Server phục vụ dashboard, xác thực, phát chính sách và tổng hợp báo cáo. [database.py](../server/database.py) dùng SQLAlchemy để mở kết nối SQLite, bật WAL và chạy migration. |
| Agent | Máy Windows 10/11 của trẻ. | Service `OGKAgent` chạy bằng LocalSystem. [scm_host.py](../agent/scm_host.py) là điểm vào của Service Control Manager. [service.py](../agent/service.py) mở API cục bộ và khởi chạy [tray.py](../agent/tray.py) trong phiên đăng nhập. Tray cung cấp trạng thái hoạt động và hiển thị thông báo. |
| Giao diện web | Trình duyệt máy tính/điện thoại của phụ huynh và trình duyệt cục bộ của trẻ. | Server phục vụ [parent.html](../dashboard/parent.html) bằng Jinja2, JavaScript và HTMX. Agent phục vụ [child.html](../dashboard/child.html). Trình duyệt gọi API cùng địa chỉ với trang đang mở. |

## Một thay đổi hạn mức đi qua hệ thống thế nào?

```mermaid
flowchart LR
    P["Trình duyệt phụ huynh"] -->|"HTTPS · cập nhật hạn mức"| S["Server FastAPI"]
    S --- DB[("SQLite máy chủ")]
    S -->|"WSS · báo có thay đổi"| A["Agent trên máy con"]
    A -->|"HTTPS · heartbeat, lấy policy, gửi sự kiện"| S
    C["Trang web của trẻ"] -->|"HTTP loopback :8765"| A
    A <-->|"IPC loopback có token"| T["Tray trong phiên Windows"]
    A --- L[("SQLite cục bộ")]
```

1. Phụ huynh lưu hạn mức. Server kiểm phiên, CSRF và quyền sở hữu thiết bị, tăng phiên bản chính sách và ghi nhật ký.
2. Agent chủ động mở WebSocket đến server. Tín hiệu qua kênh này đánh thức vòng đồng bộ. Nếu kênh gián đoạn, agent còn heartbeat HTTP định kỳ 60 giây.
3. Khi phiên bản khác nhau, agent lấy chính sách và kiểm HMAC trước khi ghi cache. Trang con đọc trạng thái đã nhận tại `/api/state`. Khi mất mạng, hàng đợi giữ sự kiện và yêu cầu để gửi lại. Chính sách có thời hạn 72 giờ. [Luồng đồng bộ](../agent/core.py) · [Kiểm tra chính sách](../shared/policy.py)

## Địa chỉ cần nhớ

| Địa chỉ mặc định | Ai kết nối |
|---|---|
| `http://127.0.0.1:8000/dashboard` | Trang phụ huynh trong demo cùng máy. `/health` kiểm server, `/docs` xem API. |
| `https://<IP-máy-chủ>:8443/dashboard` | Phụ huynh trong LAN. Agent dùng cùng server cho HTTPS và `/ws/agent` qua WSS. |
| `http://127.0.0.1:8765/` | Trang của con, mở trên chính máy có agent. `127.0.0.1` trên điện thoại là điện thoại. |
| `127.0.0.1:53` UDP/TCP | DNS proxy trong chế độ Windows. Chỉ truy vấn được gửi đến proxy mới đi qua bộ lọc. |
| `127.0.0.1` với cổng IPC được cấp khi chạy | Tray và service trao đổi thông tin phiên bằng token cục bộ. Đây là kênh riêng với API trang con. |

Server mặc định lưu `data/server.sqlite3`. Launcher demo lưu agent ở `data/agent.sqlite3`. Service Windows dùng `%ProgramData%\OGK-Agent\agent-windows.sqlite3`; mã đã cài nằm trong `%ProgramFiles%\OGK-Agent`. Hai chế độ giữ dữ liệu riêng. [Vị trí cache](../agent/local_store.py) · [Cấu hình service](../agent/service_config.py)

Chạy `run_windows.cmd` hoặc `run_lan.cmd` từ PowerShell Administrator. Phiên launcher Windows quản lý cả service `OGKAgent`, kể cả khi service đang chạy trước đó. Ctrl+C hoặc đóng cửa sổ launcher sẽ gửi lệnh dừng service và kết thúc Tray. Khi chạy service độc lập trên máy con, dùng `scripts/manage_service.py start` và `stop`.

Sau khi cập nhật mã và chạy `setup.cmd`, dùng `.\.venv\Scripts\python.exe scripts\manage_service.py update` trong PowerShell Administrator để cập nhật bản cài trong `Program Files`. Lệnh chờ service dừng, chép mã và môi trường, cập nhật đăng ký rồi khởi động lại service với cấu hình kết nối đã lưu.

## Chạy tách hai máy trong LAN

Server giới hạn API theo tài khoản hoặc thiết bị đã xác thực, tối đa 600 yêu cầu mỗi phút. API báo cáo giới hạn 120 yêu cầu mỗi phút theo tài khoản; API chưa xác thực giới hạn 120 yêu cầu mỗi phút theo IP, bên cạnh giới hạn riêng của đăng nhập và ghép đôi. Khi vượt giới hạn, server trả HTTP 429 và `Retry-After: 60`. Heartbeat và dữ liệu hoạt động tiếp tục nằm trong hàng đợi để thử lại.

**Trên máy server**, chạy `setup.cmd`, thay IP ví dụ bằng IPv4 riêng của máy. Ghi lại giá trị `MMT_SERVER_CERT_SHA256` do lệnh tạo chứng chỉ in ra.

```powershell
.\.venv\Scripts\python.exe scripts\create_certificate.py --ip 192.168.1.20
.\.venv\Scripts\python.exe scripts\run_demo.py --mode server --lan --lan-ip 192.168.1.20
```

Tạo tài khoản phụ huynh đầu tiên trên máy server tại `https://127.0.0.1:8443/dashboard`. Để truy cập bằng điện thoại, dùng cùng Wi-Fi, cho phép TCP 8443 trên mạng Private và tin cậy CA lab của nhóm trên thiết bị mở dashboard.

**Trên máy Windows của trẻ**, dùng Python cài cho mọi người dùng, chạy `setup.cmd` và chép riêng `ca.crt` từ server sang. Mở PowerShell Administrator để cài service. Thay IP, đường dẫn CA và chuỗi pin trong ví dụ.

```powershell
.\.venv\Scripts\python.exe scripts\manage_service.py install --server-url https://192.168.1.20:8443 --ca "C:\OGK-lab\ca.crt" --pin MA_PIN_64_HEX
sc.exe query OGKAgent
```

Đăng nhập phiên Windows của trẻ, kiểm biểu tượng tray và mở trang cục bộ để ghép máy. Nếu lỗi TLS, đối chiếu IP trong chứng chỉ, CA và pin. Nếu agent đã ghép nhưng chưa đo, kiểm tra tray và trạng thái service trước. Để gỡ theo quy trình có xác thực phụ huynh, dùng `scripts\manage_service.py uninstall` trên máy trẻ khi kết nối được server.

**Dữ liệu để thử báo cáo.** Trên máy server, sau khi tạo tài khoản `parent`, chạy `.\.venv\Scripts\python.exe scripts\seed_demo.py --username parent`. Trong **Báo cáo → Dữ liệu demo**, chọn máy mẫu có nhãn DEMO. Trong **Hồ sơ & Độ tuổi**, phụ huynh có thể tạo tài khoản chỉ xem cho đúng hồ sơ của con. Admin mẫu được tạo bằng `scripts\create_user.py --username admin-demo --role admin` với cùng Python và tài khoản Windows đang chạy server.

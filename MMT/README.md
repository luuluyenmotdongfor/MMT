# OGK / Đồng Hành — hướng dẫn triển khai đồ án

Ứng dụng minh bạch hỗ trợ gia đình quản lý thời gian và tên miền trên Windows 10/11. Repo ở nhánh feat/ogk-upgrade: service LocalSystem + tray phiên trẻ + FastAPI/SQLite + dashboard responsive. Không đọc nội dung trang, tài liệu, tin nhắn; không keylog/chụp màn hình. Xem [quyền riêng tư](docs/PRIVACY.md), [gap analysis](docs/GAP_ANALYSIS.md), [sơ đồ](docs/WORKFLOW_DIAGRAMS.md) và [báo cáo mạng](docs/BAO_CAO_KY_THUAT_MANG_DRAFT.md).

## Cài và demo trong khoảng 15 phút

Máy Windows 10/11 có quyền Administrator, Python 3.11+ bản **cài cho tất cả người dùng** (chọn Add Python to PATH), Internet để cài pip, PowerShell và repo checkout. Dùng LAN IPv4 riêng ổn định, ví dụ 192.168.1.20; thay IP trong lệnh. Server và máy trẻ có thể là cùng máy để demo; nếu hai máy, copy duy nhất ca.crt sang máy trẻ, cài repo và môi trường Python ở cả hai. Các bước gồm cài Python/pip có thể vượt 15 phút khi mạng chậm. Không gửi file server.key, khóa mã hóa hay database lên Git.

1. Mở PowerShell **Administrator** tại thư mục MMT bên trong checkout (thư mục chứa setup.cmd):

        py -3 scripts\setup_env.py
        .\.venv\Scripts\python.exe scripts\create_certificate.py --ip 192.168.1.20

   Chép chuỗi MMT_SERVER_CERT_SHA256 gồm 64 ký tự in ra; ba file CA, chứng chỉ, private key nằm trong data\tls. Chứng chỉ có SAN localhost, 127.0.0.1 và IP đã chọn. Nếu đổi IP/chứng chỉ, tạo lại bộ lab và cập nhật pin ở agent; không bỏ qua xác minh. Cài CA lab vào Trusted Root của **máy trình duyệt phụ huynh** nếu truy cập HTTPS từ máy/điện thoại khác, chỉ tin CA lab do mình tạo. Chứng chỉ lab không phải chứng chỉ công cộng.

2. Trên **máy trẻ**, dùng PowerShell Administrator cùng checkout và cùng bản .venv đã setup. Với demo cùng máy, dùng ca.crt vừa tạo; với hai máy, chép ca.crt vào đường dẫn an toàn và thay đường dẫn tương ứng:

        .\.venv\Scripts\python.exe scripts\manage_service.py install --server-url https://192.168.1.20:8443 --ca "C:\duong-dan\ca.crt" --pin MA_PIN_64_HEX
        sc.exe query OGKAgent
        sc.exe qfailure OGKAgent

   Lệnh install chép mã và .venv vào vị trí cài đặt bảo vệ, cấu hình tài khoản LocalSystem, tự khởi động và SCM Recovery (5s, 15s, 30s), rồi chạy service. Tránh cài Python chỉ trong profile user: LocalSystem không chạy ổn. Service tự mở agent/tray trong phiên đăng nhập trẻ; **không chạy agent/tray.py từ Session 0**. Kiểm tra biểu tượng và thông báo “Đồng Hành đã khởi động”, menu “Ứng dụng này ghi nhận gì về em”. Nếu tray không hiện/heartbeat mất, agent fail-stop. Local child UI: http://127.0.0.1:8765. Thử từ máy trẻ, không mở cổng 8765 ra LAN.

3. Trên máy server, chạy trong cửa sổ riêng (giữ cửa sổ mở). Launcher tạo khóa server bền vững trong data\secrets bằng DPAPI, không hardcode; nếu triển khai riêng, đặt OGK_MASTER_KEY từ biến môi trường bí mật ổn định. HTTPS/WSS dùng TLS tối thiểu 1.2 tại agent (agent/tls.py), CA, hostname và pin SHA-256 của DER chứng chỉ máy chủ:

        .\.venv\Scripts\python.exe scripts\run_demo.py --mode windows --lan --lan-ip 192.168.1.20

   Dashboard: https://192.168.1.20:8443/dashboard; health: https://192.168.1.20:8443/health. Cho phép TCP 8443 **chỉ trên mạng Private** nếu dùng máy khác. Không dùng scripts/run_server.py cho máy trẻ qua LAN: script đó chỉ phục vụ vòng dev HTTP loopback và tắt Secure cookie bằng biến OGK_DEV_INSECURE_COOKIE=1.

4. Mở dashboard lần đầu **ngay trên máy server** để tạo tài khoản parent (mật khẩu ≥10 ký tự); setup đầu tiên chỉ cho loopback. Nếu server chạy HTTPS bằng IP LAN và browser truy cập qua IP LAN từ cùng máy, có thể cần dùng địa chỉ https://127.0.0.1:8443/dashboard để qua điều kiện setup loopback. Tạo hồ sơ trẻ và mã ghép 8 ký tự trong dashboard; trên máy trẻ nhập mã, đọc và xác nhận phạm vi thu thập. Mã tồn tại 10 phút; server cấp device_id, access token 15 phút và refresh xoay vòng. Consent receipt không thay thế việc xác minh người giám hộ ngoài đời.

5. Tạo **tài khoản mẫu của nhóm**, không có mật khẩu mẫu đóng gói: parent tên parent tạo tại bước 4; tạo admin trên máy server bằng lệnh sau, nhập mật khẩu riêng ≥10 ký tự; sau khi seed, tạo child-view qua API parent có xác thực (giao diện hiện chưa có nút tạo child-view). Admin chỉ quản trị user, không có quyền xem dữ liệu trẻ nếu không thuộc owner. Chạy các lệnh bootstrap bằng **cùng tài khoản Windows** đã chạy server để mở đúng khóa DPAPI. Seed số liệu trung tính cho parent:

        .\.venv\Scripts\python.exe scripts\create_user.py --username admin-demo --role admin
        .\.venv\Scripts\python.exe scripts\seed_demo.py --username parent

   Để tạo child-view gắn đúng hồ sơ [DEMO], đăng nhập parent trên dashboard HTTPS, mở DevTools Console **trên đúng origin đó**, nhập đoạn sau và tự đặt mật khẩu riêng ≥10 ký tự qua prompt. API kiểm CSRF/Origin và owner_id; không dán mật khẩu thật vào chat/repo:

        const csrf = (await (await fetch("/api/session")).json()).csrf;
        const items = (await (await fetch("/api/parent/children")).json()).items;
        const id = items.find(c => c.name === "[DEMO] Bé An").id;
        await fetch("/api/parent/children/" + id + "/viewer", {method:"POST", headers:{"Content-Type":"application/json","X-CSRF-Token":csrf}, body:JSON.stringify({username:"child-demo", password:prompt("Mật khẩu child-demo từ 10 ký tự:")})}).then(r=>r.json()).then(console.log);

   Seed tạo hồ sơ [DEMO] Bé An, máy [DEMO] Máy mẫu và 7 ngày usage/app/domain .example; không tạo token hoặc consent giả, không thể dùng máy mẫu để điều khiển thật. Tài khoản child-view cần gắn hồ sơ qua giao diện/API parent; seed không tự tạo để tránh gán quyền sai. Các tên parent, child-demo, admin-demo là **tên đăng nhập gợi ý**, mật khẩu do nhóm tự đặt; không thể hứa “sẵn tài khoản” nếu server DB mới chưa được bootstrap.

## Chạy kiểm thử, đo và xử lý

        .\.venv\Scripts\python.exe -m pytest -q tests
        .\.venv\Scripts\python.exe scripts\verify.py
        .\.venv\Scripts\python.exe scripts\benchmark_m4.py --pid PID_SERVICE --server https://192.168.1.20:8443 --device-id UUID_THIET_BI --username parent --ca data\tls\ca.crt --samples 30 --output data\benchmark_m4

Lấy PID bằng Get-CimInstance Win32_Service -Filter "Name='OGKAgent'" | Select-Object ProcessId; lấy UUID thiết bị thật trong dashboard. Benchmark yêu cầu service đang ghép, parent có mật khẩu, server và agent reachable, DNS proxy thật ở 127.0.0.1:53, Internet để so sánh DNS gốc 1.1.1.1. Script ghi data\benchmark_m4.csv và .md, lặp policy 30 lần nên có audit và có thể chạy nhiều phút. Không thay số đo giả vào báo cáo. Linux test tự động đã qua 163 test + 67 subtest ở chặng 2.4; Windows native, điện thoại thật, M4/M5 vẫn cần nhóm đo.

- Nếu certificate mismatch: đối chiếu pin in bởi create_certificate.py, SAN/IP và ca.crt; không tắt pin.
- Nếu service chạy nhưng thiếu tray: đăng nhập phiên Windows của trẻ, kiểm tra biểu tượng; agent không đếm/chặn khi icon thiếu.
- DNS proxy mặc định 127.0.0.1:53 UDP/TCP, **không tự đổi cấu hình adapter**. Chỉ sau khi thử truy vấn trực tiếp qua proxy, cấu hình DNS IPv4 adapter Windows bằng 127.0.0.1 và lưu DNS cũ để khôi phục. DoH/VPN/IP trực tiếp có thể vượt; DNS drift chỉ cảnh báo, không khóa card mạng.
- Mất kết nối: policy đã ký có thể hoạt động tối đa 72 giờ, sau đó fail-open chặn/quota và cảnh báo; tray mất thì fail-stop ngay. NT6 luôn ưu tiên. Dữ liệu xóa trên server khi thiết bị offline sẽ xóa cache sau khi agent reconnect/ACK; xóa backup riêng.
- Gỡ hợp pháp từ PowerShell Administrator trên máy trẻ: .\.venv\Scripts\python.exe scripts\manage_service.py uninstall. Nhập mật khẩu phụ huynh qua prompt; server thu hồi token/ghi audit, service dừng và xóa cache. Cần mạng tới server để xác thực. Không gỡ khi đang thu thập số liệu M4.

## Cấu trúc và nộp

agent/ (Windows service, tray, IPC, cache, DNS; requirements.txt riêng), server/ (FastAPI, SQLite, RBAC, consent), dashboard/ (parent và child), tests/, scripts/, docs/. README và tài liệu Giai đoạn 4 là trạng thái mã của commit 16876fd cùng các thay đổi chỉ ở docs. [Báo cáo chính](docs/BAO_CAO_CHINH_OUTLINE.md), [threat model](docs/THREATMODEL.md) và [AI usage](docs/AI_USAGE.md) là mẫu hoàn thiện sau khi nhóm tự điền phép đo, ảnh và đóng góp thật.

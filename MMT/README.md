# OGK / Đồng Hành — hướng dẫn triển khai đồ án

Ứng dụng minh bạch hỗ trợ gia đình quản lý thời gian và tên miền trên Windows 10/11. Repo ở nhánh feat/ogk-upgrade: service LocalSystem + tray phiên trẻ + FastAPI/SQLite + dashboard responsive. Không đọc nội dung trang, tài liệu, tin nhắn; không keylog/chụp màn hình. Xem [quyền riêng tư](docs/PRIVACY.md), [gap analysis](docs/GAP_ANALYSIS.md), [sơ đồ](docs/WORKFLOW_DIAGRAMS.md) và [báo cáo mạng](docs/BaoCaoKyThuatMang.pdf).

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

3. Trên máy server, chạy trong cửa sổ riêng (giữ cửa sổ mở). Chế độ server chỉ mở máy chủ, dùng được cả khi agent nằm ở máy Windows khác. Launcher tạo khóa server bền vững trong data\secrets bằng DPAPI, không hardcode; nếu triển khai riêng, đặt OGK_MASTER_KEY từ biến môi trường bí mật ổn định. HTTPS/WSS dùng TLS tối thiểu 1.2 tại agent (agent/tls.py), CA, hostname và pin SHA-256 của DER chứng chỉ máy chủ:

        .\.venv\Scripts\python.exe scripts\run_demo.py --mode server --lan --lan-ip 192.168.1.20

   Dashboard: https://192.168.1.20:8443/dashboard; health: https://192.168.1.20:8443/health. Cho phép TCP 8443 **chỉ trên mạng Private** nếu dùng máy khác. Không dùng scripts/run_server.py cho máy trẻ qua LAN: script đó chỉ phục vụ vòng dev HTTP loopback và tắt Secure cookie bằng biến OGK_DEV_INSECURE_COOKIE=1.

4. Mở dashboard lần đầu **ngay trên máy server** để tạo tài khoản parent (mật khẩu ≥10 ký tự); setup đầu tiên chỉ cho loopback. Nếu server chạy HTTPS bằng IP LAN và browser truy cập qua IP LAN từ cùng máy, có thể cần dùng địa chỉ https://127.0.0.1:8443/dashboard để qua điều kiện setup loopback. Tạo hồ sơ trẻ và mã ghép 8 ký tự trong dashboard; trên máy trẻ nhập mã, đọc và xác nhận phạm vi thu thập. Mã tồn tại 10 phút; server cấp device_id, access token 15 phút và refresh xoay vòng. Consent receipt không thay thế việc xác minh người giám hộ ngoài đời.

5. **Tài khoản trình diễn.** Tạo `parent` ở bước 4. Trên máy chủ, dùng cùng tài khoản Windows đã mở server để tạo `admin-demo` và nạp dữ liệu mẫu cho phụ huynh:

        .\.venv\Scripts\python.exe scripts\create_user.py --username admin-demo --role admin
        .\.venv\Scripts\python.exe scripts\seed_demo.py --username parent

   Đăng nhập `parent`, mở **Hồ sơ & Độ tuổi → Tạo tài khoản xem báo cáo cho con**, chọn **[DEMO] Bé An**, đặt tên `child-demo` cùng mật khẩu riêng từ 10 ký tự. Đăng nhập bằng tài khoản đó để xem báo cáo của đúng hồ sơ. Tài khoản admin quản trị người dùng. Seed tạo thiết bị mẫu và dữ liệu bảy ngày để xem ở **Báo cáo → Dữ liệu demo**. Thiết bị mẫu không có token điều khiển.

## Chạy kiểm thử, đo và xử lý

        .\.venv\Scripts\python.exe scripts\verify.py
        .\.venv\Scripts\python.exe scripts\benchmark_m4.py --pid PID_SERVICE --server https://192.168.1.20:8443 --device-id UUID_THIET_BI --username parent --ca data\tls\ca.crt --samples 30 --output data\benchmark_m4

Lấy PID bằng Get-CimInstance Win32_Service -Filter "Name='OGKAgent'" | Select-Object ProcessId; lấy UUID thiết bị thật trong dashboard. Benchmark yêu cầu service đang ghép, parent có mật khẩu, server và agent reachable, DNS proxy thật ở 127.0.0.1:53, Internet để so sánh DNS gốc 1.1.1.1. Script ghi bảng tổng hợp .csv, .md và từng mẫu trong benchmark_m4_samples.csv, lặp policy 30 lần nên có audit và có thể chạy nhiều phút. Không thay số đo giả vào báo cáo. Linux test tự động đã qua 163 test + 67 subtest ở chặng 2.4; Windows native, điện thoại thật, M4/M5 vẫn cần nhóm đo.

- Nếu certificate mismatch: đối chiếu pin in bởi create_certificate.py, SAN/IP và ca.crt; không tắt pin.
- Nếu service chạy nhưng thiếu tray: đăng nhập phiên Windows của trẻ, kiểm tra biểu tượng; agent không đếm/chặn khi icon thiếu.
- DNS proxy mặc định 127.0.0.1:53 UDP/TCP, **không tự đổi cấu hình adapter**. Chỉ sau khi thử truy vấn trực tiếp qua proxy, cấu hình DNS IPv4 adapter Windows bằng 127.0.0.1 và lưu DNS cũ để khôi phục. DoH/VPN/IP trực tiếp có thể vượt; DNS drift chỉ cảnh báo, không khóa card mạng.
- Mất kết nối: policy đã ký có thể hoạt động tối đa 72 giờ, sau đó fail-open chặn/quota và cảnh báo; tray mất thì fail-stop ngay. NT6 luôn ưu tiên. Dữ liệu xóa trên server khi thiết bị offline sẽ xóa cache sau khi agent reconnect/ACK; xóa backup riêng.
- Gỡ hợp pháp từ PowerShell Administrator trên máy trẻ: .\.venv\Scripts\python.exe scripts\manage_service.py uninstall. Nhập mật khẩu phụ huynh qua prompt; server thu hồi token/ghi audit, service dừng và xóa cache. Cần mạng tới server để xác thực. Không gỡ khi đang thu thập số liệu M4.

## Cấu trúc và nộp

Mã nguồn nằm trong `agent/`, `server/` và `dashboard/`. Dùng `scripts/verify.py` để chạy kiểm thử trên cơ sở dữ liệu tạm. Dashboard dùng Jinja2, HTMX 2.0.8 phục vụ cục bộ và JavaScript. SQLAlchemy quản lý kết nối SQLite của server.

- [Báo cáo chính](docs/BaoCao.docx) và [phụ lục M1–M6](docs/BaoCaoKyThuatMang.pdf).
- [Video phụ đề tiếng Việt, 5 phút 25 giây](demo/video.mp4) và [kết quả đối chiếu đề bài](docs/NGHIEM_THU.md).
- [Ảnh kết quả kiểm thử](docs/evidence/verification.png), [mẫu đo M4](docs/evidence/m4-loopback.csv), [bảng 260 tên miền](agent/catalog/domains.csv).
- [Quyền riêng tư và lời giải thích cho trẻ](docs/PRIVACY.md), [mô hình mối đe dọa](docs/THREATMODEL.md), [khai báo sử dụng AI](docs/AI_USAGE.md).

<details>
<summary>Toàn văn master prompt bàn giao mốc 0.6 (lịch sử)</summary>

# MASTER PROMPT BÀN GIAO — MMT / Đồng Hành 0.6.0

Tôi chuyển sang tài khoản ChatGPT khác. Hãy tiếp tục dự án có sẵn, không dựng
lại từ đầu. Đọc code và tài liệu thực tế trước khi quyết định. Bản bàn giao
này cập nhật ngày 03/11/2026; trạng thái Git sau khi tôi push có thể mới hơn.

## Mục tiêu và cách làm việc

Tôi làm đồ án môn Mạng máy tính, được phép dùng AI nhưng nhóm phải hiểu để
bảo vệ. Cần sản phẩm chạy được, tài liệu chạy/demo/kiến thức và lịch sử tiến độ.

Trả lời tiếng Việt, xưng cậu–tớ. Tôi chưa quen terminal, đang dùng PowerShell.
Hãy làm việc chủ động, giải thích ngắn gọn theo từng mốc. Không chờ tôi chạy
check thủ công hoặc gửi ảnh để tiếp tục khi có thể kiểm tra tự động.
Sau mỗi mốc ghi: đã làm gì, còn thiếu gì, % ước lượng và bằng chứng kiểm tra.
Đừng nói “không có lỗi” chỉ vì test qua; đừng bịa kết quả Windows.

Quy trình tôi đã chọn: trợ lý tạo ZIP hoàn chỉnh → tôi giải nén vào checkout
Windows → tôi chạy terminal và git push. **Không tự kết nối/push GitHub**.
Giữ checkpoint ổn định; nếu phải dừng giữa chừng thì bỏ phần dở khỏi ZIP,
ghi rõ việc còn lại. Không xin xác nhận lại những việc tôi đã giao.

Tôi đã yêu cầu master prompt ngay ở mốc này. Giữ nội dung này đồng bộ trong
MASTER_PROMPT.md và khối master prompt đầy đủ trên README, không trì hoãn đến
cuối buổi nữa. Người tiếp theo phải tiếp tục từ source, không dựa vào ký ức chat.

## Repo và môi trường

- GitHub: https://github.com/luuluyenmotdongfor/MMT
- Checkout của tôi: C:\Users\Lenovo\Projects\MMT, main theo dõi origin/main.
- Python tôi đã xác nhận: 3.13.13; .venv\Scripts\python.exe.
- Build/check tự động của trợ lý: Linux, Python 3.12.14.
- Dependencies pin trong requirements-lock.txt. Python tối thiểu 3.11.
- Gói hiện tại: MMT_0.6.0_checkpoint.zip, toàn bộ source, không cần cài lần lượt
  các ZIP 0.3/0.4/0.5. Không chứa runtime DB, credentials, khóa TLS, .venv hay .git.
- Bằng chứng push cuối trong chat: 0de717d, mốc 0.2. Những mốc mới được đưa
  qua ZIP. Phải kiểm tra log/trạng thái thực trước khi nói GitHub đã có 0.6.
- Không yêu cầu tôi gửi mật khẩu/token hoặc database thật vào chat.
- Nếu chưa có source, nói rõ và xin ZIP hiện tại/đúng file cần thiết. Đừng
  giả vờ đọc repo hoặc tự biến bản demo mới thành sự tiếp nối của code cũ.

## Đề bài và phạm vi

Nguồn là các ảnh kiến trúc và UI thầy chiếu, chưa có rubric đầy đủ.
UI không cần giống, cần chức năng. Thiết bị trẻ là **Windows 10/11**, không phải
Android/iPhone. Phụ huynh dùng web trên điện thoại hoặc PC.

Ảnh đề cập: agent Python Windows Service/SYSTEM, UI user-session, SQLite cache,
screen time/app control/DNS; server FastAPI, HTTPS TLS1.2+, WebSocket lệnh nhanh,
heartbeat; quota ngày/app/nhóm, lịch, path/hash/publisher signer, web theo
domain/danh mục, SafeSearch/YouTube, xin giờ/mở app, nghỉ/bỏ quota/khóa,
báo cáo, preset độ tuổi, minh bạch/đồng thuận và retention 30 ngày.

Chưa xác nhận thầy bắt buộc socket thuần ở phần nào, ý nghĩa chính xác của
“nghỉ 15 phút”, quota theo thiết bị hay gộp nhiều máy, deadline/mẫu báo cáo.
Ảnh không tự biến thành rubric. Đọc docs/REQUIREMENTS.md.

Nguyên tắc: chạy công khai; không ảnh màn hình, keylog, đọc tin nhắn, tiêu đề
tài liệu, lịch sử URL hay nội dung HTTPS; không remote shell tùy ý.

## Trạng thái thực tế 0.6

Tiến độ nội bộ **79/100, làm tròn khoảng 80%**, bảng trọng số ở
docs/PROJECT_STATUS.md. Đây không phải điểm của thầy hoặc tỷ lệ native test.

Đã có:

1. Parent password/session/CSRF/Origin/TrustedHost, pairing 8 hex một lần 10 phút,
   device bearer token, SQLite WAL và additive migration.
2. Hai profile tách biệt: demo dùng nút; Windows tự đo active/idle bằng Win32.
   Cache/outbox và tổng ngày MAX chống cộng trùng, UTC+7.
3. Khóa khi hết quota opt-in, lịch máy; lệnh khóa từ parent, UUID/TTL 120 giây,
   cảnh báo desktop 30 giây, hủy/ACK và trạng thái requested/locked/unconfirmed.
4. Executable path/SHA-256, foreground app usage; quota/chặn/lịch từng app,
   quota nhóm; recheck PID+creation time/path/hash/user/session/critical trước
   khi đóng một tiến trình đã quan sát. Browser/agent/terminal/editor được bảo vệ.
5. Xin thêm tổng giờ và xin mở app. Duyệt app cho một khoảng thời gian thực
   từ lúc duyệt, hết hạn chậm nhất 0:00; không cộng vào tổng quota máy.
6. Pause tính giờ/auto enforcement 15 phút, bỏ quota thời lượng hôm nay, resume.
7. DNS proxy UDP/TCP thật, suffix allow/block, danh mục domain tự nhập và lịch,
   SafeSearch Google .com/.com.vn, YouTube Restricted Strict qua CNAME đúng host.
8. HTTPS LAN 8443/certificates, WSS xác thực để wake HTTP sync, reconnect và fallback 5 giây.
9. Parent dashboard nhiều trang, UI con xem giờ/rules/requests/tuần/app,
   hồ sơ tuổi/preset, màn hình giải thích/xác nhận đọc có thể thay đổi.
10. Audit quản lý có phân trang/filter; cleanup 30 ngày lúc start và mỗi giờ.
    Setup backup DB vào data/backups; verify.py và tài liệu demo/bảo vệ.

## File và kiến trúc cần đọc

Đọc theo thứ tự:

1. docs/PROJECT_STATUS.md, README.md, MASTER_PROMPT.md, AGENTS.md.
2. docs/ARCHITECTURE.md, REQUIREMENTS.md, FAMILY_RULES.md, NETWORK_DNS.md.
3. docs/SETUP_WINDOWS.md, DEMO_AND_DEFENSE.md, ROADMAP.md.
4. Code liên quan và tests; git status/diff/log nếu có checkout.

- server/main.py: API/auth/policy/enroll/heartbeat/request/report/audit.
- server/database.py: schema và migration; mmt_common.py: SQLite transaction.
- server/control.py, agent/enforcement.py: durable commands, TTL, countdown/ACK.
- agent/core.py: identity/cache/outbox/counters/sync/snapshot.
- agent/main.py: local child API, tick/sync/WS/retention loops.
- agent/windows_activity.py, activity.py: native input/session và bộ đếm.
- agent/windows_apps.py, apps.py; server/apps.py: catalog/hash/usage/app rules.
- mmt_rules.py: lịch tuần, UTC+7, qua đêm; mmt_family.py/server/family.py:
  nhóm/preset/exceptions/grants.
- mmt_web.py, agent/dns_proxy.py: domain policy và UDP/TCP sockets.
- server/push.py, agent/push.py: WS wakeup; không dùng WS làm kho state duy nhất.
- mmt_retention.py: DELETE logic 30 ngày.
- scripts/run_demo.py: launcher; create_certificate.py: lab CA + leaf;
  backup_data.py/setup_env.py: backup và cài môi trường.
- web/: HTML/CSS/vanilla JS; không có npm build bắt buộc.
- scripts/check_*.py, tests/: kiểm tra; verify.py chạy bộ đầy đủ.

Server một worker. Parent poll 2 giây, child poll 1 giây, agent heartbeat 5 giây hoặc WS wake.
Online nếu heartbeat gần nhất dưới 15 giây. Chạy mặc định HTTP/WS loopback 8000;
LAN HTTPS/WSS 8443; local UI con luôn 127.0.0.1:8765. DNS mặc định 127.0.0.1:5353.
DB Windows: data/agent-windows.sqlite3; demo: data/agent.sqlite3; server: data/server.sqlite3.

## Quy tắc không được làm mất khi sửa

- Không trộn thời gian demo và đo Windows; nâng DB cũ phải giữ identity/account.
- Usage gửi tổng, server lấy MAX; cấp giờ/request/command có UUID và transaction.
- Lưu requested TRƯỚC native call; restart không gọi lặp thao tác có thể đã chạy.
  LockWorkStation trả thành công chưa có nghĩa Windows đã khóa; phải quan sát WTS.
- Không thực thi khi popup chưa ACK hiển thị; bảo toàn hoãn/cooldown của bản lab.
- Lịch: đầu bao gồm, cuối không; qua đêm thuộc ngày bắt đầu; ngày UTC+7.
- App grant chỉ miễn rule riêng/nhóm của hash đó, không bỏ tổng quota/lịch máy.
  Bỏ quota hôm nay không bỏ block/lịch/DNS. Pause 15 phút dừng đo/auto rules.
- Xác nhận đọc giải thích không tự tắt rules và không phải xác minh pháp lý.
- HTTPS phải xác minh CA + hostname; không dùng verify=False, không token trong URL.
- Không tự sửa DNS/firewall/certificate trust trên máy người dùng.
- Không commit DB/token/privatekey/venv/logs/ZIP. Backup cũng chứa thông tin riêng.

## Bằng chứng kiểm thử

Linux/Python 3.12.14:

- 100 unit tests PASS.
- check_m2:11 nhóm (gồm 5 M1); v03:3; v04:6; v05:6; v06:4; family:7.
  Tổng 37 nhóm HTTP/network. Không cộng M1 hai lần.
- DNS UDP/TCP dùng socket thật và upstream fixture; HTTPS/WSS dùng Uvicorn thật,
  có kiểm tra sai token/Origin/CA/hostname, watcher wake và reconnect.
- Node/DOM stub kiểm tra tất cả parent/con pages, escaping và editor lịch.
- JS syntax, Python compile, pip check, git diff check và backup DB fixture PASS.
- Native Win32 input/lock/terminate/Tk trong test là fixture. Chưa kiểm tra bố cục
  trình duyệt thật, Windows actions 0.4+, phone CA/firewall hay DNS Internet end-to-end.
- Người dùng từng gửi M1 5/5 Windows Python 3.13.13 và báo 0.2/0.3 chạy; không dùng
  đó làm bằng chứng 0.6 đã được xác nhận trên Windows.

Lệnh dành cho người phát triển, không phải gate bắt tôi check thủ công:
.\.venv\Scripts\python.exe scripts\verify.py
Linux dùng Python của môi trường có requirements-lock.txt.
verify.py tự mở dịch vụ/DB/cổng tạm, không khóa máy hay đóng app thật.
Nếu không có Node thì nêu rõ DOM stub chưa chạy trong lần đó.

## Còn thiếu và ưu tiên tiếp theo

1. Windows Service/SYSTEM + tray/user UI + IPC xác thực, start/recovery/uninstall.
   Chưa có bản dở trong ZIP. Không chạy nguyên agent user-session dưới SYSTEM và
   nhận là đã giải quyết session isolation.
2. Kiểm chứng native Windows và trình duyệt/điện thoại thật khi có môi trường;
   sửa lỗi bằng chứng cụ thể, giữ đường thoát khi testing.
3. Authenticode/publisher identity và xử lý app update/UWP/shared host. Hiện hash
   thay đổi tạo app mới; bảo vệ theo tên file của lab còn có thể bị lợi dụng.
4. DNS triển khai/khôi phục hệ thống, IPv6/DoH/VPN, nguồn danh mục có giấy phép.
   Chưa có dataset phân loại Internet; chưa chống bypass.
5. Installer/autostart, hardening/lifecycle như revoke/đổi mật khẩu/multiple
   parents/shared child quota chỉ thêm nếu phù hợp phạm vi/rubric.
6. Báo cáo nộp môn, phân công thành viên và slide sau khi biết thông tin nhóm/mẫu.

App controller hiện đóng sau khi khởi chạy và cảnh báo, không kernel block.
Active/idle có thể bỏ video không thao tác. “Nghỉ 15 phút” không ép con rời máy.
Retention là 30 ngày lịch khi app chạy; profile/catalog/policy/backup không bị dọn,
không secure erase. Đây là giới hạn phải nói rõ khi bảo vệ.

## Lệnh cập nhật cho tôi

Dừng launcher cũ bằng Ctrl+C; nếu hỏi Y/N thì Y, Enter, chờ PS>.
ZIP được tải vào Downloads, thao tác ở checkout đã có:

cd C:\Users\Lenovo\Projects\MMT
Expand-Archive -LiteralPath "$HOME\Downloads\MMT_0.6.0_checkpoint.zip" -DestinationPath . -Force
.\setup.cmd

Setup phải thành công rồi mới commit/push/chạy. Nếu filename thêm (1), sửa cho đúng.
ZIP không đè runtime DB; khi khởi động có additive migration và retention.
Setup backup DB mặc định vào data/backups trước cập nhật.

git status --short
git add .
git commit -m "feat: complete 0.6 network and family checkpoint with handover"
git push
.\run_windows.cmd

Không yêu cầu git init lại hoặc push --force. Không nói “đã push” khi mới tạo ZIP.
Giữ cửa sổ launcher mở; nó tự mở parent và child. run_demo.cmd là mode bằng nút,
run_lan.cmd là HTTPS LAN (đọc NETWORK_DNS trước khi cấu hình trust/firewall).

Hãy bắt đầu bằng việc xác định source/checkpoint đang có, nêu ngắn phần còn
thiếu phù hợp ưu tiên, rồi tiếp tục công việc có thể làm. Sau mốc mới, cập nhật
tài liệu/2 bản master, kiểm tra, gửi ZIP và lệnh push. Nếu thiếu dữ liệu cần thiết,
chỉ hỏi đúng thông tin không thể suy ra, đừng bịa phần đã hoàn thành.

</details>

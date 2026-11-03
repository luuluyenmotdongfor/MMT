# Kịch bản demo và kiến thức để bảo vệ đồ án

## Kịch bản khoảng 8–10 phút

Dùng dữ liệu demo không chứa việc riêng. Chạy run_windows.cmd và ghép hồ sơ
Windows nếu chưa có. Khóa tự động, lịch và rule app mặc định tắt. Tài liệu này
là kịch bản sử dụng, không phải yêu cầu người dùng gửi kiểm tra thủ công.

| Bước | Thao tác | Điều giải thích |
|---|---|---|
| 1. Kết nối | Đăng nhập parent, ghép mã, xem online | Server quản lý, agent giữ token riêng; hai UI không nối trực tiếp |
| 2. Đo | Dùng máy rồi xem báo cáo/app | Tổng active theo input; app foreground, bỏ idle/lock/gap |
| 3. Quota | Đặt hạn mức ngắn, con xin thêm 5 phút, parent duyệt | Request UUID; transaction; duyệt lại không cộng trùng |
| 4. App | Mở một app thử không có tài liệu đang sửa, đặt nhóm và rule | Hash nhận diện binary; cảnh báo trước khi đóng; có guard/protected apps |
| 5. Xin mở app | Con chọn app và xin 10 phút; parent duyệt | Grant có deadline; vẫn chịu tổng quota/lịch máy |
| 6. Lịch/nhóm | Đặt quota nhóm và lịch tuần, hiển thị quy tắc phía con | Biên thời gian UTC+7; nhiều app cùng nhóm dùng chung mức |
| 7. DNS | Block example.com, dùng dns_query.py UDP rồi --tcp | NXDOMAIN không forward; DNS dùng socket thật, không đọc HTTPS |
| 8. Ngoại lệ | Pause 15 phút, xem trạng thái con; kết thúc ngoại lệ | Có deadline cache; không khẳng định trẻ đã thực sự nghỉ |
| 9. Báo cáo/audit | Xem tuần, hồ sơ tuổi, xác nhận đọc, nhật ký | Dữ liệu tổng hợp, minh bạch, audit có phân trang |
| 10. Offline/TLS | Nếu có môi trường: LAN/WSS hoặc check_v06.py | Kiểm tra mạng thật dùng fixture; phân biệt với test Windows native |

Không trình diễn đóng app có bài chưa lưu. Notepad bản desktop đơn giản có thể
dùng thử, nhưng app Windows Store/UWP tùy máy có thể khác cách nhận diện.
Bản lab chủ động giữ browser/editor/terminal để tránh mất dashboard/bài làm.
Có nút hoãn 10 phút trên con/popup; đây là giới hạn chống can thiệp cần giải thích.

Để trình diễn offline đầy đủ trong kiến trúc một máy, không Ctrl+C cả launcher
vì lệnh đó dừng cả agent. Người phát triển có thể chạy server/agent riêng; hoặc
dùng check_m2/check_v05/check_v06, các script này tự dừng server fixture và kiểm
tra agent vẫn làm việc. Không giả offline bằng cách sửa số liệu trên UI.

## Các câu nhóm cần trả lời

**1. Socket nằm ở đâu?**

agent/dns_proxy.py dùng socket.socket với SOCK_DGRAM và SOCK_STREAM; bind/listen
được socketserver hỗ trợ. dnspython xử lý cấu trúc DNS. HTTP/WSS do Uvicorn và
thư viện websockets thực hiện; không nhận là tự viết toàn bộ HTTP/TLS.

**2. TCP khác UDP thế nào trong code?**

UDP nhận từng datagram; TCP là dòng byte, recv(n) có thể chưa đủ n byte.
DNS/TCP prefix 2 byte độ dài theo network byte order, read_exact đọc đến đủ.
UDP có cờ TC thì client thử TCP. Timeout đảm bảo một upstream im lặng không giữ
worker vô hạn; số worker và query/connection được chặn trên.

**3. Sao cần WebSocket nếu đã có heartbeat?**

WS báo thay đổi nhanh; heartbeat là đường lấy snapshot có tính bền vững.
Nếu mất WS, policy/command vẫn trong SQLite và sẽ được lấy ở heartbeat tiếp theo.
Không nhầm “gửi thông báo thành công” với “Windows đã khóa thành công”.

**4. Vì sao MAX(old,new), không cộng giây mỗi gói?**

Agent gửi tổng lũy kế của cùng (device, day). Gửi lại sau timeout vẫn cùng tổng;
MAX không cộng hai lần. Điều kiện: mỗi device một writer/identity ổn định.
Không giải quyết gian lận bằng sửa DB/clock hoặc nhiều agent dùng chung token.

**5. Duyệt yêu cầu không trùng thế nào?**

UUID unique, đọc trạng thái và cập nhật/cấp giờ trong transaction.
Đã approved rồi thì trả lại approved. Nội dung khác dùng cùng ID bị 409.
App grant khác bonus time: deadline theo giờ thực, không phải phút active được cộng.

**6. Vì sao lưu requested trước khi gọi Windows?**

Nếu gọi trước rồi crash trước khi lưu, restart có thể gọi lặp. Lưu trước cho
phép nhận ra trạng thái chưa xác nhận và không replay. Đây là thiết kế tránh
lặp thao tác, không phải bảo đảm exactly-once mọi sự kiện trong hệ phân tán.

**7. HTTPS bảo vệ gì?**

Mã hóa kênh và kiểm tra danh tính server bằng CA/hostname. Không ngăn chương trình
có quyền trên máy con sửa agent/database. Certificate tự ký cần thiết lập trust
đúng; không bỏ verify. Cookie parent và bearer agent là hai loại xác thực khác nhau.

**8. DNS chặn được mọi nội dung không?**

Không. DNS nhìn tên miền, không nhìn path/video/bài viết trong HTTPS. DoH/VPN,
DNS IPv6 khác và cache có thể bypass. Danh mục tự nhập không tự biết mọi website.

**9. Vì sao chưa có Windows Service?**

Service SYSTEM và UI người dùng thuộc ranh giới phiên/quyền khác nhau; cần IPC
có xác thực và cơ chế khôi phục/gỡ cài. Chạy agent hiện tại trong user session dễ demo,
nhưng có thể bị tắt. Đây là hạng mục chưa làm, không đổi tên thành service.

**10. Đếm thời gian có chính xác tuyệt đối?**

Không: định nghĩa active/idle bỏ video không thao tác sau 60 giây, bỏ khoảng chuyển app/
sleep/error. Báo cáo ghi rõ định nghĩa; không dùng số giả khi cảm biến lỗi.

**11. Phần nào kiểm thử thật/phần nào giả lập?**

HTTP/TLS/WSS/UDP/TCP dùng cổng mạng và dịch vụ thật ở máy Linux build.
Win32 input/popup/lock/terminate là fixture. DOM stub kiểm tra logic, không kiểm tra
render layout trình duyệt. M1 Windows được người dùng cung cấp log; không suy ra 0.6 native.

**12. Dữ liệu giữ bao lâu?**

Hôm nay+29 ngày trước cho usage/events/requests/commands, dọn lúc start và mỗi giờ.
Cấu hình/catalog/identity vẫn giữ, backup không dọn. DELETE logic không bảo đảm
xóa forensic mọi byte trên ổ đĩa.

## Chia phần học theo module

- Thành viên phụ trách mạng: giải thích DNS wire/socket, TLS, WSS+heartbeat,
  timeout/reconnect; đọc NETWORK_DNS và check_v06.
- Phụ trách agent: hoạt động/idle, hash/PID guards, countdown, offline, grants;
  đọc WINDOWS_COUNTER, WINDOWS_LOCK, APPS_SCHEDULE, FAMILY_RULES và tests.
- Phụ trách server/data: auth/CSRF, pairing, transactions, migrations/MAX/audit/
  retention; đọc server/ và mmt_retention.
- Phụ trách UI/demo: cácpage, thật/demo,escapeHTML, trạng thái lệnh, README và
  kiểm chứng những gì có thểthực hiện trongmôi trường Windows của nhóm.

Các vai trò có thể gộp tùy số người; đây là gợi ý học, chưa phải phân công
cho những thành viên chưa được cung cấp tên.

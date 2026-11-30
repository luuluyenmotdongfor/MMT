# HTTPS, WebSocket và DNS trong bản 0.6

## 1. Chạy một máy và chạy LAN

Mặc định `run_windows.cmd`: parent HTTP 8000/WS, child HTTP 8765, DNS 127.0.0.1:5353.
Các địa chỉ đều loopback; điện thoại không dùng địa chỉ127.0.0.1 để vào laptop.

Chế độ LAN dành cho phụ huynh mở dashboard từ thiết bị khác:

```powershell
cd C:\Users\Lenovo\Projects\MMT
.\run_lan.cmd
```

Dừng bản launcher cũ trước. Chương trình in URL `https://<IP-laptop>:8443/dashboard`.
Nếu chọn nhầm card mạng, truyền IP riêng của laptop (thay ví dụ cho đúng):

```powershell
.\run_lan.cmd --lan-ip 192.168.1.20
```

Server bind0.0.0.0:8443, TrustedHost chỉ nhận loopback/localhost/IP đã chọn.
Agent vẫn dùnghttps://127.0.0.1:8443 với CA hợp lệ. Child UI chỉ loopback 8765.
Không dùng nhiều Uvicorn worker vì hub/rate-limit nằm trong một tiến trình.

Lần đầu tạo tài khoản phải ở máy server. Nếu mở LAN IP gặp403 khi setup,
mở `https://127.0.0.1:8443/dashboard` trên laptop để tạo tài khoản, hoặc tạo ở
mode loopback trước. Account và pairing giữ nguyên khi đổi HTTP↔HTTPS;
cookie session trên hai URL có thể khác nên đăng nhập lại.

### Chứng chỉ và firewall

Launcher tạo CA lab + server certificate trong data/tls, hạn90 ngày, có SAN
localhost/127.0.0.1/IP LAN. CA private key không được lưu; server.key được giữ
để phục vụ TLS. Agent chỉ tin CA qua đường dẫn riêng, vẫn kiểm tra hostname.

Trình duyệt/điện thoại cần tin **ca.crt** do chính lab này tạo, không phải bỏ
kiểm tra TLS. Trên laptop, có thể nhập CA cho tài khoản hiện tại:

```powershell
Import-Certificate -FilePath .\data\tls\ca.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Lưu Thumbprint trả về để xóa đúng CA khi kết thúc lab; không xóa toàn bộ store.
CA chỉ phục vụ server của đồ án, không giải mã HTTPS của các website khác.
Chỉ chuyển **ca.crt** sang điện thoại; không chia sẻ server.key hay database.
Trên iPhone/iPad, chứng chỉ cài thủ công cần bật SSL trust trong Certificate
Trust Settings theo hướng dẫn Apple. Android có mục cài CA tùy phiên bản/
nhà sản xuất. Không mặc định đã tin chỉ vì tải được file.

Hai máy cùngWi-Fi/LAN, mạng không bật client isolation. Nếu firewall chặn,
mở TCP 8443 chỉ trên mạng Private và trong subnet local bằng Windows Firewall.
Không cần mở8000/8765/DNS ra Internet, không port-forward router. Thiết lập
trust/firewall và UI điện thoại **chưa được chạy thử trong môi trường build**.

IP đổi/chứng chỉ hết hạn: dừng app, chuyển thư mục data/tls cũ sang nơi lưu riêng,
chạy launcher tạo bộ mới, tin CA mới trên các thiết bị. Không ghi đè khóa đang dùng.
Trong sản phẩm thật cần cơ chế quản lý chứng chỉ/triển khai phù hợp hơn CA lab.

## 2. WebSocket dùng để làm gì?

Parent PUT/POST lưu thay đổi vào SQLite. Hub gửi `{"type":"sync"}` cho agent
đã xác thực. Agent nhận thì gọi heartbeat HTTP lấy snapshot, không thực thi
lệnh tùy ý trong WS. Kết quả thao tác vẫn lưu DB và gửi ACK qua heartbeat.

Khi mất WebSocket, heartbeat 5 giây tiếp tục; watcher reconnect với backoff1–30 giây.
WSS dùng cùng CA/hostname verification. Token chỉ trong Authorization header.
Browser Origin và thiếu/sai token bị từ chối. Server không dùng WS làm kho
duy nhất, nên mất một gói thông báo không làm mất policy/command.

## 3. Lọc DNS mà không đổi DNS hệ thống

Trong dashboard **Lọc web**, bật rules, thêm `example.com` vào danh sách chặn
và lưu. Rule áp dụng cả tên miền phụ, không nhầm `badexample.com`.

Agent Windows mặc định mở proxy UDP/TCP127.0.0.1:5353. Có thể trình diễn socket
trực tiếp từ một PowerShell khác:

```powershell
cd C:\Users\Lenovo\Projects\MMT
.\.venv\Scripts\python.exe scripts\dns_query.py example.com
.\.venv\Scripts\python.exe scripts\dns_query.py example.com --tcp
```

Tên bị chặn trả NXDOMAIN mà không gửi tới upstream. Tắt/chỉnh rule sẽ có hiệu
lực với truy vấn tiếp theo sau sync. Đây là demo DNS thật qua socket; **chưa
khiến Chrome/Edge tự dùng proxy**. Upstream mặc định 1.1.1.1:53, có thể đổi IP:

```powershell
$env:MMT_DNS_UPSTREAM = "8.8.8.8"
.\run_windows.cmd
```

Chỉ dùng IP DNS upstream tin cậy và kết nối được. Upstream bị chặn/timeout →
SERVFAIL, không giả câu trả lời. Đổi port bằng MMT_DNS_PORT;0 tắt listener.
Nếu 5353 xung đột (ví dụ dịch vụ mDNS), dùng 5354 và truyền --port 5354 khi query.

### Áp dụng cho trình duyệt Windows — tùy chọn lab

Đây là thay cấu hình mạng thật, không phải bước bắt buộc để chạy bản bàn giao.
Chỉ làm trên máy lab và ghi lại cấu hình DNS cũ trước khi thay.

1. Dừng launcher. Đặt `$env:MMT_DNS_PORT = "53"`, chạy lại `run_windows.cmd`.
   Xem trạng thái proxy trên UI; cổng 53 phải mở được.
2. Ghi lại DNS IPv4/IPv6 và chế độ DHCP/thủ công của đúng card mạng.
   Dùng `Get-DnsClientServerAddress` để xem; không thay tất cả adapter.
3. Trên PowerShell Administrator, ví dụ card tên **Wi-Fi**, cấu hình IPv4:

```powershell
Get-DnsClientServerAddress -InterfaceAlias "Wi-Fi" -AddressFamily IPv4 |
  Set-DnsClientServerAddress -ServerAddresses "127.0.0.1"
Clear-DnsClientCache
```

4. Trình duyệt cần dùng DNS hệ thống, không Secure DNS/DoH riêng. DNS IPv6
   khác/VPN có thể bypass; listener bản này chỉ bindIPv4 loopback. Đóng/mở lại
   trình duyệt để tránh cache/connection cũ. Không suy ra filter đúng từ nút UI.
5. **Khôi phục DNS trước khi dừng proxy**. Nếu trước đây dùng DHCP IPv4:

```powershell
Get-DnsClientServerAddress -InterfaceAlias "Wi-Fi" -AddressFamily IPv4 |
  Set-DnsClientServerAddress -ResetServerAddresses
Clear-DnsClientCache
```

Nếu trước đó DNS thủ công, phục hồi đúng danh sách IP đã ghi, không reset vềDHCP.
Nếu mất mạng do proxy đã dừng, khôi phục DNS bằng cửa sổ Settings/PowerShell
trên máy. Sau đó bỏ biến môi trường khi không còn cần cổng 53:

```powershell
Remove-Item Env:\MMT_DNS_PORT -ErrorAction SilentlyContinue
```

Bản0.6 không tự sửa hoặc tự phục hồi DNS hệ thống, không cài firewall policy
chống DoH/VPN. Đây là phần cần hoàn thiện cùng Windows Service.

## 4. Quy tắc DNS và giới hạn

Ưu tiên: allowlist riêng → blocklist riêng → danh mục block → danh mục theo
lịch → danh mục allow → default allow/block. Danh mục theo lịch phải có ít nhất
một khung được bật. Danh mục là tập tên miền do phụ huynh/nhóm nhập; các nhãn
Người lớn/Cờ bạc/Bạo lực không tự phân loại Internet khi danh sách còn trống.

Google SafeSearch: rewrite www.google.com/www.google.com.vn tới
forcesafesearch.google.com. YouTube Strict: rewrite5 host được nhà cung cấp
hướng dẫn tới restrict.youtube.com; không rewrite bareyoutube.com hoặc s.ytimg.com.
Tra mã safe_target trong mmt_web.py để xem chính xác. Chỉ filter bật mới rewrite;
domain đã bị chặn vẫn bị chặn. HTTPS/SVCB hints của các host rewrite được trả
NODATA để không dùng địa chỉ gợi ý thay đường A/AAAA.

Socket client dùng UDP connect để cố định upstream, ID ngẫu nhiên và kiểm tra
ID/question của phản hồi. TC=1 thì thử TCP. TCP có prefix 2 byte network byte order;
recv có thể đọc thiếu nên cần read_exact. Giới hạn32 worker, timeout, tối đa16 query
trên một TCP connection. Không giữ tên miền trong log/history; chỉ counter tổng.
Proxy không DNSSEC validate và xóa cờ AD, không giả rằng phản hồi đã được xác thực.

DNS chặn tên miền, không trả trang giải thích HTTPS giả. Trình duyệt có thể hiện
lỗi phân giải; UI con giải thích cơ chế chung. Muốn lý do từng lượt chặn trên
tray cần thiết kế bổ sung mà không thu lịch sử duyệt web ngoài phạm vi.

## Tài liệu gốc

- [Microsoft: DNS server addresses](https://learn.microsoft.com/en-us/powershell/module/dnsclient/set-dnsclientserveraddress)
- [Microsoft: Import-Certificate](https://learn.microsoft.com/en-us/powershell/module/pki/import-certificate)
- [Apple: Trust installed certificate profiles](https://support.apple.com/en-ie/102390)
- [Google: SafeSearch on a network](https://support.google.com/websearch/answer/186669?hl=en)
- [Google Workspace: YouTube network restrictions](https://knowledge.workspace.google.com/admin/youtube/control-youtube-content-available-to-users)
- [dnspython message API](https://dnspython.readthedocs.io/en/stable/message-class.html)
- [websockets asyncio client](https://websockets.readthedocs.io/en/stable/reference/asyncio/client.html)
- [cryptography X.509 tutorial](https://cryptography.io/en/latest/x509/tutorial/)

# Báo cáo kỹ thuật mạng — phụ lục M1–M6 (bản sẵn để dàn trang PDF)

> Tài liệu của mốc trước. Kết quả hiện tại, tệp nộp và phần còn thiếu được cập nhật trong [biên bản đối chiếu](NGHIEM_THU.md).

Đồ án OGK / Đồng Hành. Phiên bản mã 16876fd. Thay mọi ô **[ĐIỀN TỪ MÁY WINDOWS]** bằng ảnh/số liệu nhóm đo trước khi xuất docs/BaoCaoKyThuatMang.pdf. Không công bố p50/p95 hoặc ngưỡng <5 giây như kết quả nghiệm thu khi chưa đo. Môi trường cần ghi: Windows build, CPU/RAM, Python, topology, IP server/agent, DNS upstream, browser, ngày giờ, mạng Private, phiên bản code.

## M1 — Gói DNS từ browser đến phản hồi chặn

Khi cấu hình adapter Windows dùng 127.0.0.1, browser hỏi resolver của Windows; agent/dns_proxy.py nhận UDP/TCP port 53, mmt_web.py:decision kiểm miền miễn chặn trước, rồi luật/danh mục. Nếu bị chặn, proxy trả NXDOMAIN, đẩy notice qua IPC tới tray với tên miền cấp hai/lý do/actor và ghi sự kiện tối thiểu. Nếu SafeSearch, proxy trả CNAME/IP mục tiêu tìm kiếm an toàn. Nếu hợp lệ, proxy forward tới upstream. Không giải mã HTTPS hoặc truy ra tab browser.

```mermaid
sequenceDiagram
  actor C as Trẻ/Browser
  participant W as Windows resolver
  participant D as DNSProxy 127.0.0.1:53
  participant P as Policy
  participant T as Tray
  C->>W: Query A/AAAA
  W->>D: UDP/TCP port 53
  D->>P: Miễn chặn rồi xét luật
  alt Bị chặn
    P-->>D: block, lý do, actor
    D-->>W: NXDOMAIN
    D->>T: IPC notice, domain eTLD+1
  else SafeSearch
    P-->>D: Rewrite CNAME an toàn
    D-->>W: DNS answer
  else Cho phép
    D-->>W: Forward upstream và trả lời
  end
```

Đây là **luồng logic**; mũi tên không chứng minh rằng tất cả browser đều dùng DNS Windows. DoH/VPN/IP trực tiếp có thể đi đường khác.

**Chụp Wireshark trên Windows thật (Npcap hỗ trợ loopback):**

1. Ghi lại DNS adapter hiện tại và trạng thái agent/tray, policy có games-001.example chặn; máy thử chỉ dùng miền trung tính. Khởi động Wireshark quyền phù hợp, chọn “Adapter for loopback traffic capture” của Npcap. Nếu capture loopback không có, thử bắt tại NIC vật lý cho upstream, ghi rõ khác biệt.
2. Bật capture filter udp port 53 or tcp port 53 (cú pháp capture filter); trong PowerShell chạy lệnh trực tiếp, không cần sửa adapter để xem bước này:

        .\.venv\Scripts\python.exe scripts\dns_query.py games-001.example --port 53
        .\.venv\Scripts\python.exe scripts\dns_query.py games-001.example --port 53 --tcp
        .\.venv\Scripts\python.exe scripts\dns_query.py education-001.example --port 53

   scripts/dns_query.py mặc định port 5353 của bản demo cũ; **phải** truyền --port 53 khi service đang nghe mặc định 53. Nếu dùng env MMT_DNS_PORT để demo, thay bằng port thực.
3. Trong ô **display filter** gõ dns && (udp.port == 53 || tcp.port == 53), hoặc dns.qry.name == "games-001.example". Ghi lại query ID, địa chỉ 127.0.0.1, UDP/TCP, query A, rcode 3 (NXDOMAIN). Filter chính xác một phản hồi: dns.flags.response == 1 && dns.flags.rcode == 3. Chụp ảnh có cột Time/Source/Destination/Protocol/Info và phần DNS Details, tránh ảnh chứa dữ liệu riêng của trẻ.
4. Mở tray để chụp popup giải thích và nút “Em nghĩ trang này bị chặn nhầm”, ghép dấu thời gian với packet. Thử education-001.example và portal NT6 để xác minh không NXDOMAIN do luật, SafeSearch bằng www.google.com (xem CNAME). NXDOMAIN của .example từ upstream đối với truy vấn **được cho phép** cũng có thể xảy ra: chỉ đo quyết định policy qua proxy và log notice, không dùng rcode duy nhất để phân biệt tác nhân; khi cần dùng domain giáo dục công khai an toàn đã xác minh và xin phép giảng viên.
5. Nếu thử browser thật, đổi adapter DNS về 127.0.0.1 sau khi ghi lại DNS cũ; tắt DoH trong browser test, flush DNS cache, truy cập miền test. **Khôi phục DNS adapter cũ** sau buổi đo. Ảnh và bảng: [ĐIỀN TỪ MÁY WINDOWS] timestamp, ID packet, policy, rcode, thời gian DNS, popup.

## M2 — Chọn kỹ thuật chặn web

| Phương án | Độ chính xác | Chặn HTTPS | Chi phí hiện thực | Khả năng bị vượt | Ảnh hưởng hiệu năng |
|---|---|---|---|---|---|
| hosts | Host tĩnh, không wildcard/schedule linh hoạt | Chặn phân giải tên cho HTTPS, không nội dung/path | Rất thấp; sửa file quyền admin | DNS riêng, IP, DoH, cache | Thấp, nhưng cập nhật thủ công |
| DNS proxy cục bộ | Domain/subdomain, policy nhóm và SafeSearch; không phân biệt path | Chặn **kết nối theo hostname trước HTTPS** khi DNS đi qua proxy; không giải mã TLS | Trung bình; socket UDP/TCP, adapter DNS, service | DoH/DoT/VPN/IP, đổi DNS | Thêm một hop local, cần đo p50/p95 |
| HTTP(S) proxy | Host/URL HTTP; HTTPS chỉ có metadata CONNECT nếu không MITM | Chặn hostname CONNECT khi browser cấu hình proxy; đọc path HTTPS cần MITM và CA, không chọn | Cao; cấu hình từng app, TLS, vấn đề quyền riêng tư | App không dùng proxy, tunneling/VPN | Tăng latency/CPU, đặc biệt TLS |
| WFP driver/callout | Có thể xét lưu lượng nhiều tầng; hostname HTTPS hạn chế nếu không kết hợp DNS | Chặn flow/IP/port; không tự biết path HTTPS | Rất cao; kernel, chữ ký, bảo trì | Admin/kernel, VPN/tunnel; cần thiết kế nhiều lớp | Thấp đến đáng kể tùy callout và tải; cần đo |

Chọn DNS proxy ở tầng ứng dụng cho đồ án vì có UDP/TCP, lập trình/giải thích được, giảm quyền can thiệp TLS và không giải mã nội dung riêng tư. **Không** tuyên bố bảo vệ toàn Internet: code không tự đổi adapter hoặc có WFP. Chặn endpoint DoH/canary chỉ hữu ích khi truy vấn đi qua proxy; phát hiện drift chỉ cảnh báo. Kiểm tra ưu/nhược với threat model trước khi nêu mức bảo vệ.

## M3 — Chín đường vòng tránh và nghiệm thu có kiểm soát

| Kỹ thuật | Kịch bản test an toàn | Biện pháp code hiện có / rủi ro còn lại |
|---|---|---|
| 1. Đổi DNS adapter thủ công | Đổi từ 127.0.0.1 sang DNS lab, quan sát trạng thái; khôi phục | agent/dns_guard.py cảnh báo ở mỗi sync; không khóa/đổi lại, cần quyền Windows tách biệt. |
| 2. DoH trong browser | Mở DoH ở profile test, hỏi miền .example; tắt lại | mmt_web.py chặn 5 endpoint phổ biến và canary khi qua proxy; DoH tới IP khác vượt. |
| 3. DoT (TCP 853) | Cấu hình resolver lab ở máy test riêng, quan sát NIC/khôi phục | Chưa chặn 853/firewall, DNS proxy không thấy truy vấn; ghi rủi ro. |
| 4. VPN hoặc proxy công cộng | Dùng endpoint do nhóm kiểm soát trong lab, không truy cập trang cấm thật | Không WFP/firewall; tunnel có thể vượt, không tuyên bố chặn. |
| 5. IP trực tiếp | Gõ IP của web server lab an toàn | Không có DNS query; HTTPS có thể lỗi SNI/cert nhưng không phải biện pháp bảo vệ. |
| 6. Safe Mode | Boot máy test VM vào Safe Mode, kiểm tra service/tray | Service có thể không chạy; fail-stop theo NT1, không chống boot. |
| 7. Boot USB | Trên máy lab/VM, boot hệ điều hành khác | Agent của Windows không còn quyền thực thi; BIOS/BitLocker/boot policy là kiểm soát ngoài code, có phép thử. |
| 8. Tài khoản Windows khác | Đăng nhập user test thứ hai, quan sát tray/session | service.py phát hiện active console session, spawn tray, fail-stop nếu không hiện; thử chuyển phiên/RDP. |
| 9. Kết thúc tiến trình | Dừng tray/service trong VM có quyền admin, quan sát báo cáo | tray_gate fail-stop ngay; SCM Recovery restart service, nhưng admin có thể vô hiệu hóa; không rootkit/chống gỡ. |

Chỉ kiểm thử với hệ thống lab có quyền, miền an toàn/miền .example. Ghi rõ quan sát, phạm vi tài khoản, restore và trạng thái chặn/tray cho từng case.

## M4 — CPU, RAM, DNS và độ trễ áp policy

scripts/benchmark_m4.py yêu cầu Windows, service PID, server HTTPS, device_id thật và parent login, CA; tối thiểu --samples 30. Script dùng psutil đo CPU/RSS rảnh và lúc DNS burst; dnspython đo DNS gốc 1.1.1.1 so với DNS agent 127.0.0.1 (UDP; miền giáo dục .example); PUT cùng quota hiện tại 30 lần, đo đến agent /api/state.policy_version tăng, tạo audit. Dữ liệu CSV UTF-8 BOM và Markdown; p50/p95 tính từ mẫu đã sắp xếp. Thời gian đo có thể dài nếu heartbeat fallback 60s; không ngắt sau 15 phút chỉ vì quy trình setup đạt mục tiêu 15 phút.

        .\.venv\Scripts\python.exe scripts\benchmark_m4.py --pid PID --server https://192.168.1.20:8443 --device-id UUID --username parent --ca data\tls\ca.crt --samples 30 --output data\benchmark_m4

Trước đo: khóa phiên/idle? chỉ khi đo rảnh; đảm bảo icon, policy version, DNS 53, upstream có Internet, mạng không đổi, mở PowerShell Administrator; ghi sample raw CSV và thời điểm. Benchmark không đo mọi TCP/DoH hoặc CPU toàn máy; đo thêm thủ công nếu rubric yêu cầu CPU tổng.

| Chỉ số | n | Trung bình | p50 | p95 | Nguồn |
|---|---:|---:|---:|---:|---|
| CPU agent rảnh (%) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |
| RAM agent rảnh (MiB) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |
| CPU agent cao điểm (%) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |
| RAM agent cao điểm (MiB) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |
| DNS gốc UDP (ms) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |
| DNS qua agent UDP (ms) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |
| Dashboard PUT → agent version (ms) | ≥30 | [ĐIỀN] | [ĐIỀN] | [ĐIỀN] | benchmark_m4.csv |

## M5 — Chịu lỗi và lựa chọn an toàn

| Kịch bản | Cách gây lỗi có kiểm soát | Quan sát cần ghi trên Windows thật | Kỳ vọng theo code và giới hạn |
|---|---|---|---|
| Mất mạng agent | Tắt mạng lab sau đồng bộ policy, đo t=0, 71h và >72h bằng đồng hồ thử/VM | [ĐIỀN] tray, local warning, policy block/quota, NT6, queue, reconnect/ACK | <=72h chỉ dùng policy HMAC còn hiệu lực; sau 72h fail-open chặn/quota, thông báo; NT6 luôn ưu tiên. Không chỉnh đồng hồ thật để mô phỏng 72h trên máy người dùng. |
| Server down | Dừng server lab, giữ tray/Internet adapter, sau đó bật lại | [ĐIỀN] heartbeat lỗi, outbox, idempotency, đồng bộ policy | Cache tiếp tục đến lease; khi online hỏi tombstone trước upload; chỉ ACK sự kiện đã nhận. |
| Kill agent/tray | Trong VM tắt tray, sau đó dừng service có quyền admin; quan sát SCM | [ĐIỀN] icon, thời điểm ngừng đo/chặn, recovery, hành vi OS | Tray mất -> fail-stop ngay NT1; SCM restart service theo Recovery Options, không thể chống Administrator dừng hẳn. |

Policy fail-open sau 72h giảm nguy cơ nhốt trẻ bằng luật cũ không cập nhật khi mất kết nối lâu; thông báo cả hai phía khi nối lại. Fail-stop khi tray mất bảo vệ minh bạch NT1, dù làm giảm hiệu lực kiểm soát. Số 111 là hotline, không phải mục DNS; không can thiệp khả năng gọi khẩn của OS. Test xóa khi agent offline phải xác nhận server không ingest ngược trước khi agent xóa cache/ACK.

## M6 — Chống lùi giờ và điều kiện đo

agent/clock_guard.py:TrustedClock.update neo server_time nhận trên heartbeat (agent/main.py sync mỗi 60 giây hoặc WSS wake) vào time.monotonic; TrustedClock.now lấy anchor + chênh lệch monotonic. Nếu wall clock thấp hơn trusted time >30 giây, agent/core.py ghi local clock_anomaly; ngày quota lấy trusted clock để lùi giờ 3 giờ không cấp lại quota. Khi monotonic reset do reboot offline, không tự cộng ngày mới cho đến khi đối chiếu server; policy có thể fail-open, không khóa quá hạn.

**Phép thử:** trong VM riêng đồng bộ một heartbeat, ghi UTC/wall/monotonic và quota; lùi Windows clock 3 giờ, đo 60 giây tiếp và ghi local clock_anomaly, quota không tăng/ngày không lùi; khôi phục đồng hồ tự động, heartbeat mới, kiểm tra báo cáo. Test unit tiêm thời gian giả trong tests/ là bằng chứng logic, chưa phải đo native Windows. Bảng: [ĐIỀN] thời điểm, offset, server_time, monotonic, quota trước/sau, cảnh báo, ảnh màn hình không chứa dữ liệu riêng.

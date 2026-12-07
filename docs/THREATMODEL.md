# Threat model — OGK / Đồng Hành

Phạm vi: máy trẻ Windows (Service LocalSystem, tray phiên trẻ, DNS proxy, SQLite ProgramData), HTTPS/WSS, server FastAPI/SQLite và dashboard; tác nhân là trẻ, phụ huynh, quản trị viên, người cùng mạng hoặc người có quyền Administrator. Không dùng sản phẩm để theo dõi bí mật người lớn, bạn đời, nhân viên hay người không có quyền đồng ý. Không coi phần mềm lab là hệ thống kiểm soát truy cập chống một Windows Administrator có toàn quyền.

## STRIDE và rủi ro lạm dụng

| # | STRIDE / kịch bản | Tài sản và hậu quả | Đối phó có trong mã | Giới hạn và bài kiểm |
|---|---|---|---|---|
| 1 | S — kẻ cùng LAN giả server/CA | Token/policy giả | agent/tls.py:pinned_context, verify_socket; agent/push.py kiểm WSS pin; service_config.py:require_pin | Pin leaf đổi khi tái cấp chứng chỉ; test CA, hostname, pin mismatch. |
| 2 | S/T — giả tray gửi IPC heartbeat | Service tưởng icon hiện | agent/ipc.py local token theo phiên, agent/tray_gate.py fail-stop | Người có Administrator/đọc token của process có thể thao tác; thử giết tray và chờ watchdog. |
| 3 | T — thay policy local hoặc replay bản cũ | Chặn sai/khóa vô thời hạn | shared/policy.py ký HMAC, agent/core.py verify version/expiry, ACL agent/local_store.py | Admin local có thể phá; test chữ ký sai/version lùi, 72h fail-open. |
| 4 | T — đổi tên exe hoặc sửa process target | Vượt app rule | agent/windows_apps.py tính SHA-256, agent/apps.py và enforcement recheck tiến trình | Tệp bị sửa thì hash mới; không kernel driver; test rename và race PID. |
| 5 | R — phụ huynh chối đã đổi luật | Khó giải quyết tranh chấp | server/audit.py:audit, server/migration21.py:audit_logs actor/role/time/IP/old/new | Audit trong SQLite không bất biến trước admin DB; test hành động và quyền xem. |
| 6 | I — lộ URL/tiêu đề/nội dung qua báo cáo | Xâm phạm đời tư trẻ | shared/events.py:Event chỉ 7 trường, eTLD+1; server/reports.py owner scope | DNS upstream thấy hostname; audit/request tự do có thể chứa thông tin do người dùng nhập; review API/log/backup. |
| 7 | I/E — parent A đoán child_id của parent B (IDOR) | Lộ báo cáo/đổi luật | server/access.py:own_child/own_device có owner_id trong SQL; server/security_routes.py:report_scope | Bất kỳ route mới đều phải dùng scope; test 2 parent và sibling. |
| 8 | E — CSRF/session cookie bị đánh cắp | Đổi luật, xóa dữ liệu | server/access.py:session_user kiểm CSRF và same-origin; cookie Secure/HttpOnly/Lax; logout server-side | XSS cùng origin vượt CSRF; kiểm escape DOM, headers và trình duyệt. |
| 9 | D — DNS flood/queue outbox làm đầy đĩa | Mất DNS, ngưng bảo vệ | agent/dns_proxy.py bounded threads; event batch tối đa 200; retention 90 ngày | Event queue offline chưa có quota cứng, cần thử stress/đĩa đầy. |
| 10 | T/D — **chính trẻ là người tấn công**: đổi DNS, bật DoH/VPN, boot USB, Safe Mode, kill service | Vượt luật, báo cáo thiếu | shared/web.py chặn endpoint/canary khi qua proxy; agent/dns_guard.py cảnh báo drift; service SCM Recovery; tray fail-stop | Không chặn VPN/DoT/IP trực tiếp/boot USB; cần quyền OS tách biệt, BIOS/BitLocker do gia đình quản lý. Không âm thầm giấu agent. |
| 11 | E — lợi dụng local API/tray để gỡ không có quyền | Mất giám sát ngoài ý muốn | scripts/uninstall_authorized.py và manage_service.py yêu cầu Administrator + mật khẩu phụ huynh qua server; revoke token/audit | Administrator có thể gỡ bằng sc.exe ngoài ứng dụng; quy trình hợp pháp không phải chống gỡ kiểu mã độc. |
| 12 | I/E — **lạm dụng thành stalkerware**: cài lén, theo dõi người khác hoặc gửi data bên thứ ba | Xâm phạm an toàn, quyền riêng tư | tray luôn hiện + thông báo/giải thích; event tối thiểu; role/owner; không có keylog/screenshot/remote shell | Chủ máy có quyền admin vẫn có thể cài trái phép; chỉ triển khai khi có quyền giám hộ và trẻ được giải thích, thu hồi consent/xóa khi phù hợp. Kiểm tra thực địa, không quảng bá là giám sát kín. |
| 13 | T/R — offline event replay sau yêu cầu xóa | Dữ liệu đã xóa xuất hiện lại | server/erasure.py:erase_child/require_ack, agent/core.py:check_erasure xóa outbox trước ACK, UNIQUE(device_id,idempotency_key) | Máy không trở lại mạng chưa thể xóa cache vật lý; backup riêng cần xóa. Test reconnect/replay. |
| 14 | D — khóa máy gây cản trở hỗ trợ khẩn cấp | Trẻ không liên hệ được | shared/web.py:SAFETY_DOMAINS immutable, tray hướng dẫn 111; LockWorkStation bình thường | Số 111 là điện thoại, không phải domain; cần thử thủ công cuộc gọi OS trên cấu hình thực tế. |
| 15 | S — lộ refresh token/khóa mã hóa | Mạo danh thiết bị, đọc cache | server/tokens.py:issue/revoke/rotate, shared/crypto.py AES-GCM/DPAPI; ProgramData DACL | Backup và process memory cần bảo vệ; không commit khóa, thử revoke/re-enroll. |

Không tuyên bố WFP, chặn truy cập IP trực tiếp hay chống quản trị viên nội bộ. DNS proxy chỉ xét query qua 127.0.0.1:53; cơ chế chặn DoH endpoint/canary không thay thế firewall/WFP. Mục tiêu lệnh khẩn <5s và lịch ≤5s cần đo native Windows.

## Checklist đối chiếu OWASP ASVS 5.0 (theo nhóm kiểm soát, không giả mạo mã điều khoản)

| Nhóm kiểm soát ASVS | Bằng chứng mã / test trong repo | Việc nhóm tự xác nhận |
|---|---|---|
| Authentication & credential lifecycle | server/security.py:hash_password, verify_password; server/security_routes.py:login, logout, create_user; tests/integration/security.py | Scrypt ≥10 ký tự, 5 lần sai khóa 15 phút, IP rate limit, logout vô hiệu session. |
| Session & CSRF | server/access.py:secure_cookie, session_user; server/security.py:same_origin; tests/integration/security.py | Secure/HttpOnly/SameSite=Lax, 12h, thử cross-site write. |
| Access control | server/access.py:own_child, own_device; server/security_routes.py:report_scope; tests/test_phase24.py | Cross-parent/child-view/admin, IDOR trong mọi SQL đọc và ghi. |
| Input validation & output encoding | shared/events.py:Event, shared/web.py:domain_name, server/reports.py:csv_bytes, dashboard/ JS | Chín type, URL/path/title bị từ chối, CSV formula injection và DOM escaping. |
| Cryptography & transport | shared/crypto.py, agent/tls.py, server/policies.py:policy_snapshot; scripts/create_certificate.py | AES-GCM key env/DPAPI; CA+SAN+pin TLS1.2+; HMAC/version, luân chuyển chứng chỉ. |
| Logging & privacy | server/audit.py:audit, server/migration21.py:audit_logs, shared/retention.py:cleanup, server/erasure.py | Bản ghi actor/IP/cũ/mới, 90 ngày, xóa cả agent; không log token/URL/path. |
| API/device protocol | server/security_routes.py:enroll, refresh, events; agent/core.py:check_erasure; tests/test_phase24.py | TTL mã 10 phút, rotating token, idempotency, tombstone trước sync. |
| Deployment & configuration | agent/local_store.py:protect_path, agent/service.py:run_service, scripts/manage_service.py | ACL/SCM recovery/service/tray trên Windows sạch, backup và quyền file. |

Nguồn tiêu chuẩn: [OWASP ASVS (bản stable 5.0.0)](https://owasp.org/projects/ASVS). Bảng là ánh xạ kiểm soát để kiểm thử, **không phải chứng nhận ASVS**.

# Gap Analysis — sau Chặng 2.4 + bộ test Giai đoạn 3

> Tài liệu của mốc trước. Kết quả hiện tại, tệp nộp và phần còn thiếu được cập nhật trong [biên bản đối chiếu](NGHIEM_THU.md).

Ngày cập nhật: 30/11/2026. **Chặng 2.4 và bộ test M3/M4 đã triển khai; chưa đo M4 trên Windows thật.** Kiểm toán gốc: [GAP_ANALYSIS_PHASE1.md](GAP_ANALYSIS_PHASE1.md). Báo cáo nghiệm thu, migration và giới hạn: [PHASE_2_1.md](PHASE_2_1.md). Nguồn: `DoAn_UD_QL_SD_PC_TreEm.docx` (mục 2, 4, 5, 6, 8), nhánh `feat/ogk-upgrade` commit `569986c` và các thay đổi chặng 2.4 cục bộ; chưa push các thay đổi này. Chưa chạy tác vụ native trên Windows. Mã hiện dùng nhãn **MMT / Đồng Hành**; OGK trong đặc tả là tên kiến trúc đích.

**Quy ước:** **[Đạt]** = mã hiện thực đúng ý chính, không đồng nghĩa đã chứng minh chỉ tiêu hiệu năng trên Windows; **[Thiếu]** = chưa có; **[Chưa chuẩn]** = có một phần nhưng không đạt nghiệm thu; **[Vi phạm nguyên tắc]** = hành vi hiện tại mâu thuẫn NT1–NT6 hoặc danh mục cấm. Một hàng có thể gộp các điều kiện liên quan nhưng ghi rõ phần đạt và chưa đạt. Đường dẫn là bằng chứng trực tiếp trong repo, không lấy phần trăm 79/100 của rubric cũ làm kết quả cho đặc tả mới.

## Kiến trúc và giao thức — mục 4

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Service Windows LocalSystem, pywin32/psutil, tự phục hồi SCM | **[Đạt]** | `agent/service.py` chạy SCM LocalSystem; `scripts/manage_service.py` cài/gỡ, Recovery Options; `agent/requirements.txt` có pywin32/psutil. Chưa chạy installer native Windows. |
| Tray user session, thông báo lúc khởi động, không có icon thì tự dừng | **[Đạt]** | `agent/tray.py` có icon, thông báo và màn giải thích cho trẻ; `agent/tray_gate.py` fail-stop khi thiếu icon/heartbeat >3 giây. Cần nghiệm thu native Windows. |
| IPC named pipe hoặc HTTP loopback có local token giữa service ↔ tray | **[Đạt]** | `agent/ipc.py` chỉ bind 127.0.0.1, giới hạn 4096 byte, token ngẫu nhiên theo phiên, payload cố định; độc lập API ngoài. |
| SQLite cache tại ProgramData, ACL SYSTEM/Administrators | **[Đạt]** | `agent/local_store.py` dùng `%ProgramData%\OGK-Agent`, DACL SYSTEM/Admin và kế thừa WAL/SHM, override env cho test; ACL mới kiểm tra mock Linux. |
| Enrollment mã 8 ký tự, TTL 10 phút, chống dùng lại | **[Đạt]** | `server/security_routes.py`: mã 8 hex, TTL 600s, lưu hash; payload retry được ràng buộc chính xác, response retry AES-GCM. Mã đã dùng không nhận payload khác. Tests HTTP 2.1 kiểm tra cả hết hạn và retry. |
| Fingerprint, server cấp device_id và access/refresh token; bằng chứng đồng ý | **[Đạt]** | **Nền 2.1:** server cấp ID/access 900s/refresh xoay vòng; fingerprint là định danh ngẫu nhiên của cài đặt, không hardware serial. Consent receipt lưu phạm vi, hai mốc đồng ý, phiên bản thông báo và căn cứ pháp lý. Quyền giám hộ/tuổi mới là tự khai, không tuyên bố đã xác minh pháp lý ngoài đời. |
| Heartbeat 60 giây, gửi policy_version và giờ server | **[Đạt]** | `agent/main.py` nhịp 60s, gửi trạng thái/usage/version/giờ máy; `server/main.py` trả version/giờ server. `agent/core.py` chỉ GET policy khi version lệch và verify HMAC trước ghi; `agent/clock_guard.py` neo monotonic; server tăng version mỗi 24h để gia hạn lease HMAC 72h khi online. |
| WebSocket lệnh khẩn dưới 5 giây | **[Chưa chuẩn]** | `server/push.py`, `agent/push.py`, `agent/enforcement.py`: lock trực tiếp không đợi 30s, add_time/unlock 15 phút + ACK; HTTPS/WSS integration xác nhận <5s. Windows native/latency M4 còn phải đo; mở khóa là cho dùng lại theo policy, không cưỡng bức mở khóa phiên OS. |
| Offline queue, idempotency_key cho **event**, không đếm đôi | **[Đạt]** | `agent/core.py:event_outbox` mã hóa 7 trường đã validate; `POST /api/agent/events/batch` ACK từng UUID, retry không đếm đôi. Collector sinh đủ 9 type trong các luồng app/DNS/quota/lock/request/grant; không thu URL/path/title. Giới hạn gửi 200 event mỗi batch, backlog lâu ngày cần giám sát. |
| Chính sách hết hạn sau N ngày offline | **[Đạt]** | Policy HMAC hết hạn 72h; `agent/clock_guard.py` chống lùi giờ sau heartbeat, `agent/core.py` fail-open quota/chặn, dashboard và child thấy cảnh báo. Tray mất thì fail-stop; ngoại lệ DNS NT6 đứng trên mọi policy. Reboot offline làm policy fail-open cho đến khi có giờ server tin cậy. |

## F1 — Thời gian

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Quota ngày thường và cuối tuần riêng | **[Đạt]** | `server/database.py` migration additive 0.6 từ daily_seconds; `server/policies.py`, `server/main.py`, `agent/core.py` chọn quota theo ngày Việt Nam; dashboard có hai ô nhập riêng. |
| Lịch 7×48, khóa ngoài giờ trong 5 giây | **[Chưa chuẩn]** | `mmt_rules.py` kiểm tra 336 ô 30 phút; dashboard có lưới 7×48 và chuyển lịch cũ; `agent/enforcement.py` bỏ chờ 30s, deadline 3s sau Tray xác nhận. Unit test ≤5s; chưa đo end-to-end native Windows nên không cam kết ngưỡng tuyệt đối. |
| Không tính lock screen/idle >5 phút; ±30 giây/giờ | **[Chưa chuẩn]** | WTS lock và monotonic ActivityClock đã có; mặc định `MMT_IDLE_SECONDS=300` trong service/Tray/Agent. Cần đo sai số ±30s/h trên Windows thật (M4/M5). |
| Cảnh báo 10–5–1 phút và ân hạn 60 giây | **[Đạt]** | `agent/enforcement.py` gửi ba mốc cho Tray, sau hết quota chờ 60s từ khi popup được xác nhận; unit test cả ba mốc và grace. |
| Chống lùi đồng hồ 3 giờ và ghi sự kiện | **[Đạt]** | `agent/clock_guard.py` neo giờ server vào monotonic ở mỗi heartbeat; `agent/core.py` dùng ngày đáng tin cho quota/usage/request, phát hiện lệch và ghi `clock_anomaly` local. Test lùi 3h không tăng quota; vẫn cần thử reboot/hardware clock native. |
| Nên có quota theo nhóm app | **[Đạt]** | `mmt_family.py:FamilyPolicy.group_limits`, `agent/apps.py:AppTracker.snapshot`, `server/family.py`. Cần kiểm tra nghiệm thu hai bộ đếm độc lập Windows. |

## F2 — App và web

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Tên process + SHA-256 EXE, đổi tên vẫn bắt | **[Chưa chuẩn]** | `agent/apps.py` đối chiếu tên tiến trình hoặc SHA-256, rename còn cùng hash vẫn nhận; `agent/windows_apps.py` xác minh lại PID/hash trước đóng, guard app hệ thống. Test giả lập rename và hash file; cần chạy native Windows. |
| Chặn app kèm thông báo lý do và người đặt luật | **[Đạt]** | `agent/enforcement.py` truyền lý do và actor policy vào Tray trước khi đóng; 30s nhắc lưu bài cho app vẫn giữ. Test state machine; native popup cần nghiệm thu. |
| DNS `127.0.0.1:53`, domain + subdomain | **[Chưa chuẩn]** | `agent/dns_proxy.py`, `agent/main.py`: UDP/TCP 127.0.0.1:53, env port cho test; suffix chặn cả subdomain, IPC đẩy notice. Chưa tự cấu hình adapter DNS Windows hoặc ngăn browser DoH, nên chưa bảo đảm mọi truy vấn OS đi qua proxy. |
| 6 nhóm, ≥200 tên miền an toàn, default 6–11 tuổi | **[Đạt]** | `mmt_web.py` đúng 6 nhóm, 240 hostname trung tính `.example`, default web policy cho 6–11 tuổi; không có miền người lớn/độc hại thật. Dataset mô phỏng để demo/test, không thể đại diện phân loại Internet thực. |
| SafeSearch DNS | **[Chưa chuẩn]** | Default policy 6–11 bật SafeSearch, DNS rewrites Google/Bing/DuckDuckGo. Chưa tự cấu hình adapter OS/DoH, nên không thể bảo đảm cưỡng chế ở browser dùng DNS riêng. |
| Nên có DoH endpoint + canary NXDOMAIN | **[Chưa chuẩn]** | `mmt_web.py` trả block/NXDOMAIN canary `use-application-dns.net` và 5 endpoint DoH phổ biến nếu truy vấn đi qua proxy. Browser dùng DoH trực tiếp, VPN hoặc IP resolver vẫn có thể vượt; chưa có WFP/firewall. |
| Nên có phát hiện/ngăn đổi DNS thủ công | **[Chưa chuẩn]** | `agent/dns_guard.py` đọc cấu hình IPv4 adapter Windows mỗi sync, ghi cảnh báo và báo server/trẻ khi khác 127.0.0.1. Không tự sửa adapter, chưa kiểm tra IPv6/VPN native. |
| Tính minh bạch khi chặn web (NT4) | **[Đạt]** | NXDOMAIN đồng thời gọi `Bridge.web_blocked` để Tray hiển thị eTLD+1, lý do, actor và nút báo chặn nhầm; test IPC/DNS. Điều kiện: truy vấn phải đi qua proxy và Tray icon hiện; cần nghiệm thu Windows native. |

## F3 — Báo cáo và minh bạch

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Event **chỉ** `ts, device_id, child_id, type, subject, duration_sec, policy_id`; 9 type; subject app/eTLD+1 | **[Đạt]** | **Phạm vi server/shared 2.1:** `ogk_events.py` khóa 7 trường/9 type, delivery giữ UUID riêng; SQL thêm đúng 1 cột metadata idempotency. Subject app basename hoặc eTLD+1 từ PSL offline; URL/path/title/extra bị từ chối. `events.subject` mã hóa, API report chỉ xuất 7 trường. Xóa exe_path legacy server/agent, heartbeat mới từ chối exe_path. Dữ liệu operational/audit/request tách riêng, không lách bằng nhét nội dung vào subject. Chặng 2.4 thêm collector/queue và báo cáo từ cùng nguồn; native Windows chưa nghiệm thu. |
| Báo cáo phụ huynh ngày/tuần, top 10 app/domain, block count, requests | **[Đạt]** | `server/reports.py` owner-filtered SQL cùng nguồn `/api/reports/summary`, dashboard chart ngày/tuần, top 10 app/domain, lượt chặn và yêu cầu web/time; dữ liệu domain event encrypted. CSV/PDF chia cùng truy vấn. |
| Trẻ xem “Hôm nay em đã dùng gì”, cùng dữ liệu và audit | **[Đạt]** | `server/reports.py` dùng chung summary cho parent/child-view, heartbeat đẩy báo cáo/audit giới hạn child vào cache mã hóa agent; `dashboard/child.js` và child-view hiển thị thân thiện, IP audit bị ẩn. |
| Retention 90 ngày, auto-clean server + cache | **[Đạt]** | `mmt_retention.py` cutoff 90 ngày ở startup/mỗi giờ cho usage, request, event, audit và app hết hạn; local outbox/event queue cũng dọn. Giữ identity/consent cần thiết khi còn ghép; backup ngoại tuyến do nhóm tạo cần xóa riêng. |
| Nút xóa toàn bộ dữ liệu trẻ server + agent cache | **[Chưa chuẩn]** | `server/erasure.py` xóa telemetry/profile và lập tombstone cho từng thiết bị; server từ chối mọi upload đến khi agent xóa cache/outbox trước và ACK, rồi thu hồi token, buộc ghép/consent lại. Offline mãi thì ACK và xóa vật lý trên máy chưa xảy ra; backup ngoại tuyến cần xử lý riêng. |
| `PRIVACY.md` bảng mục đích và bản trẻ đọc | **[Thiếu]** | Không có file theo mục 8; dự kiến Giai đoạn 4, đồng thời bản giải thích phải có trong UI trước lúc đo. |
| Nên có xuất CSV/PDF | **[Đạt]** | `/api/reports/export` dùng cùng owner-scoped summary; CSV UTF-8 có chặn công thức, PDF 1 trang không cần thư viện ngoài; `dashboard/parent.js` tải tuần. PDF chữ Việt bỏ dấu do font chuẩn. |

## F4 — Quản trị và sync

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| 1 parent : n children : m devices | **[Đạt]** | `server/migration21.py`: users/children/devices có FK, owner_id và trigger kiểm tra liên kết; không auth bằng account id=1. Migration mỗi device cũ vào một hồ sơ trẻ riêng, không tự gộp vì trùng tên. Một child mới ghép được nhiều device; kiểm thử hai parent/hai child/nhiều device. |
| Chính sách áp dụng trong 60 giây | **[Chưa chuẩn]** | 2.1 đã có policy version/HMAC và agent verify; heartbeat 60s + WS wake khi đổi policy; chưa đo độ trễ end-to-end Windows và fallback khi WS mất, thuộc Giai đoạn 3. |
| Policy version + HMAC/chữ ký verify agent | **[Đạt]** | `server/policies.py` tăng version trong cùng transaction; `ogk_policy.py` HMAC-SHA256 canonical, bind device/policy_id, kiểm tra version và expiry; `agent/core.py` verify trước ghi cache, lưu mốc cao nhất có mã hóa, verify cả khi restart. Khóa từng thiết bị được cấp trong enrollment; HMAC không chống được kẻ có quyền đọc khóa trong tiến trình agent. |
| Audit ai, lúc nào, IP, cũ/mới; trẻ xem được | **[Đạt]** | `server/audit.py` lưu actor/role/timestamp/IP/action/old_value/new_value; IP và cũ/mới AES-GCM, owner-filtered API parent/child. Audit 0.6 giữ provenance legacy-unknown thay vì bịa actor/IP. UI parent hiển thị cũ/mới; child-view có nhật ký đọc. |
| Nên có gỡ hợp pháp bằng mật khẩu phụ huynh | **[Chưa chuẩn]** | `scripts/uninstall_authorized.py` và lệnh `scripts/manage_service.py uninstall` yêu cầu Administrator và mật khẩu qua local API → server verify (khóa 15 phút sau 5 sai), revoke token/audit, dừng/gỡ SCM và xóa ProgramData. Test HTTPS auth/revoke; chưa chạy installer/uninstaller Windows thật. |

## F5 — Bảo mật

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Argon2id/scrypt, ≥10 ký tự, khóa 15p sau 5 lần sai, IP rate limit | **[Đạt]** | `server/security.py`: scrypt N=2^17,r=8,p=1, salt ngẫu nhiên; mật khẩu mới ≥10; `users.failed_attempts/locked_until` khóa 900s sau 5 sai, bền qua restart; IP 10/phút. PBKDF2 chỉ verify legacy để nâng cấp khi login; mật khẩu cũ <10 phải đổi trước cấp session. |
| Cookie HttpOnly, Secure, SameSite=Lax, 12h, logout server-side, CSRF | **[Đạt]** | `server/access.py`/`security_routes.py`: HttpOnly, Secure mặc định, SameSite=Lax, TTL43200s; opaque token hash server, logout xóa session; preauth CSRF cho setup/login và CSRF+Origin cho mọi browser write. Chỉ OGK_DEV_INSECURE_COOKIE=1 + HTTP + host/client loopback mới tắt Secure; launcher demo đặt rõ biến này. |
| TLS1.2+ và certificate pinning | **[Đạt]** | `agent/tls.py`: CA/hostname, TLS ≥1.2, pin SHA-256 leaf trên chính socket HTTPS/WSS trước token; thiếu/sai pin bị từ chối. `scripts/create_certificate.py` in pin; HTTP chỉ loopback. Test TLS thật đã pass; native Windows chưa thử. |
| Device access 15p + refresh + revocation | **[Đạt]** | `server/tokens.py`: access900s, refresh30 ngày xoay vòng; hash lưu DB, reuse thu hồi cả family; gỡ thiết bị thu hồi mọi token và WSS kiểm tra lại quyền. Agent đã tích hợp refresh. Refresh mất response có thể cần ghép lại, không tự bỏ cơ chế phát hiện reuse. |
| AES-GCM trường nhạy cảm, key từ env/DPAPI | **[Đạt]** | `ogk_crypto.py`: AES-256-GCM, nonce12 byte ngẫu nhiên, AAD từng hàng/trường. Server key OGK_MASTER_KEY; launcher Windows bọc key bằng DPAPI, agent AES key từng record bọc DPAPI user identity. Linux demo dùng OGK_AGENT_KEY. Sai/mất key không đọc DB; native DPAPI chưa chạy trong môi trường Linux. |
| RBAC parent/child-view/admin; ownership ở query | **[Đạt]** | `server/access.py`: role gates và owner_id ngay trong SQL đọc/ghi; parent chỉ gia đình mình; child-view chỉ hồ sơ mình, chỉ đọc; admin quản lý user, không tự xem báo cáo trẻ. Kiểm thử truy cập chéo trên policy, child, request, command, audit, event, revoke. |
| Tài khoản trẻ không phải admin; ACL cache | **[Chưa chuẩn]** | Đã khóa DB trong ProgramData và code service trong Program Files, user chỉ đọc/chạy. Chưa thiết lập/kiểm tra tài khoản trẻ không phải admin và ACL trên máy Windows thật. |
| STRIDE ≥8 và phạm vi không lạm dụng | **[Chưa chuẩn]** | `docs/NETWORK_DNS.md`, `docs/ARCHITECTURE.md` có giới hạn kỹ thuật; chưa có `THREATMODEL.md`, checklist ASVS, kịch bản trẻ tấn công/stalkerware. |

## NT1–NT6 và danh mục cấm

| Nguyên tắc | Trạng thái | Bằng chứng và điểm chặn triển khai |
|---|---|---|
| NT1 tray/khởi động/màn giải thích dễ hiểu; fail-stop | **[Đạt]** | `agent/tray.py` có icon, thông báo, màn chữ đơn giản; `agent/core.py`, `enforcement.py`, `tray_gate.py` dừng đo và thực thi khi mất tray. Test Linux xanh; native tray cần xác nhận. |
| NT2 dữ liệu tối thiểu, 7 trường và chỉ app/eTLD+1 | **[Đạt]** | `ogk_events.py` khóa 7 trường/9 type; `agent/core.py` lưu queue đã mã hóa và gửi batch UUID, DNS/app/control chỉ sinh subject app basename hoặc eTLD+1. Operational usage/outbox tách bảng để giữ bộ đếm cũ; không lưu URL/title/keylog/screenshot. |
| NT3 xin giờ và báo chặn nhầm, log/phản hồi | **[Đạt]** | Parent nhập phản hồi tối đa 500 ký tự cho time/web/app; `requests.feedback` AES-GCM server, agent/Tray/child UI hiện lời nhắn và trạng thái. Có integration HTTPS kiểm tra duyệt và đồng bộ. |
| NT4 app/web hiện lý do + ai đặt luật | **[Chưa chuẩn]** | App và DNS proxy đều có notice nêu lý do/actor trong Tray; browser dùng DoH/DNS khác không đi qua proxy nên không thể hiển thị lý do cho các lượt chặn ngoài đường đi này. |
| NT5 trẻ xem cùng báo cáo + audit | **[Đạt]** | Parent, child-view và child local dùng `server/reports.py` theo owner/child SQL; audit child cùng dữ liệu nhưng ẩn IP; test luồng báo cáo và xóa. |
| NT6 miễn chặn vĩnh viễn trường/111/cứu hộ, cuộc gọi OS | **[Đạt]** | `mmt_web.py:SAFETY_DOMAINS` là frozenset ưu tiên trước policy, validator không cho chặn cổng trường/cổng nhà nước; Tray + child UI hiện cách gọi 111. Agent chỉ lock phiên Windows, không sửa API cuộc gọi OS. Cổng trường trong code là ví dụ đã xác minh; cần cấu hình thêm cổng trường cụ thể khi triển khai. |
| Danh mục cấm | **[Đạt]** | Code đã đọc không có keylogger, screenshot, đọc nội dung, ẩn tiến trình, remote shell hoặc gửi analytics bên thứ ba; upstream DNS bình thường vẫn thấy domain được forward. Chỉ dùng miền công khai an toàn và `.example` trung tính ở dataset/test mới. |

## Tệp giao nộp — mục 8

| Tệp/thư mục | Trạng thái | Hiện trạng |
|---|---|---|
| `/agent` + requirements + service install | **[Đạt]** | Có `agent/requirements.txt`, service/tray/IPC/ProgramData ACL, installer SCM. Chưa nghiệm thu installer native Windows. |
| `/server` + migrations + seed | **[Đạt]** | Có `server/requirements.txt`, migration tương thích DB0.6, CLI bootstrap không nhận mật khẩu qua argv; `scripts/seed_demo.py` tạo dữ liệu mẫu idempotent, không tạo token/consent giả. |
| `/dashboard` responsive + child UI | **[Chưa chuẩn]** | Parent/child responsive có top 10, phản hồi, xóa, xuất và audit; DOM test chạy, chưa kiểm tra layout trên điện thoại thật. |
| `/tests` ≥15 unit + ≥5 integration, 50 domain | **[Chưa chuẩn]** | 163 pytest + 67 subtest, >5 integration HTTPS/WSS và bộ đúng 50 miền trung tính (20 giáo dục, 30 cần chặn: 100%/0% trên fixture); `scripts/benchmark_m4.py` xuất CSV/Markdown ≥30 mẫu. Chưa có phép đo M4/Windows native và một số M1–M6 end-to-end. |
| `/docs/BaoCao.docx` 20–30 trang | **[Thiếu]** | Chưa có. |
| `/docs/BaoCaoKyThuatMang.pdf` M1–M6 | **[Thiếu]** | Có tài liệu M1/M2 rời, chưa PDF M1–M6 và số đo M4/M5. |
| `/docs/PRIVACY.md`, `THREATMODEL.md`, `AI_USAGE.md` | **[Thiếu]** | Dự kiến Giai đoạn 4. |
| `/demo/video.mp4` 5–7 phút | **[Thiếu]** | Chưa có; cần nhóm quay/chọn tỷ lệ đóng góp và tài liệu đầu vào. |
| `/README.md` cài trong 15 phút Windows sạch | **[Chưa chuẩn]** | README hiện chưa hướng dẫn cài service/CA/pin theo 2.2, tài khoản demo và nghiệm thu Windows sạch; cập nhật ở Giai đoạn 4. |

## Chốt pháp lý và phạm vi

File đặc tả yêu cầu viện dẫn Nghị định 13/2023/NĐ-CP như điểm ghi nhận đồng ý. **Đến ngày đối chiếu, Nghị định 13 đã hết hiệu lực từ 01/01/2026 theo Điều 42 Nghị định 356/2025/NĐ-CP.** Luật 91/2025/QH15 có hiệu lực cùng ngày; Điều 24 có quy định riêng về dữ liệu trẻ em. Vẫn trình bày sự liên hệ với NĐ 13 để đáp ứng rubric lịch sử, nhưng triển khai/diễn giải pháp lý hiện hành phải đối chiếu Luật 91 và NĐ 356. Mã ghép 8 ký tự tự nó không chứng minh quan hệ giám hộ, độ tuổi, phạm vi đồng ý hay đồng ý của trẻ trong trường hợp pháp luật yêu cầu. Nguồn: [NĐ 356, Điều 42](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/01/356-nd.signed.pdf), [Luật 91, Điều 24](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/7/91qh.signed.pdf), [NĐ 13 cũ, Điều 20](https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/4/13nd.signed.pdf).

### Bốn chặng của Giai đoạn 2

| Chặng | Phạm vi | Trạng thái / điều kiện chuyển |
|---|---|---|
| 2.1 | Dữ liệu, event contract, ownership/RBAC, sessions/CSRF, enrollment/consent/token, HMAC/AES/audit, migration | Đã duyệt. |
| 2.2 | Service/tray fail-stop, IPC token, ProgramData ACL, TLS1.2+/pinning | Đã duyệt. |
| 2.3 | F1, F2, heartbeat60/WS, NT3–NT4–NT6 | Đã triển khai và test tự động; dừng chờ duyệt 2.4. Native Windows/DNS adapter và phần F3 còn là khoảng trống rõ ở các hàng phía trên. |
| 2.4 | Báo cáo/xóa/DoH/DNS drift/export/uninstall, 50 miền, script M4 | Đã triển khai và chạy test Linux; Windows native/điện thoại/M4 cần nhóm đo để nghiệm thu. |

Bộ test 50 miền và script M4 đã có, nhưng chưa thay thế phép đo M1–M6 native Windows của nhóm. NT1 cần nghiệm thu icon/service trên Windows thật; NT6 tuyệt đối vẫn là điều kiện trước khi coi bản agent phù hợp dùng với trẻ thật. Không diễn giải fail-open là bỏ qua các ngoại lệ an toàn. Không công bố điểm phần trăm của toàn bộ đồ án từ số lượng test.

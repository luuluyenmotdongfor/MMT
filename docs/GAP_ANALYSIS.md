# Gap Analysis — sau Chặng 2.1 (0.7.0)

Ngày cập nhật: 30/11/2026. **Chặng 2.1 đã triển khai; dừng chờ duyệt 2.2.** Kiểm toán gốc: [GAP_ANALYSIS_PHASE1.md](GAP_ANALYSIS_PHASE1.md). Báo cáo nghiệm thu, migration và giới hạn: [PHASE_2_1.md](PHASE_2_1.md). Nguồn: `DoAn_UD_QL_SD_PC_TreEm.docx` (mục 2, 4, 5, 6, 8), nền commit `14b7a41` của repo MMT cùng các thay đổi cục bộ 0.7.0; chưa push GitHub. Chưa chạy tác vụ native trên Windows. Mã hiện dùng nhãn **MMT / Đồng Hành**; OGK trong đặc tả là tên kiến trúc đích.

**Quy ước:** **[Đạt]** = mã hiện thực đúng ý chính, không đồng nghĩa đã chứng minh chỉ tiêu hiệu năng trên Windows; **[Thiếu]** = chưa có; **[Chưa chuẩn]** = có một phần nhưng không đạt nghiệm thu; **[Vi phạm nguyên tắc]** = hành vi hiện tại mâu thuẫn NT1–NT6 hoặc danh mục cấm. Một hàng có thể gộp các điều kiện liên quan nhưng ghi rõ phần đạt và chưa đạt. Đường dẫn là bằng chứng trực tiếp trong repo, không lấy phần trăm 79/100 của rubric cũ làm kết quả cho đặc tả mới.

## Kiến trúc và giao thức — mục 4

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Service Windows LocalSystem, pywin32/psutil, tự phục hồi SCM | **[Thiếu]** | `agent/main.py` chạy FastAPI trong user session; `agent/windows_activity.py` cố ý từ chối Session 0; `requirements.txt` thiếu pywin32. Tách service, helper UI và quy trình khởi động/phục hồi. |
| Tray user session, thông báo lúc khởi động, không có icon thì tự dừng | **[Vi phạm nguyên tắc]** | `agent/notice.py` là popup Tk cho cảnh báo; `dashboard/child.html` là trang mở thủ công. Không có tray/watchdog icon. NT1 là gate an toàn trước khi thu thập/thực thi. |
| IPC named pipe hoặc HTTP loopback có local token giữa service ↔ tray | **[Thiếu]** | `agent/main.py` có HTTP `127.0.0.1:8765` và CSRF cấp qua `GET /api/state`; không có service/tray và chưa tách token/ACL theo phiên. |
| SQLite cache tại ProgramData, ACL SYSTEM/Administrators | **[Chưa chuẩn]** | `agent/core.py`, `mmt_common.py`, `agent/main.py`: SQLite WAL + outbox có thật, nhưng đặt tại `data/agent-windows.sqlite3` dưới repo, chưa quản ACL. |
| Enrollment mã 8 ký tự, TTL 10 phút, chống dùng lại | **[Đạt]** | `server/security_routes.py`: mã 8 hex, TTL 600s, lưu hash; payload retry được ràng buộc chính xác, response retry AES-GCM. Mã đã dùng không nhận payload khác. Tests HTTP 2.1 kiểm tra cả hết hạn và retry. |
| Fingerprint, server cấp device_id và access/refresh token; bằng chứng đồng ý | **[Đạt]** | **Nền 2.1:** server cấp ID/access 900s/refresh xoay vòng; fingerprint là định danh ngẫu nhiên của cài đặt, không hardware serial. Consent receipt lưu phạm vi, hai mốc đồng ý, phiên bản thông báo và căn cứ pháp lý. Quyền giám hộ/tuổi mới là tự khai, không tuyên bố đã xác minh pháp lý ngoài đời. |
| Heartbeat 60 giây, gửi policy_version và giờ server | **[Chưa chuẩn]** | `server/policies.py` đã có version/HMAC/expiry; heartbeat có server_time. Vẫn poll 5 giây và chưa neo monotonic vào giờ server; hoàn thiện 2.2. |
| WebSocket lệnh khẩn dưới 5 giây | **[Chưa chuẩn]** | `agent/push.py`, `server/push.py` đánh thức HTTP sync, fallback 5 giây; `agent/enforcement.py` bắt buộc popup **30 giây** trước native lock. Chưa có phép đo end-to-end và lệnh mở/cộng 15 phút dưới 5 giây. |
| Offline queue, idempotency_key cho **event**, không đếm đôi | **[Chưa chuẩn]** | **2.1:** `events` + `POST /api/agent/events/batch`, UNIQUE(device_id,idempotency_key), retry cùng nội dung trả duplicate; khác nội dung 409 và rollback cả batch. Queue/phát sinh đủ 9 loại event tại agent chưa nối vào bộ thu thập, thuộc 2.3; outbox legacy/MAX usage giữ hoạt động. |
| Chính sách hết hạn sau N ngày offline | **[Chưa chuẩn]** | **Đã chốt và có nền 2.1:** signed expires_at = 72h, agent bỏ chặn/quota khi hết hạn, UI hai phía có cảnh báo. Chống chỉnh giờ để không kéo dài expiry, tray fail-stop và NT6 bất biến còn ở 2.2/2.3; không coi cơ chế hiện tại đã chống bypass đầy đủ. |

## F1 — Thời gian

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Quota ngày thường và cuối tuần riêng | **[Chưa chuẩn]** | `devices.daily_seconds` trong `server/database.py` là một quota; `mmt_family.py:PRESETS` chỉ mức theo tuổi. Thêm weekday/weekend và migration. |
| Lịch 7×48, khóa ngoài giờ trong 5 giây | **[Chưa chuẩn]** | `mmt_rules.py:Schedule` dùng tối đa 14 khoảng theo phút, không ma trận 336 ô; `Enforcer.WARNING_SECONDS=30` nên không đạt 5 giây. Chọn ngữ nghĩa lịch khác quota và thiết kế cảnh báo trước mốc hết giờ. |
| Không tính lock screen/idle >5 phút; ±30 giây/giờ | **[Chưa chuẩn]** | `agent/windows_activity.py` kiểm tra WTS và idle, `ActivityClock` dùng uptime/awake monotonic, **mặc định idle 60 giây** ở `agent/main.py`; chưa đo sai số trên Windows. |
| Cảnh báo 10–5–1 phút và ân hạn 60 giây | **[Chưa chuẩn]** | `dashboard/child.js` chỉ có banner khi ≤600s, không có mốc 5/1; `agent/enforcement.py` nhắc 30 giây. |
| Chống lùi đồng hồ 3 giờ và ghi sự kiện | **[Chưa chuẩn]** | `ActivityClock` tính khoảng monotonic; `today()` và các deadline vẫn phụ thuộc giờ hệ thống; server trả giờ nhưng agent chưa kiểm tra hay ghi clock-change event. |
| Nên có quota theo nhóm app | **[Đạt]** | `mmt_family.py:FamilyPolicy.group_limits`, `agent/apps.py:AppTracker.snapshot`, `server/family.py`. Cần kiểm tra nghiệm thu hai bộ đếm độc lập Windows. |

## F2 — App và web

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Tên process + SHA-256 EXE, đổi tên vẫn bắt | **[Chưa chuẩn]** | `agent/windows_apps.py:FileHashes` dùng SHA-256, rule khóa bằng `app_id` hash; `name` chỉ hiển thị, không đối chiếu phối hợp/tùy trường hợp. Các process bảo vệ không bị đóng; cần nghiệm thu đổi tên trên Windows. |
| Chặn app kèm thông báo lý do và người đặt luật | **[Chưa chuẩn]** | `agent/enforcement.py:show_pending` hiện lý do và cảnh báo, `WindowsApplications.close` kiểm tra lại PID/hash; chưa gắn actor của rule, có 30 giây trì hoãn và có thể mất dữ liệu chưa lưu. |
| DNS `127.0.0.1:53`, domain + subdomain | **[Chưa chuẩn]** | `agent/dns_proxy.py` xử lý UDP/TCP và `mmt_web.py:matches` dùng suffix chính xác; mặc định **5353**, không cấu hình DNS OS; trình duyệt thường không đi qua proxy. |
| 6 nhóm, ≥200 tên miền an toàn, default 6–11 tuổi | **[Chưa chuẩn]** | `mmt_web.py:CATEGORY_NAMES` có 5 nhóm khác rubric và nhập tay, không có dataset; preset 6–8 và 9–11 cho **thời gian/app**, không có default web 6–11. Không dùng miền người lớn/độc hại thật trong dataset/test. |
| SafeSearch DNS | **[Chưa chuẩn]** | `mmt_web.py:safe_target`, `agent/dns_proxy.py` xử lý Google khi `enabled` và `safe_search` bật; chưa có mặc định cưỡng chế, chưa chứng minh OS/browser dùng proxy cổng 53. |
| Nên có DoH endpoint + canary NXDOMAIN | **[Thiếu]** | Không có chính sách DoH/canary; proxy hiện không nhìn thấy truy vấn vượt DNS OS/VPN. |
| Nên có phát hiện/ngăn đổi DNS thủ công | **[Thiếu]** | `agent/dns_proxy.py` ghi rõ không đổi DNS OS. Đề xuất phát hiện cấu hình lệch, trình bày giới hạn quyền admin và phương án khôi phục; không tự sửa âm thầm. |
| Tính minh bạch khi chặn web (NT4) | **[Vi phạm nguyên tắc]** | `DNSProxy.answer()` trả NXDOMAIN im lặng; không có popup/phản hồi lý do, actor hoặc nút báo chặn nhầm. Không thể suy ra browser sẽ hiện lý do từ NXDOMAIN. |

## F3 — Báo cáo và minh bạch

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Event **chỉ** `ts, device_id, child_id, type, subject, duration_sec, policy_id`; 9 type; subject app/eTLD+1 | **[Đạt]** | **Phạm vi server/shared 2.1:** `ogk_events.py` khóa 7 trường/9 type, delivery giữ UUID riêng; SQL thêm đúng 1 cột metadata idempotency. Subject app basename hoặc eTLD+1 từ PSL offline; URL/path/title/extra bị từ chối. `events.subject` mã hóa, API report chỉ xuất 7 trường. Xóa exe_path legacy server/agent, heartbeat mới từ chối exe_path. Dữ liệu operational/audit/request tách riêng, không lách bằng nhét nội dung vào subject. Collector/report F3 đầy đủ còn ở 2.3. |
| Báo cáo phụ huynh ngày/tuần, top 10 app/domain, block count, requests | **[Chưa chuẩn]** | `server/main.py:overview` có tuần, usage/app inventory, requests; `dashboard/parent.js` có biểu diễn, thiếu top domain, block count và phân tích event chuẩn. |
| Trẻ xem “Hôm nay em đã dùng gì”, cùng dữ liệu và audit | **[Chưa chuẩn]** | **2.1:** child-view đọc cùng `/api/reports/events` với parent, giới hạn một child ở SQL; `/api/child/audit` đọc audit cùng owner/child, che IP. Có UI đọc cơ bản khi đăng nhập child-view. Chưa nối đủ collector, dashboard thống kê mới và UI trẻ local; hoàn thiện 2.3. |
| Retention 90 ngày, auto-clean server + cache | **[Chưa chuẩn]** | `mmt_retention.py` cleanup lúc start/mỗi giờ nhưng chỉ **30 ngày**; profile/policy/backups giữ lại, không có deletion orchestration. |
| Nút xóa toàn bộ dữ liệu trẻ server + agent cache | **[Thiếu]** | Không có API/UI hoặc tombstone đồng bộ; cần xử lý cả backup/pending offline để tránh nạp lại dữ liệu đã xóa. |
| `PRIVACY.md` bảng mục đích và bản trẻ đọc | **[Thiếu]** | Không có file theo mục 8; dự kiến Giai đoạn 4, đồng thời bản giải thích phải có trong UI trước lúc đo. |
| Nên có xuất CSV/PDF | **[Thiếu]** | Không có export. |

## F4 — Quản trị và sync

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| 1 parent : n children : m devices | **[Đạt]** | `server/migration21.py`: users/children/devices có FK, owner_id và trigger kiểm tra liên kết; không auth bằng account id=1. Migration mỗi device cũ vào một hồ sơ trẻ riêng, không tự gộp vì trùng tên. Một child mới ghép được nhiều device; kiểm thử hai parent/hai child/nhiều device. |
| Chính sách áp dụng trong 60 giây | **[Chưa chuẩn]** | 2.1 đã có policy version/HMAC và agent verify; giữ HTTP 5s + WS wake. Chỉ tiêu latency end-to-end trên Windows chưa đo, thuộc 2.2 và Giai đoạn 3. |
| Policy version + HMAC/chữ ký verify agent | **[Đạt]** | `server/policies.py` tăng version trong cùng transaction; `ogk_policy.py` HMAC-SHA256 canonical, bind device/policy_id, kiểm tra version và expiry; `agent/core.py` verify trước ghi cache, lưu mốc cao nhất có mã hóa, verify cả khi restart. Khóa từng thiết bị được cấp trong enrollment; HMAC không chống được kẻ có quyền đọc khóa trong tiến trình agent. |
| Audit ai, lúc nào, IP, cũ/mới; trẻ xem được | **[Đạt]** | `server/audit.py` lưu actor/role/timestamp/IP/action/old_value/new_value; IP và cũ/mới AES-GCM, owner-filtered API parent/child. Audit 0.6 giữ provenance legacy-unknown thay vì bịa actor/IP. UI parent hiển thị cũ/mới; child-view có nhật ký đọc. |
| Nên có gỡ hợp pháp bằng mật khẩu phụ huynh | **[Chưa chuẩn]** | **2.1:** parent DELETE thiết bị thu hồi access/refresh, đóng WSS đang mở, đánh dấu consent withdrawn. Đây là gỡ liên kết trên server, chưa là uninstall Windows/nhập lại mật khẩu; phần còn lại 2.4. |

## F5 — Bảo mật

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Argon2id/scrypt, ≥10 ký tự, khóa 15p sau 5 lần sai, IP rate limit | **[Đạt]** | `server/security.py`: scrypt N=2^17,r=8,p=1, salt ngẫu nhiên; mật khẩu mới ≥10; `users.failed_attempts/locked_until` khóa 900s sau 5 sai, bền qua restart; IP 10/phút. PBKDF2 chỉ verify legacy để nâng cấp khi login; mật khẩu cũ <10 phải đổi trước cấp session. |
| Cookie HttpOnly, Secure, SameSite=Lax, 12h, logout server-side, CSRF | **[Đạt]** | `server/access.py`/`security_routes.py`: HttpOnly, Secure mặc định, SameSite=Lax, TTL43200s; opaque token hash server, logout xóa session; preauth CSRF cho setup/login và CSRF+Origin cho mọi browser write. Chỉ OGK_DEV_INSECURE_COOKIE=1 + HTTP + host/client loopback mới tắt Secure; launcher demo đặt rõ biến này. |
| TLS1.2+ và certificate pinning | **[Chưa chuẩn]** | `agent/core.py` dùng CA từ env, hostname chuẩn và TLS min 1.2; `scripts/create_certificate.py` tạo CA lab. Chưa pin leaf/SPKI; HTTP loopback vẫn là chế độ mặc định. |
| Device access 15p + refresh + revocation | **[Đạt]** | `server/tokens.py`: access900s, refresh30 ngày xoay vòng; hash lưu DB, reuse thu hồi cả family; gỡ thiết bị thu hồi mọi token và WSS kiểm tra lại quyền. Agent đã tích hợp refresh. Refresh mất response có thể cần ghép lại, không tự bỏ cơ chế phát hiện reuse. |
| AES-GCM trường nhạy cảm, key từ env/DPAPI | **[Đạt]** | `ogk_crypto.py`: AES-256-GCM, nonce12 byte ngẫu nhiên, AAD từng hàng/trường. Server key OGK_MASTER_KEY; launcher Windows bọc key bằng DPAPI, agent AES key từng record bọc DPAPI user identity. Linux demo dùng OGK_AGENT_KEY. Sai/mất key không đọc DB; native DPAPI chưa chạy trong môi trường Linux. |
| RBAC parent/child-view/admin; ownership ở query | **[Đạt]** | `server/access.py`: role gates và owner_id ngay trong SQL đọc/ghi; parent chỉ gia đình mình; child-view chỉ hồ sơ mình, chỉ đọc; admin quản lý user, không tự xem báo cáo trẻ. Kiểm thử truy cập chéo trên policy, child, request, command, audit, event, revoke. |
| Tài khoản trẻ không phải admin; ACL cache | **[Thiếu]** | Không có installer/service thiết lập tài khoản và ProgramData ACL; ghi rõ tiền đề demo khi làm Windows. |
| STRIDE ≥8 và phạm vi không lạm dụng | **[Chưa chuẩn]** | `docs/NETWORK_DNS.md`, `docs/ARCHITECTURE.md` có giới hạn kỹ thuật; chưa có `THREATMODEL.md`, checklist ASVS, kịch bản trẻ tấn công/stalkerware. |

## NT1–NT6 và danh mục cấm

| Nguyên tắc | Trạng thái | Bằng chứng và điểm chặn triển khai |
|---|---|---|
| NT1 tray/khởi động/màn giải thích dễ hiểu; fail-stop | **[Vi phạm nguyên tắc]** | Màn giải thích `dashboard/child.html` hiện có nhưng nhiều thuật ngữ, không có tray/khởi động/fail-stop. Không bật service thu thập khi UI chưa xác nhận sẵn sàng. |
| NT2 dữ liệu tối thiểu, 7 trường và chỉ app/eTLD+1 | **[Chưa chuẩn]** | Nền event/validation và loại bỏ full exe_path đã đạt ở 2.1. Chưa thay toàn bộ collector legacy usage/activity/outbox bằng event chuẩn và chưa hoàn thiện cùng báo cáo 90 ngày; 2.3 phải xử lý dứt điểm. Không thêm URL/title/keylog/screenshot. |
| NT3 xin giờ và báo chặn nhầm, log/phản hồi | **[Chưa chuẩn]** | Có xin giờ/mở app và status duyệt/từ chối (`agent/core.py`, `dashboard/child.js`); thiếu yêu cầu **web bị chặn nhầm** và phản hồi nội dung của phụ huynh. |
| NT4 app/web hiện lý do + ai đặt luật | **[Vi phạm nguyên tắc]** | App popup có lý do, chưa actor; web NXDOMAIN thầm lặng. |
| NT5 trẻ xem cùng báo cáo + audit | **[Chưa chuẩn]** | 2.1 thêm read-only child-view cùng nguồn event + audit SQL đúng owner; chưa đưa đủ collector/report mới vào UI trẻ local. Không đánh dấu NT5 toàn hệ thống đạt trước 2.3. |
| NT6 miễn chặn vĩnh viễn trường/111/cứu hộ, cuộc gọi OS | **[Vi phạm nguyên tắc]** | Allowlist hiện sửa/xóa được và phụ thuộc `enabled`/ưu tiên rule; không có immutable safety allowlist hoặc bảo vệ luồng OS khẩn. **111 là số điện thoại**, không phải domain DNS: UI cần hướng dẫn gọi 111 và cho phép cổng thông tin chính thức được phụ huynh/trường xác minh. |
| Danh mục cấm | **[Đạt]** | Code đã đọc không có keylogger, screenshot, đọc nội dung, ẩn tiến trình, remote shell hoặc gửi analytics bên thứ ba; upstream DNS bình thường vẫn thấy domain được forward. Chỉ dùng miền công khai an toàn và `.example` trung tính ở dataset/test mới. |

## Tệp giao nộp — mục 8

| Tệp/thư mục | Trạng thái | Hiện trạng |
|---|---|---|
| `/agent` + requirements + service install | **[Chưa chuẩn]** | Đã thêm `agent/requirements.txt` (dùng bộ dependency chung), giữ import chung tại root. Installer/Service/ProgramData ACL chưa có, ở 2.2. |
| `/server` + migrations + seed | **[Chưa chuẩn]** | Đã có `server/requirements.txt`, migration 2.1 tương thích DB0.6, CLI bootstrap user không nhận mật khẩu ở argv. Seed gia đình/demo đầy đủ thuộc 2.4. |
| `/dashboard` responsive + child UI | **[Chưa chuẩn]** | Đã chuyển web/ sang dashboard/ và cập nhật static paths/DOM test; giữ viewport/CSS responsive. Chưa kiểm chứng mobile thật và chưa đủ báo cáo F3, ở 2.3. |
| `/tests` ≥15 unit + ≥5 integration, 50 domain | **[Chưa chuẩn]** | Sau 2.1: 128 unit (100 cũ +28 mới), 49 nhóm integration (37 cũ +12 mới), DOM stub. Chưa bộ 50 miền hoặc benchmark M4 và kiểm thử Windows; Giai đoạn 3 vẫn riêng. |
| `/docs/BaoCao.docx` 20–30 trang | **[Thiếu]** | Chưa có. |
| `/docs/BaoCaoKyThuatMang.pdf` M1–M6 | **[Thiếu]** | Có tài liệu M1/M2 rời, chưa PDF M1–M6 và số đo M4/M5. |
| `/docs/PRIVACY.md`, `THREATMODEL.md`, `AI_USAGE.md` | **[Thiếu]** | Dự kiến Giai đoạn 4. |
| `/demo/video.mp4` 5–7 phút | **[Thiếu]** | Chưa có; cần nhóm quay/chọn tỷ lệ đóng góp và tài liệu đầu vào. |
| `/README.md` cài trong 15 phút Windows sạch | **[Chưa chuẩn]** | Có chạy demo 0.6, chưa service, pinning/CA, account seed; không nhận là đáp ứng bản OGK. |

## Chốt pháp lý và phạm vi

File đặc tả yêu cầu viện dẫn Nghị định 13/2023/NĐ-CP như điểm ghi nhận đồng ý. **Đến ngày đối chiếu, Nghị định 13 đã hết hiệu lực từ 01/01/2026 theo Điều 42 Nghị định 356/2025/NĐ-CP.** Luật 91/2025/QH15 có hiệu lực cùng ngày; Điều 24 có quy định riêng về dữ liệu trẻ em. Vẫn trình bày sự liên hệ với NĐ 13 để đáp ứng rubric lịch sử, nhưng triển khai/diễn giải pháp lý hiện hành phải đối chiếu Luật 91 và NĐ 356. Mã ghép 8 ký tự tự nó không chứng minh quan hệ giám hộ, độ tuổi, phạm vi đồng ý hay đồng ý của trẻ trong trường hợp pháp luật yêu cầu. Nguồn: [NĐ 356, Điều 42](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/01/356-nd.signed.pdf), [Luật 91, Điều 24](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/7/91qh.signed.pdf), [NĐ 13 cũ, Điều 20](https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/4/13nd.signed.pdf).

### Bốn chặng của Giai đoạn 2

| Chặng | Phạm vi | Trạng thái / điều kiện chuyển |
|---|---|---|
| 2.1 | Dữ liệu, event contract, ownership/RBAC, sessions/CSRF, enrollment/consent/token, HMAC/AES/audit, migration | **Hoàn tất triển khai và test tự động; chờ người dùng duyệt 2.2.** |
| 2.2 | Service/tray fail-stop, IPC/local token, ProgramData ACL, timer F1/7×48/weekday-weekend/idle300/warnings/grace, neo monotonic vào server, heartbeat60/pinning/urgent path, nền NT6 | Chưa bắt đầu. Full regression + cập nhật gap rồi dừng duyệt. |
| 2.3 | DNS53/app matching + thông báo actor, 6 nhóm/≥200 miền an toàn/SafeSearch, NT3–NT6, collector/queue event, report parent/child, retention90/xóa cả cache, mobile | Chưa bắt đầu. Full regression + cập nhật gap rồi dừng duyệt. |
| 2.4 | Khuyến nghị DoH/DNS tamper, xuất CSV/PDF, uninstall hợp pháp, seed demo, kiểm tra tích hợp/cấu trúc nộp cuối | Chưa bắt đầu. Full regression + cập nhật gap rồi dừng duyệt Giai đoạn 3. |

Các test mới ở 2.1 bảo vệ hợp đồng vừa đổi, không thay thế bộ nghiệm thu M1–M6 của Giai đoạn 3. NT1 fail-stop và NT6 tuyệt đối vẫn là điều kiện trước khi coi bản agent phù hợp dùng với trẻ thật. Không diễn giải fail-open là bỏ qua các ngoại lệ an toàn. Không công bố điểm phần trăm của toàn bộ đồ án từ số lượng test.

# Kiểm toán checkpoint 0.6.0 theo đặc tả OGK

Ngày đối chiếu: 30/11/2026. Nguồn: `DoAn_UD_QL_SD_PC_TreEm.docx` (mục 2, 4, 5, 6, 8), mã nguồn ở commit `14b7a41` của repo MMT. Chưa chạy tác vụ native trên Windows. Mã hiện dùng nhãn **MMT / Đồng Hành**; OGK trong đặc tả là tên kiến trúc đích.

**Quy ước:** **[Đạt]** = mã hiện thực đúng ý chính, không đồng nghĩa đã chứng minh chỉ tiêu hiệu năng trên Windows; **[Thiếu]** = chưa có; **[Chưa chuẩn]** = có một phần nhưng không đạt nghiệm thu; **[Vi phạm nguyên tắc]** = hành vi hiện tại mâu thuẫn NT1–NT6 hoặc danh mục cấm. Một hàng có thể gộp các điều kiện liên quan nhưng ghi rõ phần đạt và chưa đạt. Đường dẫn là bằng chứng trực tiếp trong repo, không lấy phần trăm 79/100 của rubric cũ làm kết quả cho đặc tả mới.

## Kiến trúc và giao thức — mục 4

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Service Windows LocalSystem, pywin32/psutil, tự phục hồi SCM | **[Thiếu]** | `agent/main.py` chạy FastAPI trong user session; `agent/windows_activity.py` cố ý từ chối Session 0; `requirements.txt` thiếu pywin32. Tách service, helper UI và quy trình khởi động/phục hồi. |
| Tray user session, thông báo lúc khởi động, không có icon thì tự dừng | **[Vi phạm nguyên tắc]** | `agent/notice.py` là popup Tk cho cảnh báo; `web/child.html` là trang mở thủ công. Không có tray/watchdog icon. NT1 là gate an toàn trước khi thu thập/thực thi. |
| IPC named pipe hoặc HTTP loopback có local token giữa service ↔ tray | **[Thiếu]** | `agent/main.py` có HTTP `127.0.0.1:8765` và CSRF cấp qua `GET /api/state`; không có service/tray và chưa tách token/ACL theo phiên. |
| SQLite cache tại ProgramData, ACL SYSTEM/Administrators | **[Chưa chuẩn]** | `agent/core.py`, `mmt_common.py`, `agent/main.py`: SQLite WAL + outbox có thật, nhưng đặt tại `data/agent-windows.sqlite3` dưới repo, chưa quản ACL. |
| Enrollment mã 8 ký tự, TTL 10 phút, chống dùng lại | **[Đạt]** | `server/main.py`: `secrets.token_hex(4)`, expires `+600`, mã lưu hash; `agent/core.py` lưu enrollment UUID trước retry. |
| Fingerprint, server cấp device_id và access/refresh token; bằng chứng đồng ý | **[Chưa chuẩn]** | `server/main.py:Enrollment` nhận bearer token do agent tự tạo; không fingerprint, token 15 phút/refresh, bản ghi đồng ý phụ huynh/trẻ. `acknowledge` trên máy trẻ chỉ xác nhận đọc. |
| Heartbeat 60 giây, gửi policy_version và giờ server | **[Chưa chuẩn]** | `agent/main.py:sync_loop` gửi mỗi **5 giây**, `server/main.py:heartbeat` có `server_time` nhưng agent không đối chiếu; gửi snapshot đầy đủ, không version. |
| WebSocket lệnh khẩn dưới 5 giây | **[Chưa chuẩn]** | `agent/push.py`, `server/push.py` đánh thức HTTP sync, fallback 5 giây; `agent/enforcement.py` bắt buộc popup **30 giây** trước native lock. Chưa có phép đo end-to-end và lệnh mở/cộng 15 phút dưới 5 giây. |
| Offline queue, idempotency_key cho **event**, không đếm đôi | **[Chưa chuẩn]** | `agent/core.py` có outbox yêu cầu dùng UUID và usage tổng/MAX trên server; **không** có hàng đợi sự kiện 7 trường hay `idempotency_key` riêng. |
| Chính sách hết hạn sau N ngày offline | **[Thiếu]** | Cache áp dụng không có mốc hết hạn. **Quyết định đề xuất:** dùng policy có chữ ký tối đa 72 giờ offline, sau đó **fail-open** đối với chặn/quota, giữ tray và hiển thị cảnh báo cả hai phía; khu vực khẩn cấp luôn được phép. Lý do: không để chính sách cũ khóa trẻ vô thời hạn khi server hỏng; ghi rõ đây là giới hạn chống bypass. Nếu tray mất, dừng ngay mọi chức năng agent theo NT1. |

## F1 — Thời gian

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Quota ngày thường và cuối tuần riêng | **[Chưa chuẩn]** | `devices.daily_seconds` trong `server/database.py` là một quota; `mmt_family.py:PRESETS` chỉ mức theo tuổi. Thêm weekday/weekend và migration. |
| Lịch 7×48, khóa ngoài giờ trong 5 giây | **[Chưa chuẩn]** | `mmt_rules.py:Schedule` dùng tối đa 14 khoảng theo phút, không ma trận 336 ô; `Enforcer.WARNING_SECONDS=30` nên không đạt 5 giây. Chọn ngữ nghĩa lịch khác quota và thiết kế cảnh báo trước mốc hết giờ. |
| Không tính lock screen/idle >5 phút; ±30 giây/giờ | **[Chưa chuẩn]** | `agent/windows_activity.py` kiểm tra WTS và idle, `ActivityClock` dùng uptime/awake monotonic, **mặc định idle 60 giây** ở `agent/main.py`; chưa đo sai số trên Windows. |
| Cảnh báo 10–5–1 phút và ân hạn 60 giây | **[Chưa chuẩn]** | `web/child.js` chỉ có banner khi ≤600s, không có mốc 5/1; `agent/enforcement.py` nhắc 30 giây. |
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
| Event **chỉ** `ts, device_id, child_id, type, subject, duration_sec, policy_id`; 9 type; subject app/eTLD+1 | **[Vi phạm nguyên tắc]** | `server/database.py` lưu usage/app usage/audit; chưa có bảng event chuẩn. `applications.exe_path` lưu **đường dẫn đầy đủ**, `requests.reason` là văn bản tự do, `activity_events` có `at,state`; cần xác định dữ liệu vận hành tách event, giảm/không đồng bộ đường dẫn nhận diện, kiểm soát nội dung tự do. DNS hiện chỉ ghi counters tổng, không domain event. Cấm URL/title/keylog/screenshot. |
| Báo cáo phụ huynh ngày/tuần, top 10 app/domain, block count, requests | **[Chưa chuẩn]** | `server/main.py:overview` có tuần, usage/app inventory, requests; `web/parent.js` có biểu diễn, thiếu top domain, block count và phân tích event chuẩn. |
| Trẻ xem “Hôm nay em đã dùng gì”, cùng dữ liệu và audit | **[Vi phạm nguyên tắc]** | `web/child.html` có tuần/app/quota, `agent/core.py:snapshot` có dữ liệu cục bộ; không có cùng báo cáo domain/block, **không có audit thay đổi luật** dành cho trẻ. |
| Retention 90 ngày, auto-clean server + cache | **[Chưa chuẩn]** | `mmt_retention.py` cleanup lúc start/mỗi giờ nhưng chỉ **30 ngày**; profile/policy/backups giữ lại, không có deletion orchestration. |
| Nút xóa toàn bộ dữ liệu trẻ server + agent cache | **[Thiếu]** | Không có API/UI hoặc tombstone đồng bộ; cần xử lý cả backup/pending offline để tránh nạp lại dữ liệu đã xóa. |
| `PRIVACY.md` bảng mục đích và bản trẻ đọc | **[Thiếu]** | Không có file theo mục 8; dự kiến Giai đoạn 4, đồng thời bản giải thích phải có trong UI trước lúc đo. |
| Nên có xuất CSV/PDF | **[Thiếu]** | Không có export. |

## F4 — Quản trị và sync

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| 1 parent : n children : m devices | **[Chưa chuẩn]** | `account` chỉ `id=1`; `devices` nhiều bản ghi nhưng `family_policy.child_name` là thuộc tính mỗi device, không có children table hay liên kết m:n. |
| Chính sách áp dụng trong 60 giây | **[Chưa chuẩn]** | Poll 5 giây + WS wake hiện có (`agent/main.py`, `server/push.py`), nhưng không có policy version, ký toàn vẹn hay đo latency. |
| Policy version + HMAC/chữ ký verify agent | **[Thiếu]** | Snapshot JSON được đưa vào cache trong `agent/core.py:sync` mà không xác minh phiên bản/chữ ký. |
| Audit ai, lúc nào, IP, cũ/mới; trẻ xem được | **[Chưa chuẩn]** | `server/control.py:audit` chỉ `device_id,action,detail,at`, không actor/IP/old/new; `/api/parent/audit` chỉ parent xem, UI con thiếu. |
| Nên có gỡ hợp pháp bằng mật khẩu phụ huynh | **[Thiếu]** | Launcher `.cmd`, không có service/uninstall workflow hay revoke. |

## F5 — Bảo mật

| Yêu cầu | Trạng thái | Bằng chứng và việc cần làm |
|---|---|---|
| Argon2id/scrypt, ≥10 ký tự, khóa 15p sau 5 lần sai, IP rate limit | **[Chưa chuẩn]** | `server/security.py` PBKDF2 600k, limiter **10/phút** in-memory theo IP; `server/main.py:Password` min **8**; không có lock account 15p. |
| Cookie HttpOnly, Secure, SameSite=Lax, 12h, logout server-side, CSRF | **[Chưa chuẩn]** | `server/main.py:new_session` HttpOnly/12h/CSRF và logout có thật; SameSite **Strict**, Secure **chỉ khi HTTPS** (HTTP loopback demo), khác yêu cầu cấu hình production. |
| TLS1.2+ và certificate pinning | **[Chưa chuẩn]** | `agent/core.py` dùng CA từ env, hostname chuẩn và TLS min 1.2; `scripts/create_certificate.py` tạo CA lab. Chưa pin leaf/SPKI; HTTP loopback vẫn là chế độ mặc định. |
| Device access 15p + refresh + revocation | **[Thiếu]** | Bearer token duy nhất do agent tạo lưu hash trên server (`devices.token_hash`), không expiry/refresh/revoke; WS dùng cùng token. |
| AES-GCM trường nhạy cảm, key từ env/DPAPI | **[Thiếu]** | `mmt_common.py` SQLite thuần; agent identity chứa token đọc được trong `settings`; không có AES-GCM/DPAPI. |
| RBAC parent/child-view/admin; ownership ở query | **[Thiếu]** | `parent()` xác thực một account, `device()` xác thực một device; không có roles/owner_id, không thể chống cross-parent IDOR bằng SQL. |
| Tài khoản trẻ không phải admin; ACL cache | **[Thiếu]** | Không có installer/service thiết lập tài khoản và ProgramData ACL; ghi rõ tiền đề demo khi làm Windows. |
| STRIDE ≥8 và phạm vi không lạm dụng | **[Chưa chuẩn]** | `docs/NETWORK_DNS.md`, `docs/ARCHITECTURE.md` có giới hạn kỹ thuật; chưa có `THREATMODEL.md`, checklist ASVS, kịch bản trẻ tấn công/stalkerware. |

## NT1–NT6 và danh mục cấm

| Nguyên tắc | Trạng thái | Bằng chứng và điểm chặn triển khai |
|---|---|---|
| NT1 tray/khởi động/màn giải thích dễ hiểu; fail-stop | **[Vi phạm nguyên tắc]** | Màn giải thích `web/child.html` hiện có nhưng nhiều thuật ngữ, không có tray/khởi động/fail-stop. Không bật service thu thập khi UI chưa xác nhận sẵn sàng. |
| NT2 dữ liệu tối thiểu, 7 trường và chỉ app/eTLD+1 | **[Vi phạm nguyên tắc]** | Lưu full `exe_path` và lý do tự do ngoài event, chưa có validator 7 trường; không thấy code lưu full URL/window title/keylog/screenshot. |
| NT3 xin giờ và báo chặn nhầm, log/phản hồi | **[Chưa chuẩn]** | Có xin giờ/mở app và status duyệt/từ chối (`agent/core.py`, `web/child.js`); thiếu yêu cầu **web bị chặn nhầm** và phản hồi nội dung của phụ huynh. |
| NT4 app/web hiện lý do + ai đặt luật | **[Vi phạm nguyên tắc]** | App popup có lý do, chưa actor; web NXDOMAIN thầm lặng. |
| NT5 trẻ xem cùng báo cáo + audit | **[Vi phạm nguyên tắc]** | Chỉ phần tuần/app, không domain/block/audit. |
| NT6 miễn chặn vĩnh viễn trường/111/cứu hộ, cuộc gọi OS | **[Vi phạm nguyên tắc]** | Allowlist hiện sửa/xóa được và phụ thuộc `enabled`/ưu tiên rule; không có immutable safety allowlist hoặc bảo vệ luồng OS khẩn. **111 là số điện thoại**, không phải domain DNS: UI cần hướng dẫn gọi 111 và cho phép cổng thông tin chính thức được phụ huynh/trường xác minh. |
| Danh mục cấm | **[Đạt]** | Code đã đọc không có keylogger, screenshot, đọc nội dung, ẩn tiến trình, remote shell hoặc gửi analytics bên thứ ba; upstream DNS bình thường vẫn thấy domain được forward. Chỉ dùng miền công khai an toàn và `.example` trung tính ở dataset/test mới. |

## Tệp giao nộp — mục 8

| Tệp/thư mục | Trạng thái | Hiện trạng |
|---|---|---|
| `/agent` + requirements + service install | **[Chưa chuẩn]** | Có `agent/`, requirements ở **root**, chưa service installer. |
| `/server` + migrations + seed | **[Chưa chuẩn]** | Có `server/`, migration additive trong `server/database.py`, chưa seed/demo family. |
| `/dashboard` responsive + child UI | **[Chưa chuẩn]** | Đang dùng `web/`; có meta viewport và CSS responsive nhưng cần đo mobile/browser và minh bạch đủ. |
| `/tests` ≥15 unit + ≥5 integration, 50 domain | **[Chưa chuẩn]** | `tests/` có nhiều unit và scripts HTTP/network; chưa bao phủ yêu cầu mới, bộ 50 miền, screenshot kết quả. |
| `/docs/BaoCao.docx` 20–30 trang | **[Thiếu]** | Chưa có. |
| `/docs/BaoCaoKyThuatMang.pdf` M1–M6 | **[Thiếu]** | Có tài liệu M1/M2 rời, chưa PDF M1–M6 và số đo M4/M5. |
| `/docs/PRIVACY.md`, `THREATMODEL.md`, `AI_USAGE.md` | **[Thiếu]** | Dự kiến Giai đoạn 4. |
| `/demo/video.mp4` 5–7 phút | **[Thiếu]** | Chưa có; cần nhóm quay/chọn tỷ lệ đóng góp và tài liệu đầu vào. |
| `/README.md` cài trong 15 phút Windows sạch | **[Chưa chuẩn]** | Có chạy demo 0.6, chưa service, pinning/CA, account seed; không nhận là đáp ứng bản OGK. |

## Chốt pháp lý và phạm vi

File đặc tả yêu cầu viện dẫn Nghị định 13/2023/NĐ-CP như điểm ghi nhận đồng ý. **Đến ngày đối chiếu, Nghị định 13 đã hết hiệu lực từ 01/01/2026 theo Điều 42 Nghị định 356/2025/NĐ-CP.** Luật 91/2025/QH15 có hiệu lực cùng ngày; Điều 24 có quy định riêng về dữ liệu trẻ em. Vẫn trình bày sự liên hệ với NĐ 13 để đáp ứng rubric lịch sử, nhưng triển khai/diễn giải pháp lý hiện hành phải đối chiếu Luật 91 và NĐ 356. Mã ghép 8 ký tự tự nó không chứng minh quan hệ giám hộ, độ tuổi, phạm vi đồng ý hay đồng ý của trẻ trong trường hợp pháp luật yêu cầu. Nguồn: [NĐ 356, Điều 42](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/01/356-nd.signed.pdf), [Luật 91, Điều 24](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/7/91qh.signed.pdf), [NĐ 13 cũ, Điều 20](https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/4/13nd.signed.pdf).

### Ưu tiên Giai đoạn 2

1. Khóa những luồng có nguy cơ vi phạm NT1/2/4/5/6: tray gate, schema + dữ liệu cũ, giải thích DNS, báo cáo/audit của trẻ, whitelist bất biến; thiết kế deletion và consent trước khi bật Service.
2. Chia service SYSTEM ↔ tray phiên người dùng với IPC xác thực, ProgramData ACL; nâng migration theo đường lui. Nâng enrollment/token/ownership/RBAC/crypto/versioned policy trong server trước khi thay client.
3. Hoàn thiện F1 (weekday/weekend, 7×48, idle 300, warnings/grace, monotonic/server drift), F2 (53, SafeSearch/default, dataset an toàn), F3/4/5 (reports/retention/delete/audit/security) theo một giao thức versioned.
4. Thêm khuyến nghị DoH/DNS, CSV/PDF, uninstall có mật khẩu sau chức năng bắt buộc; benchmark và kiểm thử nghiệm thu thuộc Giai đoạn 3.

Không diễn giải “fail-open” là bỏ qua an toàn: miền trường/cổng hỗ trợ đã xác thực và đường gọi khẩn của OS được miễn mọi luật từ đầu. Mọi quyền admin ở máy trẻ và VPN vẫn là giới hạn của cơ chế DNS user mode, cần công bố trong demo.

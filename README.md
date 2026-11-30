# Đồng Hành — OGK Agent, Server và Dashboard

**0.7.0 · Hoàn thành Chặng 2.1, chờ duyệt trước 2.2.** Ứng dụng đồng hành quản lý việc dùng máy tính của trẻ, không thu thập nội dung tin nhắn, phím gõ, ảnh màn hình hay URL đầy đủ.

Bản này bổ sung mô hình nhiều gia đình, event tối thiểu, ownership/RBAC, xác thực và consent, token xoay vòng, policy HMAC, AES-GCM và audit. Đã chạy **128 unit tests +49 nhóm integration**, cùng kiểm tra DOM bằng Node. Agent vẫn là bản lab user-session: **chưa Service/tray fail-stop, NT6 và bộ báo cáo mới đầy đủ**; chưa nghiệm thu native Windows hoặc mobile thật.

- [Bàn giao 2.1 và hướng dẫn migration](docs/PHASE_2_1.md)
- [Gap Analysis cập nhật](docs/GAP_ANALYSIS.md) · [Bằng chứng kiểm tra](docs/VERIFICATION_2_1.md)
- [Danh sách file thay đổi](docs/CHANGED_FILES_2_1.md) · [Kiến trúc hiện tại](docs/ARCHITECTURE.md)
- [Sáu sơ đồ đích](docs/WORKFLOW_DIAGRAMS.md) · [Bản đồ HTML có tab](docs/PROJECT_VISUAL_OVERVIEW.html)

## Chạy hoặc nâng cấp trên Windows

Dừng các process cũ, giải nén `MMT_phase2_1_security.zip` vào checkout, giữ thư mục `data/`. Sau đó:

```powershell
.\setup.cmd
.\run_demo.cmd
```

`setup.cmd` backup DB mặc định trước khi cài dependencies. `run_demo.cmd` chạy bộ đếm bằng nút; `run_windows.cmd` chạy bộ đo user-session Windows hiện hữu; `run_lan.cmd` dùng HTTPS cho LAN. Cấu trúc đã chuyển `web/` → `dashboard/`, không cần npm; thư mục web cũ nếu còn sau chép đè không được phục vụ nữa, có thể xóa sau khi đã đối chiếu.

| Trang | Địa chỉ demo loopback |
|---|---|
| Phụ huynh | http://127.0.0.1:8000/dashboard |
| Máy trẻ | http://127.0.0.1:8765 |
| API | http://127.0.0.1:8000/docs |

Lần đầu tạo username/mật khẩu≥10 ký tự. Thêm thiết bị: chọn/tạo child, khai nhóm tuổi, đọc phạm vi thu thập và xác nhận → tạo mã8ký tự → trẻ đọc giải thích cùng phụ huynh và xác nhận trước ghép đôi.

**DB0.6.0:** đăng nhập username `parent` bằng mật khẩu cũ để nâng hash. Nếu mật khẩu cũ<10, điền ô mật khẩu mới. Token/session cũ bị vô hiệu hóa có chủ đích: phụ huynh chọn **ghép lại thiết bị cũ** và đúng hồ sơ rồi tạo mã mới. ID/lịch sử/quy tắc được giữ; không xóa DB để ghép lại. Xem [quy trình migration và rollback](docs/PHASE_2_1.md#migration-từ-db-060).

Launcher tự tạo key ngẫu nhiên bền vững trong `data/secrets/` (Windows bọc DPAPI), nạp vào env cho server. **Giữ key cùng kế hoạch backup DB; mất key không giải mã được.** Chạy server trực tiếp phải đặt `OGK_MASTER_KEY` base64 của32 byte random. Cookie Secure bật mặc định; chỉ launcher HTTP loopback đặt `OGK_DEV_INSECURE_COOKIE=1`. LAN dùngHTTPS, hướng dẫnCA ở [NETWORK_DNS.md](docs/NETWORK_DNS.md); pinning/Service được hoàn thiện ở2.2.

Tạo thêm phụ huynh hoặc admin trên máy server (mật khẩu nhập kín):

```powershell
.\.venv\Scripts\python.exe scripts\create_user.py --username parent2 --role parent
.\.venv\Scripts\python.exe scripts\create_user.py --username ops --role admin
```

`child-view` được parent tạo qua API `/api/parent/children/{child_id}/viewer`. Tài khoản đó đăng nhập dashboard để đọc event/audit của mình; UI quản trị các tài khoản và báo cáo đầy đủ chưa là mục tiêu chặng này. Admin không mặc nhiên xem dữ liệu trẻ.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe scripts\verify.py
```

Có thể cài bằng `pip install -r requirements-lock.txt`; `agent/requirements.txt` và `server/requirements.txt` tham chiếu bộ dependency chung để chạy từ root. Python3.11+, bản testLinux3.12.14. Node chỉ phục vụ DOMstub tùy chọn. Các script dùng DBtạm và không thực hiện khóa/đóngappnative. Không suy ra số đo hiệu năngWindows từ testfixture.

## Tiến độ và giới hạn

2.1 hoàn tất nền5nhóm đã giao. 2.2 xử lýService/tray/F1;2.3 xử lýDNS/app/event/report/minh bạch/xóa/retention90;2.4 xử lýkhuyến nghị/seed/uninstall/export và tích hợp. **Dừng duyệt ở từng chặng.** Giai đoạn 3 vẫn dành cho kiểm thử nghiệm thu vàM1–M6;Giai đoạn 4 dành bộ tài liệu nộp.

Sự kiệnAPI mới khóa7 trường và9 type; idempotency làmetadata. Agent collector mới chưa nối đủ9 type, hiện giữusage/outbox cũ. Retentionlegacy vẫn30 ngày;gỡthiếtbị làthu hồi quyền,chưa xóatoànbộ dữliệu. Offlineexpiry72h đã có nềnHMAC nhưng chốnglùi giờ vàNT1/NT6 cònphải hoànthiện. Không có datasetngười lớn/độchại thật.

Các tài liệu0.6 về DNS/lịch/Windows là nền kỹ thuật, mô tả auth/đườngdẫn cũ có thể đã thay; lấy PHASE_2_1.md và code 0.7 làm chuẩn. Không dùng con số79/100 cũ như mức đáp ứng đặc tảDOCX.

## Cấu trúc

| Thư mục/module | Vai trò |
|---|---|
| `agent/` | Counter, cache/token/policy, DNS, Windows adapters, UI API cục bộ |
| `server/` | FastAPI, migration, users/ownership, consent/auth/token, event/audit/policy |
| `dashboard/` | HTML/CSS/JS parent/child, responsive CSS hiện hữu |
| `ogk_*.py` | Eventcontract, cryptography, HMAC dùng chung |
| `tests/`, `scripts/check_*.py` | Unit + integration thật với fixture |
| `docs/` | Gap, sơ đồ, giao thức, bàn giao, trạng thái |

## Master prompt chuyển phiên

Đồng bộ nguyên văn với [MASTER_PROMPT.md](MASTER_PROMPT.md).

<details>
<summary><strong>Mở master prompt — sau Chặng 2.1</strong></summary>

````text
# MASTER PROMPT — Đồng Hành / OGK, sau Chặng 2.1 (0.7.0)

Tiếp tục repo hiện hữu https://github.com/luuluyenmotdongfor/MMT. Đọc code trước khi sửa. Nền kiểm toán là commit14b7a41 (0.6.0); bản bàn giao0.7.0 chưa push, không đoán SHA mới. Đây là đồ án Mạng máy tính gồm Agent Windows, FastAPI Server và Dashboard; trả lời tiếng Việt cậu–tớ, giải thích đủ để nhóm3 người hiểu và vấn đáp.

## Quy trình bắt buộc mới nhất

Giai đoạn 1 đã được duyệt. Giai đoạn 2 chia4 chặng; **2.1 đã triển khai và đang chờ xác nhận sang2.2**. Không tự sang chặng tiếp theo. Cuối mỗi chặng chạy toàn bộ tests, cập nhật docs/GAP_ANALYSIS.md, liệt kê file thay đổi, giao ZIP và dừng duyệt. Giai đoạn 3 là bộ nghiệm thu/benchmarkM1–M6; Giai đoạn 4 là bộ tài liệu nộp. Không bỏ test cũ để làm xanh suite. Không tuyên bố Windows/mobile chạy khi chỉ có fixture Linux.

Người dùng tự chép ZIP vào checkout Windows và git push. Không push GitHub trực tiếp. Không gửi dữ liệu/token/key lên bên thứ ba. Không đưa runtime DB, key, log, .venv hay .git vào ZIP. Giữ MASTER_PROMPT.md đồng bộ nguyên văn với khối details ở README.

## Ràng buộc

- NT1: tray luôn hiện, thông báo khởi động, giải thích dễ hiểu; mất tray phải fail-stop. Chặng 2.1 chưa có tray, không coi bản lab đã đạt NT1.
- NT2: activity event chỉ7 trường ts/device_id/child_id/type/subject/duration_sec/policy_id; idempotency là metadata delivery.9 loại trong ogk_events.py. Subject basename app/eTLD+1; không URL/title/path/keylog/screenshot, không đọc nội dung.
- NT3: xin giờ và báo chặn nhầm, log + phản hồi phụ huynh. NT4: chặn có lý do/ai đặt. NT5: trẻ cùng nguồn báo cáo + audit. NT6: trường/111/cứu hộ miễn chặn tuyệt đối, không chặn cuộc gọi khẩnOS.
- Dataset≥200 và test50domain: chỉ miền công khai an toàn hoặc mô phỏng trung tính .example; không tên miền người lớn/độc hại thật.
- Offline đã chốt fail-open chặn/quota sau72h, cảnh báo hai phía, NT6 luôn ưu tiên. NT1 fail-stop độc lập.
- NĐ13/2023 giữ là rubric lịch sử; pháp lý hiện hành tham chiếu Luật91/2025 Điều24 và NĐ356/2025 Điều42. Consent receipt không tự chứng minh giám hộ/độ tuổi.

## Trạng thái 2.1

Đọc docs/PHASE_2_1.md, docs/VERIFICATION_2_1.md, docs/GAP_ANALYSIS.md và docs/ARCHITECTURE.md. Không dùng 79/100 checkpoint0.6 như tỷ lệ hoàn thành đặc tảDOCX mới.

- users(parent/child-view/admin)→children→devices; FK/triggers và owner-filtered SQL; admin vận hành không tự xem dữ liệu trẻ.
- scrypt N2^17/r8/p1, min10, khóa15 phút sau5 sai, IP10/phút. PBKDF2 chỉ verify legacy rồi nâng cấp. Cookie Secure mặc định/HttpOnly/Lax12h, CSRF cả setup/login, logout server-side. Dev HTTP chỉ tắt Secure bằng OGK_DEV_INSECURE_COOKIE=1 cùng host/client loopback.
- Enrollment code8hex/10 phút, hai xác nhận rõ ràng, pseudonymous install fingerprint, consent scope/time/legal. Access900s/refresh30 ngày xoay vòng, replay thu hồi family; revoke gỡ thiết bị và WSS đang mở. Agent refresh tự động, mất quyền thì chờ ghép lại.
- events7 trường + khóa delivery UNIQUE(device,key); schema9 types/eTLD+1 bằng PSL offline; batch idempotent; parent/child-view đọc cùng API. Chưa collector/queue9 event đầy đủ và dashboardF3 mới.
- Policy tăngversion, expires72h, HMAC-SHA256 canonical; agent verify trướccache/restart và chốngrollback. Còn phải neo time/monotonic để chống lùi giờ ở2.2.
- AES-GCM/AAD server với OGK_MASTER_KEY; agent Windows AES key bọcDPAPI, Linuxdev OGK_AGENT_KEY. Launcher giữ key bền trong data/secrets; không hardcode. NativeDPAPI chưa test trênWindows.
- audit actor/role/time/IP/action/cũ/mới, AES choIP/cũ/mới, owner/child-filtered. Legacy audit ghi rõ unknown, không bịa dữ liệu.
- web/ đã chuyển dashboard/; server/agent staticpaths cập nhật; requirements riêng trong agent/server trỏ bộ chungroot. Giữ launchers, HTTP/HTTPS/WSS, usage legacy/MAX, requests, apps/quota và DNS proxy cũ.

## Nâng cấp và chạy

Dừng processcũ, giữ data/, giải nén ZIP, setup.cmd (backup SQLite đường dẫn mặc định), run_demo.cmd hoặc run_windows.cmd/run_lan.cmd. Server0.7 tự migration; tài khoảncũ username=parent. Đăng nhập mật khẩu cũ để rehash; nếu<10 nhập mật khẩu mới. Token/sessioncũ không dùng tiếp. Parent chọn **ghép lại thiết bịcũ** và đúng hồsơtrẻ; child đồng ý rồi nhập mã. DeviceID/usage/rules giữ; mỗi devicecũ map một child riêng, không tự gộp tên.

Khóa và DB phải được bảo quản cùng phương ánrestore. Không dùng code 0.6 mở DBmới; rollback cả code + backuptrước migration. Không tự bỏ DB/key để chữa lỗi. DPAPI theo user không tự đọc được bởiSYSTEM;2.2 cần thiết kế chuyển quyền an toàn.

CLI bootstrap local: python scripts/create_user.py --username ops --role admin (passwordgetpass). Server trực tiếp cần OGK_MASTER_KEY; launcher tự tạo/nạp. LoopbackHTTP chỉdev; LAN dùngHTTPS/CA. Hiện mới CA+hostname, chưa leaf/SPKI pinning.

## Kiểm thử

python scripts/verify.py chạy **128 unit +49 nhóm integration (37 cũ +12 mới)** và DOMstubNode nếu có. Tests dùng DBtạm/keyngẫu nhiên; HTTPS/WSS/DNS socket thật vớifixture, không native lock/close. Test DPAPI mock chỉ kiểm tra envelope/AES. Không thay thế Windows/mobile/đoM4. Tests security mới ở tests/test_security21.py và tests/check_security21.py. Versionapp0.7.0 khác migrationschema2.1.

## Bốn chặng và việc tiếp theo

2.1 dữ liệu/auth/consent/tokens/policycrypto/audit — xong, **chờ người dùng duyệt2.2**.
2.2 Service/tray fail-stop/IPC/ACL, F1 lịch7×48/quota weekday-weekend/idle300/warnings10-5-1/grace60/monotonic, heartbeat60/pinning/urgentpath, nềnNT6.
2.3 DNS53/app matching + popupactor,6nhóm/200miềnan toàn/SafeSearch, NT3–NT6, eventcollector/queue/report parent-child/retention90/deletion/mobile.
2.4 DoH/DNStamper, CSV/PDF, uninstall hợp pháp, seed/demo, tích hợp/cấu trúc nộp.

Giữ rõ ranh giới: hiện retentionlegacy30 ngày; event/auditmới chưa cleanup90; gỡdevice là revocation, không xóa toàn bộ dữ liệu; DNS5353 chưa OSrouting/popupsweb/NT6 bất biến; idle60/nhắc30s làcodecũ; chưaService/tray/benchmarkM4. Không nói toànF1–F5 hoặc toànNT đã đạt.
````

</details>

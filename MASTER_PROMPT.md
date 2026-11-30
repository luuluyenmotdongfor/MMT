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

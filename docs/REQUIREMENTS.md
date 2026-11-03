# Đối chiếu ảnh đề bài với 0.6

Nguồn: 11 ảnh lớp học, có ảnh trùng. UI có thể khác mẫu. Chưa có đề chính thức/
rubric; các ví dụ thời lượng không phải yêu cầu cố định cho mọi trẻ.

| ID | Nội dung ảnh | Tình trạng bản 0.6 |
|---|---|---|
| F01 | Child Windows; phụ huynh web trên điện thoại | Có agent Windows, UI responsive, launcher HTTPS LAN; chưa test điện thoại thật |
| F02 | Auth, đăng ký thiết bị/trẻ, policy | Có auth/pairing/device policy và tên/nhãn tuổi; quota theo từng máy |
| F03 | Quota ngày, đã dùng/còn lại, cảnh báo | Có demo/Windows riêng, web warning, popup 30 giây và lock opt-in |
| F04 | App/nhóm, lịch ngày/tuần | Có quota app/nhóm, lịch app/máy, qua đêm; app bảo vệ không bị đóng |
| F05 | Path, hash, chữ ký nhà phát hành | Có path/SHA-256/PID guards; chưa signer/Authenticode |
| F06 | Lọc domain/danh mục/allowlist | Có DNS UDP/TCP, suffix matching, danh mục tự nhập; chưa dataset Internet |
| F07 | SafeSearch, YouTube Restricted | Có CNAME mapping đúng host hỗ trợ; test upstream fixture, chưa Internet end-to-end |
| F08 | Xin giờ/mở app, duyệt/từ chối | Có cả hai; TTL/đến hết ngày, không cấp trùng khi retry |
| F09 | Nghỉ 15 phút, bỏ giới hạn hôm nay, khóa | Có 3 thao tác; nghỉ = pause timer/auto rules, không khóa cứng 15 phút |
| F10 | Báo cáo ngày/tuần/app/nhóm, trẻ cùng xem | Có dữ liệu thật từ usage, child có tuần và từng app; parent có phân bổ nhóm |
| F11 | Mẫu tuổi, minh bạch/đồng thuận | Có 3 mẫu quota và xác nhận đọc; không phải xác minh đồng thuận pháp lý |
| F12 | Service + UI riêng, SQLite/offline | Có user-session agent, Tk process, cache/outbox; chưa SYSTEM service/tray/IPC giữa quyền |
| F13 | HTTPS/TLS1.2+, WebSocket, heartbeat60 giây | Có HTTPS/WSS, heartbeat 5 giây cho lab; HTTP loopback là mode mặc định |
| F14 | Audit, rate limit, phân trang | Có log thao tác quản lý, auth/enroll rate limit, audit pagination/filter; không audit mọi HTTP request |
| F15 | Không giám sát lén/chụp/URL/content | Giữ nguyên; app path/hash/thời lượng, DNS chỉ counters |
| F16 | Báo cáo tự xóa30 ngày | Có cleanup start/hourly ở server/agent; backup/profile/policy không tự xóa |

## Điều chưa được thầy xác nhận

- Bắt buộc tự viết socket thuần phần nào? Hiện đã có UDP/TCP DNS trực tiếp;
  HTTP/WSS dùng framework. Không thay rubric bằng số test hay UI đẹp.
- Mức bắt buộc/nâng cao, deadline, số người và mẫu báo cáo.
- Định nghĩa screen time: hiện dựa active/idle, không dựa mọi phút video phát.
- Nghỉ 15 phút có cần bắt buộc khóa? Hiện chọn tạm dừng bộ đếm và auto enforcement.
- Quota theo thiết bị hay gộp nhiều máy của một trẻ?
- Mức chống né bộ lọc/Service có bắt buộc để đạt yêu cầu tối thiểu?

Tiến độ nội bộ **79/100 ≈80%**, bảng trọng số ở PROJECT_STATUS. Không coi những
câu hỏi còn mở là yêu cầu đã biết và không cam kết thầy sẽ chấm cùng tỷ lệ đó.

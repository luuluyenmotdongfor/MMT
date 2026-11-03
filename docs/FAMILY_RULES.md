# Hồ sơ, yêu cầu và ngoại lệ — 0.6

## Chức năng người dùng

- **Hồ sơ & Độ tuổi**: đặt tên gọi, nhãn tuổi, quota chung của từng nhóm app.
  Phân nhóm ở **Ứng dụng & Lịch**. Nhóm app chưa gán thuộc Khác.
- Ba mẫu quota: 6–8 (75 phút, game 0/giải trí 15), 9–11 (120, game 60/giải trí 60),
  12–14 (180, game 90/giải trí 90). Đây là mẫu đồ án do nhóm chọn; có thể sửa.
  Áp dụng mẫu thay tổng quota và các quota nhóm, giữ tên/lịch/web/app rules.
- **Con xin giờ dùng máy**: phụ huynh duyệt thì cộng tổng quota của riêng ngày
  hiện tại. Không tự đổi lịch hoặc hạn mức/chặn của app.
- **Con xin mở app**: chọn app đã được agent ghi nhận, số phút và lý do. Sau
  duyệt, app đó tạm bỏ chặn/lịch/quota riêng và quota nhóm; tổng quota/lịch máy
  vẫn giữ. Ví dụ duyệt 20 phút lúc 19:00 → có hiệu lực đến 19:20, kể cả đóng app.
- Nếu một app có nhiều yêu cầu được duyệt, deadline là lớn nhất của các grant
  còn hiệu lực, không cộng dồn phút. Mọi grant bị cắt tại 0:00 UTC+7.
- Tối đa5 yêu cầu pending/queued mỗi ngày. Quá ngày thì expired; offline giữ
  hàng đợi trong SQLite. UUID và transaction đảm bảo retry không cộng hai lần.

## Các ngoại lệ thời gian

| Thao tác | Đo giờ | Quota thời lượng | Chặn/lịch app và lịch máy | DNS |
|---|---|---|---|---|
| Bình thường | Có khi active | Áp dụng | Áp dụng | Áp dụng nếu bật/routed |
| Tạm dừng15 phút | Dừng | Tạm dừng | Auto enforcement tạm dừng | Vẫn áp dụng |
| Bỏ hạn mức hôm nay | Tiếp tục | Miễn máy/app/nhóm | Vẫn áp dụng | Vẫn áp dụng |
| App grant | Tiếp tục | Miễn riêng app/nhóm của app đó | Miễn rule riêng app; lịch máy giữ | Vẫn áp dụng |

“Tạm dừng” không chứng minh con đang nghỉ thật, không ép rời máy. Nút **Kết
thúc ngoại lệ** hủy pause/suspend; không thu hồi app grant đã duyệt. Chưa có nút
thu hồi grant riêng; grant tự hết hạn. Khi offline agent dùng deadline cache.

Nút hoãn 10 phút ở child là cơ chế lab, khác ngoại lệ phụ huynh. Nó hoãn thao
tác khóa/đóng app, không làm mất số phút sử dụng đã đo. Các thao tác native còn
phải qua popup 30 giây và kiểm tra lại quy tắc.

Quota nhóm tính từ tổng thời lượng active foreground của các app theo nhãn
**hiện tại**. Đổi nhãn có thể thay nhóm của số liệu đã ghi trong ngày/tuần.
Quota nhóm áp dụng cho app đã phân nhóm kể cả công tắc rule riêng tắt;
app được bảo vệ (Windows/agent/browser/terminal/editor) vẫn không bị đóng.

## Minh bạch và báo cáo

Child có bảng7 ngày, thời lượng app, quy tắc hiện tại, lịch sử yêu cầu và phần
“Phần mềm này làm gì?”. Nút xác nhận đọc bản giải thích lưu version/boolean/
timestamp local rồi gửi server. Có thể đổi lại để trao đổi; không tự tắt rules,
không xác minh danh tính trẻ hay thay thế quy trình đồng thuận pháp lý.

Server/agent xóa dữ liệu usage, requests, commands/events quá cửa sổ30 ngày
lịch (hôm nay+29 ngày), lúc start và mỗi giờ. Credentials/profile/policy/catalog
giữ để tiếp tục dùng. Dữ liệu báo cáo cũ trong policy cache cũng được gỡ.
Backup trong data/backups phải do chủ máy quản lý; không thuộc cleanup.
SQLite DELETE không phải công cụ xóa dữ liệu forensic.

## Endpoint và dữ liệu

| API | Nội dung |
|---|---|
| PUT /api/parent/devices/{id}/family | child_name, age_band, group_limits |
| POST /api/parent/devices/{id}/preset | age_band |
| POST /api/parent/devices/{id}/exceptions | UUID id; action break/suspend/resume |
| POST /api/agent/requests | UUID id, day, minutes, reason, kind=time/app, app_id nếu app |
| POST /api/parent/requests/{id}/decision | approved boolean |
| POST /api/transparency (local) | acknowledged boolean; CSRF local |
| GET /api/parent/audit | offset, limit1..100; device_id tùy chọn |

Migration bổ sung cột kind/app_id cho request/outbox; dữ liệu cũ là kind=time.
Thêm bảng app_grants, exception_actions, audit_events. Schema cũ giữ được
tài khoản, pairing, policies và số liệu còn trong retention. Thiết bị demo
không nhận family presets/exceptions dành cho Windows.

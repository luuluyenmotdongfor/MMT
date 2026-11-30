> Tài liệu mốc lịch sử. Bản hiện tại là **0.6.0**; xem [PROJECT_STATUS](PROJECT_STATUS.md), [FAMILY_RULES](FAMILY_RULES.md) và [NETWORK_DNS](NETWORK_DNS.md). Những đoạn “chưa có” bên dưới mô tả thời điểm mốc cũ, không phải phạm vi hiện tại.

# 0.5 — Ứng dụng và lịch sử dụng

## Cách dùng

Sau khi chép bản cập nhật vào repo, chạy `setup.cmd` để cài thêm psutil 7.2.2,
rồi `run_windows.cmd`. Tài khoản và hồ sơ Windows cũ được giữ lại.

1. Mở ứng dụng trên máy con và dùng vài giây. Agent chỉ nhận diện cửa sổ
   foreground trong phiên người dùng đang chạy nó.
2. Trong dashboard phụ huynh, mở **Ứng dụng & Lịch**. Sau heartbeat, ứng dụng
   hiện với đường dẫn, hash và thời gian hôm nay.
3. Chọn **Chỉnh quy tắc**: đặt nhãn/nhóm, bật hạn chế, chọn chặn hoặc quota/lịch.
4. Chọn **Chỉnh lịch dùng máy** để đặt lịch chung. Lịch chung áp dụng độc lập
   với công tắc khóa theo quota ở trang Điều khiển.

Lịch và hạn chế app mới mặc định tắt. Khi được bật, app vi phạm sẽ có popup
30 giây trước khi tiến trình bị kết thúc; thay đổi chưa lưu có thể mất.
UI con luôn có nút hoãn 10 phút. Các hướng dẫn này dành cho sử dụng/demo;
người dùng không cần gửi kiểm tra thủ công để tiếp tục phát triển dự án.

## Quy tắc thời gian

| Nội dung | Quy ước |
|---|---|
| Lịch | UTC+7; thứ Hai = 0, Chủ nhật = 6 |
| Biên | Bao gồm giờ bắt đầu, không bao gồm giờ kết thúc |
| Qua đêm | Thứ Bảy 22:00–01:00 gồm tối thứ Bảy và sáng Chủ nhật trước 01:00 |
| Cả ngày | 00:00–24:00 của ngày đã chọn; UI có checkbox Cả ngày |
| Nhiều khung | Hợp các khung được phép; tối đa 14 khung/một lịch |
| Không bật lịch | Không hạn chế theo lịch đó |
| Quota app | Tổng thời gian foreground active của executable trong ngày |
| Mức ưu tiên | Quota máy (nếu bật khóa), lịch máy, sau đó quy tắc app |
| Trong rule app | Chặn luôn, ngoài lịch, rồi hết quota |
| Xin thêm giờ | Chỉ tăng quota ngày của máy; không tự bỏ lịch hoặc tăng quota app |

Bộ đếm lấy mẫu khoảng 1 giây. Khoảng đầu tiên, chuyển app, idle/lock, sleep,
lỗi đọc hoặc gián đoạn không gán cho app. Vì thế tổng app có thể nhỏ hơn tổng
máy. Qua ngày UTC+7 chuyển sổ usage mới; không chuyển phút dư sang ngày sau.
Phân nhóm do phụ huynh đặt; phần trăm báo cáo được tính theo nhóm hiện tại,
không phân loại nội dung tự động. Chưa có quota chung theo nhóm.

## Luồng dữ liệu và giao thức

`GetForegroundWindow` → PID → psutil đọc executable + creation time → SHA-256.
Agent lưu `applications` và `application_usage` trong SQLite, rồi heartbeat
gửi catalog/tổng thời gian app. Server lưu theo `(device_id, app_id, day)`;
`MAX(old,new)` giữ việc retry không cộng trùng. Policy trả về cùng heartbeat.

| Endpoint mới | Bên gọi | Dữ liệu chính |
|---|---|---|
| `PUT /api/parent/devices/{id}/schedule` | Parent cookie + CSRF | `enabled`, `windows[{days,start,end}]` |
| `PUT /api/parent/devices/{id}/apps/{hash}` | Parent cookie + CSRF | `label`, `category`, `enabled`, `blocked`, `daily_minutes`, `schedule` |
| `POST /api/agent/heartbeat` (mở rộng) | Agent bearer token | `applications`, `app_usage` |
| `GET /api/parent/overview` (mở rộng) | Parent cookie | Catalog, rules, tổng hôm nay/7 ngày |
| `GET /api/state` (mở rộng) | UI local của con | App, quy tắc cache, giờ hôm nay, foreground, lỗi |

Ví dụ lịch cuối tuần (start/end là số phút từ 00:00):

```json
{"enabled": true, "windows": [{"days": [5, 6], "start": 1140, "end": 1200}]}
```

Agent gửi app usage trong 7 ngày gần đây; tổng thời gian máy vẫn gửi cửa sổ
31 ngày như trước. Bản lab giới hạn 100 hash ứng dụng/thiết bị. Đây không phải
chính sách xóa dữ liệu 30 ngày: hiện chưa có tác vụ dọn dữ liệu cũ.

## Cảnh báo và đóng ứng dụng

Controller dùng cùng máy trạng thái với khóa màn hình. Một thông báo xử lý
một tiến trình. Chỉ bắt đầu 30 giây khi popup xác nhận đang hiển thị. Trước khi
đóng, kiểm tra lại rule, PID + thời điểm tạo, user/session, executable path/hash,
và `IsProcessCritical`. Nếu kiểm tra thất bại hoặc mất popup thì dừng thao tác.

`psutil.Process.terminate()` trên Windows dùng TerminateProcess; đây không phải
yêu cầu lưu file hay đóng cửa sổ nhẹ nhàng. Agent không đóng cả cây tiến trình
và không nâng quyền. Trước native call lưu `requested`; sau đó quan sát process
kết thúc mới ghi `closed`. Chưa xác nhận sau 10 giây thì ghi `unconfirmed`.
Restart không gọi lại hành động có thể đã chạy. Hủy/tắt rule trong countdown
có hiệu lực khi agent nhận policy mới.

Mất server: dùng rule/lịch đã cache. Lệnh khóa từ xa chưa thực hiện vẫn bị hủy
khi hết cửa sổ online, như 0.4. Hoãn local ảnh hưởng cả khóa máy và đóng app.
Sau lỗi/gián đoạn hoặc khóa tự động có cooldown 10 phút. Đóng app thành công
không thêm cooldown; app được mở lại sẽ có một cảnh báo mới đủ 30 giây.

## Phạm vi nhận diện

- Hash không đổi khi đổi tên file với cùng nội dung. Khi file được cập nhật,
  hash thay đổi: tạo bản ghi mới và cần đặt lại rule. Chưa kiểm chứng chữ ký
  Authenticode/nhà phát hành và chưa cam kết chống mọi cách đổi tên/vượt hạn chế.
- Chỉ theo dõi các process từng ở foreground trong phiên agent; không quét toàn
  bộ phần mềm cài đặt. App chỉ chạy nền chưa được quan sát sẽ không bị xử lý.
- File lớn hơn 256 MiB, tiến trình thiếu quyền đọc, UWP/shared host và app nhiều
  process có thể không được nhận diện hoặc đóng như app desktop đơn giản.
- Windows/agent/terminal/editor/browser được bảo vệ ở bản lab. Vì vậy công tắc
  hạn chế các app đó bị vô hiệu hóa; vẫn có thể đặt nhãn/nhóm để báo cáo.
- Chỉ gửi tên file, đường dẫn executable, hash và thời lượng. Không gửi tiêu đề
  tài liệu, nội dung cửa sổ, phím gõ, ảnh hay URL. Đường dẫn có thể chứa tên user
  Windows, nên không đưa database thật vào Git hoặc gói demo chia sẻ.

## Kiểm chứng

72 unit tests và 6 nhóm `scripts/check_v05.py` đã qua cùng bộ hồi quy HTTP cũ
trên Linux. Kiểm tra bao gồm sửa policy lúc đang cảnh báo, dữ liệu sai/rollback,
hai thiết bị dùng cùng hash, MAX retry, offline/restart, PID tái sử dụng và file
đổi hash. Native APIs/popup/actions trong test được giả lập, không phải bằng
chứng thao tác trên Windows thật. Node/DOM stub chỉ kiểm tra logic/render chuỗi;
chưa xác nhận bố cục trên trình duyệt thật.

Tài liệu gốc cho nhóm đọc:

- [GetForegroundWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getforegroundwindow)
- [GetWindowThreadProcessId](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowthreadprocessid)
- [psutil 7.2 API](https://psutil.io/7.2/)
- [LockWorkStation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-lockworkstation)

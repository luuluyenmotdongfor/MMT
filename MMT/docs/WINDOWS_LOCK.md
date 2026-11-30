> Tài liệu mốc lịch sử. Bản hiện tại là **0.6.0**; xem [PROJECT_STATUS](PROJECT_STATUS.md), [FAMILY_RULES](FAMILY_RULES.md) và [NETWORK_DNS](NETWORK_DNS.md). Những đoạn “chưa có” bên dưới mô tả thời điểm mốc cũ, không phải phạm vi hiện tại.

# 0.4 — Thông báo và khóa Windows

> Tài liệu này mô tả mốc 0.4. Bản hiện tại 0.5 thêm lịch máy/app và đóng ứng
> dụng sau cảnh báo, xem [APPS_SCHEDULE.md](APPS_SCHEDULE.md). Các kịch bản
> Windows bên dưới được giữ cho nhóm tham khảo; người dùng đã yêu cầu không
> dùng kiểm tra thủ công làm điều kiện tiếp tục phát triển.

## Chạy bản cập nhật

Dừng cửa sổ chạy cũ bằng Ctrl+C. Nếu hỏi `Terminate batch job (Y/N)?`, gõ Y.
Giải nén gói cập nhật vào thư mục repo, rồi chạy:

```powershell
.\run_windows.cmd
```

Không cần thêm gói pip; Tkinter là thành phần tùy chọn đi kèm bộ cài Python.
Nếu cửa sổ thông báo không mở được, bộ đếm vẫn chạy nhưng khóa không thực hiện;
trạng thái lỗi hiện trong mục Điều khiển. Cần sửa bộ cài Python/Tcl-Tk nếu thiếu.

Giữ tài khoản và ghép đôi 0.3. Không xóa `data/` hoặc tạo thiết bị mới nếu đã
có hồ sơ Windows. Nếu bắt đầu từ 0.2, ghép hồ sơ Windows theo WINDOWS_COUNTER.md.

## Kịch bản thử lần lượt

Phụ huynh: http://127.0.0.1:8000/dashboard — chọn **Điều khiển**.
Con: http://127.0.0.1:8765. Giữ launcher mở; không cần mở tab con để nhận popup.

1. **Hủy trước khi khóa**: bấm “Nhắc & khóa sau 30 giây”. Trong khoảng 5 giây,
   cửa sổ desktop phải xuất hiện, đếm từ 30 giây. Bấm “Hủy lệnh” trên dashboard
   sớm trong lúc đếm. Trạng thái đi qua “Đang gửi yêu cầu hủy” rồi “Đã hủy”.
   Cửa sổ đóng và Windows không khóa.
2. **Khóa thật**: lưu bài đang làm; gửi lại lệnh và để hết đếm ngược. Windows
   phải chuyển sang màn hình đăng nhập. Đăng nhập lại bình thường. Dashboard
   chỉ hiện “Đã xác nhận khóa” khi agent đã quan sát trạng thái khóa qua WTS.
   “Đã gửi Windows · chờ xác nhận” không đồng nghĩa thành công.
3. **Hoãn**: gửi một lệnh nữa, bấm “Hoãn khóa 10 phút (bản lab)” trên popup
   hoặc trang con. Lệnh đang chờ bị hủy, các lần khóa tiếp theo hoãn 10 phút.
   Đóng popup bằng nút X cũng hoãn. Không thể thu hồi một yêu cầu native đã gửi.
4. **Theo quota**: sau thời gian hoãn/cooldown, đặt hạn mức thấp hơn thời gian
   đã dùng trong Tổng quan. Bật “Khóa khi hết hạn mức” trong Điều khiển. Khi
   hoạt động trên máy sẽ xuất hiện cảnh báo. Tắt lại tùy chọn trước khi hết
   30 giây: cảnh báo phải hủy sau nhịp đồng bộ. Có thể thử duyệt thêm đủ phút
   để remaining > 0 thay cho tắt policy; cảnh báo quota cũng phải hủy.
5. **Đóng tab**: lặp lại cảnh báo với tab con đã đóng; popup desktop vẫn phải
   hiện. Chỉ thu nhỏ popup không phải đồng ý khóa: nếu không còn xác nhận cửa
   sổ hiển thị, agent hủy lần đó và ghi lỗi.

Bật khóa theo quota mặc định TẮT, kể cả khi nâng cấp hồ sơ đang quá hạn mức.
Khi hết giờ, con vẫn có đủ 30 giây cảnh báo sau khi popup xác nhận hiển thị.
Trong lúc cảnh báo và hoãn, bộ đếm tiếp tục ghi nhận usage thật.

## Cách hoạt động để nhóm giải thích

1. Dashboard gửi POST qua HTTP tới server, kèm cookie session và CSRF. Chỉ có
   hành động cố định khóa màn hình; không nhận lệnh hệ điều hành tùy ý.
2. Server ghi UUID và hạn 120 giây vào SQLite. Agent nhận lệnh ở heartbeat
   5 giây tiếp theo, xác thực bằng bearer token riêng của thiết bị.
3. Agent ghi lệnh local, yêu cầu tiến trình Tk hiển thị cảnh báo qua pipe
   stdin/stdout do agent tạo. Đây chưa phải named pipe giữa service và tray.
4. Tk xác nhận cửa sổ đang hiện. Agent bắt đầu đồng hồ monotonic 30 giây,
   tiếp tục kiểm tra phiên, kết nối và popup. Sleep hoặc gián đoạn hủy lần này.
5. Trước khi gọi LockWorkStation, agent ghi trạng thái `requested` bền vững.
   Crash ở giữa có thể khiến lệnh chưa được gọi; ưu tiên không khóa lặp.
6. API trả thành công chỉ nghĩa là đã nhận yêu cầu. Agent đợi tối đa 10 giây
   để mẫu WTS báo khóa; khi đó mới ghi `locked`, nếu không ghi `unconfirmed`.
7. Kết quả lưu local và gửi lại qua heartbeat; server không ghi đè kết quả
   cuối bằng một báo cáo cảnh báo cũ. Retry cùng UUID không tạo khóa lần hai.

## Tính nhất quán và phục hồi

- Restart khi đang cảnh báo: hủy lệnh cũ, không tiếp tục một đếm ngược bất ngờ.
- Restart sau khi đã đánh dấu gọi native: báo chưa xác nhận; không gọi lại.
- Lệnh từ phụ huynh mất kết nối server >=15 giây khi chờ: hủy. Quota đã cache
  vẫn có thể cảnh báo/khóa offline nếu đã được bật từ trước.
- Lệnh hết 120 giây không được thực hiện muộn. Dashboard offline không gửi
  lệnh mới; cần agent online và popup sẵn sàng.
- Hủy là best effort qua heartbeat: nếu native đã được gọi trước khi agent
  nhận hủy, không thể mở khóa từ server. Kết quả thực thi đến muộn vẫn được ghi.
- Sau lần khóa tự động hoặc một số lần xử lý gián đoạn, có cooldown 10 phút.
  Nếu quota còn hết, máy active trở lại và hết cooldown, cảnh báo mới xuất hiện.
- Hoãn local 10 phút áp dụng cả lệnh phụ huynh và quota; lưu qua restart.
- Ctrl+C dừng launcher, agent và popup; không thay mật khẩu, firewall hoặc DNS.
- Dùng tài khoản Windows của mình để mở khóa; ứng dụng không hỗ trợ mở khóa từ xa.

## API mới

| Endpoint | Vai trò |
|---|---|
| `PUT /api/parent/devices/{id}/control-policy` | Bật/tắt `lock_on_limit` |
| `POST /api/parent/devices/{id}/commands` | Tạo lệnh khóa với UUID idempotency |
| `POST /api/parent/commands/{id}/cancel` | Yêu cầu agent hủy lệnh đang chờ |
| `POST /api/agent/heartbeat` | Thêm capability, kết quả lệnh; trả lệnh và policy |
| `POST /api/control/defer` trên agent | Hoãn local 10 phút, có kiểm tra CSRF/Origin |

Server thêm `commands`, `control_audit`, các cột control trên devices. Agent
thêm `local_commands` và settings cooldown/pause; migration giữ dữ liệu cũ.
Audit hiện chỉ gồm tính năng điều khiển, chưa phải audit đầy đủ của đề.

## Kiểm tra tự động và giới hạn

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\check_v04.py
```

Các kiểm tra tạo DB tạm và giả lập Windows/popup/native; không khóa máy test.
Chưa thay thế các ca thủ công ở trên. Bản 0.4 cần người dùng kiểm chứng Windows.
Agent còn ở user session, có thể bị tắt; con có thể hoãn hoặc tự mở khóa. Đây
là bước thực thi đồ án có phục hồi, chưa chống vượt giới hạn. Khóa theo lịch,
chặn app, DNS và service sẽ là các bước riêng. Giao tiếp còn HTTP loopback,
chưa điều khiển từ điện thoại khác hay Internet.

Nguồn chính thức:
- https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-lockworkstation
- https://docs.python.org/3/library/tkinter.html
- https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfoex_level1_w

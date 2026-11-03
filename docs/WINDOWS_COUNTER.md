> Tài liệu mốc lịch sử. Bản hiện tại là **0.6.0**; xem [PROJECT_STATUS](PROJECT_STATUS.md), [FAMILY_RULES](FAMILY_RULES.md) và [NETWORK_DNS](NETWORK_DNS.md). Những đoạn “chưa có” bên dưới mô tả thời điểm mốc cũ, không phải phạm vi hiện tại.

# 0.3.0 — Bộ đếm hoạt động Windows

> Bản 0.5 đã thêm thời lượng từng app và lịch; xem [APPS_SCHEDULE.md](APPS_SCHEDULE.md).
> Các phần ghi chưa có tính năng bên dưới là phạm vi của mốc 0.3.

> Phần này mô tả bộ đếm được đưa vào từ 0.3. Từ 0.4 có thêm cảnh báo/khóa
> tùy chọn; xem [WINDOWS_LOCK.md](WINDOWS_LOCK.md). Các giới hạn “chưa khóa”
> bên dưới là phạm vi lịch sử của 0.3.

Đây là bước đầu phần Windows thật trong roadmap (M4). Agent chạy trong phiên
người dùng. Chưa phải Windows Service, chưa khóa máy/chặn ứng dụng.

## Chạy sau khi nâng từ 0.2.0

1. Dừng demo cũ bằng Ctrl+C, Y/Enter nếu được hỏi. Chép bản cập nhật vào repo.
2. Chạy `./run_windows.cmd` trong PowerShell. Không cần cài thêm thư viện hoặc
   chạy Administrator. Launcher kiểm tra đọc được API Windows rồi mở hai trang.
3. Đăng nhập phụ huynh bằng mật khẩu đã tạo. Thêm một thiết bị tên
   **Lenovo - Windows thật**, lấy mã ghép đôi và nhập vào trang của con.
4. Sau ghép đôi, bộ đếm tự chạy khi máy đang được sử dụng. Trang của con hiển
   thị trạng thái đang dùng/nghỉ/khóa và lịch sử thay đổi gần nhất.
5. `run_demo.cmd` vẫn mở hồ sơ demo riêng. Chỉ chạy một launcher tại một thời
   điểm vì cả hai dùng cùng cổng 8000/8765.

Hồ sơ Windows mới dùng `data/agent-windows.sqlite3`. Hồ sơ demo cũ vẫn ở
`data/agent.sqlite3`; tài khoản phụ huynh và server vẫn ở `data/server.sqlite3`.
Server thêm các cột bằng migration, giữ dữ liệu cũ và gắn nhãn demo cho thiết
bị 0.2.0. Dashboard/báo cáo tách số liệu Windows khỏi demo.

## Quy tắc tính giờ hiện tại

| Tình huống | Hành vi |
|---|---|
| Phiên đang hoạt động, vừa có thao tác chuột/phím | Tự tính thời gian |
| Không thao tác từ 60 giây trở lên | Dừng tính; thao tác trở lại thì tự tiếp tục |
| Khóa bằng Win+L hoặc chuyển sang phiên khác | Dừng tính |
| Sleep/hibernate hoặc vòng lấy mẫu gián đoạn >3 giây | Bỏ khoảng không xác định; lấy mẫu lại khi hoạt động |
| Dừng agent hoặc tắt máy | Không đo được khoảng đó; khởi động lại giữ số đã lưu |
| Hết hạn mức | Còn lại = 0, hiện nhắc; vẫn đo phần dùng tiếp vì chưa chặn Windows |
| Mất kết nối server | Tiếp tục đo và lưu local; gửi lại khi server có lại |
| API Windows lỗi hoặc chưa biết trạng thái | Dừng tính và hiện lỗi; không đổi sang số liệu giả |
| Sang ngày mới UTC+7 | Usage ngày mới, không mang phút thưởng cũ sang |

Đây là **ước lượng thời gian hoạt động dựa trên tương tác**, không phải thời
lượng toàn bộ màn hình bật. 60 giây đầu sau thao tác cuối vẫn được tính; xem
video/đọc tài liệu không chạm chuột phím trên 60 giây có thể bị xem là nghỉ.
Ngưỡng này là quyết định triển khai ban đầu, chưa phải định nghĩa đã được thầy
chốt. Mỗi mẫu khoảng 1 giây; các khoảng chuyển trạng thái không rõ bị bỏ, nên
không coi đây là đo chính xác tuyệt đối. Chưa thống kê riêng từng ứng dụng.

Agent chỉ đọc thời điểm thao tác cuối, không nội dung phím, không chụp màn
hình, không gửi tên tài khoản Windows. Lịch sử trạng thái giữ tối đa 50 mốc
local, UI hiển thị 10 mốc gần nhất. Dashboard chỉ nhận trạng thái gần nhất.

## Tự kiểm tra trên Windows

Sau ghép đôi, thử từng trường hợp:

1. Di chuyển chuột/gõ trong 10–15 giây: thời gian đã dùng tăng.
2. Bỏ tay khỏi chuột/phím ít nhất 65 giây: UI tự đổi sang nghỉ, số đã dùng dừng.
   Không cần bấm refresh. Chạm chuột: tự tiếp tục sau 1–2 mẫu.
3. Win+L, chờ 10 giây rồi mở khóa: xem **Trạng thái gần đây** có mốc khóa;
   thời gian khóa không bị cộng nguyên khoảng đó.
4. Sleep rồi đánh thức: tổng thời gian không nhảy thêm nguyên thời gian ngủ.
5. Tắt launcher và chạy lại: đã ghép và số phút vẫn còn, bộ đếm tự lấy mẫu lại.
6. Đặt hạn mức 1 phút: khi vượt hạn mức, phần còn lại bằng 0 nhưng số **đã dùng**
   vẫn tăng nếu máy còn hoạt động. Xin/duyệt thêm giờ vẫn hoạt động như 0.2.0.

Nếu launcher báo `Windows activity check failed`, chạy công cụ chỉ đọc:

```powershell
.\.venv\Scripts\python.exe scripts\check_windows_activity.py --seconds 90 --idle-seconds 10
```

Ngưỡng 10 giây chỉ thuộc lần chẩn đoán này, không đổi policy hay dữ liệu thật.
Công cụ in trạng thái, số giây idle và số giây đủ điều kiện; thử ngồi yên,
khóa/mở khóa. Nó chỉ liệt kê trạng thái quan sát được, không tự tuyên bố mọi
trường hợp đều PASS. Gửi log lỗi nếu có; không gửi database hoặc token.

## Nhóm đọc code theo thứ tự

1. `agent/windows_activity.py`: ctypes gọi GetLastInputInfo, GetTickCount64,
   QueryUnbiasedInterruptTime và WTSQuerySessionInformationW trong phiên hiện tại.
2. `agent/activity.py`: chỉ cộng khoảng ngắn có hai đầu đều active, cùng ngày.
   Đồng hồ unbiased không bao gồm thời gian sleep; thêm kiểm tra khoảng gián đoạn.
3. `agent/core.py`: cộng usage, giữ trên SQLite, trạng thái và lịch sử local;
   gửi heartbeat. Chế độ Windows tự chạy và tiếp tục đo sau quota.
4. `server/database.py`: migration có thể chạy lại; default demo cho dữ liệu cũ.
5. `server/main.py`: ghi mode lúc enroll, nhận trạng thái, báo cáo tách hai mode.

HTTP/JSON vẫn chạy trên loopback. Chưa thêm WebSocket, TLS, truy cập điện thoại
qua LAN hoặc socket TCP/UDP trực tiếp. Chưa có chống sửa DB, đổi đồng hồ, tắt
agent hay vượt hạn mức. Cần chốt định nghĩa screen time với thầy trước bản cuối.

## Bằng chứng máy build

- 27 unit tests PASS trên Linux/Python 3.12.14: clock, trạng thái, native-buffer
  giả lập, quota, restart, migration và giữ riêng mode.
- `scripts/check_m2.py`: 11 nhóm PASS; bao gồm 5 HTTP checks M1.
- `scripts/check_v03.py`: 3 nhóm HTTP PASS; đầu vào Windows **được giả lập**,
  kiểm chứng riêng report/mode/trạng thái/restart, không chứng minh API Windows chạy.
- Kiểm tra cú pháp JS, ID HTML và logic render báo cáo với DOM stub: PASS.
  Chưa kiểm thử render/layout trình duyệt tự động trong môi trường build.
- **Chưa chạy native Windows trên máy build.** Việc thử các tình huống phía
  trên trên máy người dùng là bước xác nhận cần thiết tiếp theo.

## Tài liệu API chính thức

- [GetLastInputInfo](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo)
- [WTSINFOEX_LEVEL1_W: trạng thái khóa phiên](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfoex_level1_w)
- [WTSQuerySessionInformationW](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/nf-wtsapi32-wtsquerysessioninformationw)
- [QueryUnbiasedInterruptTime](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-queryunbiasedinterrupttime)

# Trạng thái MMT — 0.6.0

> Tài liệu của mốc trước. Kết quả hiện tại, tệp nộp và phần còn thiếu được cập nhật trong [biên bản đối chiếu](NGHIEM_THU.md).

Cập nhật **03/11/2026**. Bản bàn giao có thể chạy/demo; chưa phải sản phẩm
kiểm soát thiết bị hoàn chỉnh để triển khai thực tế.

## Tiến độ: khoảng 80% (79/100 theo bảng nội bộ)

Đây là ước lượng khối lượng/chức năng từ ảnh, **không phải điểm của thầy hoặc
tỷ lệ kiểm thử Windows thành công**. Chưa có rubric đầy đủ. Điểm từng nhóm
bao gồm phần triển khai và các giới hạn kiểm chứng đã biết.

| Nhóm việc | Đạt / trọng số | Phần còn thiếu |
|---|---:|---|
| Tài khoản, ghép đôi, chính sách theo thiết bị | 8 / 8 | Một tài khoản gia đình; không có quota chia sẻ nhiều máy |
| HTTP, TLS, WebSocket, socket DNS | 10 / 10 | Chạy qua mạng thật tại build; LAN điện thoại chưa xác nhận |
| Đếm thời gian, quota tổng | 8 / 8 | Native 0.3 chỉ được người dùng báo chạy; chưa có đủ ca Windows |
| Khóa máy, ngoại lệ, kết quả lệnh | 8 / 10 | Native lock/Tk chưa được kiểm chứng tại build |
| Nhận diện, đo và hạn chế app | 8 / 12 | Chưa chữ ký nhà phát hành; app nâng quyền/UWP/nhiều process còn giới hạn |
| Lịch, quota nhóm, yêu cầu, hồ sơ tuổi | 10 / 10 | Các mẫu là lựa chọn của bản lab, không trùng mọi chi tiết UI thầy |
| Lọc web, danh mục, SafeSearch/YouTube | 6 / 10 | Tự nhập domain; phải định tuyến DNS; DoH/VPN/cache có thể vượt |
| UI phụ huynh/con, báo cáo | 7 / 8 | DOM logic đã kiểm tra; chưa có kiểm chứng bố cục trình duyệt thật |
| Offline, retention, audit/phân trang | 8 / 8 | Xóa logic khi chạy; không xóa forensic hoặc bản backup |
| Windows Service, tray và IPC giữa các quyền | 0 / 10 | Chưa triển khai |
| Tài liệu, kiểm tra, gói ZIP, master prompt | 6 / 6 | Người dùng tự commit/push ZIP vào GitHub |
| **Tổng** | **79 / 100** | **Làm tròn: khoảng 80%** |

Các giới hạn nêu trong cột cuối vẫn có thể cần xử lý dù nhóm đó đạt đủ điểm
nội bộ. Không cộng phần trăm dựa vào số file, số dòng hoặc số test.

## Phần mới hoàn thành ở 0.6

- DNS proxy loopback UDP/TCP: framing TCP 2 byte, giới hạn số worker, timeout,
  kiểm tra response identity, UDP→TCP fallback, NXDOMAIN cho tên miền bị chặn.
- Chính sách DNS theo từng máy: allow/block, 5 nhóm domain tự nhập, lịch nhóm,
  Google SafeSearch (.com/.com.vn), YouTube Restricted Mode Strict.
- HTTPS LAN ở 8443 với CA lab/certificate riêng; agent xác minh CA + hostname.
  WebSocket có bearer token đánh thức HTTP sync; heartbeat 5 giây dự phòng.
- Quota nhóm app, hồ sơ/tên gọi/nhãn tuổi, 3 mẫu tổng giờ và quota nhóm.
- Xin mở app theo hash và phút thực tế từ lúc duyệt; hết ngày tự hết hạn.
  Quy tắc riêng/nhóm app được miễn tạm, tổng giờ và lịch máy vẫn áp dụng.
- Tạm dừng tính giờ/thực thi tự động 15 phút; bỏ các quota thời lượng hôm nay;
  kết thúc ngoại lệ. UUID chống gửi lại thành lệnh mới.
- Báo cáo tuần cho con; màn hình giải thích và xác nhận đọc có thể thay đổi.
- Nhật ký quản lý có phân trang/lọc; retention 30 ngày lịch ở server/agent,
  dọn lúc khởi động và mỗi giờ. Catalog/cấu hình/danh tính giữ để tiếp tục dùng.
- Setup sao lưu database cũ bằng SQLite backup vào data/backups trước cập nhật.
- Master prompt đầy đủ trong README và file riêng, tài liệu mạng/demo/bảo vệ,
  một lệnh kiểm tra tự động và ZIP đầy đủ mã nguồn.

## Bằng chứng kiểm tra

Máy build: Linux, Python **3.12.14**, dependencies cố định trong requirements-lock.txt.
Không có môi trường Windows hoặc trình duyệt đồ họa để thực thi native.

| Kiểm tra | Kết quả |
|---|---|
| unittest discover | **100 PASS** |
| check_m2.py | **11 nhóm PASS**, bao gồm 5 kiểm tra HTTP M1 |
| check_v03.py | **3 nhóm PASS** |
| check_v04.py | **6 nhóm PASS** |
| check_v05.py | **6 nhóm PASS** |
| check_v06.py | **4 nhóm PASS**: HTTPS, WSS auth, watcher/reconnect, DNS offline |
| check_family.py | **7 nhóm PASS**: hồ sơ, app request, ngoại lệ, minh bạch, audit, retention, local API |
| Node check_ui.cjs | Tất cả trang parent/con, escape HTML, editor lịch, nhóm báo cáo — PASS bằng DOM stub |
| Python compile, JS syntax, pip check, git diff check | PASS |
| Backup SQLite | PASS với DB tạm, đường dẫn có dấu cách |

**37 nhóm HTTP/network**, không cộng 5 M1 lần nữa. DNS gửi gói socket thật
đến upstream fixture; TLS/WSS chạy dịch vụ Uvicorn thật. Không dùng native lock/
terminate trong các test. Sau sửa cache cũ và thêm kiểm tra migration request0.5,
bộ cuối cùng 100 unit tests và DOM stub được chạy lại PASS. Tải dependency wheel
Windows x64/Python3.13 cũng thành công; đây không phải kiểm thử native Windows.

Bằng chứng người dùng đã có trước đây: M1 5/5 trên Windows/Python 3.13.13;
demo 0.2 và bộ đếm 0.3 được báo chạy. Không suy ra 0.6 đã chạy Windows từ các log đó.

## Giới hạn còn phải giữ rõ

- User-session agent có thể bị tắt. Popup Tk không phải tray hay Windows Service.
  Cần thiết kế SYSTEM service + UI user-session + IPC có xác thực trước khi thêm.
- Chưa signer/Authenticode; hash thay đổi khi app cập nhật. Đổi tên thành tên
  được bảo vệ của lab hoặc shared host có thể vượt quy tắc: không chống can thiệp.
- Đóng tiến trình sau khi app đã chạy, không ngăn thực thi tại kernel. Lưu bài
  trước popup; TerminateProcess có thể làm mất thay đổi chưa lưu.
- Active/idle dựa vào input; xem video không thao tác có thể được tính là nghỉ.
  Tổng app có thể thấp hơn tổng máy do bỏ khoảng chuyển app/lỗi đọc.
- DNS không lọc nội dung bên trong trang, không tự phân loại domain trên Internet.
  Không tự đổi DNS Windows. 5353 dành cho demo trực tiếp; OS cần proxy cổng 53.
  DoH/VPN, IPv6 DNS khác và cache có thể bypass.
- SafeSearch/YouTube là chuyển tên miền theo hướng dẫn nhà cung cấp; không
  chứng minh đã lọc mọi video/nội dung thật. Chưa kiểm tra với điện thoại thật.
- Nghỉ 15 phút trong bản này nghĩa là tạm dừng tính giờ/auto rules, không ép trẻ
  nghỉ hoặc khóa 15 phút. Bỏ quota hôm nay vẫn giữ chặn app, lịch và DNS.
- Một account gia đình, từng device có quota riêng; chưa role nhiều phụ huynh
  hoặc một hồ sơ trẻ dùng chung quota nhiều máy.
- Retention là DELETE logic của dữ liệu báo cáo/sự kiện, chạy khi chương trình
  hoạt động. Backup thủ công/setup, profile và policy không tự xóa sau 30 ngày.

## Git và gói bàn giao

Bằng chứng push cuối người dùng cung cấp: `0de717d` trên main (0.2).
Các checkpoint mới được chuẩn bị cục bộ; **không push trực tiếp lên GitHub**.
ZIP 0.6 chứa toàn bộ source cần thiết; chép lên bản 0.2–0.5, không phải cài
từng bản trung gian. User tự chạy setup, commit và push theo README.

Không chứa database, môi trường Python, token, private key hoặc lịch sử Git.
Sau khi người dùng push, assistant ở tài khoản mới cần kiểm tra trạng thái thực
tế; SHA commit mới do Git trên máy người dùng tạo, không được tự đoán.

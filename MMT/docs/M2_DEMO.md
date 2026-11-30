> Tài liệu mốc lịch sử. Bản hiện tại là **0.6.0**; xem [PROJECT_STATUS](PROJECT_STATUS.md), [FAMILY_RULES](FAMILY_RULES.md) và [NETWORK_DNS](NETWORK_DNS.md). Những đoạn “chưa có” bên dưới mô tả thời điểm mốc cũ, không phải phạm vi hiện tại.

# Chạy thử 0.2.0

Bản này gộp M2 (kết nối) với các chức năng demo của M3 trong roadmap. UI dùng
số liệu của agent đang chạy, không dùng số liệu cố định. Master prompt để cuối
buổi theo yêu cầu người dùng.

## Demo trong vài phút

1. Dừng `run_server.cmd` cũ bằng Ctrl+C, nhập Y nếu được hỏi. Không nhập lệnh
   mới vào chỗ đang hỏi Y/N.
2. Trong PowerShell tại repo chạy `./run_demo.cmd`. Chỉ cần một cửa sổ.
3. Trang phụ huynh tự mở: tạo mật khẩu, thêm thiết bị tên `Máy học của An`.
4. Nhập mã ghép đôi vào trang của con; mã dùng một lần, hết hạn sau 10 phút.
5. Phụ huynh đổi giới hạn xuống **1 phút** để thử nhanh; chờ khoảng 5 giây.
6. Con bấm **Bắt đầu demo**. Đếm đến 0 thì đồng hồ dừng, hiện lý do. Windows
   vẫn hoạt động bình thường vì chưa có cơ chế chặn.
7. Con xin thêm **5 phút**, nhập lý do. Phụ huynh duyệt; con nhận thêm giờ rồi
   bấm Bắt đầu để tiếp tục. Thử một yêu cầu khác và chọn Từ chối.
8. Xem Tổng quan và Báo cáo. Tắt demo bằng Ctrl+C, chạy lại: ghép đôi, giới hạn,
   dữ liệu và yêu cầu vẫn còn; đồng hồ bắt đầu ở trạng thái tạm dừng.

## Nhóm cần hiểu gì?

- **Hai tiến trình**: server cổng 8000 và agent cổng 8765. Hai tab chỉ là giao
  diện; agent giao tiếp với server độc lập với việc mở/đóng tab.
- **HTTP/JSON trên TCP**: agent gửi các POST, server trả JSON. Đây là lập trình
  ứng dụng mạng qua thư viện; chưa phải tự dùng `socket.send/recv`, chưa có WebSocket.
- **Ghép đôi**: phụ huynh tạo mã ngắn hạn; agent sinh token bí mật, đăng ký thiết
  bị bằng mã. Sau đó agent dùng `Authorization: Bearer ...`. Server chỉ lưu hash token.
- **Heartbeat 5 giây**: báo tổng thời gian từng ngày và nhận giới hạn/phản hồi.
  Quá 15 giây không có heartbeat thì dashboard xem thiết bị là offline. Đây là
  thông số demo; ảnh thầy ghi heartbeat 60 giây. Giao diện tải lại số liệu 1–2 giây.
- **Gửi lại an toàn**: usage gửi tổng tích lũy, server lấy MAX, không cộng mỗi
  lần nhận. Yêu cầu có UUID; cùng UUID gửi lại không tạo yêu cầu thứ hai. Quyết
  định và cộng giờ nằm trong một transaction; duyệt hai lần không cộng hai lần.
- **Mất kết nối server**: agent tiếp tục dùng giới hạn đã lưu, lưu usage và yêu
  cầu ở SQLite, gửi lại khi server trở lại. `check_m2.py` có tình huống này.
  Tắt Wi-Fi không làm đứt kết nối `127.0.0.1`; muốn thử phải dừng tiến trình server
  riêng hoặc chạy bộ kiểm tra tự động.
- **Ngày và đồng hồ**: hạn mức theo ngày Việt Nam UTC+7. Phút thưởng chỉ thuộc
  hôm được xin. Bộ đếm dùng monotonic, bỏ khoảng gián đoạn trên 3 giây; đây là
  quy tắc demo, chưa phải thuật toán phát hiện Windows idle/sleep chuẩn.
- **Quyền**: phụ huynh dùng session cookie HttpOnly/SameSite và CSRF; thiết bị
  dùng token riêng. Agent local có nonce CSRF và kiểm tra Origin/Host. Người có
  toàn quyền máy vẫn có thể đọc/sửa DB: chưa có chống can thiệp/Windows Service.

## API chính

| API | Người gọi | Ý nghĩa |
|---|---|---|
| `POST /api/setup`, `/api/login` | Giao diện phụ huynh | Tạo mật khẩu lần đầu / đăng nhập |
| `GET /api/parent/overview` | Phụ huynh có session | Thiết bị, yêu cầu và số liệu 7 ngày |
| `POST /api/parent/pair-codes` | Phụ huynh có session + CSRF | Tạo mã ghép đôi |
| `POST /api/agent/enroll` | Agent có mã | Đăng ký thiết bị và token |
| `POST /api/agent/heartbeat` | Agent có token | Gửi usage, nhận giới hạn và phản hồi |
| `PUT /api/parent/devices/{id}/policy` | Phụ huynh | Đổi số phút cơ bản mỗi ngày |
| `POST /api/agent/requests` | Agent | Xin thêm giờ với UUID |
| `POST /api/parent/requests/{id}/decision` | Phụ huynh | Duyệt / từ chối |

Các endpoint `/api/state`, `/api/pair`, `/api/timer`, `/api/requests` trên cổng
8765 chỉ phục vụ giao diện con. `/docs` ở cổng 8000 có schema API server.

## Khi có lỗi

- `Port ... already in use`: server/demo cũ còn chạy. Quay lại cửa sổ đó, Ctrl+C.
- Mã hết hạn hoặc đã dùng: phụ huynh tạo mã mới. Agent đã ghép thì không cần nhập
  lại sau khởi động. Không xóa DB để xử lý một lỗi kết nối thông thường.
- Chưa thấy đổi giới hạn: giữ server và agent hoạt động, đợi một nhịp 5 giây.
- Chỉ thấy JSON: mở `/dashboard`, không phải `/` hoặc `/health`.
- Trang trắng/cũ sau cập nhật: Ctrl+F5. UI không cần tải tài nguyên ngoài Internet.
- Quên mật khẩu: bản demo chưa có phục hồi mật khẩu. Không tự xóa `data/`, vì
  sẽ mất dữ liệu và thông tin ghép đôi; ghi nhận lỗi để xử lý riêng.

## Phần tiếp theo

Đo thời gian Windows thật, phát hiện idle/khóa/ngủ và thông báo công khai; sau
đó mới thực thi chặn, lịch ứng dụng và DNS. Cần xác nhận tiêu chí thầy về socket
trực tiếp. M2 chưa có TLS/LAN, nhận diện app, bộ quy tắc tuổi, xóa dữ liệu 30 ngày
hoặc installer. Dashboard co giãn trên màn hình nhỏ, nhưng chưa mở truy cập từ
điện thoại khác vì server đang bind loopback.

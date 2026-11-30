# Changelog — hiện tại 0.6.0

## 0.6.0 — 03/11/2026

- Thêm DNS proxy UDP/TCP và quản lý tên miền/danh mục, SafeSearch/YouTube.
- Thêm HTTPS LAN/certificate lab, authenticated WebSocket, reconnect và fallback.
- Thêm quota nhóm, hồ sơ/mẫu tuổi, xin mở ứng dụng và grant có deadline.
- Thêm pause15phút, bỏ quota hôm nay, resume với UUID chống lặp.
- Thêm báo cáo tuần của con, xác nhận đọc giải thích có thể thay đổi.
- Thêm audit phân trang/lọc, cleanup30ngày, SQLite backup trước setup.
- Migration cộng thêm cột/bảng, giữ tài khoản/pairing; không trộn Windows/demo.
- Thêm verify.py, network/family tests; tổng100 unit và 37 nhóm HTTP/network PASS.
- Viết lại master prompt và nhúng đầy đủ trong README, cập nhật tài liệu bàn giao.
- Chưa Service/tray/Authenticode; chưa kiểm chứng native Windows0.4+ hoặc phone.

## Lịch sử trước 0.6

# Nhật ký thay đổi

## 0.5.0 — 2026-11-03

- Foreground executable tracker dùng psutil 7.2.2 + Win32, hash SHA-256/cache,
  lưu usage từng app và báo cáo 7 ngày theo app/nhóm.
- Lịch tuần UTC+7 (có qua đêm), lịch dùng máy, quota/lịch/chặn từng app.
- Sau cảnh báo 30 giây có thể kết thúc process đã quan sát; kiểm tra identity,
  PID reuse, user/session, critical process; giữ app hệ thống/công cụ làm bài.
- Policy cache offline, retry MAX, dữ liệu cô lập theo thiết bị; migration giữ
  account/pairing, app và lịch mới mặc định tắt. Giao diện phụ huynh/con cập nhật.
- 72 unit tests; HTTP M2/0.3/0.4/0.5: 11/3/6/6 nhóm PASS trên Linux, Windows
  input/actions giả lập. JavaScript/DOM-stub checks PASS, không phải browser QA.
- Native Windows/Tk chưa được kiểm chứng. Không chờ người dùng check thủ công
  theo yêu cầu mới; master prompt giữ nguyên đến cuối buổi.

## 0.4.0 — 2026-11-03

- Lệnh khóa Windows có cảnh báo desktop 30 giây, trang Điều khiển, hủy lệnh.
- Quota locking opt-in (mặc định tắt), hoãn local và cooldown 10 phút.
- Kết quả requested/locked/unconfirmed riêng biệt; UUID, TTL, ACK bền vững,
  không gọi lại native action sau crash; audit điều khiển trong SQLite.
- Giữ dữ liệu 0.2/0.3 qua migration; không đổi master prompt theo yêu cầu.
- 49 unit tests, 11 nhóm M2, 3 nhóm 0.3 và 6 nhóm 0.4 trên Linux. Popup và khóa
  Windows thật chưa xác nhận. 0.3 được người dùng báo chạy được.

## 0.3.0 — đo hoạt động Windows, 03/11/2026

- Bổ sung sampler Win32 (idle/lock/session), bộ đếm tự động, loại khoảng sleep/gap.
- Ghi nhận usage cả khi vượt quota; chưa khóa/chặn hệ điều hành.
- Hồ sơ Windows riêng, migration giữ dữ liệu cũ và báo cáo riêng Windows/demo.
- Giao diện trạng thái/lịch sử, launcher Windows và công cụ chẩn đoán chỉ đọc.
- 27 unit tests, 11 nhóm hồi quy M2 và 3 nhóm HTTP 0.3 PASS trên Linux; các
  đầu vào Windows được giả lập. Chờ kiểm chứng Windows/API/UI thực ở máy người dùng.
- Đã xác nhận remote 0.2 tại `0de717d`. Master prompt để cuối buổi, không sửa.

## 0.2.0 — demo kết nối, 03/11/2026

- Thêm đăng nhập phụ huynh, session/CSRF, pairing/token, heartbeat và SQLite.
- Thêm dashboard, UI con, hạn mức, bộ đếm demo, yêu cầu/duyệt/từ chối và báo cáo.
- Cache và outbox cục bộ, gửi lại an toàn, dữ liệu tồn tại sau restart.
- Thêm `run_demo.cmd` chạy hai tiến trình bằng một lệnh; không thêm dependency.
- 11 nhóm integration qua HTTP thật và 6 counter tests PASS trên Linux/Python 3.12.14.
- Chưa thực thi Windows enforcement; chờ chạy M2 trên Windows người dùng.
- Theo yêu cầu người dùng, master prompt để cuối buổi, chưa cập nhật ở bản này.

## 0.1.0 — M1, kiểm chứng ngày 03/11/2026

- Thêm server FastAPI với `/`, `/health`, schema phản hồi và tài liệu OpenAPI.
- Thêm script thiết lập môi trường, chạy server trên Windows và kiểm tra HTTP.
- Thêm dependency lock và quy tắc xuống dòng.
- Thêm master prompt, trạng thái dự án, kiến trúc, yêu cầu và roadmap.
- HTTP smoke check: PASS 5/5 trên máy build Linux / Python 3.12.14.
- Người dùng xác nhận PASS 5/5 trên Windows / Python 3.13.13; cập nhật bằng chứng
  và master prompt, bổ sung hướng dẫn mở terminal thứ hai.
- Chưa triển khai agent hoặc hành vi quản lý máy Windows.
- Xem `PROJECT_STATUS.md` để phân biệt kết quả máy build, máy Windows và trạng thái push.

## M0 — 03/11/2026

- Người dùng tạo repository `luuluyenmotdongfor/MMT`.
- Tạo README và .gitignore; commit `168eac3`, push thành công lên `main`.
- Thiết lập `main` theo dõi `origin/main`.

# Trạng thái dự án MMT

Cập nhật 03/11/2026 — **0.2.0, demo kết nối M2 + chức năng demo M3**.

## Đã chạy được

- Server FastAPI, một tài khoản phụ huynh local, mật khẩu PBKDF2, session và CSRF.
- Ghép đôi bằng mã một lần, token riêng cho từng thiết bị, heartbeat 5 giây,
  phân biệt online/offline sau 15 giây.
- Dashboard phụ huynh và giao diện con bằng HTML/CSS/JavaScript.
- Hạn mức theo ngày, bộ đếm do người dùng bật/tắt, xin thêm giờ, duyệt/từ chối,
  báo cáo tổng 7 ngày. Phút thưởng hết hiệu lực khi sang ngày mới (UTC+7).
- SQLite cho server/agent; giữ giới hạn và hàng đợi khi mất kết nối; gửi lại
  không cộng trùng. Khởi động lại giữ dữ liệu, đồng hồ tạm dừng.
- Một lệnh `run_demo.cmd` chạy cả hai tiến trình và mở hai trang.

Bộ đếm **là demo**, chưa đo hoạt động Windows thực hoặc chặn hệ điều hành.

## Bằng chứng kiểm tra

Máy build Linux / Python 3.12.14:

- `scripts/check_m2.py`: PASS 11 nhóm, chạy HTTP thật và hai tiến trình thật.
  Gồm auth/CSRF, pairing/retry, usage retry, duyệt đúng một lần, quota, offline,
  khởi động lại server/agent, phân tách token, hết hạn và đăng nhập/đăng xuất.
- Launcher một lệnh: đã thử khởi động hai tiến trình và dừng bằng Ctrl+C trên Linux.
- Bộ kiểm tra này cũng chạy lại 5 kiểm tra HTTP M1: PASS với phiên bản 0.2.0.
- `python -m unittest discover -s tests -v`: PASS 6 ca về quota, pause/suspend,
  qua ngày, restart, đồng bộ thất bại và lỗi outbox không làm dừng nhận policy.
- Kiểm tra cú pháp JavaScript: PASS. Chưa chạy kiểm thử trình duyệt tự động:
  môi trường build không có Chromium và nguồn tải trình duyệt không khả dụng.
  Cần xác nhận thao tác/UI trên trình duyệt Windows; không coi API tests là UI tests.

Máy Windows người dùng / Python 3.13.13:

- M1 (0.1.0): đã xác nhận 5/5 HTTP checks. Bằng chứng giữ trong `VERIFICATION_M1.md`.
- M2 (0.2.0): **chờ người dùng chạy**; không suy ra từ M1 hoặc máy build.
- Launcher `.cmd` chưa được thực thi trên Windows trong môi trường build.

## Git và bàn giao

Repo: https://github.com/luuluyenmotdongfor/MMT ; nhánh `main`.
Remote đọc được gần nhất vẫn là `168eac3` (khởi tạo). Chưa có bằng chứng push
M1/M2; phiên build không có xác thực để push GitHub. Gói mã nguồn được chuyển
cho người dùng chép vào checkout Windows rồi commit/push bằng tài khoản của mình.
Không đưa `.venv/`, `data/`, database hoặc token lên Git.

Theo yêu cầu mới nhất: **chưa cập nhật MASTER_PROMPT.md ở bước này**. File đó
vẫn ở M1; đọc tài liệu này và code để biết hiện trạng. Chốt handover cuối buổi.

## Phần còn thiếu so với mục tiêu trong ảnh

Windows Service và đo thời gian thực; khóa/chặn app; lịch; nhận diện path/hash/
signer; DNS proxy và danh mục; SafeSearch; lệnh khẩn/WebSocket; HTTPS và nhiều
máy; hồ sơ tuổi/đồng thuận; báo cáo từng ứng dụng; audit đầy đủ; tự xóa dữ liệu
sau 30 ngày; installer. Chưa chứng minh khó vượt qua hoặc sẵn sàng dùng thực tế.

## Bước tiếp theo

Chạy bản demo trên Windows và lưu code vào Git, rồi làm bộ đếm Windows thực
với idle/lock/sleep. Yêu cầu socket TCP/UDP trực tiếp, hạn nộp và thang chấm chưa
được xác nhận; không khẳng định HTTP đã đủ tiêu chí socket của môn học.

# Nhật ký thay đổi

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

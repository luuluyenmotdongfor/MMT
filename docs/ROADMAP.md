# Roadmap đề xuất

Đây là thứ tự phát triển, không phải cam kết tiến độ hoặc thang chấm của thầy.

**Cập nhật 0.2.0:** đã gộp M2 và phần demo của M3 để có một vòng thao tác hoàn
chỉnh; đã kiểm tra API/agent trên máy build, chờ chạy Windows. Tiếp theo là M4.

| Mốc | Kết quả cần thấy | Điều kiện chốt |
|---|---|---|
| M0 | Repo, README, .gitignore | Đã push `168eac3` |
| M1 | Server HTTP chạy, `/health`, tài liệu API và hướng dẫn | Đã PASS 5/5 trên Linux 3.12.14 và Windows 3.13.13; chốt bằng commit/push |
| M2 | Đăng nhập phụ huynh, ghép đôi/token thiết bị, heartbeat và SQLite | Hai tiến trình trao đổi thật; thấy online/offline; từ chối token sai |
| M3 | Hạn mức, bộ đếm demo, yêu cầu thêm giờ, duyệt/từ chối và báo cáo cơ bản | Luồng end-to-end, dữ liệu tồn tại sau khởi động lại, không cộng đôi khi gửi lại |
| M4 | Agent Windows thật, bộ đếm thực, thông báo, thao tác giới hạn đã chốt | Kiểm chứng idle/khóa/ngủ, quyền Windows và ranh giới service/UI |
| M5 | Lịch/app controller và DNS proxy | Demo chặn thật trong phạm vi đã định; mô tả giới hạn, khôi phục cấu hình khi gỡ |
| M6 | Offline, TLS, hồ sơ tuổi, lưu trữ 30 ngày, đóng gói và báo cáo | Kịch bản demo, checklist đối chiếu đề, nhóm giải thích được kiến trúc/giao thức |

Chỉ bắt đầu phần phụ thuộc sau khi nền tảng cần thiết đã được kiểm chứng.
Không dùng giao diện có số liệu cố định để chứng minh đã hoàn thành tính năng.
Sau mỗi mốc: cập nhật code, tài liệu, bằng chứng và commit tương ứng.

# Việc tiếp theo sau 0.6

Bản hiện tại khoảng 80%; xem bảng trọng số và bằng chứng trong PROJECT_STATUS.

1. **Kiểm chứng native Windows** khi có môi trường: idle/lock/sleep/qua ngày;
   Tk hiển thị; LockWorkStation và đóng ứng dụng không quan trọng; giữ app được
   bảo vệ. Không gọi kết quả fixture là bằng chứng Windows. Không bắt người dùng
   gửi lại các kiểm tra M1 đã qua.
2. **Windows Service + UI/tray**: tách phần có quyền hệ thống khỏi UI, chọn
   named pipe có ACL hoặc IPC xác thực tương đương; kiểm tra session isolation,
   start/stop/recovery/uninstall. Cần Windows thật; không biến agent user-session
   hiện tại thành SYSTEM bằng một dòng lệnh rồi coi đã xong.
3. **Danh tính ứng dụng**: kiểm tra Authenticode/nhà phát hành, chính sách cho
   phiên bản app mới và runtime/UWP; thiết kế danh sách bảo vệ dựa trên danh tính,
   không chỉ tên file. Giữ recheck PID + creation time trước thao tác.
4. **DNS triển khai thực tế**: cấu hình/khôi phục DNS có backup, IPv6 và Secure DNS;
   đánh giá DoH/VPN theo phạm vi thầy yêu cầu. Thêm nguồn danh mục có giấy phép,
   cập nhật và xử lý sai phân loại. Không cam kết chặn tất cả.
5. **Demo LAN/trình duyệt thật**: responsive trên điện thoại, CA trust, firewall
   Private, mất/kết nối lại Wi-Fi; agent không dùng verify=False. Sau đó cải thiện
   installer/autostart, đổi mật khẩu/revoke thiết bị nếu cần trong rubric.
6. **Đối chiếu đề chính thức và chuẩn bị bảo vệ**: nhóm đọc DEMO_AND_DEFENSE,
   chia phần, chụp/tự tạo dữ liệu demo không chứa thông tin riêng. Làm báo cáo môn
   học sau khi biết mẫu nộp, tên thành viên, deadline và thang chấm.

Mỗi mốc tiếp theo phải cập nhật PROJECT_STATUS, CHANGELOG, hướng dẫn và hai bản
master prompt; gửi ZIP ổn định, ghi phần còn thiếu và hướng dẫn commit/push.
Không tự nối GitHub. Người dùng ưu tiên tiếp tục công việc qua các tài khoản.

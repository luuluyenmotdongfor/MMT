# Làm việc trong repo Đồng Hành

Đọc `README.md`, `docs/CLIENT_SERVER.md`, `docs/TINH_NANG.md` và mã của phần liên quan trước khi sửa. Trao đổi với người dùng bằng tiếng Việt. Đây là đồ án Mạng máy tính, nhóm cần giải thích được giao thức và các quyết định kỹ thuật.

- Chạy kiểm thử từ gốc Git bằng `python scripts/verify.py`. Các kịch bản tích hợp dùng dữ liệu tạm. Ghi rõ phần quan sát trên Windows thật và phần chạy bằng dữ liệu mô phỏng.
- Giữ riêng danh tính, số liệu của chế độ demo và service Windows. Giữ tray hiển thị và tôn trọng quyền của trẻ. Chỉ ghi siêu dữ liệu được mô tả trong `docs/PRIVACY.md`.
- Giữ các kiểm tra quyền, thông báo, cơ chế hoãn và kiểm tra trạng thái Windows trước khi xác nhận lệnh thành công. Giới hạn thực thi ở những thao tác đã định nghĩa. Bảo vệ tiến trình hệ thống, agent, trình duyệt, terminal và trình soạn thảo.
- Khôi phục trạng thái sau khi khởi động lại phải tránh lặp hành động đã thực hiện. DNS chỉ xử lý truy vấn đi qua proxy. Giữ cấu hình DNS, firewall và kho CA của hệ điều hành dưới quyền kiểm soát của người vận hành.
- Bàn giao ZIP riêng khi hoàn thành mốc. Chỉ push khi người dùng yêu cầu. Giữ database, thông tin đăng nhập, khóa riêng, cache Python, môi trường ảo và ZIP ngoài Git.

# Chức năng từ ảnh và các điểm chưa xác nhận

Nguồn: 11 ảnh người dùng gửi ngày 03/11/2026, gồm phần kiến trúc hệ thống,
bảng thành phần/trách nhiệm và UI thầy minh họa. Có ảnh chụp trùng màn hình.
Chưa có đề đầy đủ hoặc rubric chấm điểm. Không coi các con số demo là yêu cầu
cố định cho mọi trẻ. UI có thể khác hình nếu đáp ứng chức năng theo lời người dùng.

| ID | Nội dung đọc được | Trạng thái M1 |
|---|---|---|
| F01 | Quản lý máy Windows 10/11 của trẻ; phụ huynh dùng web trên điện thoại | Chưa triển khai |
| F02 | Đăng nhập phụ huynh, đăng ký/gắn thiết bị và chính sách theo thiết bị/trẻ | Chưa triển khai |
| F03 | Hạn mức dùng máy mỗi ngày; đã dùng/còn lại; nhắc trước khi hết giờ | Chưa triển khai |
| F04 | Quy tắc theo ứng dụng/nhóm; lịch ngày trong tuần và khung giờ | Chưa triển khai |
| F05 | Nhận diện app theo đường dẫn, hash và chữ ký nhà phát hành | Chưa triển khai |
| F06 | Lọc web theo danh mục/tên miền; allowlist/blocklist | Chưa triển khai |
| F07 | SafeSearch và YouTube Restricted Mode | Chưa triển khai |
| F08 | Xin thêm giờ hoặc mở app, kèm lý do; phụ huynh duyệt/từ chối | Chưa triển khai |
| F09 | Lệnh nghỉ 15 phút, tạm bỏ giới hạn hôm nay, khóa máy có thông báo | Chưa triển khai |
| F10 | Báo cáo thời lượng theo ngày/tuần, ứng dụng/nhóm; trẻ cùng xem | Chưa triển khai |
| F11 | Bộ quy tắc theo độ tuổi, ghi nhận đồng thuận/màn hình giải thích | Chưa triển khai |
| F12 | Agent chạy service, UI riêng, cache SQLite và tiếp tục khi mất mạng | Chưa triển khai |
| F13 | HTTPS/TLS 1.2+, WebSocket, heartbeat 60 giây | Mới có HTTP loopback |
| F14 | Nhật ký thao tác, giới hạn tần suất, phân trang | Chưa triển khai |
| F15 | Không chụp màn hình/giám sát lén, không lưu từng URL hay nội dung app | Chưa thu thập dữ liệu; phải giữ nguyên tắc khi phát triển |
| F16 | Dữ liệu báo cáo tự xóa sau 30 ngày theo UI | Chưa triển khai |

## Cần hỏi hoặc đọc đề trước khi chốt

1. Socket trực tiếp có bắt buộc không? Phần nào được dùng framework?
2. Bắt buộc đủ các chức năng trên hay có mức cơ bản/nâng cao?
3. Deadline, số người, công nghệ giới hạn và môi trường demo?
4. Thời gian được tính khi app ở foreground hay chỉ cần đang chạy; xử lý idle,
   ngủ/khóa máy, mở nhiều app, qua nửa đêm như thế nào?
5. Lệnh nghỉ 15 phút trong UI mang nghĩa cụ thể gì khi xét khóa máy và bộ đếm?
6. Giới hạn áp dụng cho mỗi thiết bị hay dùng chung cho nhiều thiết bị của một trẻ?

Không tự biến việc chưa rõ thành yêu cầu đã xác nhận. Có thể chọn mặc định tạm
cho một bản demo, nhưng phải ghi rõ quyết định và ảnh hưởng của nó.

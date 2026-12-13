# Progress — Trạng thái sau khi sửa toàn bộ lỗi mã nguồn

Toàn bộ các lỗi mã nguồn (Mục 1 và Mục 2 trước đây) đã được sửa xong và kiểm chứng bằng `.\.venv\Scripts\python.exe scripts\verify.py` (**170 unit tests PASS, skipped=2 + Node UI DOM-stub PASS + 7/7 bộ tích hợp 49 nhóm PASS** trên dữ liệu tạm/mô phỏng).

---

## Việc duy nhất còn lại: chạy thử trên Windows thật trước khi quay video demo

- [ ] Cài lại Windows Service `OGKAgent` bằng bản mã nguồn mới nhất (`.\.venv\Scripts\python.exe scripts\manage_service.py install` bằng PowerShell quyền Administrator) để cập nhật code mới vào `C:\Program Files\OGK-Agent` (ẩn cửa sổ cmd đen, hiển thị tooltip thời gian còn lại + menu **Xin thêm giờ** trên Tray).
- [ ] Chạy thử thực tế trên Windows các cảnh sẽ đưa vào video:
  - Khóa màn hình khi hết quota (nhớ bật **Khóa tự động** trong mục **Điều khiển** nếu muốn khóa thật), khi ngoài lịch 7×48 (`<= 5s`) và lệnh khẩn qua WebSocket.
  - Chặn & đóng 1 ứng dụng thật theo SHA-256 kèm popup giải thích.
  - Chặn tên miền qua DNS `127.0.0.1:53` trên trình duyệt thật kèm popup giải thích + nút **Em nghĩ trang này bị chặn nhầm**.
  - Kiểm tra màn hình con (**Hôm nay em đã dùng gì** có hình minh họa + nhật ký đổi luật tiếng Việt không bị tự đóng) và giao diện phụ huynh trên trình duyệt điện thoại / khung mobile.

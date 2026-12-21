# Progress — Trạng thái sau khi hợp nhất mã nguồn, tài liệu và video demo

- Mã nguồn nhánh `fix/ogk-bugs` đã hợp nhất đầy đủ các bản vá bảo mật, khôi phục đồng hồ, xác minh chữ ký số tiến trình, giới hạn tần suất API và quản lý vòng đời Windows Service từ `feat/ogk-lab-handover` (`25a9649`).
- Bộ kiểm thử tự động `.\.venv\Scripts\python.exe scripts\verify.py` trên Python 3.12.10: **180 unit tests PASS (`skipped=2`) + Node UI DOM-stub PASS + 7/7 bộ tích hợp (49 nhóm) PASS** trên cơ sở dữ liệu tạm/mô phỏng (log tại `docs/evidence/verification.txt`).
- Video demo thực tế trên Windows 11 có thuyết minh tiếng Việt đã được cập nhật tại `demo/video.mp4`.
- Đã đồng bộ `docs/PRIVACY.md`, `docs/CLIENT_SERVER.md`, `docs/AI_USAGE.md` và đường dẫn tệp mã nguồn trong `docs/BaoCao.docx`.

---

## Các mục còn lại trước khi đóng gói nộp môn

- [x] Điền Họ tên, MSSV, phần việc và mức độ đóng góp (`100%`, chia đều 1/3 khối lượng nhóm) của 3 thành viên vào Chương 19 `docs/BaoCao.docx` và bảng xác nhận trong `docs/AI_USAGE.md`.
- [ ] Bổ sung thực nghiệm Windows thật / LAN thật cho phụ lục mạng `docs/BaoCaoKyThuatMang.pdf` (M1 Wireshark loopback thật, M3 7 ca thử vượt rào, M4/M5 với `OGKAgent` Service & LAN, ảnh chụp điện thoại thật `:8443` và sai số bộ đếm 1 giờ).
- [ ] Xóa tệp nháp `progress.md` (nếu không muốn giữ trong bản nộp), commit các thay đổi và đóng gói ZIP bàn giao ngoài Git.

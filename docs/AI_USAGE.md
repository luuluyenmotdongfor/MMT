# Khai báo sử dụng AI — mẫu nhóm tự ký trước khi nộp

**02–03/12/2026, nhánh feat/ogk-upgrade.** Codex hỗ trợ sửa lỗi Windows, tích hợp SQLAlchemy và Jinja2/HTMX, dựng lab loopback, thu số liệu, tạo báo cáo và dựng video phụ đề từ các màn hình dữ liệu mẫu. Đã chạy verify.py, Chrome headless và nslookup; Wireshark giải mã hai thông điệp DNS do socket thử ghi lại. Kết quả và phạm vi ở [phần kiểm chứng trong bản đồ tính năng](TINH_NANG.md). Phần xác nhận của sinh viên chờ nhóm ký.

## Khai báo trung thực

Nhóm sử dụng **ChatGPT / OpenAI Codex** để hỗ trợ kiểm toán khoảng trống theo đặc tả, gợi ý kiến trúc, soạn/chỉnh Python/FastAPI/JS, tạo unit/integration test, bộ miền .example an toàn, sơ đồ Mermaid, hướng dẫn cài đặt và bản nháp tài liệu. Công cụ có thể tạo mã và câu chữ sai. Thành viên nhóm đọc lại mã, tự chạy, tự đo Windows, kiểm tra các giả định an toàn/pháp lý và chịu trách nhiệm cuối cùng. **Không** coi đầu ra AI hoặc test Linux là bằng chứng đã nghiệm thu Windows, không tạo số liệu, ảnh Wireshark, kết quả M4/M5 hay tỷ lệ đóng góp giả.

| Hạng mục | AI hỗ trợ | Người xác nhận và bằng chứng nhóm điền |
|---|---|---|
| Agent Service/Tray/DNS, pinning | Thiết kế, code và test giả lập | [Tên] — [commit], Event Viewer, tray/SCM/DNS capture Windows |
| Server/RBAC/consent/erasure | Code, migration, test HTTPS | [Tên] — [log test], cross-parent IDOR và xóa/reconnect |
| Dashboard/report/export | HTML/CSS/JS và API | [Tên] — [video/ảnh mobile thật], tính đúng số liệu |
| M1–M6 & pháp lý | Dàn ý, nhắc nguồn và giới hạn | [Tên] — [Wireshark CSV/ảnh, tra luật gốc, phép đo] |
| Tổng hợp tài liệu | Viết bản nháp, liên kết code | [Tên] — [review từng file], ký xác nhận |

## Checklist tự kiểm chứng tối thiểu

- [ ] Đọc lại các hàm được dẫn trong README/PRIVACY/THREATMODEL; đối chiếu schema SQLite bằng PRAGMA table_info, chạy migration trên **bản sao** DB 0.6.
- [ ] Trên Windows 10/11 sạch cài cho tất cả người dùng, setup, CA/pin, service LocalSystem/SCM Recovery, tray hiện và thông báo; giết tray xác nhận fail-stop; quyền ACL/DPAPI.
- [ ] Npcap/Wireshark: bắt UDP và TCP DNS 53, NXDOMAIN + popup cho miền .example, SafeSearch, giáo dục và miễn chặn; tắt/thử DoH/đổi DNS rồi khôi phục cấu hình.
- [ ] Chạy pytest + verify, lưu terminal log và commit; kiểm tra 50 tên miền (20 giáo dục/30 nhóm cần chặn), không dùng miền độc hại thật.
- [ ] Chạy benchmark_m4.py n≥30 trên Windows, giữ CSV/Markdown và cấu hình máy; đo riêng M5 mất mạng/server down/kill agent và mốc <5s trên cùng máy.
- [ ] Trên điện thoại thật thử dashboard, báo cáo hai phía, phản hồi của phụ huynh và nút xóa; xác minh offline agent xóa cache trước sync, backup riêng cũng được xử lý.
- [ ] Đọc văn bản gốc Luật 91/2025 Điều 24 và NĐ 356/2025 Điều 42; không gọi NĐ 13/2023 là văn bản hiện hành. Xác minh quy trình đồng ý/đại diện hợp pháp thực tế trước khi dùng ngoài lab.
- [ ] Điền tên người phụ trách, đóng góp % từ công việc thật, số đo/ảnh thật, ngày kiểm tra, ghi rõ vấn đề chưa đạt và sửa/đề xuất xử lý.

**Thông tin lần nộp:** Ngày [___]; phiên bản commit [___]; công cụ và model [___]; người kiểm tra [___]; phần AI hỗ trợ đã trích dẫn nếu quy định môn yêu cầu [___].

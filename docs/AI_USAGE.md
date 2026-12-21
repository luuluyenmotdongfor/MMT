# Khai báo sử dụng AI — mẫu nhóm tự ký trước khi nộp

**12/2026, các nhánh `feat/ogk-upgrade`, `feat/ogk-lab-handover`, `fix/ogk-bugs`.** Công cụ AI (OpenAI Codex, ChatGPT và Google Antigravity) hỗ trợ kiểm toán theo đặc tả, tích hợp SQLAlchemy và Jinja2/HTMX, hoàn thiện quy trình Windows Service/Tray/DNS/chống lệch đồng hồ, dựng bộ kiểm thử tự động (`scripts/verify.py`), thu số liệu lab loopback và rà soát tài liệu. Video trình diễn tại [demo/video.mp4](../demo/video.mp4) do thành viên nhóm trực tiếp chạy ứng dụng, quay màn hình và thuyết minh tiếng Việt trên Windows 11 thật. Kết quả và phạm vi ở [phần kiểm chứng trong bản đồ tính năng](TINH_NANG.md). Phần xác nhận của sinh viên chờ nhóm ký.

## Khai báo trung thực

Nhóm sử dụng **ChatGPT / OpenAI Codex / Google Antigravity** để hỗ trợ kiểm toán khoảng trống theo đặc tả, gợi ý kiến trúc, soạn/chỉnh Python/FastAPI/JS, tạo unit/integration test, bộ miền `.example` an toàn, sơ đồ Mermaid, hướng dẫn cài đặt và bản nháp tài liệu. Công cụ có thể tạo mã và câu chữ sai. Thành viên nhóm đọc lại mã, tự chạy, tự quay demo và đo trên Windows, kiểm tra các giả định an toàn/pháp lý và chịu trách nhiệm cuối cùng. **Không** coi đầu ra AI hoặc test giả lập là bằng chứng đã nghiệm thu toàn bộ Windows, không tạo số liệu, ảnh Wireshark, kết quả M4/M5 hay tỷ lệ đóng góp giả.

| Hạng mục | AI hỗ trợ | Người xác nhận và bằng chứng của nhóm |
|---|---|---|
| Agent Service/Tray/DNS, pinning | Thiết kế, code và test giả lập | Đặng Trung Hiếu (`25122067`) & Nguyễn Hoàng Minh Quân (`25122086`) — các commit `d5e7516`, `569986c`, `25a9649`, `6e00f97`; kiểm thử `test_service22.py`, `test_launcher_service.py`, chạy thật Tray & DNS cổng `53` trên Windows 11 |
| Server/RBAC/consent/erasure | Code, migration, test HTTPS | Phạm Đặng Ngọc Anh (`25122060`) & Đặng Trung Hiếu (`25122067`) — các commit `916af01`, `16876fd`, `25a9649`; log `scripts/verify.py` (`tests/integration/security.py`, `test_phase24.py`) |
| Dashboard/report/export & Video demo | Hỗ trợ HTML/CSS/JS và API | Nguyễn Hoàng Minh Quân (`25122086`) — commit `6e00f97`; kiểm thử UI (`tests/check_ui.cjs`), kiểm thử thực tế trên Windows 11 và trực tiếp quay, thuyết minh `demo/video.mp4` |
| M1–M6 & pháp lý | Dàn ý, nhắc nguồn và giới hạn | Phạm Đặng Ngọc Anh (`25122060`) & Nguyễn Hoàng Minh Quân (`25122086`) — các commit `16876fd`, `0b02dfe`, `6e00f97`; dữ liệu `docs/evidence/`, tra cứu Luật 91/2025/QH15 & Nghị định 356/2025/NĐ-CP |
| Tổng hợp tài liệu & kiểm thử tích hợp | Viết bản nháp, liên kết code | Đặng Trung Hiếu (`25122067`), Phạm Đặng Ngọc Anh (`25122060`), Nguyễn Hoàng Minh Quân (`25122086`) — các commit `83aa8a2`, `6d9ff74`, `6e00f97`; rà soát toàn bộ tài liệu, đóng góp đồng đều `100%` mỗi thành viên (chia đều 1/3 khối lượng nhóm) |

## Checklist tự kiểm chứng tối thiểu

- [x] Đọc lại các hàm được dẫn trong README/PRIVACY/THREATMODEL; đối chiếu schema SQLite bằng PRAGMA table_info, chạy migration trên **bản sao** DB 0.6 (`tests/test_migration.py`, `tests/test_security21.py`).
- [ ] Trên Windows 10/11 sạch cài cho tất cả người dùng, setup, CA/pin, service LocalSystem/SCM Recovery, tray hiện và thông báo; giết tray xác nhận fail-stop; quyền ACL/DPAPI *(đã chạy thực tế trên máy Windows 11 phát triển trong video demo; còn chờ thử cài mới từ máy Windows sạch < 15 phút)*.
- [ ] Npcap/Wireshark: bắt UDP và TCP DNS 53, NXDOMAIN + popup cho miền .example, SafeSearch, giáo dục và miễn chặn; tắt/thử DoH/đổi DNS rồi khôi phục cấu hình *(đã có `m1-dns-pdu.pcap` và demo chặn DNS trình duyệt thật; còn mở bắt gói đầy đủ trên loopback adapter & 7 ca M3)*.
- [x] Chạy unittest + `scripts/verify.py` (`180` unit tests + UI check + `7` bộ tích hợp PASS tại `docs/evidence/verification.txt`); kiểm tra bộ tên miền (20 giáo dục + nhóm cần chặn), không dùng miền độc hại thật.
- [x] Chạy `benchmark_m4.py` n=30 trên Windows 11 (`docs/evidence/m4-loopback.csv`), giữ CSV và cấu hình máy *(còn mở phép đo lặp lại qua mạng LAN thật và SCM Recovery tự động cho M5)*.
- [ ] Trên điện thoại thật thử dashboard, báo cáo hai phía, phản hồi của phụ huynh và nút xóa; xác minh offline agent xóa cache trước sync, backup riêng cũng được xử lý.
- [x] Đọc văn bản gốc Luật 91/2025 Điều 24 và NĐ 356/2025 Điều 42; không gọi NĐ 13/2023 là văn bản hiện hành. Xác minh quy trình đồng ý/đại diện hợp pháp thực tế trước khi dùng ngoài lab.
- [x] Điền tên người phụ trách, đóng góp 100% mỗi thành viên (phân chia đều 1/3 khối lượng nhóm), ngày kiểm tra, ghi rõ các mục đã đo loopback và các mục còn chờ đo thực địa.

**Thông tin cập nhật:** Ngày `21/12/2026`; nhánh `fix/ogk-bugs`; công cụ hỗ trợ: `ChatGPT / OpenAI Codex / Google Antigravity`; nhóm kiểm tra & xác nhận: **Đặng Trung Hiếu (`25122067`), Phạm Đặng Ngọc Anh (`25122060`), Nguyễn Hoàng Minh Quân (`25122086`)**; các phần AI hỗ trợ và giới hạn nghiệm thu đã được khai báo tại tài liệu này và Chương 18–20 của `docs/BaoCao.docx`.

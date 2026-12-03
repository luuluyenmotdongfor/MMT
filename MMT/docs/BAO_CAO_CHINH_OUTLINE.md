# Dàn ý báo cáo chính 20–30 trang (OGK / Đồng Hành)

> Tài liệu của mốc trước. Kết quả hiện tại, tệp nộp và phần còn thiếu được cập nhật trong [biên bản đối chiếu](NGHIEM_THU.md).

Khung 26 trang **chưa điền kết quả máy Windows thật**. Dùng tài liệu kỹ thuật M1–M6 làm phụ lục riêng; bảng dưới là kế hoạch trang, không phải kết quả hoặc % đóng góp thực tế.

| Phần | Trang gợi ý | Nội dung bắt buộc và bằng chứng |
|---|---:|---|
| Bìa, cam đoan, AI usage, tóm tắt | 1–2 | Tên nhóm/môn, mục tiêu đồng hành minh bạch, phiên bản commit và giới hạn. |
| 1. Bối cảnh/LO1 | 3–4 | Vấn đề, nhu cầu phụ huynh/trẻ, NT1–NT6, danh mục cấm; biểu mẫu đồng ý và phạm vi sử dụng lab. |
| 2. Yêu cầu/LO1–LO2 | 5–7 | F1–F5 và phi chức năng, use case 1 parent:n child:m device, bảng gap theo docs/GAP_ANALYSIS.md, ưu tiên bắt buộc. |
| 3. Kiến trúc/giao thức/LO2 | 8–11 | Service LocalSystem, tray IPC token, SQLite ACL, server/dashboard, enrollment, HTTPS/WSS, heartbeat 60s, DNS 53, HMAC và offline 72h; vẽ từ WORKFLOW_DIAGRAMS. |
| 4. Thiết kế dữ liệu/LO3 | 12–14 | ERD server và agent; 7 trường event + idempotency metadata, 9 type, quyền parent/child-view/admin, migration 0.6→2.1, 90 ngày, tombstone/ACK. |
| 5. Chức năng/LO3–LO4 | 15–18 | F1 quota weekday/weekend, 7×48, idle/lock, 10–5–1/grace; F2 hash app/DNS/SafeSearch/allowlist; F3 report/CSV/PDF/xóa; F4 policy/audit; F5 auth/pin/encryption. Ảnh UI parent và child thật, actor/lý do chặn. |
| 6. Bảo mật, pháp lý, đạo đức/LO5 | 19–21 | STRIDE ≥10 ở THREATMODEL, ASVS mapping, NT1 fail-stop, NT6/111, hạn chế DoH/VPN/admin, Luật 91/2025 Điều 24 + NĐ 356/2025 Điều 42, NĐ 13 lịch sử. |
| 7. Kiểm thử, số đo/LO4–LO6 | 22–25 | pytest 163 + 67 subtest trên Linux của mốc 2.4 (chạy lại sau chỉnh code); test 50 miền trung tính; bảng số M1–M6 **điền từ Windows thật**, p50/p95, URL ảnh/CSV; so ngưỡng rubric và ghi không đạt nếu có. |
| 8. Kết luận và hướng phát triển/LO6 | 26–27 | Bài học, giới hạn DNS adapter/DoH ngoài proxy/native Windows, phương án WFP nếu được phép, quyền trẻ và phương án triển khai hợp pháp. |
| Tài liệu tham khảo/phụ lục | 28–30 | Đặc tả, luật gốc, ASVS, README, AI_USAGE, M1–M6, hướng dẫn dựng lab; link repo và hash commit. |

## Ma trận LO để nhóm tập vấn đáp

| LO | Câu hỏi cần trả lời được | Người chủ trì |
|---|---|---|
| LO1 | Vì sao giải pháp cần minh bạch và giảm dữ liệu? | [Sinh viên 1] |
| LO2 | Vì sao service/tray tách phiên, DNS proxy/HMAC/WSS? | [Sinh viên 2] |
| LO3 | Schema, quyền sở hữu SQL, migration, tombstone hoạt động thế nào? | [Sinh viên 3] |
| LO4 | Cách chứng minh F1/F2/F3 và tính lại p95 từ CSV? | [Sinh viên 1] |
| LO5 | NT1–NT6, consent, luật hiện hành, STRIDE/ASVS áp dụng ở đâu? | [Sinh viên 2] |
| LO6 | Hạn chế, kết quả định lượng, đóng góp và hướng cải tiến? | [Sinh viên 3] |

## Bảng phân công và đóng góp (điền **số thực**, không mặc định chia đều)

| Thành viên / MSSV | Phần code, tài liệu và phép đo đã thực hiện | Bằng chứng commit/log | % đóng góp |
|---|---|---|---:|
| [Sinh viên 1 / MSSV] | [F1/agent/M4…] | [commit, ảnh, log] | [___]% |
| [Sinh viên 2 / MSSV] | [F2/network/M1–M3…] | [commit, ảnh, log] | [___]% |
| [Sinh viên 3 / MSSV] | [server/dashboard/LO5…] | [commit, ảnh, log] | [___]% |
| **Tổng** | | | **100% khi đã xác nhận** |

## Năm việc bắt buộc tự làm trên máy Windows thật trước khi nộp

1. Cài lại trên Windows sạch: CA/pin, server HTTPS, LocalSystem + Recovery, tray/icon/thông báo, ACL và fail-stop; chụp log và thời gian cài.
2. Chạy M1/M3 với Npcap: gói UDP/TCP/NXDOMAIN/SafeSearch, popup, đổi DNS/DoH; tuyệt đối chỉ dùng domain an toàn hoặc .example và khôi phục DNS.
3. Chạy script M4 ≥30 mẫu, lưu CSV/Markdown, đo thêm khóa lịch/lệnh WS <5s và ±30s/h bằng kịch bản có timestamp.
4. Chạy M5/M6: mất mạng/server down/kill tray/service, policy 72h, chống lùi 3 giờ; test xóa offline rồi reconnect không đồng bộ ngược.
5. Kiểm thử dashboard điện thoại và cả hai vai trò, yêu cầu/phản hồi/xóa, đối chiếu consent và gỡ có mật khẩu; điền ảnh, số liệu, tên và % đóng góp thật vào báo cáo.

Tài liệu này là outline; xuất PDF chính và phụ lục kỹ thuật chỉ sau khi các ô [___]/[ĐIỀN] được điền và nhóm đã duyệt.

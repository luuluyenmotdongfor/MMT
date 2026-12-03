# Đối chiếu OpenGuard Kids với motadoan.pdf

Bản làm việc ngày 03/12/2026 trên nhánh `feat/ogk-upgrade`, nền Git `8a88e9d`. Windows 11 build 26200 x64 và CPython 3.12.10. Đồ án chạy được trong lab. Việc nghiệm thu Windows Service trên máy sạch và xác nhận đóng góp của nhóm còn mở.

## Chức năng trong đề

| Mục | Bằng chứng hiện có | Còn phải xác nhận |
|---|---|---|
| F1 · Quota, lịch và thời gian thực | Test quota ngày thường/cuối tuần, lịch 7×48, ngưỡng idle 300 giây, cảnh báo 10/5/1 phút, ân hạn 60 giây và lùi giờ 3 giờ bằng đồng hồ tiêm vào. | Trên phiên người dùng thật, quan sát quota 3 phút và ân hạn, thời gian khóa ngoài lịch ≤5 giây, sai số trong một giờ ≤30 giây. |
| F2 · App và DNS | Luật app theo tên/hash. CSV 260 miền, sáu nhóm. Thử riêng **50/50** tên cần chặn, **0/20** trường bị chặn nhầm, trên cả UDP và TCP qua upstream loopback. Có nslookup tại cổng 53 cho NXDOMAIN, miền giáo dục và SafeSearch. | Đổi tên app thử và quan sát thông báo native. Kiểm tra SafeSearch trên trình duyệt thực qua DNS Windows, cùng ngoại lệ cổng trường và khả năng tiếp cận trợ giúp khi khóa. |
| F3 · Sự kiện và báo cáo | Lược đồ bảy trường, chín loại; báo cáo tuần, phản hồi yêu cầu, export, retention 90 ngày và xóa dữ liệu theo hồ sơ. Chrome thử việc xin và duyệt 5 phút, agent xác nhận thêm 300 giây. | Đối chiếu dữ liệu sinh ra từ một phiên Windows thực trên báo cáo của cả hai vai trò. |
| F4 · Điều khiển từ xa | HTTPS/WSS, policy có phiên bản và HMAC, bảo vệ owner, audit. Đo 30 lần từ PUT đến lúc agent demo thấy giá trị mới. | Đo trên LAN thời gian áp chính sách ≤60 giây và từng lệnh khẩn <5 giây tới hành động thực tế. |
| F5 · Bảo mật và minh bạch | Scrypt, khóa đăng nhập, cookie/CSRF, token theo máy, AES-GCM, ba vai trò. Thử đăng nhập tài khoản chỉ đọc tạo từ dashboard; phần máy chủ kiểm quyền chủ sở hữu. Có PRIVACY, STRIDE/ASVS và AI_USAGE. | Cài, khởi động, kiểm ACL, tray, hành vi dừng khi mất tray và gỡ hợp lệ bằng tài khoản Windows thích hợp. |

## Phụ lục mạng

| Mục | Kết quả |
|---|---|
| M1 | Ảnh Wireshark và PCAP chứa đúng byte câu hỏi và phản hồi DNS ghi tại socket. Cùng transaction ID 0x9e66. Khoảng cách hai mốc 2,551 ms. Tệp dùng link type 252 (Upper PDU), không chứa header IP/UDP. nslookup với cổng 53 là phép thử độc lập. Tuyến trình duyệt → Windows resolver trên máy đã cấu hình vẫn cần quan sát. |
| M2 | PDF so sánh hosts, DNS proxy, HTTP(S) proxy và WFP theo năm tiêu chí. |
| M3 | Có phân tích chín tình huống, giới hạn và các quan sát trong lab. Chưa đủ bảy kết quả thực nghiệm riêng theo yêu cầu. |
| M4 | 210 mẫu thuộc bảy chỉ số. p95 DNS trực tiếp đến upstream mẫu **2,048 ms**, qua proxy **3,960 ms**. p95 giao chính sách **246,886 ms**. CPU/RSS đo tiến trình DNS. Còn thiếu đối chứng toàn bộ service và mạng LAN. |
| M5 | Đã thử ba lỗi độc lập: chỉ ngắt liên kết agent trong khi server còn trả health (**0,720 s** để nhận lại yêu cầu đúng một lần); khởi động lại server (**1,763 s** để nhận yêu cầu chờ); mở lại tiến trình agent demo (**1,084 s** để đọc trạng thái đã ghép). Mỗi thời gian là một lần quan sát. Wi-Fi vật lý và SCM recovery chưa đo. |
| M6 | Lùi wall clock 10.800 giây bằng đầu vào kiểm thử. Ngày quota không đổi, đồng hồ tin cậy tăng 60 giây theo monotonic và phát hiện sai lệch. Cần đối chiếu sau reboot trên VM. |

## Kiểm thử và sản phẩm nộp

Chạy `scripts/verify.py` trên Windows. Unittest báo 164 ca, gồm 162 đạt và 2 ca dành cho nền tảng khác được bỏ qua. Kiểm tra JavaScript và 49 nhóm tích hợp đều đạt (11 + 3 + 6 + 6 + 4 + 7 + 12). Năm kiểm tra HTTP khói đã nằm trong nhóm 11. Trong môi trường CPython trống, `pip check` xác nhận bộ phụ thuộc nhất quán. Chưa đo cài đặt đầu cuối trong 15 phút trên Windows sạch.

- [Báo cáo chính](BaoCao.docx) có mục phân công. Nhóm cần điền họ tên, MSSV, công việc thực tế và tỷ lệ đóng góp của ba thành viên.
- [Phụ lục mạng](BaoCaoKyThuatMang.pdf) và [video demo phụ đề tiếng Việt](../demo/video.mp4). Video dài 5 phút 25 giây, dựng từ màn hình Chrome và đầu ra lab với dữ liệu mẫu.
- [Ảnh kết quả kiểm thử](evidence/verification.png), [ảnh Wireshark](evidence/m1-wireshark.png), [PCAP](evidence/m1-dns-pdu.pcap), [đầu ra nslookup](evidence/nslookup-windows.txt), [210 mẫu M4](evidence/m4-loopback.csv), [kết quả lab](evidence/lab-results.json) và [số đo mất liên kết](evidence/m5-link.json).
- [Bảng phân loại](../agent/catalog/domains.csv), [quyền riêng tư](PRIVACY.md), [mô hình mối đe dọa](THREATMODEL.md) và [khai báo AI](AI_USAGE.md).

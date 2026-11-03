# Trạng thái dự án MMT

Cập nhật: 03/11/2026. Tài liệu này ghi bằng chứng đã có, không thay thế việc đọc
code và kết quả chạy mới nhất.

## Đã xác nhận

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Repository | Đã tạo và push | `https://github.com/luuluyenmotdongfor/MMT` |
| Nhánh ban đầu | `main` | Theo dõi `origin/main` |
| Commit khởi tạo | `168eac3525bafba489c893ee071cd5f3a98f2b95` | README và .gitignore; người dùng đã gửi log push thành công |
| Máy người dùng | Windows, PowerShell | `C:\Users\Lenovo\Projects\MMT` |
| M1 mã nguồn | Đã chạy và kiểm tra | `server/main.py`, script setup/chạy/kiểm tra, tài liệu |
| Chạy M1 trên máy Windows người dùng | PASS 5/5, Python 3.13.13 | Người dùng cung cấp ảnh `/health`, log phiên bản Python và toàn bộ kết quả smoke check ngày 03/11/2026 |
| Commit/push M1 | Tra cứu trạng thái Git của bản checkout | Bản ghi kiểm thử này chưa có SHA commit M1; xem `git log`, `git status` và đối chiếu remote |

## Phạm vi M1

- Server FastAPI + Uvicorn trên HTTP `127.0.0.1:8000`.
- `GET /` trả thông tin dự án và đường dẫn kiểm tra/tài liệu.
- `GET /health` trả JSON trạng thái và thời gian UTC.
- `/docs`, `/openapi.json` do FastAPI tạo.
- Cài môi trường riêng, phụ thuộc đã khóa phiên bản, script kiểm tra HTTP thật.
- Master prompt, kiến trúc, yêu cầu, roadmap và hướng dẫn Windows.

Không có dữ liệu mẫu giả làm dữ liệu sử dụng thật. Chưa có hành động tác động
đến Windows hoặc chức năng quản lý trẻ.

## Kiểm thử trên máy build

Ngày 03/11/2026, trên Linux / Python 3.12.14:

- Cài FastAPI 0.162.0, Uvicorn 0.54.0 trong môi trường sạch: PASS.
- Chạy lại `scripts/setup_env.py` với dependency lock: PASS.
- `pip check`: không có phụ thuộc hỏng.
- Khởi động Uvicorn và chạy HTTP client thật: **5/5 PASS**.
- Client khi không có server: trả mã thoát 1 và thông báo cần khởi động server.
- Đã tải thành công các wheel cho Windows x64 / Python 3.12, gồm pydantic-core
  và colorama. Việc này xác nhận gói cài có sẵn, không phải đã chạy trên Windows.
- Máy build không chạy `.cmd`; kiểm chứng Windows của người dùng được ghi riêng bên dưới.
- Chưa kiểm tra Swagger UI tải tài nguyên CDN.

Xem [VERIFICATION_M1.md](VERIFICATION_M1.md) để biết kết quả và phạm vi kiểm chứng.
Tại phiên chuẩn bị M1, Git đọc được repo nhưng không có xác thực để push;
mã nguồn được bàn giao để người dùng chạy và commit/push từ máy Windows.

## Kiểm thử trên máy Windows của người dùng

Ngày 03/11/2026, PowerShell tại `C:\Users\Lenovo\Projects\MMT`, Python 3.13.13:

- Server khởi động qua `run_server.cmd`, `/health` hiển thị `status: "ok"`,
  `service: "mmt-server"`, `version: "0.1.0"` trên trình duyệt.
- `scripts/check_server.py`: **5/5 PASS**, người dùng đã gửi đầy đủ output.
- Đã xác nhận root metadata, health JSON, schema OpenAPI, HTML của `/docs`
  và mã 404 cho route không tồn tại.
- Chưa xác nhận Swagger UI tải tài nguyên CDN; không coi HTTP smoke check là
  kiểm chứng agent, TLS, nhiều máy hoặc chức năng chặn.

Phần chạy và kiểm tra M1 đã hoàn tất. Chỉ còn đưa code cùng tài liệu đã cập nhật
vào commit và xác nhận push trước khi chuyển sang M2. Không cần chạy lại cùng
bộ kiểm tra nếu chỉ cập nhật tài liệu và không thay code/môi trường.

## Các phần chưa triển khai

Đăng nhập/phân quyền; ghép đôi/token thiết bị; heartbeat; WebSocket; SQLite;
agent Windows; giao diện trẻ; dashboard phụ huynh; bộ đếm/thời gian; lịch;
yêu cầu xin thêm giờ; báo cáo; điều khiển từ xa; quản lý ứng dụng; DNS proxy;
SafeSearch/YouTube Restricted Mode; chế độ mất mạng; bộ quy tắc độ tuổi;
đồng thuận/minh bạch; xóa dữ liệu sau 30 ngày; TLS; đóng gói cài đặt.

## Bước tiếp theo

1. Đưa bản cập nhật tài liệu xác nhận Windows vào repo.
2. Review file thay đổi, commit và push M1; kiểm tra log push hoặc remote.
3. Bắt đầu M2: thiết bị, đăng nhập/ghép đôi/token, heartbeat và SQLite.

## Chưa rõ từ đề

- Thầy có bắt buộc lập trình socket TCP/UDP trực tiếp hay chấp nhận HTTPS/WebSocket?
- Toàn bộ kiến trúc/công nghệ trong ảnh là bắt buộc hay hướng dẫn tham khảo?
- Nhóm có bao nhiêu thành viên, hạn nộp và tiêu chí chấm điểm?
- Quy tắc đếm khi idle/khóa/ngủ, ý nghĩa chính xác của lệnh cho nghỉ 15 phút.

Các câu hỏi này không cản việc chạy M1; cần giải quyết trước các quyết định
triển khai phụ thuộc vào chúng.

# Bằng chứng kiểm tra M1

Ngày: 03/11/2026. Đã có hai nguồn bằng chứng độc lập:

| Môi trường | Python | Nguồn bằng chứng | HTTP smoke check |
|---|---|---|---|
| Linux, máy build | 3.12.14 | Chạy trực tiếp khi tạo baseline | 5/5 PASS |
| Windows, máy người dùng | 3.13.13 | Ảnh và log PowerShell người dùng cung cấp | 5/5 PASS |

Các mục cài đặt và HTTP đầu tiên bên dưới mô tả máy build. Kết quả Windows
được ghi riêng để không trộn lẫn môi trường.

## Cài đặt

- Tạo môi trường mới và cài các phụ thuộc trực tiếp: thành công.
- Khóa phiên bản vào `requirements-lock.txt`, chạy script setup: thành công.
- `python -m pip check`: `No broken requirements found.`
- Tải wheel theo đích Windows x64, CPython 3.12: thành công cho 15 gói.

## HTTP thật

Khởi động `python -m uvicorn server.main:app --host 127.0.0.1 --port 8000`.
Chạy `python scripts/check_server.py` trong cùng môi trường mạng với server.

Kết quả thực tế:

```text
PASS /health: HTTP 200; version 0.1.0; UTC timestamp
PASS /: service metadata
PASS /openapi.json: API schema
PASS /docs: documentation HTML (browser assets are not checked)
PASS unknown route: HTTP 404
M1 HTTP smoke check passed (5 checks).
```

Ví dụ phản hồi thực tế đã nhận:

```json
{
  "status": "ok",
  "service": "mmt-server",
  "version": "0.1.0",
  "time_utc": "2026-11-03T12:46:05.713042Z"
}
```

Khi chạy lại, `time_utc` phải thay đổi. Không dùng nguyên timestamp này làm dữ liệu
cố định trong code hoặc làm bằng chứng đã chạy ở một thời điểm khác.

Kiểm tra âm với cổng không có server: client trả mã thoát 1 và thông báo
`Start the server in another terminal, then retry.`

## Windows — bằng chứng người dùng cung cấp

Thư mục: `C:\Users\Lenovo\Projects\MMT`. Terminal: PowerShell.

```text
Python 3.13.13
PASS /health: HTTP 200; version 0.1.0; UTC timestamp
PASS /: service metadata
PASS /openapi.json: API schema
PASS /docs: documentation HTML (browser assets are not checked)
PASS unknown route: HTTP 404
M1 HTTP smoke check passed (5 checks).
```

Server và client kiểm tra chạy trong hai cửa sổ riêng. Người dùng cũng cung cấp
ảnh trình duyệt mở `/health` thành công và log Uvicorn khởi động qua script Windows.
Các lỗi thao tác ban đầu (dừng server trước khi kiểm tra, dán nối lệnh hai lần)
đã được giải quyết bằng hướng dẫn terminal, không cần sửa code server.

## Giới hạn của kết quả

- Kiểm tra `/docs` chỉ xác nhận server trả HTML, chưa xác nhận CDN/browser render.
- Việc tải wheel cho Python 3.12 chỉ kiểm tra khả năng cài; bằng chứng chạy Windows
  thực tế ở trên dùng Python 3.13.13.
- Chưa có xác thực, HTTPS, WebSocket, database hay agent để kiểm chứng.
- Chưa kiểm tra nhiều máy/LAN, chính sách Windows hoặc bất kỳ chức năng chặn nào.
- Kết quả kiểm tra chưa chứng minh M1 đã được commit/push. Kiểm tra Git riêng.

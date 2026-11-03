# Chạy M1 trên Windows bằng PowerShell

> Phần dưới lưu hướng dẫn M1 đã kiểm chứng. **Bản hiện tại là 0.2.0**:
> xem [README](../README.md) và [M2_DEMO.md](M2_DEMO.md); chạy `run_demo.cmd`
> để mở cả server lẫn agent bằng một lệnh, không cần terminal thứ hai.

## 1. Đưa file vào repo

Repo đã tồn tại ở `C:\Users\Lenovo\Projects\MMT`, nhánh `main`, đã có commit
`168eac3`. Không chạy `git init` lại.

Nếu nhận file `MMT_baseline_M1.zip`, lưu nó vào Downloads rồi chạy tại repo:

```powershell
Expand-Archive -LiteralPath "$HOME\Downloads\MMT_baseline_M1.zip" -DestinationPath . -Force
```

Gói có `server`, `scripts`, `docs`, README mới, master prompt, file phụ thuộc
và script chạy. Nó không chứa `.git` hoặc `.venv`. README được cập nhật từ
bản khởi tạo; `.gitignore` đang có được giữ nguyên.

Nếu trình duyệt đổi tên file khi tải (ví dụ thêm `(1)`), sửa tên file trong
lệnh cho đúng hoặc dùng chức năng giải nén của Windows. File `setup.cmd`
phải nằm trực tiếp trong thư mục `MMT`, không bị lồng thêm một thư mục cùng tên.

## 2. Cài môi trường

```powershell
.\setup.cmd
```

Script tìm Python qua `py` rồi đến `python`, yêu cầu Python >= 3.11, tạo `.venv`
và cài `requirements-lock.txt`. Khuyến nghị dùng Python 3.12, phiên bản đã kiểm thử
trên máy build. Lần cài đầu cần Internet. Không cần activate, thay đổi Execution
Policy hoặc mở PowerShell bằng quyền Administrator.

Máy người dùng hiện dùng Python 3.13.13 và đã PASS 5/5 kiểm tra M1. Không cần đổi
phiên bản chỉ để chạy lại M1 nếu môi trường này đang hoạt động.

Nếu muốn chọn đúng Python 3.12 khi máy có nhiều phiên bản:

```powershell
py -3.12 scripts\setup_env.py
```

## 3. Khởi động

```powershell
.\run_server.cmd
```

Khi thấy `Uvicorn running on http://127.0.0.1:8000`, mở trình duyệt tới
<http://127.0.0.1:8000/health>. JSON sẽ có `status: "ok"`, `service: "mmt-server"`,
`version: "0.1.0"` và thời gian hiện tại ở UTC.

Mở <http://127.0.0.1:8000/docs>, chọn `GET /health`, `Try it out`, `Execute`
để thấy mã HTTP 200 và nội dung phản hồi. Swagger UI tải tài nguyên từ CDN;
nếu mất Internet mà `/docs` trắng, kiểm tra `/health` trực tiếp.

## 4. Kiểm tra bằng một client Python

Giữ terminal server mở. Nhấn **Windows + R**, gõ `powershell`, nhấn Enter để mở
một cửa sổ nhập lệnh khác. Trong cửa sổ mới:

```powershell
cd C:\Users\Lenovo\Projects\MMT
.\.venv\Scripts\python.exe scripts\check_server.py
```

Script sử dụng thư viện chuẩn `urllib.request` để gửi yêu cầu HTTP thực tế qua
loopback. Nó không phải agent giám sát và không chứng minh đã có lập trình
socket TCP/UDP trực tiếp. Kết quả mong đợi: 5 kiểm tra PASS.

Dán lệnh một lần và nhấn Enter. Nếu lệnh đã nằm trên dòng nhập thì chỉ nhấn Enter,
không dán lại nối vào cuối. Không dừng server để lấy lại prompt; dùng cửa sổ thứ hai.
Khi muốn dừng server, Ctrl+C có thể hiện `Terminate batch job (Y/N)?`: gõ `Y` rồi
Enter; đợi prompt PowerShell quay lại trước khi nhập lệnh tiếp theo.

## 5. Ghi nhận sau khi chạy thành công

Cập nhật `docs/PROJECT_STATUS.md` với phiên bản Python, hệ điều hành, kết quả
kiểm tra và ngày xác nhận. Sau đó review các file thay đổi:

```powershell
git status
git diff --stat
```

Khi các file đã đúng, có thể lưu mốc M1:

```powershell
git add README.md .gitattributes AGENTS.md MASTER_PROMPT.md requirements.txt requirements-lock.txt setup.cmd run_server.cmd server scripts docs
git commit -m "feat: add M1 HTTP server baseline and handover docs"
git push
```

`.venv` nằm trong `.gitignore`, không đưa nó lên GitHub. Không dùng `git push --force`.

## Lỗi thường gặp

| Dấu hiệu | Cách xử lý |
|---|---|
| Python was not found | Cài Python 3.12 từ python.org, mở lại PowerShell rồi chạy setup |
| Python quá cũ | Dùng `py -3.12 scripts\setup_env.py`; nếu `.venv` cũ tồn tại, hỏi trước khi thay nó |
| Cài thư viện thất bại | Giữ toàn bộ lỗi pip; kiểm tra Internet và gửi lỗi để chẩn đoán |
| Không tìm thấy `setup.cmd` | Kiểm tra đang ở `MMT` và giải nén không bị lồng thư mục |
| No module named fastapi/uvicorn | Chạy lại setup; dùng Python trong `.venv` |
| Cổng 8000 đã được dùng | Dừng bản server cũ bằng Ctrl+C; không dừng bừa tiến trình không xác định |
| Không mở được `/health` | Kiểm tra terminal server còn chạy; đúng địa chỉ `http`, không phải `https` |
| PASS `/health` nhưng `/docs` trắng | Kiểm tra kết nối CDN; dùng `/openapi.json` hoặc client kiểm tra |
| LF/CRLF warning | Cảnh báo xuống dòng, không phải lỗi; `.gitattributes` quy định cách lưu file |

Đổi cổng nếu thật sự cần:

```powershell
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8001
.\.venv\Scripts\python.exe scripts\check_server.py --url http://127.0.0.1:8001
```

Lệnh kiểm tra vẫn cần chạy ở terminal thứ hai. Dừng server bằng Ctrl+C.

## Kiến thức cần hiểu ở M1

- Uvicorn mở dịch vụ HTTP trên địa chỉ IP và cổng đã chọn.
- FastAPI ánh xạ một HTTP request tới hàm xử lý dựa trên method và path.
- `GET /health` là yêu cầu lấy trạng thái; phản hồi là JSON cùng mã HTTP 200.
- `127.0.0.1` là loopback của chính máy đang dùng. Điện thoại mở địa chỉ này
  sẽ trỏ vào điện thoại, không phải laptop của cậu.
- Cổng 8000 phân biệt dịch vụ này với các dịch vụ khác trên cùng máy.
- `--reload` chỉ phục vụ phát triển, giúp tải lại ứng dụng khi code thay đổi.
- `.venv` tách thư viện dự án; Git lưu code và danh sách phụ thuộc, không lưu
  toàn bộ môi trường có thể cài lại.

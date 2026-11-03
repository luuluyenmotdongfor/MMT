# Cập nhật và chạy trên Windows — 0.6.0

Repo của người dùng: C:\Users\Lenovo\Projects\MMT, Git đã có origin.
Không chạy git init lại. Không cần cài lần lượt0.3/0.4/0.5; ZIP 0.6 chứa toàn bộ source.

## Cập nhật

1. Ở cửa sổ đang chạy app, Ctrl+C. Nếu hỏi Terminate batch job(Y/N), gõ Y rồi Enter.
   Chờ dòng PS...> trước khi nhập lệnh khác.
2. Tải MMT_0.6.0_checkpoint.zip vào Downloads. Dán từng khối sau **một lần**:

```powershell
cd C:\Users\Lenovo\Projects\MMT
Expand-Archive -LiteralPath "$HOME\Downloads\MMT_0.6.0_checkpoint.zip" -DestinationPath . -Force
.\setup.cmd
```

Nếu tên tải xuống có(1) thì đổi lại đúng tên hoặc sửa đường dẫn trong lệnh.
setup.cmd phải ở ngay thư mụcMMT, không lồng thêmMMT bên trong.

Setup sao lưu 3 database mặc định hiện có vào data/backups/<UTCstamp> qua SQLite
backup rồi cài dependencies. Đây là backup local, có thể chứa token/thông tin
riêng; không gửi lên Git hoặc chat. Biến MMT_* trỏ DB tùy chỉnh không thuộc backup
mặc định. Bản cài trước chưa có database thì không tạo backup thừa.

## Lưu mốc GitHub

Sau khi setup hoàn thành thành công:

```powershell
git status --short
git add .
git commit -m "feat: complete 0.6 network and family checkpoint with handover"
git push
```

ZIP chứa source/docs/tests; runtime data, môi trường và keys được ignore.
Nếu tự tạo file riêng khác trong repo, xem git status để tránh commit nhầm.
Không dùng push --force. Nếu push bị từ chối do remote mới, giữ log để xử lý
merge theo trạng thái thực, không reset mất thay đổi.

Assistant đã chuẩn bị gói, chưa push; chỉ log git push thành công mới xác nhận
GitHub đã cập nhật. README sau push có toàn bộ master prompt có thể sao chép.

## Chạy

```powershell
.\run_windows.cmd
```

Một cửa sổ tự chạy server, agent và mở2 tab:
- Parent: http://127.0.0.1:8000/dashboard
- Child: http://127.0.0.1:8765

Giữ cửa sổ này mở. Nếu đã ghép 0.3–0.5 thì giữ hồ sơ Windows cũ. Nếu chỉ từng
ghép demo 0.2, cần tạo mã mới cho **hồ sơ Windows** — dữ liệu demo không biến thành
thời gian thật. Tài khoản phụ huynh cũ vẫn dùng được.

Chế độ mô phỏng: run_demo.cmd, tính giờ bằng nút, không khóa/đóng app/DNS Windows.
Chế độ điện thoại/LAN: run_lan.cmd; xem NETWORK_DNS.md về CA/firewall. LAN không
bắt buộc để mở và dùng sản phẩm trên một máy.

Không cần activate .venv, sửa ExecutionPolicy hoặc chạy quyềnadmin để demo mặc
định. Python yêu cầu3.11+, build kiểm tra 3.12.14; người dùng đang có3.13.13.
Khóa/đóng app/Tk và cài dependencies mới trên Windows vẫn cần bằng chứng native;
không bắt người dùng chạy thủ công lại để bàn giao.

## Khi có lỗi

| Dấu hiệu | Cách xử lý |
|---|---|
| No module named… | Chạy setup.cmd; không dùng Python ngoài .venv để khởi động |
| Port8000/8765 đang dùng | Dừng launcher cũ, không tắt process lạ tùy tiện |
| Proxy DNS không mở | Xem lỗi/cổng trên UI; chọn cổng khác cho demo query |
| Certificate verify failed | Dùng đúng CA và IP/SAN, kiểm tra ngày máy; không tắtverify |
| HTTP 403 khi tạo account ởLAN | Tạo trên127.0.0.1 của máy server trước |
| Không có app trong danh sách | Mở và thao tác app foreground; chỉ Windows mode đo app |
| Không đóng browser/editor | Các công cụ này được bảo vệ ở bản lab |
| Không thấy popup hoặc lock | Xem control_status; mất cửa sổACK thì không thực thi |
| Bấm blockweb nhưng vẫn vàođược | Chưaroute DNS/cóDoH/VPN/cache; đọc NETWORK_DNS |
| Quên mật khẩu | Chưa có UI reset; giữDB, không xóa dữ liệu để chữa vội |

Có thể sao lưu chủ động: `.\.venv\Scripts\python.exe scripts\backup_data.py`.
Muốn khôi phụcdatabase: dừngserver/agent, giữ bộ hiện tại cùngfileWAL/SHM ở một
thư mục riêng, phục hồi đúng bộbackup vào data rồi chạy lại. Không dùngDB backup
chia sẻ công khai và không phục hồi file khi ứng dụng đang ghi.

## Kiểm tra tự động cho người phát triển

```powershell
.\.venv\Scripts\python.exe scripts\verify.py
```

Script tự mở dịch vụ ởcổng tạm, database tạm và tự dọn; không cần2cửa sổserver.
Native input/lock/close dùngfixture; không khóa máy thật. Nếu có Node thì chạy
thêmDOM stub; không càiNode để dùngsản phẩm. Người dùng không cần gửi lại kiểm tra
này để assistant tiếp tục; nó dành cho lần sửa tiếp theo hoặc nhóm tự tìm hiểu.

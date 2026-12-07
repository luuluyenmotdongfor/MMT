# Học Đồng Hành bằng cách lần theo một yêu cầu

Giả sử con bấm **Xin thêm 5 phút**. Ai nhận cái bấm ấy? Nếu máy chủ đang tắt, lời nhắn nằm ở đâu? Sau khi phụ huynh duyệt, dòng mã nào biến 5 phút thành 300 giây? Trả lời được ba câu này, cậu đã đi qua giao diện, mạng, cơ sở dữ liệu và phần lớn cơ chế đồng bộ của đồ án.

Hãy đọc phần 1–3 cạnh một bản demo đang chạy. Sau đó làm bài ở phần 5 để tự thêm lựa chọn **15 phút**. Các lệnh PowerShell trong bài đều chạy từ thư mục có `setup.cmd`.

## 1. Mở hai trang và nhận diện ba thành phần

```powershell
.\setup.cmd
.\run_demo.cmd
```

Dùng Python 3.12 trên Windows. Lệnh đầu tạo môi trường `.venv`. Lệnh sau mở **hai tiến trình Python** bằng Uvicorn – chương trình lắng nghe kết nối và chuyển yêu cầu cho ứng dụng FastAPI. Cả hai trang đều mở được trên một máy vì chúng dùng hai **cổng** khác nhau.

| Thành phần | Địa chỉ trong demo | Thử quan sát |
|---|---|---|
| **Server** giữ dữ liệu chung của gia đình | `http://127.0.0.1:8000/dashboard` | Tạo tài khoản phụ huynh, thêm hồ sơ và lấy mã ghép. Mở thêm `/health` trên cùng cổng để kiểm tra tiến trình. |
| **Agent** giữ trạng thái của máy con | `http://127.0.0.1:8765/` | Nhập mã ghép và xác nhận. Mở `/api/state` trên cùng cổng để xem dữ liệu mà giao diện con đang đọc. |
| **Dashboard** là mã chạy trong trình duyệt | Trang phụ huynh do server phục vụ, trang con do agent phục vụ | Mở hai trang cạnh nhau. Thử gửi yêu cầu từ trang con rồi xem mục **Yêu cầu** bên phụ huynh. |

`127.0.0.1` nghĩa là **chính máy đang mở kết nối**. Vì thế, nhập địa chỉ demo trên điện thoại sẽ tìm server trên điện thoại. Khi triển khai LAN, điện thoại mở `https://<IP-máy-chủ>:8443/dashboard`. Trang con vẫn ở cổng 8765 trên máy con. Đồ án dùng Jinja2 để dựng trang phụ huynh và mẩu HTML, HTMX cho một số cập nhật giao diện, còn các form như **Xin thêm giờ** dùng JavaScript gọi API. [Launcher](../scripts/run_demo.py) · [Cấu hình LAN và Windows Service](CLIENT_SERVER.md)

## 2. Lần theo 5 phút từ cú bấm đến cơ sở dữ liệu

```mermaid
sequenceDiagram
    participant C as Trang con
    participant A as Agent
    participant S as Server
    participant P as Trang phụ huynh
    C->>A: POST /api/requests (5 phút)
    A-->>C: id của yêu cầu đã lưu
    A->>S: POST /api/agent/requests (cùng id)
    P->>S: POST /api/parent/requests/{id}/decision
    S-->>A: Hạn mức và trạng thái mới khi đồng bộ
    C->>A: GET /api/state
    A-->>C: bonus_seconds đã tăng 300
```

| Bước | Mở file và tìm | Điều cần hiểu |
|---|---|---|
| **1. Con bấm Gửi** | [dashboard/child.js](../dashboard/child.js), tìm `#extra-time-form` | JavaScript lấy số phút và lý do. Giá trị của ô chọn HTML là chuỗi, nên mã dùng `Number(...)` để gửi số nguyên trong JSON. Đường dẫn `/api/requests` bắt đầu bằng dấu gạch chéo, trình duyệt gửi nó về cùng địa chỉ với trang con, tức cổng **8765**. |
| **2. Agent lưu lời nhắn** | [agent/main.py](../agent/main.py), tìm `request_time`, rồi [agent/core.py](../agent/core.py), tìm `add_request` | FastAPI kiểm đầu vào. Agent kiểm máy đã ghép, tạo ID và ghi một dòng `queued` vào bảng SQLite `outbox`. ID trả về cho trang con xác nhận agent đã lưu. Phụ huynh có thể chưa nhìn thấy yêu cầu ở thời điểm này. |
| **3. Agent chuyển yêu cầu** | [agent/core.py](../agent/core.py), tìm `Agent.sync` và chuỗi `/api/agent/requests` | Agent đóng vai **client HTTP** của server, dùng token thiết bị, gửi cùng ID. Khi mạng chập chờn, giữ ID qua các lần thử lại giúp server nhận ra một yêu cầu đã gặp. |
| **4. Phụ huynh duyệt** | [server/main.py](../server/main.py), tìm `def decide(` | Server tìm yêu cầu thuộc thiết bị của đúng phụ huynh. Với loại `time`, nó ghi `row["minutes"] * 60` vào hạn mức thưởng của thiết bị trong ngày, cập nhật trạng thái và phiên bản luật. Gửi lại cùng quyết định đã xử lý sẽ trả trạng thái cũ. |
| **5. Con thấy kết quả** | [agent/core.py](../agent/core.py), tìm `snapshot`, rồi [dashboard/child.js](../dashboard/child.js), tìm `refreshChild` | Agent nhận trạng thái mới khi đồng bộ. Trang con đọc lại `/api/state` mỗi giây. Nếu đã có 120 giây thưởng trước đó thì sau khi duyệt 5 phút sẽ thấy 420 giây. Hãy so **chênh lệch** thay vì giả định giá trị ban đầu bằng 0. |

**Tự quan sát.** Mở F12 → **Network** ở trang con, chọn **Fetch/XHR**, gửi một yêu cầu. Tìm `POST /api/requests`, xem trường `minutes` trong **Payload** và `id` trong **Response**. Cửa sổ Network của trang này chỉ quan sát được chặng trình duyệt ↔ agent. Chặng agent ↔ server do Python thực hiện. Muốn xem một ví dụ đã kiểm tra cả hai chặng, mở [tests/integration/pairing.py](../tests/integration/pairing.py) và tìm `bonus_seconds"] == 300`.

## 3. Bốn quyết định kỹ thuật giải thích phần còn lại của repo

### Tại sao vừa có HTTP vừa có WebSocket?

HTTP phù hợp khi một bên biết mình cần gì: trang con dùng GET để hỏi trạng thái, phụ huynh dùng POST để gửi quyết định. WebSocket giữ một kết nối mở để server có thể báo ngay cho agent khi cần đồng bộ hoặc chuyển lệnh khẩn. Agent còn gửi **heartbeat**, tức lần liên lạc định kỳ với server, với khoảng chờ 60 giây. Khi phiên bản luật khác nhau, agent lấy policy và kiểm chữ ký HMAC trước khi dùng. Trong LAN, HTTPS/WSS và pin chứng chỉ giúp agent xác minh đầu bên kia; HMAC giúp kiểm tra chính bản chính sách. [Vòng đồng bộ](../agent/main.py) · [Kênh WebSocket](../agent/push.py) · [Chính sách và HMAC](../shared/policy.py)

### Vì sao hai phía đều có SQLite?

Server cần biết nhiều trẻ và nhiều thiết bị. Agent cần tiếp tục đếm, hiển thị luật đã nhận và lưu yêu cầu khi mất kết nối. Trong demo, hai kho tương ứng là `data/server.sqlite3` và `data/agent.sqlite3`. Server dùng SQLAlchemy quản lý kết nối và thực thi các truy vấn SQLite. **Transaction** gộp các thay đổi liên quan thành một lần ghi, chẳng hạn đánh dấu yêu cầu đã duyệt và cộng hạn mức. `outbox` ở agent giữ lời nhắn của trẻ; `event_outbox` giữ sự kiện đo chờ xác nhận. Phân biệt hai bảng này khi lần lỗi “đã gửi nhưng chưa thấy”. [Kho server](../server/database.py) · [Kho và hàng đợi agent](../agent/core.py) · [Dọn dữ liệu quá hạn](../shared/retention.py)

### Khi con mở một trang web, DNS lọc ở bước nào?

Trước khi kết nối đến một trang, trình duyệt thường cần địa chỉ IP cho tên miền. Nếu truy vấn đi qua proxy của Đồng Hành, proxy hỏi hàm `decision()` xem tên đó được phép hay bị chặn. Với miền bị chặn, proxy trả **NXDOMAIN**. Với miền được phép, nó chuyển câu hỏi đến **upstream**, tức DNS ở chặng tiếp theo. Với SafeSearch, proxy có thể trả **CNAME**, bản ghi trỏ tên đang hỏi sang tên dịch vụ tìm kiếm an toàn. DNS nhìn thấy tên miền; phần đường dẫn như `/bai-hoc/1` thuộc yêu cầu web ở bước sau. [Quyết định theo luật](../shared/web.py) · [Trao đổi DNS qua UDP/TCP](../agent/dns_proxy.py)

Muốn quan sát đường đi này ngay trong demo, chạy bài test socket sau trong terminal thứ hai. Nó khởi tạo proxy và upstream mẫu trên loopback, gửi truy vấn thật qua UDP và TCP, rồi kiểm tra câu trả lời. Cấu hình DNS của máy được giữ nguyên.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_dns.SocketDNSTests.test_default_catalog_over_udp_and_tcp -v
```

### Vì sao bản demo có nút đếm giờ, còn bản Windows có cả service và tray?

Trong demo, nút **Bắt đầu** tạo hoạt động mẫu để học luồng dữ liệu. Trong bản Windows, **service** là tiến trình nền quản lý chính sách và cache. **Tray** là biểu tượng và giao diện chạy trong phiên đăng nhập của trẻ, nơi có thể quan sát trạng thái hoạt động và hiển thị lý do chặn. Hai tiến trình trao đổi qua IPC, tức kênh liên lạc nội bộ trên loopback có token. Nếu tray mất tín hiệu hiển thị, agent dừng phần đo và áp luật. Nếu demo chạy được nhưng bộ đếm Windows đứng yên, hãy kiểm tra kết nối service–tray trước khi sửa phép cộng thời gian. [Service](../agent/service.py) · [IPC](../agent/ipc.py) · [Điều kiện tray sẵn sàng](../agent/tray_gate.py) · [Bộ đếm](../agent/activity.py)

## 4. Chọn đúng điểm bắt đầu khi cần sửa

| Nếu muốn thay đổi… | Điểm bắt đầu | Thứ cần kiểm tra kế tiếp |
|---|---|---|
| Chữ trên nút, lựa chọn trong form | `dashboard/child.html` hoặc `dashboard/parent.html` | File JS nào đọc `id` hay thuộc tính `data-*` của phần tử đó? |
| Kiểu hoặc giới hạn dữ liệu của một yêu cầu | `RequestDetails` trong [shared/family.py](../shared/family.py) | Cả agent lẫn server dùng model này. Đối chiếu giới hạn trên form và ca thử giá trị biên. |
| Cách tính ngày, quota hoặc giờ đang dùng | [shared/rules.py](../shared/rules.py), [agent/clock_guard.py](../agent/clock_guard.py), [agent/activity.py](../agent/activity.py) | Phân biệt phút nhập trên UI với giây được lưu. Ngày quota tính theo giờ Việt Nam; thời lượng cần đồng hồ đơn điệu để tránh sai khi đổi giờ hệ thống. |
| Luật cho ứng dụng Windows | [agent/apps.py](../agent/apps.py), [agent/windows_apps.py](../agent/windows_apps.py) | Luật có thể dùng tên và SHA-256 của tệp thực thi. Đọc test với tiến trình giả trước khi thử hành động trong phiên Windows. |
| Báo cáo hiển thị sai hoặc thiếu số liệu | [server/reports.py](../server/reports.py), [shared/events.py](../shared/events.py) | Đúng hồ sơ chưa? Đúng chế độ demo/Windows chưa? Kiểm tra phản hồi API trước khi sửa cách vẽ biểu đồ. |

**Mẹo tìm mã.** Trong VS Code nhấn Ctrl+Shift+F, tìm nguyên đường dẫn API nhìn thấy ở Network. Thường sẽ gặp một chỗ **gọi** trong JS và một chỗ **nhận** trong Python. Tiếp tục tìm tên hàm được gọi ở phía Python. Hai file đều có tên `main.py`; nhìn thư mục `agent/` hoặc `server/` để biết mình đang ở đầu nào của kết nối.

## 5. Bài thực hành: tự thêm lựa chọn “15 phút”

**Tiêu chí hoàn thành:** trang con có thêm lựa chọn 15 phút, mặc định vẫn là 20 phút, phụ huynh thấy yêu cầu 15 phút và khi duyệt thì số giây thưởng tại máy con tăng 900. Dùng hồ sơ demo còn đủ khoảng trống dưới trần thưởng ngày.

1. **Đọc hợp đồng đầu vào.** Tìm `RequestDetails.minutes` trong [shared/family.py](../shared/family.py). Model chấp nhận số nguyên từ 1 đến 120. Giá trị 15 đã hợp lệ ở cả hai phía, nên bài này chỉ cần sửa danh sách lựa chọn.
2. **Sửa một nơi.** Mở [dashboard/child.html](../dashboard/child.html), tìm `id="minutes"`. Chèn dòng sau ngay sau lựa chọn 10 phút, bên trong `<select>`. Giữ thuộc tính `selected` ở lựa chọn 20 phút.

   ```html
   <option value="15">15 phút</option>
   ```

3. **Thử trước khi duyệt.** Tải lại trang con. Ghi giá trị thưởng ban đầu bằng lệnh bên dưới. Chọn **15 phút**, nhập lý do, gửi, rồi kiểm tra `minutes: 15` trong Network và số phút trên trang phụ huynh.

   ```powershell
   (Invoke-RestMethod http://127.0.0.1:8765/api/state).bonus_seconds
   ```

4. **Thử sau khi duyệt.** Duyệt đúng yêu cầu, chờ agent đồng bộ rồi chạy lại lệnh trên. Nếu ban đầu là 300 thì kết quả mong đợi là 1200. Nếu Network đã gửi 15 và server đã duyệt nhưng agent còn hiển thị giá trị cũ, kiểm tra `online`, `transport` và `policy_version` trong `/api/state`.
5. **Kiểm tra phạm vi thay đổi.** Chạy `git diff -- dashboard/child.html` để xem phần sửa chưa stage. Nếu có Node.js, chạy `node tests/check_ui.cjs` để kiểm tra các trang còn dựng được. Bài UI này dùng DOM mô phỏng; chính phép thử ở bước 3–4 mới xác nhận lựa chọn mới đi hết đường.

**Nếu dùng công cụ sửa mã tự động**, hãy giao việc với điều kiện quan sát được. Ví dụ: “Trong form xin thêm giờ của trẻ, thêm lựa chọn 15 phút sau 10 phút, giữ mặc định 20. Kiểm tra giới hạn đang dùng ở cả agent và server. Chạy thử với hồ sơ demo và báo giá trị thưởng trước/sau khi duyệt.” Nhìn lại diff: với phiên bản repo này, một thay đổi ở danh sách lựa chọn là đủ. Có thể sửa thử trong một bản sao repo nếu thư mục đang có công việc chưa commit.

## 6. Khi kết quả khác dự kiến

| Dấu hiệu | Cách khoanh vùng |
|---|---|
| Không mở được trang | Thử `http://127.0.0.1:8000/health` và `http://127.0.0.1:8765/api/state` riêng. Cổng nào không trả lời thì đọc lỗi khởi động của tiến trình đó. |
| API trả `422` | Đọc `detail` trong Response. So tên trường, kiểu dữ liệu và giới hạn với model Pydantic. Ví dụ JSON số `15` khác chuỗi `"15"` khi trường yêu cầu số nguyên nghiêm ngặt. |
| API trả `401` hoặc `403` | Xác định yêu cầu đến từ trang phụ huynh hay agent. Kiểm tra đăng nhập, quyền của hồ sơ và việc giao diện gửi CSRF cho thao tác ghi. Hãy dùng phiên demo đúng vai trò để tái hiện. |
| Con thấy đã gửi, phụ huynh chưa thấy | Ghi lại ID trả về. Kiểm tra máy đã ghép, trạng thái `queued` và kết nối agent–server. Bấm gửi lần nữa tạo một yêu cầu người dùng mới. |
| Muốn thử mất kết nối, gửi lại và khởi động lại | Chạy `.\.venv\Scripts\python.exe -m tests.integration.pairing`. Kịch bản tạo hai dịch vụ riêng với SQLite tạm, kiểm tra cả yêu cầu ngoại tuyến và việc cộng giờ sau khi kết nối lại. |

**Tự kiểm tra sau khi đọc:** Nếu trang con trả về ID nhưng agent đang offline, yêu cầu đang ở `outbox` của ai? Nếu trang phụ huynh hiện đúng 15 phút nhưng trang con chưa tăng 900 giây, cậu sẽ xem phản hồi nào đầu tiên? Nếu chỉ sửa nhãn HTML từ “10 phút” thành “15 phút” mà giữ `value="10"`, trường `minutes` thực sự gửi đi là bao nhiêu? Cậu có thể kiểm chứng cả ba câu bằng luồng ở phần 2 và bài thực hành ở phần 5.

# OGK — sáu sơ đồ để chia việc và luyện vấn đáp

**Sơ đồ mã sau Chặng 2.4 và bộ test Giai đoạn 3; các mốc thời gian/Windows native còn cần đo.** Hiện trạng và giới hạn đối chiếu ở [GAP_ANALYSIS.md](GAP_ANALYSIS.md). Mermaid hiển thị ngay trên GitHub. `OS call` là LockWorkStation bình thường, không can thiệp cuộc gọi khẩn hoặc thành phần bảo vệ của Windows.

## A. Kiến trúc tổng thể — ai làm gì?

```mermaid
flowchart TB
  subgraph Child[Máy của trẻ · Windows 10/11]
    UI["Tray UI · phiên user · NT1, NT3, NT4, NT5"]
    IPC["HTTP loopback IPC có token theo phiên"]
    SVC["OGK-Agent · Service SYSTEM · timer, app, DNS, policy"]
    DB["SQLite ProgramData · policy ký + event queue · ACL"]
    UI <--> IPC <--> SVC
    SVC <--> DB
  end
  subgraph Host[Máy chủ LAN hoặc VPS lab]
    API["OGK-Server · FastAPI · auth, enroll, policy, event, report, audit"]
    Store["SQLite · gia đình, policy, event, audit"]
    API <--> Store
  end
  Parent["Dashboard phụ huynh · mobile browser"] <--> |"HTTPS · cookie + CSRF"| API
  SVC <--> |"TLS 1.2+ · pinning · HTTP heartbeat/event + WSS"| API
  DNS["Resolver của Windows"] --> |"127.0.0.1:53 UDP/TCP"| SVC
```

Service không thể tự vẽ tray trong Session 0; UI user session xác nhận icon thật sự sẵn sàng trước khi Service xử lý. Cache và khóa nằm ở ACL phù hợp. DNS proxy chỉ lọc lưu lượng được hệ điều hành định tuyến qua nó. **Trong mã:** agent/service.py chạy LocalSystem, agent/tray.py ở phiên trẻ, agent/ipc.py token loopback, agent/local_store.py ProgramData/ACL, agent/dns_proxy.py cổng 53. Adapter DNS Windows chưa tự cấu hình.

## B. Ghép đôi và xác thực — ai đồng ý, token đi đâu?

```mermaid
sequenceDiagram
  autonumber
  actor P as Phụ huynh
  participant D as Dashboard
  participant A as Tray + Agent
  participant S as OGK-Server
  participant DB as Server DB
  P->>D: Đăng nhập và xem phạm vi thu thập
  D->>S: POST /api/parent/pair-codes + cookie/CSRF
  S->>DB: Hash mã 8 ký tự, TTL 10 phút, audit
  S-->>D: Mã ghép đôi và hạn dùng
  P->>A: Nhập mã trên máy trẻ, xác nhận thiết bị
  A->>A: Hiện giải thích phù hợp tuổi, ghi nhận đồng ý theo luồng áp dụng
  A->>S: POST /api/agent/enroll (code, fingerprint, enrollment_id)
  S->>DB: Kiểm tra mã một lần, chủ sở hữu, đồng ý, chống replay
  S-->>A: device_id + access 15 phút + refresh xoay vòng + khóa verify policy
  A->>A: Lưu bí mật bằng DPAPI, chỉ bắt đầu khi tray hiện
  A->>S: HTTPS/WSS access token theo device_id
  S-->>A: Policy có version và HMAC
  A->>A: Verify HMAC rồi mới ghi cache và áp dụng
  A->>S: Refresh token khi hết hạn, token cũ bị thu hồi
```

Mã ghép đôi **không tự nó** xác minh quyền giám hộ hay sự đồng ý hợp pháp. Phải thiết kế bằng chứng đồng ý có phạm vi và việc xử lý rút đồng ý/xóa dữ liệu. Đặc tả viện dẫn NĐ 13/2023 như rubric lịch sử; NĐ này đã hết hiệu lực từ 01/01/2026 theo [NĐ 356/2025, Điều 42](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/01/356-nd.signed.pdf); tham chiếu luật hiện hành là [Luật 91/2025, Điều 24](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/7/91qh.signed.pdf). **Trong mã:** server/security_routes.py cấp device ID/access/refresh và consent receipt; server/policies.py HMAC; agent/core.py xác minh chữ ký/version. Tuổi và quyền đại diện phải xác minh ngoài đời.

## C. M1 — Gói DNS bị chặn và SafeSearch

```mermaid
sequenceDiagram
  autonumber
  actor C as Trẻ / Browser
  participant R as Windows stub resolver
  participant X as DNS proxy 127.0.0.1:53
  participant L as Policy local + miễn chặn
  participant T as Tray UI
  participant U as Upstream DNS
  C->>R: Mở tên miền, chỉ hỏi tên miền
  R->>X: UDP/TCP query A/AAAA
  X->>L: Chuẩn hóa domain, kiểm tra miễn chặn trước
  alt Domain thuộc allowlist an toàn
    L-->>X: Cho phép bất kể luật phụ huynh
    X->>U: Forward DNS bình thường
    U-->>X: Answer
    X-->>R: Answer
  else Bị chặn theo luật
    L-->>X: Block + policy_id + lý do + actor
    X->>T: Báo chung tên miền cấp hai và lý do qua IPC
    T-->>C: Popup + nút báo chặn nhầm
    X-->>R: NXDOMAIN và event tối thiểu
    R-->>C: Không phân giải được tên miền
  else SafeSearch bật, miền tìm kiếm hợp lệ
    L-->>X: Rewrite tới đích SafeSearch
    X->>U: Hỏi địa chỉ đích SafeSearch
    U-->>X: Answer của đích
    X-->>R: CNAME + địa chỉ; không ghi URL
  end
```

Một phản hồi NXDOMAIN riêng nó **không thể** mang thông điệp giao diện tới browser. Popup là thông báo riêng qua tray, không cam kết xác định tab nào tạo truy vấn (DNS resolver có thể gom/cache các query). DoH/VPN/đổi DNS/cached address có thể bypass; không mô tả đây là lọc nội dung HTTPS. Tổng đài **111 là số điện thoại**, hiển thị lối tiếp cận khẩn; các cổng trường và cứu hộ online phải được xác minh trước khi đưa vào miễn chặn bất biến. **Trong mã:** DNSProxy UDP/TCP 53, IPC notice/tray; mmt_web.py có canary, endpoint DoH và SafeSearch. Cần chụp packet native và thử adapter.

## D. Policy, nhịp tim và ngoại tuyến

```mermaid
sequenceDiagram
  autonumber
  participant D as Dashboard
  participant S as OGK-Server
  participant A as Agent Service
  participant L as Cache/queue local
  D->>S: PUT policy, ghi audit actor/IP/cũ/mới
  S->>S: version tăng, ký HMAC theo device
  S-->>A: WSS báo có thay đổi hoặc lệnh khẩn
  A->>S: GET /policy?version hiện tại qua TLS pinning
  S-->>A: Snapshot version + HMAC + expires_at
  A->>A: Verify HMAC, version không lùi, ngoại lệ NT6
  A->>L: Commit policy hợp lệ
  loop Mỗi 60 giây hoặc WSS đánh thức
    A->>S: Heartbeat: device_id, version, usage, clock sample
    S-->>A: server_time, version mới và lệnh chờ
  end
  D->>S: Khóa/mở/cộng giờ khẩn + UUID
  S-->>A: WSS wakeup, mục tiêu nhận và phản hồi dưới 5 giây
  A->>A: Chỉ thao tác cố định, tray thông báo rõ
  A-->>S: ACK trạng thái đã quan sát
  opt Mất kết nối
    A->>L: Tiếp tục policy đã xác minh tối đa 72 giờ
    A->>L: Queue event có idempotency_key duy nhất
    A->>S: Khi online, POST /events/batch
    S->>S: UNIQUE(device_id, idempotency_key)
    S-->>A: Xóa cache/ACK trước sync, hoặc ACK event
  end
```

**Chính sách offline hiện thực:** sau 72 giờ mất mạng, fail-open với chặn/quota và thông báo rõ; không khóa vô hạn bằng một policy cũ. Khi tray mất, agent dừng toàn bộ theo NT1; ngoại lệ NT6 luôn ưu tiên. Tránh diễn giải WSS là bằng chứng lệnh đã thực thi: cần ACK sau quan sát OS. **Trong mã:** agent/main.py heartbeat 60s và WSS wake; server/policies.py version/HMAC, server/migration21.py UNIQUE event; agent/core.py hỏi tombstone trước upload. agent/enforcement.py bỏ chờ 30s cho lệnh khẩn. Cần đo latency native Windows.

## E. Vòng đời đếm giờ, cảnh báo và chống chỉnh giờ

```mermaid
stateDiagram-v2
  [*] --> Active: tray hiện, policy hợp lệ
  Active --> Idle: không thao tác trên 300 giây
  Idle --> Active: có thao tác
  Active --> ScreenLocked: Windows khóa phiên
  ScreenLocked --> Active: mở khóa và còn quota
  Active --> Warn10: còn 10 phút
  Warn10 --> Warn5: còn 5 phút
  Warn5 --> Warn1: còn 1 phút
  Warn1 --> Grace: hết quota
  Grace --> Restricted: hết ân hạn 60 giây
  Active --> Restricted: lịch kết thúc, áp dụng trong 5 giây
  Restricted --> Request: Xin thêm giờ
  Request --> Active: phụ huynh duyệt và luật cho phép
  Request --> Restricted: từ chối hoặc chờ
  Active --> ClockCheck: giờ tường lùi hoặc nhảy
  ClockCheck --> Active: ghi sự kiện, dùng monotonic + giờ server
  Restricted --> [*]: tray mất thì agent dừng
```

Idle, màn hình Windows khóa và ngủ máy không tăng thời gian; thời gian qua ngày được neo bằng mẫu giờ server mỗi heartbeat và monotonic khi offline, không cộng lại quota do lùi giờ ba tiếng. Cảnh báo 10/5/1 ở trước hạn; ân hạn 60 giây cho **quota**, còn lịch tuần có mốc hard deadline riêng để đạt ≤5 giây. `Restricted` là trạng thái quy tắc; LockWorkStation vẫn có thể được người dùng mở bằng tài khoản Windows, nên cần đánh giá lại điều kiện mà không tạo vòng khóa vô hạn. **Trong mã:** idle mặc định 300s, WTS lock, cảnh báo 10/5/1, grace 60s và TrustedClock. Deadline/sai số còn phải đo native Windows.

## F. RBAC và ranh giới dữ liệu NT1–NT6

```mermaid
flowchart TB
  P["parent · chỉ con và máy thuộc gia đình"] --> Q["Query có owner_id + RBAC"]
  C["child-view · báo cáo của mình + audit luật"] --> Q
  A["admin · vận hành, không xem nội dung riêng ngoài quyền"] --> Q
  Q --> E["event 7 trường, 9 type · subject: app hoặc eTLD+1"]
  Q --> R["policy, request, audit đã giới hạn quyền"]
  T["Tray hiển thị + thông báo · NT1, NT3, NT4"] --> C
  E --> K["90 ngày · xóa server + cache"]
  R --> K
  X["Miễn chặn trường, 111, cứu hộ · NT6"] --> T
```

| Nguyên tắc | Điểm kiểm tra của nhóm |
|---|---|
| NT1 | Tray thực sự hiện, có thông báo start; watchdog fail-stop; màn giải thích cho trẻ. |
| NT2 | Chỉ 7 trường event, 9 type hợp lệ; subject chỉ tên app/tên miền cấp hai; không URL, title, keylog, screenshot. Tách bản ghi vận hành tối thiểu khỏi event và không lộ đường dẫn đầy đủ trong báo cáo. |
| NT3 | Hai nút xin giờ và báo chặn nhầm, request có ID và phản hồi phụ huynh nhìn thấy trên máy trẻ. |
| NT4 | Mọi chặn app/web có lý do và actor; DNS không âm thầm giả lỗi mạng. |
| NT5 | Parent và child cùng nguồn số liệu, child xem audit luật (lọc dữ liệu người khác). |
| NT6 | Quy tắc miễn chặn có ưu tiên cao nhất, không thể sửa qua dashboard; Windows gọi khẩn được giữ nguyên. |

**Trong mã:** server/access.py RBAC/owner_id SQL, ogk_events.py bảy trường, mmt_web.py miễn chặn bất biến, server/erasure.py tombstone. Xóa local cần thiết bị reconnect và ACK.

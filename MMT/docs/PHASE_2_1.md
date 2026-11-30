# Bàn giao Chặng 2.1 — nền dữ liệu, phân quyền và bảo mật

Ngày: **30/11/2026**. Phiên bản ứng dụng **0.7.0**, migration schema **2.1**, nền Git **14b7a41 (0.6.0)**. Chỉ hoàn thành chặng được giao; **dừng chờ xác nhận trước 2.2**. Không push GitHub.

## Kết quả theo phạm vi được giao

| Hạng mục | Hiện thực | Bằng chứng |
|---|---|---|
| 1 parent : n children : m devices | `users` 3 role; `children.owner_id`; `devices.owner_id/child_id`; FK + trigger kiểm tra liên kết. Parent UUID tự sở hữu, không dùng singleton id=1. | `server/migration21.py`, `server/access.py`; integration hai parent, nhiều child/device, truy cập chéo |
| Event NT2 | Model khóa 7 trường/9 loại; SQL có thêm duy nhất metadata `idempotency_key`; subject basename app hoặc eTLD+1; API report đúng 7 trường | `ogk_events.py`, batch API, SQL constraints; tests unit + HTTPS |
| Auth/session/RBAC | scrypt, min10, khóa900s sau5 sai bền qua restart; IP10/phút; Secure mặc định/HttpOnly/Lax/12h; preauth CSRF, logout server; ownership SQL | `server/security.py`, `access.py`, `security_routes.py` |
| Enrollment/consent/token | Mã8/TTL600s; fingerprint tối thiểu; đồng ý parent/child rõ ràng; receipt scope/time/legal; server cấp token access900s/refresh30ngày, rotation/reuse/revoke | `security_routes.py`, `tokens.py`; actual agent refresh, WSS revocation |
| Policy/crypto/audit | Version tăng transactionally, expiry72h, HMAC canonical, agent chống signature sai/rollback/cache tamper; AES-256-GCM + AAD; audit actor/role/time/IP/action/cũ/mới | `server/policies.py`, `ogk_policy.py`, `ogk_crypto.py`, `server/audit.py` |

**5/5 nhóm công việc 2.1 đã có mã và kiểm thử tự động**; đây không phải tỷ lệ hoàn thành toàn đồ án hoặc chứng nhận nghiệm thu Windows. Xem trạng thái các yêu cầu còn lại trong [GAP_ANALYSIS.md](GAP_ANALYSIS.md).

## Migration từ DB 0.6.0

1. Dừng launcher/server/agent cũ. Giải nén ZIP vào checkout, giữ thư mục `data/`. Chạy `setup.cmd`: script hiện hữu sao lưu SQLite bằng SQLite backup API trước cài dependencies. Nếu dùng `MMT_SERVER_DB/MMT_AGENT_DB` ngoài `data/`, tự sao lưu các file đó bằng cùng cơ chế khi đã dừng ứng dụng; setup chỉ sao lưu đường dẫn mặc định.
2. Chạy launcher hiện hữu (`run_demo.cmd`, `run_windows.cmd`, `run_lan.cmd`). Launcher tạo một khóa ngẫu nhiên **một lần**, nạp vào `OGK_MASTER_KEY`; trên Windows bản lưu của khóa được bọc DPAPI theo tài khoản chạy launcher. Linux dev giữ file mode0600. Khi chạy Uvicorn trực tiếp, phải tự cung cấp khóa env bền vững.
3. Server tạo bảng/column/index mới, ánh xạ account cũ thành user **`parent`** UUID mới. PBKDF2 legacy giữ chỉ để xác thực nâng cấp: đăng nhập thành công đổi hash sang scrypt; mật khẩu cũ <10 phải gửi `new_password` ≥10 trước cấp phiên (UI có ô mật khẩu mới).
4. Mỗi device cũ được gắn một child riêng, lấy tên hồ sơ cũ nếu có. Không tự gộp trẻ chỉ vì trùng tên. Giữ device ID, quota/rules, usage và request còn trong kỳ retention cũ. Các record vốn quá30ngày vẫn bị cleanup legacy như trước. DB mồ côi có devices mà không có account tạo owner disabled; không tự trao dữ liệu đó cho tài khoản setup mới.
5. Thu hồi sessions/pair-codes cũ; token thiết bị kiểu0.6 không còn được chấp nhận. Đặt `needs_reenroll`. Mã hóa tên trẻ/thiết bị, family policy, request, khóa policy; xóa giá trị `applications.exe_path`. Audit cũ chuyển sang `audit_logs` với `legacy-unknown` cho actor/IP không từng được ghi.
6. Phụ huynh đăng nhập → **Thêm thiết bị → Ghép lại thiết bị cũ** → chọn đúng child/device → đọc và xác nhận phạm vi → tạo mã. Trên máy trẻ đọc giải thích, xác nhận rồi nhập mã. Agent yêu cầu `expected_device_id` khớp target nên không tự tạo máy mới rồi gán lịch sử cũ sang máy khác. Re-enroll giữ ID/lịch sử, tăng version, xoay khóa HMAC và thu hồi consent/token cũ.
7. Migration có marker và transaction, chạy lại không tạo thêm parent/child hoặc mã hóa hai lần. Có sentinel AES để sai master key làm startup lỗi rõ ràng. Bật SQLite secure_delete và checkpoint/VACUUM sau lần migration đầu; **không tuyên bố xóa forensic hoặc tự làm sạch backup cũ**.

Không mở DB đã nâng cấp bằng server0.6. Nếu phải rollback: dừng mọi process, khôi phục **cả mã nguồn0.6 và bản backup DB trước migration**. Các thay đổi sau backup không tự được ghép vào bản cũ.

## Khóa và dữ liệu nhạy cảm

| Dữ liệu | Bảo vệ / nơi giữ |
|---|---|
| Mật khẩu mới | scrypt N=131072,r=8,p=1, salt128bit; không mã hóa để giải ngược |
| Session/access/refresh/mã ghép | DB giữ SHA-256 của token entropy cao. Riêng response enrollment phục vụ retry nằm trong AES-GCM; chỉ trả lại khi mã còn hạn và payload y hệt. Row mã hết hạn bị dọn khi tạo mã mới hoặc cleanup/startup (vòng cleanup mỗi giờ). |
| Tên child/device, family profile, lý do request | AES-256-GCM; AAD gồm ID hàng và tên trường |
| Subject event, audit cũ/mới và IP | AES-256-GCM; API giải mã sau kiểm tra quyền. Child-view không thấy IP audit. |
| Khóa HMAC từng device | AES-GCM trên server; giao qua enrollment HTTPS; nằm trong cache bí mật của agent |
| Agent identity, policy, policy_meta, enrollment pending | Windows: AES-GCM cho record, key ngẫu nhiên từng record được DPAPI bọc theo Windows identity. Linux test/dev: AES-GCM với `OGK_AGENT_KEY`. |
| Master server key | `OGK_MASTER_KEY` base64 của32byte ngẫu nhiên; không hardcode. Launcher lưu bọc DPAPI trên Windows trong `data/secrets/`; production lấy từ môi trường quản lý bí mật. |

Username đăng nhập, UUID liên kết, loại event, số giây, version/time và cấu hình quy tắc không phải bí mật xác thực nên vẫn là cột truy vấn; đây là **mã hóa trường**, không phải mã hóa toàn bộ SQLite. Nonce AES12byte ngẫu nhiên và tag kiểm tra cả dữ liệu/AAD. Giữ backup DB cùng phương án sao lưu/khôi phục key riêng; mất key không thể giải mã. DPAPI user-bound không tự chuyển sang tài khoản SYSTEM hay máy khác: 2.2 phải xử lý việc bàn giao key có xác thực khi tách Service, không chép token plaintext.

## Hợp đồng API cần biết

- `GET /api/session`: lấy cookie và CSRF trước setup/login; preauth10phút. Browser write gửi `X-CSRF-Token`, Origin đúng nếu có. Setup chỉ loopback một lần. `POST /api/logout` hủy session trong DB; cookie12h không sliding.
- `POST /api/admin/users`: admin tạo parent/admin/child-view. Admin không mặc nhiên đọc báo cáo trẻ. Bootstrap admin tại máy server: `python scripts/create_user.py --username ops --role admin` (mật khẩu nhập kín, không trong command line).
- `GET/POST /api/parent/children`; `POST /api/parent/children/{id}/viewer`: tạo child-view cho đúng con. Parent chỉ xem/sửa resource có `owner_id` của mình. Child-view chỉ đọc event/audit của một child; không sửa luật hay đọc sibling.
- `GET /api/consent-notice`; `POST /api/parent/pair-codes` với child_id, name, parent_acknowledged=true, notice_version=`ogk-2.1`; re-enroll thêm target_device_id. Enrollment gửi code/enrollment_id/fingerprint/measurement_mode/child_acknowledged=true/notice_version; không được gửi token tự chọn.
- `POST /api/agent/refresh`: xoay refresh một lần. Replay refresh cũ thu hồi cả family; access đã cấp không hợp lệ ngay sau revoke. Refresh mất response có thể phải ghép lại — không retry mù để né phát hiện reuse.
- `DELETE /api/parent/devices/{id}`: thu hồi token, đánh dấu consent withdrawn, WSS đang mở bị đóng khi vòng kiểm tra quyền chạy (1s). Agent khi refresh401 đánh dấu cần ghép lại, ngừng quy tắc và đo usage, không lặp refresh mãi. **Đây không phải xóa toàn bộ lịch sử hoặc uninstall.** Thiết bị mất mạng không thể nhận thu hồi ngay; deletion đồng bộ ở2.3.
- `POST /api/agent/events/batch`: Bearer access, tối đa200 delivery. Event timestamp có timezone, trong90ngày và không quá5phút tương lai. Policy/device/child phải khớp. Duplicate cùng event trả ACK duplicate; cùng key khác nội dung trả409 và rollback batch, không cộng lần hai.
- `GET /api/reports/events`: parent/child-view đọc đúng7 trường; limit≤200, offset. `GET /api/parent/audit` và `/api/child/audit` phân trang. Audit/request/consent là dữ liệu vận hành riêng, không phải event thứ8 hoặc subject tự do.

Ví dụ event mô phỏng an toàn:

```json
{
  "items": [{
    "idempotency_key": "c1852c3e-b263-4f20-a6fd-b73e17e51ec2",
    "event": {
      "ts": "2026-11-30T07:00:00Z",
      "device_id": "ID-server-cap",
      "child_id": "ID-ho-so-tre",
      "type": "blocked_domain",
      "subject": "blocked-test-01.example",
      "duration_sec": 0,
      "policy_id": "ID-server-cap:2"
    }
  }]
}
```

Chỉ9 loại được chấp nhận: `app_start`, `app_stop`, `domain_query`, `blocked_app`, `blocked_domain`, `quota_warning`, `locked`, `unlock_request`, `override_granted`. Domain normalize bằng PSL **đóng gói trong dependency, không gọi dịch vụ ngoài**. Domain event có duration0; control event subject=null. App phải basename `.exe/.com`, không đường dẫn. Bảng `events` có8 cột vật lý =7 dữ liệu +1 khóa delivery; không thêm id/window_title/URL/exe_path.

## Policy, offline và bảo vệ còn thiếu

Policy HMAC-SHA256 trên JSON canonical UTF-8 (sort keys, separators cố định), bao gồm device/id/version/expiry. Mỗi thay đổi luật/duyệt yêu cầu/re-enroll tăng version, ghi revision và audit trong cùng transaction. Agent kiểm tra trước ghi cache; version hoặc expiry lùi bị từ chối; cache được xác thực lại khi mở. HMAC là khóa đối xứng: người chiếm quyền đọc bộ nhớ của agent có thể lấy khóa, không tương đương chữ ký bất đối xứng chống local admin.

Cache hết72h thì mở quota/chặn và thông báo cả hai phía. Chống lùi giờ để không kéo dài hạn cần phần monotonic/server-time ở2.2; vẫn chưa thể gọi đây là cơ chế chống bypass hoàn chỉnh. Tray fail-stop/NT6 còn phải triển khai theo chốt thiết kế đã duyệt.

## Consent và căn cứ pháp lý

Receipt giữ phiên bản thông báo, phạm vi tên app/tên miền đăng ký/thời lượng/mốc giờ/policy/liên kết child-device, thời điểm parent và child xác nhận, fingerprint băm, trạng thái withdrawn. Không mặc định tick checkbox; server từ chối false hoặc kiểu ép như chuỗi `"true"`. Không biến nút “đã đọc” cũ thành consent mới một cách âm thầm.

[NĐ13/2023](https://datafiles.chinhphu.vn/cpp/files/vbpq/2023/4/13nd.signed.pdf) được giữ dưới tên historical coursework reference. Tham chiếu hiện hành: [Luật91/2025/QH15, Điều24](https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/7/91qh.signed.pdf), [NĐ356/2025/NĐ-CP, Điều42](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/01/356-nd.signed.pdf) về hiệu lực/thay thế văn bản. App yêu cầu cả hai xác nhận; với trẻ nhỏ phụ huynh đọc cùng. Tuổi/quan hệ đại diện hiện do người dùng khai, **mã ghép không chứng minh quyền giám hộ**. Bản receipt là bằng chứng thao tác trong lab, không phải tuyên bố đáp ứng toàn bộ nghĩa vụ xử lý dữ liệu trẻ em; quyền xóa/rút đồng ý trên mọi cache và tài liệu chi tiết cần các chặng sau.

## Kiểm chứng và giới hạn

Chạy từ root: `python scripts/verify.py`. Kết quả bản bàn giao: **128 unit PASS +49 nhóm integration PASS** (37 cũ +12 nhóm bảo mật mới), Node DOM-stub PASS. `tests/test_security21.py` thêm28 unit; `tests/check_security21.py` chạy Uvicorn HTTPS/WSS thật, DB tạm, không khóa máy/đóng ứng dụng thật. Test cũ chỉ đổi hợp đồng enrollment/token/consent và bỏ kỳ vọng render path, không bỏ test hồi quy.

127/128? Số chính thức luôn theo kết quả `Ran ... tests` được lưu trong [VERIFICATION_2_1.md](VERIFICATION_2_1.md); không cộng số assert như số test. Chưa có kiểm thử native DPAPI/Windows Service/tray, trình duyệt mobile thật, số đoM4 hay cam kết latency OS<5s. Test DPAPI envelope mock chỉ kiểm tra cách bọc key/AES, không chứng minh API Windows chạy.

Event API mới đã có; agent vẫn gửi usage/outbox0.6 để giữ luồng chạy. Chưa collector phát sinh đủ9 event, top10 domain/block chart, retention90 cho toàn bộ server/cache, nút xóa mọi dữ liệu, pinning SPKI, tray/NT6, dataset200/50domain hay uninstall Windows. Các mục đó vẫn [Thiếu]/[Chưa chuẩn]/[Vi phạm] đúng thực tế trong GAP; không mở rộng việc sang2.2 khi chưa được xác nhận.

## File thay đổi và bước tiếp

Danh sách đầy đủ: [CHANGED_FILES_2_1.md](CHANGED_FILES_2_1.md). Cấu trúc `agent/`, `server/`, `dashboard/`, `tests/`, `docs/` đã có; agent và server có requirements riêng tham chiếu dependency chung. Các launcher vẫn chạy từ root vì có module dùng chung.

Chặng2.2 dự kiến xử lý Service/tray/IPC/ACL và F1, heartbeat60/pinning/urgent channel cùng nền NT6. Sau chặng đó lại chạy toàn bộ test, cập nhật GAP và dừng duyệt. Chặng2.3 báo cáo/event/DNS/minh bạch/deletion;2.4 các khuyến nghị và đóng gói tích hợp. Giai đoạn3 đoM1–M6 và Giai đoạn4 tài liệu nộp vẫn giữ riêng.

# Kiến trúc hiện tại — 0.7.0 / Chặng 2.1

AgentWindows hiện là **user-session**. ServiceSYSTEM/tray/IPCđặcquyền ở2.2. Sơđồkiếntrúcđích riêng trong WORKFLOW_DIAGRAMS.md, không dùng nó như bằng chứng đã triểnkhai.

```mermaid
flowchart TB
  B["Dashboard parent hoặc child-view"] -->|"Cookie, CSRF, HTTPS"| S["FastAPI / server"]
  S -->|"Role và owner_id trong SQL"| D["SQLite: users, children, devices, events, audit"]
  A["Agent user-session"] -->|"Access 15p / refresh xoay vòng"| S
  S -->|"HMAC policy + WSS wake"| A
  A --> K["SQLite cache: AES-GCM, Windows DPAPI key"]
  U["Child UI loopback"] -->|"Local CSRF hiện hữu"| A
  A --> N["Windows adapters, popup, DNS proxy"]
```

## Ranh giới và module

| Module | Trách nhiệm |
|---|---|
| `server/database.py`, `migration21.py` | NângDB0.6, FK/ownertriggers, mãhóa legacy, revokecredentialcũ, sentinelkey |
| `server/security.py`, `access.py` | scrypt/lock/IP limiter;session/CSRF;role/ownerquery;deviceBearer |
| `server/security_routes.py`, `tokens.py` | Consent/enrollment, refresh/revoke, child/user, batch events, reports/audit read |
| `server/policies.py`, `ogk_policy.py` | Versionrevision, expiry72h, canonical HMAC và verify |
| `ogk_crypto.py`, `server/audit.py` | AES-GCM/AAD/DPAPIkeywrap; actor/time/IP/cũ/mới |
| `ogk_events.py` |7 trường/9 type, basenameapp, eTLD+1PSLoffline, deliveryUUID |
| `server/main.py`, `apps.py`, `family.py`, `control.py` | Flowlegacy được owner-scope; mutationbump/audit |
| `agent/core.py`, `push.py` | Enrollmentmới, rotation, authenticatedcache, high-water version, HTTP/WSreconnect |
| `agent/apps.py`, `windows_apps.py` | Path chỉ ở memory để hash/recheckprocess; SQLite/payload/reportkhônggiữpath |
| `dashboard/` | Staticparent/child, formsconsent/username/re-enroll, child-viewread/audit |
| `scripts/runtime_keys.py`, `run_demo.py`, `run_server.py` | Launcherkeybền và devloopback exception có chủ đích |

## Luồng đã hiện thực

1. Parent tạo child, đọc phạmvi, xác nhận và tạo mã8hex10 phút. Child đọc cùngparent, xácnhận trước enrollment. ServercấpdeviceID/token/keypolicy; minimalfingerprint làinstallUUIDbăm, khônghardwareID. Consentreceipt lưu timestamps/scope/legal/withdrawal.
2. Cookieopaque12h, hashởserver; Securemặcđịnh, HttpOnly, Lax. Setup/login cần preauthCSRF. Parentqueries luônowner-filter;child-view mộtchildread-only;adminquảnuser khôngxemreporttrẻ.
3. Agent refresh trướcaccesshết30s. Refreshxoayvòng, reusehủycảfamily. DELETEdevice thu hồi cảaccess/refresh, WSkiểmtraquyềnmỗigiây. Agentmấtquyềnchờghéplại, ngừngusage/rules sauconfirmedrefresh401.
4. Mutationlaw/approval tăngversionvàrevision trongtransaction; trảsnapshotcanonicalHMAC. Agentverifydevice/version/expiry/signature trước commit; lưu policy_meta mãhóa. Re-enrolltăngversionvàxoaykey.
5. BatchAPI nhận7-field event +UUIDdelivery; comparepayloadnormalized khi duplicate; conflictrollbackcảbatch. Parents/child-view đọc chungsource. Legacyusage/MAX/outboxcònchạy đến2.3; collector9 event chưa nối.
6. Heartbeatvẫn5s, WSđánhthứcHTTP. Cachesigned hết72h bỏquota/block, UIcảnhbáo; chốnglùigiờ đến2.2. Commandlockvẫnpopup30s trướcOSaction; chưađạtlatency5s Windows.

## Dữ liệu và bảo mật

Chi tiết trườngđượcmãhóa, key/DPAPI, API/migration/rollback, consentvàtest ở [PHASE_2_1.md](PHASE_2_1.md). DBgồm dữ liệu hoạt động7 trường và các bảng operational riêng (auth, policy, audit, request, consent). Khônggánnội dungtựdo vàoeventsubject. PSLoffline khônggửidomainđi dịchvụ phânloại.

TLSagent kiểmCA/hostname vàminimumTLS1.2; chưaSPKIpin. LaunchLAN dùngHTTPS/WSS, UIchildloopback. Devinsecurecookie chỉkhiHTTP+client/hostloopback+envexplicit. Dùng mộtUvicornworker choPushHub/IP limiter bộnhớ; accountlock/revocation bềntrongDB. DPAPItheouser chưa chuyểnquaSYSTEM. Scrypt128MiB/verify phùhợp lab; chưa loadtestproduction.

Retentionlegacy30 ngày, vòngcleanupstart/mỗigiờ; batchacceptwindow90 ngày khôngđồngnghĩađãcleanup90. Event/auditmới, deletionvàbackupretentionphảihoànthiện2.3. Không cóService/tray/NT6bấtbiến,pinning,M4 haytuyênbốchốnglocaladmin.

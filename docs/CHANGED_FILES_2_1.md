# File thay đổi ở Chặng 2.1

So sánh với gói Giai đoạn1 đã bàn giao (nền14b7a41), không tínhruntime/data hoặc lịch sửGit.
Fileweb/ được chuyển sangdashboard/; ZIPkhông tự xóaweb/ cũ khi chépđè, nhưngserver/agent khôngphụcvụ thưmục đó nữa.

Nhóm chính: **server** (môhình/auth/ownership/consent/token/policy/audit/API), **shared**
(event/crypto/HMAC), **agent** (contract mới/cache/refresh/scrubpath), **dashboard** (relocate/consent/login/audit),
**scripts/tests** (launcherkey/bootstrap vàregression), **docs** (GAP/migration/trạngthái/master).

**77 đường dẫn thay đổi** (bao gồm đường dẫn cũ và mới khi chuyển thư mục).

| Thao tác | File |
|---|---|
| Sửa | `AGENTS.md` |
| Sửa | `MASTER_PROMPT.md` |
| Sửa | `README.md` |
| Sửa | `agent/apps.py` |
| Sửa | `agent/core.py` |
| Sửa | `agent/main.py` |
| Sửa | `agent/push.py` |
| Thêm | `agent/requirements.txt` |
| Chuyển từ web/ (nội dung giữ nguyên) | `dashboard/app.css` |
| Chuyển từ web/ + cập nhật | `dashboard/child.html` |
| Chuyển từ web/ + cập nhật | `dashboard/child.js` |
| Chuyển từ web/ (nội dung giữ nguyên) | `dashboard/common.js` |
| Chuyển từ web/ + cập nhật | `dashboard/parent.html` |
| Chuyển từ web/ + cập nhật | `dashboard/parent.js` |
| Chuyển từ web/ + cập nhật | `dashboard/parent_audit.js` |
| Chuyển từ web/ (nội dung giữ nguyên) | `dashboard/parent_family.js` |
| Chuyển từ web/ + cập nhật | `dashboard/parent_rules.js` |
| Chuyển từ web/ (nội dung giữ nguyên) | `dashboard/parent_web.js` |
| Sửa | `docs/ARCHITECTURE.md` |
| Thêm | `docs/CHANGED_FILES_2_1.md` |
| Sửa | `docs/GAP_ANALYSIS.md` |
| Thêm | `docs/GAP_ANALYSIS_PHASE1.md` |
| Thêm | `docs/PHASE_2_1.md` |
| Sửa | `docs/PROJECT_STATUS.md` |
| Sửa | `docs/PROJECT_VISUAL_OVERVIEW.html` |
| Thêm | `docs/VERIFICATION_2_1.md` |
| Sửa | `docs/WORKFLOW_DIAGRAMS.md` |
| Sửa | `mmt_common.py` |
| Sửa | `mmt_retention.py` |
| Thêm | `ogk_crypto.py` |
| Thêm | `ogk_events.py` |
| Thêm | `ogk_policy.py` |
| Sửa | `requirements-lock.txt` |
| Sửa | `requirements.txt` |
| Sửa | `run_server.cmd` |
| Sửa | `scripts/check_family.py` |
| Sửa | `scripts/check_m2.py` |
| Sửa | `scripts/check_ui.cjs` |
| Sửa | `scripts/check_v03.py` |
| Sửa | `scripts/check_v04.py` |
| Sửa | `scripts/check_v05.py` |
| Sửa | `scripts/check_v06.py` |
| Thêm | `scripts/create_user.py` |
| Sửa | `scripts/run_demo.py` |
| Thêm | `scripts/run_server.py` |
| Thêm | `scripts/runtime_keys.py` |
| Sửa | `scripts/verify.py` |
| Sửa | `server/__init__.py` |
| Thêm | `server/access.py` |
| Sửa | `server/apps.py` |
| Thêm | `server/audit.py` |
| Sửa | `server/control.py` |
| Sửa | `server/database.py` |
| Sửa | `server/family.py` |
| Sửa | `server/main.py` |
| Thêm | `server/migration21.py` |
| Thêm | `server/policies.py` |
| Sửa | `server/push.py` |
| Thêm | `server/requirements.txt` |
| Sửa | `server/security.py` |
| Thêm | `server/security_routes.py` |
| Thêm | `server/tokens.py` |
| Thêm | `tests/check_security21.py` |
| Sửa | `tests/test_activity.py` |
| Sửa | `tests/test_agent.py` |
| Sửa | `tests/test_family.py` |
| Thêm | `tests/test_security21.py` |
| Xóa/chuyển | `web/app.css` |
| Xóa/chuyển | `web/child.html` |
| Xóa/chuyển | `web/child.js` |
| Xóa/chuyển | `web/common.js` |
| Xóa/chuyển | `web/parent.html` |
| Xóa/chuyển | `web/parent.js` |
| Xóa/chuyển | `web/parent_audit.js` |
| Xóa/chuyển | `web/parent_family.js` |
| Xóa/chuyển | `web/parent_rules.js` |
| Xóa/chuyển | `web/parent_web.js` |

Danh sách không có nghĩa mỗi file đều thay đổi chức năng: một sốPython được format lại để mã dễ đọc; test cũ chỉ sửa fixture/API hợp lệ và giữ assertions nghiệp vụ.

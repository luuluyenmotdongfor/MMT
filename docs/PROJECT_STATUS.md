# Trạng thái — OGK Chặng 2.1 / ứng dụng0.7.0

Cập nhật30/11/2026, dựa trên đặc tảDOCX đã đọc ởGiai đoạn 1. **Chờ người dùng duyệt2.2.** NềnGit14b7a41; thay đổi cục bộ, không push. Chốt offline72h fail-open, mấttray fail-stop,NT6 tuyệtđối và căn cứpháp lý mới giữ nguyên.

| Chặng | Trạng thái |
|---|---|
| 2.1 Data/RBAC/security/consent/token/HMAC/AES/audit | 5/5 nhóm đã triển khai,128 unit+49integration vàDOMstub qua; giới hạnnativeWindows chưaverify |
| 2.2 Service/tray/IPC/ACL,F1,timeanchor,heartbeat60/pinning | Chưa bắt đầu, cần xácnhận |
| 2.3 DNS/app/events/reports,NT3–6,retention90/deletion/mobile | Chưa bắt đầu |
| 2.4 DoH/DNSguard,export/uninstall/seed/tích hợp | Chưa bắt đầu |

Không sử dụng79/100 của checklist cũ làm phần trăm đặc tả mới. Không cộng tỷ lệ theo sốfile/dòng/test. [GAP_ANALYSIS.md](GAP_ANALYSIS.md) là ma trận trạng thái hiện hành; [GAP_ANALYSIS_PHASE1.md](GAP_ANALYSIS_PHASE1.md) giữ kiểm toán gốc.

[Báo cáo bàn giao2.1](PHASE_2_1.md), [bằng chứng test](VERIFICATION_2_1.md), [file thay đổi](CHANGED_FILES_2_1.md). User nhậnZIP rồi cập nhậtcheckoutWindows vàpush. ZIPkhôngchứaDB/key/.venv/.git.

ChưaService/tray/NT6, collector9 event, reportdomain/block, cleanup90/event/audit, xóacacheđồngbộ, dataset200/50, benchmarkM4, pinning hoặc kiểm thửnative. Bảnlab vẫn giữflowcũ: idle60s, popup30s, heartbeat5s, DNS5353, retention30 ngày. Không quảng bá đã đápứngtoànNT1–6/F1–5.

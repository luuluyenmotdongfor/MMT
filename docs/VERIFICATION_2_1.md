# Bằng chứng kiểm tra — Chặng 2.1

Ngày30/11/2026. Linux, Python3.12.14; dependencies ở requirements-lock.txt.
Lệnh chạy từ root: `python scripts/verify.py`. Log cuối kết thúc bằng
`All selected checks passed.`. Không có test bị skip/xóa để né hợp đồng mới.

| Bộ kiểm tra | Kết quả |
|---|---:|
| `unittest discover -s tests -v` | **128 PASS**, gồm100 cũ +28 mới |
| `scripts/check_m2.py` |11nhóm PASS, bao gồm5kiểm traM1 HTTP |
| `scripts/check_v03.py` |3nhóm PASS |
| `scripts/check_v04.py` |6nhóm PASS |
| `scripts/check_v05.py` |6nhóm PASS |
| `scripts/check_v06.py` |4nhóm PASS |
| `scripts/check_family.py` |7nhóm PASS |
| `tests/check_security21.py` |**12nhóm PASS**, HTTPS/WSS vớiUvicorn thật |
| `scripts/check_ui.cjs` |PASS bằngDOMstub, kiểmtraescaping/IDs/cácpage/schedule/report |
| JS syntax toàn dashboard, Python AST |PASS |
| `pip check`, RuffF821, `git diff --check` |PASS |
| README master mirror +6diagram nhúngMD/HTML |PASS |

Tổng **49nhóm integration**. Không cộng5M1 lần nữa vì đã nằm trong11M2.
Các phép thử dùng DB/key tạm và dữ liệu giả an toàn; không khóa máy hoặc đóngappnative.

## 12nhóm bảo mật chạy quaHTTP/TLS/WSS

1. HTTPS Secure/HttpOnly/Lax 12h cookie, CSRF setup and three-role separation
2. enrollment explicit dual acknowledgement, 8-character/10min code, encrypted consent, server token and exact retry
3. 1 parent:n children:m devices; ownership filtering and cross-parent IDOR denied across every policy route
4. request/command IDOR, CSRF on writes, no executable paths in heartbeat/reports and versioned signed updates
5. seven-field events, eTLD+1 normalization, encryption, idempotency conflict rollback and device/child/policy binding
6. child-view read-only same event source, sibling isolation and complete actor/IP/old/new audit
7. rotating refresh, device binding and replay revocation of the entire token family
8. device removal revokes access/refresh, withdraws consent and closes an already-open WSS connection
9. actual agent automatically refreshes, encrypts credentials and verifies signed persisted cache after restart
10. re-enrollment preserves device/history and advances policy; expired access denied and logout invalidates server session
11. legacy PBKDF2 login upgrades to scrypt; five failures persist 15min lock across restart and expiry resets it
12. per-IP rate limit rejects the eleventh attempt without relying on account existence

## 28unit mới

- `test_cookie_secure_default_and_explicit_loopback_override_only (test_security21.BoundaryTests.test_cookie_secure_default_and_explicit_loopback_override_only)`
- `test_rate_limiter_window_expires (test_security21.BoundaryTests.test_rate_limiter_window_expires)`
- `test_sql_event_type_and_device_child_policy_binding (test_security21.BoundaryTests.test_sql_event_type_and_device_child_policy_binding)`
- `test_sql_rejects_orphan_device_and_cross_parent_child_view (test_security21.BoundaryTests.test_sql_rejects_orphan_device_and_cross_parent_child_view)`
- `test_windows_envelope_uses_aes_and_dpapi_key_wrapper (test_security21.BoundaryTests.test_windows_envelope_uses_aes_and_dpapi_key_wrapper)`
- `test_aes_ciphertext_tampering_and_wrong_key_rejected (test_security21.CryptoTests.test_aes_ciphertext_tampering_and_wrong_key_rejected)`
- `test_aes_nonce_random_and_aad_binding (test_security21.CryptoTests.test_aes_nonce_random_and_aad_binding)`
- `test_key_is_required_and_must_have_256_bits (test_security21.CryptoTests.test_key_is_required_and_must_have_256_bits)`
- `test_legacy_pbkdf2_verifies_only_for_migration (test_security21.CryptoTests.test_legacy_pbkdf2_verifies_only_for_migration)`
- `test_local_secret_roundtrip (test_security21.CryptoTests.test_local_secret_roundtrip)`
- `test_new_short_password_rejected (test_security21.CryptoTests.test_new_short_password_rejected)`
- `test_scrypt_random_salts_and_password_verification (test_security21.CryptoTests.test_scrypt_random_salts_and_password_verification)`
- `test_app_basename_normalization (test_security21.EventTests.test_app_basename_normalization)`
- `test_consent_is_explicit_strict_boolean (test_security21.EventTests.test_consent_is_explicit_strict_boolean)`
- `test_domain_etld_plus_one_uses_offline_psl (test_security21.EventTests.test_domain_etld_plus_one_uses_offline_psl)`
- `test_naive_time_bool_duration_and_domain_duration_rejected (test_security21.EventTests.test_naive_time_bool_duration_and_domain_duration_rejected)`
- `test_seven_fields_and_delivery_metadata_separate (test_security21.EventTests.test_seven_fields_and_delivery_metadata_separate)`
- `test_unknown_type_and_control_free_text_rejected (test_security21.EventTests.test_unknown_type_and_control_free_text_rejected)`
- `test_urls_paths_titles_and_extra_fields_rejected (test_security21.EventTests.test_urls_paths_titles_and_extra_fields_rejected)`
- `test_agent_migration_keeps_usage_but_disables_legacy_bearer (test_security21.Migration21Tests.test_agent_migration_keeps_usage_but_disables_legacy_bearer)`
- `test_legacy_account_devices_data_and_privacy_migrate_idempotently (test_security21.Migration21Tests.test_legacy_account_devices_data_and_privacy_migrate_idempotently)`
- `test_startup_with_wrong_master_key_fails (test_security21.Migration21Tests.test_startup_with_wrong_master_key_fails)`
- `test_72_hour_cache_expiry_opens_quota_app_and_dns (test_security21.PolicyTests.test_72_hour_cache_expiry_opens_quota_app_and_dns)`
- `test_agent_rejects_bad_policy_without_overwriting_cache (test_security21.PolicyTests.test_agent_rejects_bad_policy_without_overwriting_cache)`
- `test_signature_is_canonical_and_valid (test_security21.PolicyTests.test_signature_is_canonical_and_valid)`
- `test_tampered_wrong_device_and_wrong_key_rejected (test_security21.PolicyTests.test_tampered_wrong_device_and_wrong_key_rejected)`
- `test_valid_old_version_or_expired_policy_rejected (test_security21.PolicyTests.test_valid_old_version_or_expired_policy_rejected)`
- `test_confirmed_revocation_stops_controls_and_refresh_retries (test_security21.RevokedAgentTests.test_confirmed_revocation_stops_controls_and_refresh_retries)`

## Phạm vi bằng chứng

Bản này chưa chạy trênWindows10/11 thật. MockDPAPI chỉ kiểmtraAESenvelope/AAD/keywrapping;
không xácnhậnWindowsAPI. DOMstub không phải screenshot/browser/mobile test. Không có
benchmarkM4/≥30mẫu hoặc phép đoWindows<5s. Không coi batchingAPI đã chứngminh collector9event.

SHA-256 tổng hợp bản đồhash source/test/runtimeUI ở thời điểm đónggói:
`bfbb8acf22cb38495ce5560f4f975e0b5ef69f6eee3c410fed2eb852521f963f`.
Thuậttoán: hash từngfile `.py/.js/.cjs/.html/.css/.cmd` ngoài docs, serialize mapping
path→sha256 bằng JSON sort_keys=True,separators=(',',':'), rồi SHA-256 UTF-8.
Khôngnhúnglog chứa dữliệu thật hoặc credentials vào repo/ZIP.

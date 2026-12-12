<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Laporan Tes AAZ

Dijalankan lokal 2026-12-12 (Python 3.12):
- python3 -m unittest tests/test_control_server_auth.py tests/test_bridge_fail_closed.py tests/test_gateway_v1.py tests/test_device_control.py tests/test_self_management_v2.py tests/test_local_llm.py tests/test_android_app_scaffold.py -> Ran 63 tests OK
- python3 -m unittest tests/test_orchestrator.py -> Ran 18 tests OK
Tes baru: control auth (tanpa/salah/valid token, delete tanpa token 401, menolak start tanpa token), bridge fail-closed (tanpa key ditolak, env key diterima, tidak ada literal), Android GatewayRemediationTest 7 tes (Bearer, 401 satu request, tanpa token nol request, timeout, tidak ada field secret BuildConfig, parser, persistensi tanpa secret).
Android lokal: ./gradlew test assembleDebug TIDAK bisa jalan, tidak ada Java/Android SDK di VM (JAVA_HOME not set). Kompilasi dibuktikan CI GitHub Actions (lint + testDebugUnitTest + assembleDebug) — lihat ANDROID_FINAL_STATUS.md untuk run id.
CI Python kini menjalankan scaffold, self_management_v2, gateway_v1, device_control, control_server_auth, bridge_fail_closed.
Tidak ada endpoint hapus yang dijalankan saat tes.

<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Rencana Remediasi Android AAZ

## Temuan terverifikasi (Tahap 1)
| ID | Area | Path & simbol | Bukti | Status | Risiko | Usulan |
|---|---|---|---|---|---|---|
| V-02 | BuildConfig | app/build.gradle.kts plugin secrets | .env di-inject ke BuildConfig, key bisa tertanam APK | BROKEN | Tinggi | Cabut plugin, buildConfig=false, runtime Secret Vault |
| V-04 | Permission | AndroidManifest.xml | MANAGE_EXTERNAL_STORAGE, legacy, allowBackup=true, RUN_COMMAND | PARTIAL | Tinggi | Permission minimum, allowBackup=false |
| V-08 | Control v2 | self_management/control_server.py handle_get/post | /v2/* tanpa auth, delete execute, owner_id dari body | BROKEN | Kritis | Fail-closed Bearer setara gateway |
| V-09 | Bridge | termux-bridge/bridge_daemon.py DEFAULT_PROXY_API_KEY (baris ~38) | Literal default key | BROKEN | Kritis | Hapus literal, fail-closed env/file Owner |
| V-10 | Integrasi | GuidedBridgeViewModel, AazGatewayV1Client | Studio HTTP langsung :3001, klien gateway dead code, registered:false | PARTIAL | Tinggi | Wire Zero/Multi ke /v1/tasks |
| V-11 | Python AI | runtime/config.py, agents/orchestrator.py | Default llama langsung, timeout 30/45/90 dtk | PARTIAL | Tinggi | FreeLLMAPI :3001, timeout >=300 dtk |
| V-12 | Persistensi | app/ | Config/riwayat hilang saat proses mati | PARTIAL | Sedang | SharedPreferences privat, secret terpisah |
| V-13 | Probe | gateway/service.py _probe | 401 FreeLLMAPI -> DEGRADED menyesatkan | PARTIAL | Sedang | Status AUTH_REQUIRED jujur |
| V-14 | CI secret | .github/workflows/build-android-apk.yml | Secret ditulis ke .env untuk APK | BROKEN | Tinggi | Hapus penulisan .env |
| V-15 | Log | app/src/main | Tidak ada Log.*/println; SecretRedactor ada | IMPLEMENTED | Rendah | Pertahankan |
| V-16 | TODO | app/ | Tidak ada TODO/FIXME | IMPLEMENTED | Rendah | - |

Tes existing: AiTimeoutsTest, GuidedBridgeRobolectricTest, GuidedBridgeUnitTest, ExampleInstrumentedTest; Python test_gateway_v1, test_device_control, test_self_management_v2.

## Urutan
P0 keamanan -> P1 integrasi gateway/persistensi/rute Python -> P2 device -> P3 dashboard -> P4 ketahanan -> tes/CI -> dokumentasi. Tanpa hapus file, tanpa merge, localhost-only, Rp0.

<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Log Remediasi AAZ 2026-12-12

Otorisasi: Owner eksplisit 2026-12-12 22:24 WIB melanjutkan remediasi P0-P4 dari clone ini (edit/tes/build/commit/push branch integration saja, tanpa merge/hapus file).

## P0
- control_server.py: Bearer fail-closed semua /v2/* (env AAZ_GATEWAY_TOKEN atau ~/.aaz-gateway-token, min 16), owner_id body diabaikan.
- bridge_daemon.py: literal default key dihapus; fail-closed tanpa AAZ_PROXY_API_KEY / file ~/.config/aaz/freellmapi.key.
- Android: Secrets plugin dicabut (app/root/libs.versions), buildConfig=false, BuildConfig.FREELLMAPI_API_KEY dihapus; permission storage/RUN_COMMAND dicabut, allowBackup=false, backup rules kecualikan vault/db/file; AazControlClient tidak lagi memanggil /v2/*; watchdog hanya probe.
- CI workflow: tidak lagi menulis secret ke .env.

## P1
- AazGatewayV1Client aktif: Bearer konsisten, error bertipe, tanpa retry, token tidak bocor di pesan.
- Studio Zero/Multi daftar task ke POST /v1/tasks dulu; WAITING_APPROVAL/REJECTED menghentikan eksekusi; fallback langsung hanya chat biasa dengan banner+label+audit jelas.
- Approval hapus lewat gateway; eksekusi hapus tetap diblokir jujur (gateway tidak menghapus).
- Device bridge: status registered/lastError nyata, backoff 401, restart setelah token disimpan; layar Device Control cek status nyata.
- Persistensi GatewayPersistence: config tanpa secret, mode, riwayat task maks 50.
- Python: default provider freellmapi :3001, timeout 300 dtk; orchestrator per-agent 300/total 1800; probe 401 -> AUTH_REQUIRED.

## P2-P4
AccessibilityService dipertahankan, allowlist+approval gateway; panel Gateway & Perangkat HEALTHY/DEGRADED/OFFLINE/AUTH_REQUIRED dari probe nyata, Approval Center, riwayat task; health/reconnect/retry terbatas tanpa retry 401/403.

## Belum selesai
Kompilasi Android belum terbukti lokal (tidak ada Java/SDK di VM) — CI yang membuktikan. Uji tablet Owner belum dilakukan. Rotasi unified key oleh Owner. Snapshot IPC guided_bridge & auto-heal Termux sengaja mati (permission minimum).

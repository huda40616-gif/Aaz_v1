# Secure Runtime Gateway v1 — status & cara menjalankan

Status: **PARTIALLY READY** (backend gateway teruji di VM Linux; belum
terverifikasi di tablet/Termux, APK belum ter-build di lingkungan ini,
worker Crush/OpenCode dan provider 3001/8080 belum terverifikasi di perangkat).

## Yang dibangun (branch `integration/android-termux-gateway`)
- Paket `gateway/`: server HTTP loopback `127.0.0.1:3002`, autentikasi token
  lokal (`AAZ_GATEWAY_TOKEN`, dibandingkan konstan-waktu, fail-closed tanpa
  token), validasi payload (maks 64 KiB), redaksi respons.
- Endpoint: `GET /v1/health` (terbuka, minimal), `GET /v1/status`
  (`?probe=1` untuk probe provider), `GET /v1/departments`, `GET /v1/workers`,
  `POST /v1/tasks`, `GET /v1/tasks/{id}`, `POST /v1/approvals`,
  `GET /v1/approvals`, `POST /v1/approvals/{id}/decision`, `GET /v1/audit`,
  `GET /v1/audit/verify`.
- Enam departemen memakai registry existing `self_management.models`;
  routing deterministik kata kunci/eksplisit. Planner deterministik tanpa LLM
  (dilabeli jujur; bukan hasil provider).
- Policy: baca = allow; `write_file` = approval (memakai `security.policy`);
  delete & transaksi/berbayar = approval wajib dan **tidak pernah dieksekusi
  gateway** (batas otomatis Rp0). Approval: TTL 15 menit, fingerprint
  SHA-256, single-use, revalidasi sebelum eksekusi, kedaluwarsa/reuse ditolak.
- Executor: hanya `write_file` CREATE-only di dalam workspace yang diizinkan.
- Persistence SQLite non-destruktif (`gw_tasks`, `gw_approvals`, `gw_audit`);
  restart: task `RUNNING` → `RECOVERY_REQUIRED`, approval approved belum
  terpakai → `expired`. Audit append-only level aplikasi dengan hash-chain +
  verifikasi; bukan klaim immutable terhadap akses tulis file DB.
- APK: `AazGatewayV1Client.kt` aditif (token via penyimpanan aman, UI dan
  identitas `org.agenticai.zero` tidak diubah). Belum di-wire ke ViewModel/UI
  dan belum ter-compile di VM ini (tidak ada Java) — andalkan CI
  `build-android-apk.yml`.
- Control server lama `/v2/*` (`self_management/control_server.py`) TIDAK
  diubah di commit ini, tetapi diketahui tanpa autentikasi dan menerima
  `owner_id` bebas: jangan diekspos; migrasikan APK ke `/v1` lalu matikan `/v2`.

## Menjalankan di Termux (tablet)
```sh
cd ~/agentic-ai-zero-integration   # sesuaikan lokasi clone di tablet
export AAZ_GATEWAY_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
# simpan token yang sama di pengaturan aman APK; jangan commit token
python3 -m gateway --host 127.0.0.1 --port 3002
```
Berhenti: `Ctrl+C`. Database default `~/.aaz/gateway.db`, workspace tulis
`~/.aaz/workspace` (ubah dengan `--db` / `--workspace` atau env
`AAZ_GATEWAY_DB` / `AAZ_GATEWAY_WORKSPACE`).

Cek cepat:
```sh
curl -s http://127.0.0.1:3002/v1/health
curl -s -H "Authorization: Bearer $AAZ_GATEWAY_TOKEN" http://127.0.0.1:3002/v1/status?probe=1
```

## Test
```sh
python3 -m unittest tests.test_gateway_v1 -v
```

## Setup AI FreeLLMAPI (error 503 "no provider key")

FreeLLMAPI (`127.0.0.1:3001`) hanya jembatan dan tidak membawa API key
sendiri. Jika chat gagal HTTP 503 dengan pesan "No candidate model has a
configured, usable provider key", artinya belum ada API key provider yang
ditambahkan Owner di dashboard FreeLLMAPI. Ini bukan masalah token gateway
atau aksesibilitas, dan AI memang belum bisa menjawab sampai key ditambah.

Langkah Owner (gratis, sekali saja, copy-paste friendly):

1. Pastikan FreeLLMAPI berjalan di Termux.
2. Di APK, buka tab **Layanan & Heal** di Agentic AI studio, atau layar
   **AAZ Device Control**, lalu ketuk **Buka Dashboard FreeLLMAPI**
   (membuka `http://127.0.0.1:3001` di browser).
3. Di dashboard, buka menu **Providers** atau **API Keys**.
4. Tempel API key provider **gratis** milik Owner, lalu simpan.
5. Pilih model gratisnya, kembali ke APK, ketuk **Cek Status AI**.
6. Kirim prompt uji lagi. Sukses hanya terbukti bila chat benar-benar
   menjawab dari model, bukan dari daftar model saja.

Jangan bagikan API key ke siapa pun (termasuk chat/screenshot) dan jangan
tanam key di APK/kode. Tombol **Cek Status AI** hanya membaca
`GET http://127.0.0.1:3001/v1/models` tanpa mengirim key; daftar model yang
muncul tidak membuktikan key sudah ada. Jika FreeLLMAPI tidak terhubung,
jalankan dulu di Termux lalu cek lagi. Cek manual dari Termux:

```sh
curl -s http://127.0.0.1:3001/v1/models
```

## BLOCKED / belum terverifikasi
- Build APK lokal: Java/Gradle tidak ada di VM Muse; gunakan CI.
- Worker AAZCrush/AAZOpenCode: binary tidak ada di VM; status dilaporkan
  BLOCKED apa adanya, tidak ada adapter palsu.
- FreeLLMAPI 3001 & llama.cpp 8080 milik tablet tidak terjangkau dari VM.
- Alur APK→Gateway di perangkat nyata belum dibuktikan.

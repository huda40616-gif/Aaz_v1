# Kontrol Perangkat & Loop Agen Umum AAZ

AAZ diarahkan menjadi agen umum otonom ala **Manus AI / OpenManus**
(alternatif open-source Manus): menerima tujuan, membuat rencana
multi-langkah, memakai tool/browser/perangkat, mengamati hasil,
memperbaiki langkah, sampai selesai — diadaptasi ke Android/Termux
Owner. Ini implementasi sendiri, bukan menyalin kode OpenManus.

## Pemetaan Manus/OpenManus → AAZ

| Konsep Manus/OpenManus | Padanan AAZ |
|---|---|
| Chat + tujuan pengguna | Chat/suara Agentic AI Studio existing |
| Planner multi-langkah | Planner + 6 departemen di gateway (`/v1/tasks`, `/v1/agent/runs`) |
| Agent loop plan→act→observe | Loop `/v1/agent/runs/{id}/step`: `device` → `observe` → `replan`/`finish`, batas iterasi maks 25 |
| Tool use (browser, file, kode) | Tool runtime existing + aksi perangkat AccessibilityService |
| Computer use / kendali layar | `AazDeviceControlService`: snapshot pohon UI, tap, swipe/scroll, ketik, buka aplikasi, back/home/recents, screenshot (Android 11+) |
| Memory | Memory per task + persistence SQLite gateway |
| Sandbox & izin | Gateway loopback 127.0.0.1:3002, token lokal, policy Rp0, approval Owner single-use, audit hash-chain |
| Berhenti aman | `finish`/`fail`/`stop`, batas iterasi, restart → `RECOVERY_REQUIRED` |

Catatan jujur: gateway adalah pengendali loop (state, batas, policy,
approval, audit). Pengusul langkah berikutnya adalah provider/worker/
APK yang memanggil API step; gateway tidak mengarang hasil LLM.
Browser use penuh ala Manus belum ada; yang ada kendali perangkat
Android Owner sendiri.

## Arsitektur kontrol perangkat

```
Owner ── Agentic AI Studio APK ──(polling 127.0.0.1:3002 + token)── Gateway
                                                                      │
                              approval Owner / sesi terpercaya ───────┤
                                                                      ▼
                                              antrean aksi perangkat (SQLite)
APK: AazDeviceBridge ──klaim aksi──► AazDeviceControlService (Accessibility)
     └──lapor hasil (snapshot/ok/detail)──► Gateway ──► audit hash-chain
```

- Semua endpoint wajib token lokal. Gateway hanya bind loopback.
- `snapshot` = aksi baca, tanpa approval. Teks field password tidak
  pernah masuk snapshot.
- Mutasi (`tap`, `swipe`, `scroll`, `type_text`, `open_app`, `back`,
  `home`, `recents`, `screenshot`) wajib approval Owner single-use
  (TTL 15 menit, fingerprint), kecuali sesi terpercaya eksplisit
  berbatas waktu (default OFF, maks 30 menit,
  `POST /v1/device/trusted-session`).
- Selalu ditolak, bahkan dengan approval/sesi terpercaya: mengetik ke
  field password/PIN/OTP, pembayaran/transaksi, penghapusan data, dan
  mengubah setelan keamanan/aksesibilitas (termasuk membuka aplikasi
  Setelan sistem). Batas transaksi otomatis tetap Rp0.
- Isi teks yang diketik tidak dicatat di audit/respons API (hanya
  panjangnya); APK menerima teks utuh saat mengklaim aksi.
- Aksi yang sudah diklaim tetapi hasilnya tidak dilaporkan sebelum
  restart menjadi `RECOVERY_REQUIRED`, tidak dijalankan ulang otomatis.

## Endpoint

| Method & path | Fungsi |
|---|---|
| `GET /v1/device/status` | Status registrasi, aksesibilitas, sesi terpercaya, antrean |
| `POST /v1/device/register` | APK mendaftarkan kemampuan/status |
| `POST /v1/device/actions` | Ajukan aksi (`snapshot` langsung antre; mutasi menunggu approval) |
| `GET /v1/device/actions` / `GET /v1/device/actions/{id}` | Daftar/hasil aksi |
| `GET /v1/device/actions/next` | Polling APK: klaim satu aksi yang sudah disetujui |
| `POST /v1/device/actions/{id}/result` | APK melaporkan hasil |
| `POST /v1/device/trusted-session` | Owner mengaktifkan/mematikan sesi terpercaya |
| `POST /v1/agent/runs` | Mulai loop tugas umum dari tujuan |
| `POST /v1/agent/runs/{id}/step` | `device` / `observe` / `replan` / `finish` / `fail` |
| `POST /v1/agent/runs/{id}/stop` | Berhenti aman |

Contoh aksi:

```json
{"type": "snapshot"}
{"type": "tap", "ref": "0.2.1"}
{"type": "tap", "x": 540, "y": 1200}
{"type": "swipe", "x1": 540, "y1": 1600, "x2": 540, "y2": 600, "duration_ms": 350}
{"type": "scroll", "direction": "down"}
{"type": "type_text", "text": "halo"}
{"type": "open_app", "package": "com.whatsapp"}
{"type": "back"}
```

`ref` berasal dari snapshot terakhir (jalur indeks anak, mis. `0.2.1`);
bila UI sudah berubah, tap ref gagal dengan aman dan agen harus
snapshot ulang (loop observe→replan).

## Panduan Owner: mengaktifkan kontrol perangkat

1. Jalankan gateway di Termux dengan token (lihat README-OWNER),
   contoh: `python3 -m gateway --host 127.0.0.1 --port 3002`.
2. Buka aplikasi **AAZ Device Control** (ikon terpisah di launcher).
3. Tempel token yang sama dengan `AAZ_GATEWAY_TOKEN`, ketuk
   **Simpan token & mulai bridge**. Token disimpan terenkripsi di
   tablet, tidak ditanam di APK.
4. Ketuk **Buka Setelan Aksesibilitas**, cari **AAZ Device Control**
   (di bagian aplikasi terinstal), lalu aktifkan dan setujui dialog
   sistem. Ini keputusanmu sendiri; AAZ tidak bisa mengaktifkannya.
5. Kembali ke AAZ Device Control: status harus **AKTIF**.
6. Uji dari Termux:
   `curl -s -H "Authorization: Bearer $AAZ_GATEWAY_TOKEN" http://127.0.0.1:3002/v1/device/status`
   lalu ajukan snapshot:
   `curl -s -X POST -H "Authorization: Bearer $AAZ_GATEWAY_TOKEN" -H "Content-Type: application/json" -d '{"type":"snapshot"}' http://127.0.0.1:3002/v1/device/actions`
7. Untuk mematikan: Setelan > Aksesibilitas > AAZ Device Control > matikan.
   Kontrol berhenti seketika; antrean tidak dijalankan.

## Tanpa root

AAZ **tidak membutuhkan dan tidak menggunakan root** di Samsung Tab A9+.
Kontrol perangkat hanya memakai AccessibilityService resmi Android yang
diaktifkan Owner sendiri di Setelan, dan gateway lokal di Termux.
Tidak ada langkah root, unlock bootloader, atau modifikasi sistem dalam
panduan ini.

## Batas yang diketahui

- Build APK belum terverifikasi di sesi ini (tidak ada Java/Gradle di
  komputer Muse); gunakan workflow CI `build-android-apk.yml` setelah
  push branch, lalu verifikasi di Tab A9+.
- Screenshot butuh Android 11+ dan approval (isi layar sensitif);
  snapshot pohon UI adalah jalur utama.
- Token gateway dimasukkan manual sekali di layar AAZ Device Control;
  belum ada pairing otomatis.
- Control server lama `/v2/*` tanpa autentikasi masih ada untuk
  kompatibilitas; jangan diekspos, migrasikan ke `/v1`.

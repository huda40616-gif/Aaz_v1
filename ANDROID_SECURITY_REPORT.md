<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Laporan Keamanan AAZ

- Gateway v1 127.0.0.1:3002: Bearer fail-closed, hanya GET /v1/health terbuka, policy deny-by-default, approval single-use, audit hash-chain, hapus/bayar tidak dieksekusi.
- Control server v2: kini Bearer fail-closed sama seperti gateway; tanpa token menolak start; delete propose/approve/execute butuh token; owner_id body tidak dipercaya. APK tidak lagi memanggil /v2/*.
- Bridge: tidak ada default key; fail-closed tanpa env/file Owner; logger meredaksi secret.
- APK: tidak ada secret BuildConfig/.env; kredensial input Owner ke Secret Vault terenkripsi; allowBackup=false; permission minimum; cleartext hanya loopback.
- CI: secret tidak ditulis ke .env/APK.
- Sisa risiko: unified key FreeLLMAPI lama yang pernah terekspos WAJIB dirotasi Owner; token gateway harus sama antara ~/.aaz-gateway-token dan Device Control; goal teks bebas yang menyebut aksi sensitif dinilai gateway sebagai tugas perencanaan (action terstruktur yang digerbangi policy).

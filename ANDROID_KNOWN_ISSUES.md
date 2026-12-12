<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Masalah Diketahui AAZ

- Status PARTIALLY READY: belum uji tablet untuk build remediasi ini.
- Gateway deterministik tanpa LLM; departemen routing+label, worker deteksi binary, belum eksekusi worker nyata.
- Goal teks bebas sensitif tidak otomatis jadi action terstruktur; policy menggerbangi action terstruktur.
- Snapshot IPC guided_bridge dan auto-heal Termux mati sengaja (permission minimum); pemulihan manual aaz-on.
- customHeadersRaw tidak dipersist (bisa memuat kredensial).
- Probe UI berkala memanggil status/approvals/audit; amati beban di tablet.
- Unified key lama wajib rotasi Owner. Token dua perintah lama: jangan jalankan keduanya.
- versionCode masih 1.

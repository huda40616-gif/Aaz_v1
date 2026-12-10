# Offline Audit Anchor Intake

Tempatkan hanya checkpoint yang sudah disiapkan dan ditandatangani Owner:

- `checkpoint.json` — payload kanonik dari `security.audit_anchor`.
- `checkpoint.sig` — signature detached atas byte payload kanonik.
- `signer-info.md` — algoritma, fingerprint public key, waktu, dan tool verifikasi.
- `OWNER-TRUST-DECISION.md` — keputusan Owner yang mem-pin signer tepercaya.

Jangan simpan raw audit logs, event details, private key, credential, atau data
pribadi di direktori ini. Private key tetap di luar working copy dan tidak boleh
diberikan kepada agent.

CP-L tetap `FAIL` sampai signature diverifikasi terhadap fingerprint yang
disetujui Owner, anchor disimpan di lokasi independen dari log rotasi, serta
deteksi penghapusan/rollback diuji. File di direktori ini tidak otomatis
meluluskan gate atau mengubah status proyek.

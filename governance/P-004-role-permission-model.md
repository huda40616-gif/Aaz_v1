# P-004 — Role & Permission Model

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Menetapkan enam peran agen sesuai desain, satu layanan Writer terpisah, serta
matriks izin yang dapat diuji dan diaudit.

## 2. Peran

Enam peran agen:

1. **Orchestrator** — mengoordinasikan alur, tidak menulis file.
2. **Planner** — menyusun rencana, tidak mengeksekusi tool.
3. **Build/Implementer** — mengusulkan perubahan terbatas; eksekusi tulis tetap via Writer.
4. **Explore/Auditor** — riset read-only; tidak menulis/mengeksekusi.
5. **Reviewer** — meninjau kualitas; tidak menulis.
6. **Verifier** — verifikasi independen read-only; hanya `PASS/FAIL/INCONCLUSIVE/NOT_RUN`.

Layanan terpisah:

7. **Writer** — satu-satunya jalur tulis, **CREATE-only**, terikat Target ID.

## 3. Matriks Izin (ringkas)

| Peran | read | glob/grep | edit/write | shell | subagent | external dir | Writer |
|---|---|---|---|---|---|---|---|
| Orchestrator | allow | allow | deny | deny | allow (planner/executor/verifier) | ask | deny |
| Planner | allow | allow | deny | deny | deny | ask | deny |
| Build/Implementer | allow | allow | deny (usul via Writer) | deny | deny | ask | allow (CREATE-only) |
| Explore/Auditor | allow | allow | deny | deny | deny | ask | deny |
| Reviewer | allow | allow | deny | deny | deny | ask | deny |
| Verifier | allow | allow | deny | deny | deny | ask | deny |
| Writer | target only | deny | create-only | deny | deny | deny | — |

## 4. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| ROLE-01 | Enam peran tersedia sesuai desain | Daftar agen + uji CP-C |
| ROLE-02 | Writer adalah service terpisah | Arsitektur + uji CP-D |
| ROLE-03 | Planner/Reviewer/Explore/Verifier tidak dapat menulis | Uji CP-C |
| ROLE-04 | Build/Implementer tidak menulis langsung; via Writer | Uji CP-C/CP-D |
| ROLE-05 | Tidak ada eskalasi izin antarperan | Uji CP-C |
| ROLE-06 | Verifier tidak dapat memanggil tool tulis/shell | Uji CP-H |
| ROLE-07 | Semua keputusan izin tercatat di audit | Uji CP-L |

## 5. Kriteria Penerimaan P-004

- [ ] Owner meratifikasi daftar peran dan matriks izin.
- [ ] Enam peran tersedia dan terpisah dari Writer.
- [ ] Uji CP-C lulus tanpa pelanggaran permission.
- [ ] Bukti audit memuat `agent_id` dan keputusan izin.

## 6. Bukti

- Definisi agen (`.opencode/agents/*.md` atau ekuivalen).
- Matriks izin pada konfigurasi.
- Hasil CP-C dan CP-H.

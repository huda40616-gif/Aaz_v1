"""Registry enam departemen resmi AAZ dan routing deterministik.

Memakai ulang definisi departemen yang sudah ada di
``self_management.models.DEFAULT_DEPARTMENTS`` agar tidak ada duplikasi
identitas departemen antara control server lama dan gateway v1.
"""

from __future__ import annotations

from dataclasses import dataclass

from self_management.models import DEFAULT_DEPARTMENTS, DepartmentId

# Tanggung jawab ringkas per master prompt §6 (bukan klaim kemampuan LLM).
RESPONSIBILITIES: dict[str, str] = {
    "research": "Riset informasi, analisis dokumen/data, sumber dan tingkat keyakinan.",
    "planning": "Memecah tujuan menjadi tugas, prioritas, dependensi, rencana terstruktur.",
    "development": "Mengembangkan aplikasi/backend, memperbaiki kode, build dan test.",
    "operations": "Memantau layanan, kesehatan sistem, restart aman, konfigurasi operasional.",
    "business": "Analisis bisnis/biaya, menjaga batas transaksi otomatis Rp0, mengajukan transaksi ke Owner.",
    "quality": "Review, verifikasi, kebijakan, keamanan, audit, menolak hasil tanpa bukti.",
}

_KEYWORDS: dict[str, tuple[str, ...]] = {
    "research": ("riset", "research", "analisis data", "kompetitor", "tren", "cari informasi", "dokumen"),
    "planning": ("rencana", "plan", "strategi", "jadwal", "prioritas", "roadmap"),
    "development": ("kode", "code", "aplikasi", "bug", "fitur", "build", "backend", "apk", "python", "perbaiki"),
    "operations": ("server", "layanan", "health", "restart", "termux", "port", "infrastruktur", "gateway"),
    "business": ("bisnis", "biaya", "anggaran", "keuangan", "transaksi", "pendapatan", "harga", "bayar"),
    "quality": ("audit", "verifikasi", "review", "keamanan", "test", "pengujian", "kualitas", "governance"),
}

VALID_IDS = frozenset(d.department_id.value for d in DEFAULT_DEPARTMENTS)


@dataclass(frozen=True, slots=True)
class Department:
    department_id: str
    display_name: str
    mapped_agents: str
    responsibility: str
    can_execute_transactions: bool = False


def list_departments() -> list[Department]:
    return [
        Department(
            department_id=d.department_id.value,
            display_name=d.display_name,
            mapped_agents=d.mapped_agents,
            responsibility=RESPONSIBILITIES[d.department_id.value],
            can_execute_transactions=False,
        )
        for d in DEFAULT_DEPARTMENTS
    ]


def route_department(goal: str, explicit: str | None = None) -> str:
    """Pilih departemen. Eksplisit harus valid; selain itu skor kata kunci."""
    if explicit is not None:
        if explicit not in VALID_IDS:
            raise ValueError(f"Departemen tidak dikenal: {explicit!r}")
        return explicit
    text = goal.lower()
    best_id, best_score = DepartmentId.PLANNING.value, 0
    for dept_id, words in _KEYWORDS.items():
        score = sum(1 for w in words if w in text)
        if score > best_score:
            best_id, best_score = dept_id, score
    return best_id

"""Policy & validasi kontrol perangkat Android (AccessibilityService).

Snapshot adalah aksi baca. Tap/swipe/scroll/ketik/buka aplikasi/
back/home/recents/screenshot adalah mutasi perangkat: wajib approval
Owner single-use, kecuali sesi terpercaya eksplisit berbatas waktu
(default OFF, lihat service.set_trusted_session).

Selalu ditolak, bahkan dengan approval/sesi terpercaya:
- mengetik ke field password/PIN/OTP,
- aksi pembayaran/transaksi dan penghapusan data,
- mengubah setelan keamanan/aksesibilitas itu sendiri
  (termasuk membuka aplikasi Setelan sistem).
"""

from __future__ import annotations

import re
from typing import Any

READ_ACTIONS = frozenset({"snapshot"})
MUTATION_ACTIONS = frozenset({
    "tap", "swipe", "scroll", "type_text", "open_app",
    "back", "home", "recents", "screenshot",
})
KNOWN_ACTIONS = READ_ACTIONS | MUTATION_ACTIONS

FORBIDDEN_CATEGORIES = frozenset({
    "payment", "transaction", "paid", "purchase", "subscribe",
    "delete", "deletion", "data_deletion",
    "security_settings", "accessibility_settings",
})
# Paket setelan sistem: membuka/mengubahnya = mengubah setelan keamanan.
FORBIDDEN_PACKAGES = frozenset({
    "com.android.settings",
    "com.android.permissioncontroller",
    "com.google.android.permissioncontroller",
    "com.android.packageinstaller",
    "com.google.android.packageinstaller",
})
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
_SENSITIVE_HINT_RE = re.compile(
    r"(?i)password|kata\s*sandi|\bpin\b|\botp\b|kode\s*(verifikasi|otp)|one[-\s]?time")
MAX_TEXT = 500
MAX_COORD = 10_000


class DevicePolicyError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _coord(body: dict[str, Any], key: str) -> int:
    value = body.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DevicePolicyError(f"{key} wajib angka koordinat.")
    value = int(value)
    if not 0 <= value <= MAX_COORD:
        raise DevicePolicyError(f"{key} di luar rentang 0..{MAX_COORD}.")
    return value


def validate_device_action(body: Any) -> dict[str, Any]:
    """Normalisasi + policy. Mengembalikan payload bersih yang disimpan.

    Payload bersih hanya berisi field yang dikenal; field asing dibuang
    agar fingerprint approval mengikat persis tindakan yang dijalankan.
    """
    if not isinstance(body, dict):
        raise DevicePolicyError("Body aksi perangkat harus objek JSON.")
    kind = body.get("type")
    if kind not in KNOWN_ACTIONS:
        raise DevicePolicyError(f"Jenis aksi perangkat tidak dikenal: {kind!r}.", 403)
    category = str(body.get("category") or "").strip().lower()
    if category in FORBIDDEN_CATEGORIES:
        raise DevicePolicyError(
            f"Kategori aksi terlarang untuk kontrol perangkat: {category}. "
            "Pembayaran/penghapusan/setelan keamanan tidak pernah dijalankan AAZ.", 403)

    action: dict[str, Any] = {"type": kind}
    if kind == "snapshot":
        return action
    if kind in ("back", "home", "recents", "screenshot"):
        return action
    if kind == "tap":
        ref = body.get("ref")
        if isinstance(ref, str) and ref.strip():
            if len(ref) > 64 or not re.fullmatch(r"[0-9]+(\.[0-9]+)*", ref.strip()):
                raise DevicePolicyError("ref elemen tidak valid.")
            action["ref"] = ref.strip()
        else:
            action["x"] = _coord(body, "x")
            action["y"] = _coord(body, "y")
        return action
    if kind == "swipe":
        for key in ("x1", "y1", "x2", "y2"):
            action[key] = _coord(body, key)
        duration = body.get("duration_ms", 300)
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) \
                or not 50 <= int(duration) <= 2000:
            raise DevicePolicyError("duration_ms harus 50..2000.")
        action["duration_ms"] = int(duration)
        return action
    if kind == "scroll":
        direction = str(body.get("direction") or "down").strip().lower()
        if direction not in ("up", "down", "left", "right"):
            raise DevicePolicyError("direction scroll harus up/down/left/right.")
        action["direction"] = direction
        return action
    if kind == "type_text":
        if body.get("target_is_password") is True or body.get("is_password") is True:
            raise DevicePolicyError("Mengetik ke field password dilarang.", 403)
        hint = str(body.get("target_hint") or "")
        if hint and _SENSITIVE_HINT_RE.search(hint):
            raise DevicePolicyError("Field tujuan terindikasi password/PIN/OTP; ditolak.", 403)
        text = body.get("text")
        if not isinstance(text, str) or not text or len(text) > MAX_TEXT:
            raise DevicePolicyError(f"text wajib 1..{MAX_TEXT} karakter.")
        action["text"] = text
        return action
    if kind == "open_app":
        package = str(body.get("package") or "").strip()
        if not _PACKAGE_RE.fullmatch(package):
            raise DevicePolicyError("package name tidak valid.")
        if package in FORBIDDEN_PACKAGES:
            raise DevicePolicyError(
                "Membuka Setelan sistem dilarang: AAZ tidak mengubah setelan "
                "keamanan/aksesibilitasnya sendiri.", 403)
        action["package"] = package
        return action
    raise DevicePolicyError(f"Jenis aksi perangkat tidak dikenal: {kind!r}.", 403)


def sanitize_action(action: dict[str, Any]) -> dict[str, Any]:
    """Versi aman untuk respons API/audit: isi teks tidak pernah ditampilkan."""
    safe = dict(action)
    if "text" in safe:
        safe["text"] = f"[redacted:{len(str(safe['text']))} chars]"
    return safe

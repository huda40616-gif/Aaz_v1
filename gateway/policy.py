"""Policy gateway: batas Rp0, larangan hapus/transaksi tanpa approval.

Keputusan memakai ulang ``security.policy.PolicyEngine`` untuk tool
filesystem yang sudah dikenal, dan menambahkan aturan master prompt:
penghapusan dan tindakan berbayar tidak pernah otomatis dan tidak
dieksekusi oleh gateway ini bahkan setelah approval (executor destruktif/
berbayar sengaja tidak diaktifkan; lihat docs/gateway-v1.md).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from security.policy import PolicyDecision, PolicyEngine

READ_ACTIONS = frozenset({"read", "list_directory", "read_file", "status", "health"})
WRITE_ACTIONS = frozenset({"write_file"})
DELETE_ACTIONS = frozenset({"delete", "delete_file", "remove", "rmdir"})
PAID_ACTIONS = frozenset({"transaction", "paid_api", "purchase", "subscribe", "payment"})
DEVICE_ACTIONS = frozenset({"device_action"})
KNOWN_ACTIONS = READ_ACTIONS | WRITE_ACTIONS | DELETE_ACTIONS | PAID_ACTIONS | DEVICE_ACTIONS

REGISTERED_TOOLS = ["read_file", "list_directory", "write_file"]


@dataclass(frozen=True, slots=True)
class GatewayPolicyResult:
    decision: str  # allow | require_approval | deny
    reason: str
    risk: str
    cost_idr: int
    executable_after_approval: bool


def fingerprint(action: dict[str, Any]) -> str:
    canonical = json.dumps(action, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate_action(action: dict[str, Any] | None) -> GatewayPolicyResult:
    if action is None:
        return GatewayPolicyResult("allow", "Tugas baca/perencanaan tanpa mutasi.", "rendah", 0, True)
    if not isinstance(action, dict):
        return GatewayPolicyResult("deny", "Action harus berupa objek JSON.", "tinggi", 0, False)
    kind = action.get("type")
    if kind not in KNOWN_ACTIONS:
        return GatewayPolicyResult("deny", f"Jenis action tidak dikenal: {kind!r}.", "tinggi", 0, False)
    if kind in DELETE_ACTIONS:
        return GatewayPolicyResult(
            "require_approval",
            "Penghapusan wajib persetujuan Owner; gateway tidak mengeksekusi penghapusan.",
            "tinggi", 0, False,
        )
    if kind in PAID_ACTIONS:
        amount = action.get("amount_idr", action.get("amount", 0))
        cost = int(amount) if isinstance(amount, (int, float)) and amount > 0 else 0
        return GatewayPolicyResult(
            "require_approval",
            "Transaksi/layanan berbayar wajib persetujuan Owner; batas otomatis Rp0; gateway tidak mengeksekusi pembayaran.",
            "tinggi", cost, False,
        )
    if kind in DEVICE_ACTIONS:
        # Mutasi perangkat: approval Owner, lalu antre untuk APK; gateway
        # sendiri tidak menyentuh perangkat.
        return GatewayPolicyResult(
            "require_approval",
            "Mutasi perangkat wajib persetujuan Owner (atau sesi terpercaya aktif).",
            "sedang", 0, True)
    if kind in READ_ACTIONS:
        return GatewayPolicyResult("allow", "Action baca tanpa mutasi.", "rendah", 0, True)
    # write_file: delegasikan skema ke PolicyEngine existing.
    args = {k: action[k] for k in ("path", "content") if k in action}
    result = PolicyEngine().evaluate("write_file", args, REGISTERED_TOOLS)
    if result.decision is PolicyDecision.REQUIRE_APPROVAL:
        return GatewayPolicyResult("require_approval", result.reason, "sedang", 0, True)
    return GatewayPolicyResult("deny", result.reason, "sedang", 0, False)

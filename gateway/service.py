"""AAZ Core service di belakang gateway: planner, routing, policy, executor.

Planner di sini deterministik (tanpa LLM) dan jujur dilabeli demikian;
provider AI (FreeLLMAPI/llama.cpp) hanya diprobe statusnya, tidak dipakai
untuk mengklaim hasil. Executor hanya menjalankan write_file CREATE-only
di dalam workspace yang diizinkan setelah approval ter-consume.
Penghapusan dan pembayaran tidak pernah dieksekusi gateway.
"""

from __future__ import annotations

import os
import shutil
import urllib.error
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any

from gateway.departments import list_departments, route_department
from gateway.device import (MUTATION_ACTIONS, DevicePolicyError,
                            sanitize_action, validate_device_action)
from gateway.policy import evaluate_action, fingerprint
from gateway.store import GatewayStore, StoreError

MAX_GOAL = 4000
MAX_CONTENT = 65536


class ServiceError(ValueError):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def make_plan(goal: str, department: str, action: dict | None) -> list[dict[str, str]]:
    steps = [
        {"step": "1", "owner": "planning", "task": f"Memahami tujuan Owner: {goal[:200]}"},
        {"step": "2", "owner": department, "task": "Menyiapkan hasil kerja/proposal departemen terpilih."},
        {"step": "3", "owner": "quality", "task": "Reviewer memeriksa rencana dan kebijakan."},
    ]
    if action:
        steps.append({"step": "4", "owner": "runtime",
                      "task": f"Policy Engine menilai action {action.get('type')!r}; approval Owner bila berisiko."})
        steps.append({"step": "5", "owner": "quality", "task": "Verifier memeriksa hasil dan audit dicatat."})
    return steps


class AazCoreService:
    def __init__(self, store: GatewayStore, *, workspace_root: Path | str) -> None:
        self.store = store
        self.workspace_root = Path(workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    # --- status --------------------------------------------------------
    def departments(self) -> list[dict[str, Any]]:
        counts = self.store.count_tasks()
        return [{**asdict(d), "status": "siap"} for d in list_departments()] + [] if counts is not None else []

    def workers(self) -> list[dict[str, Any]]:
        out = []
        for worker_id, binary in (("aaz_crush", "crush"), ("aaz_opencode", "opencode")):
            path = shutil.which(binary)
            out.append({"worker_id": worker_id, "binary": binary,
                        "available": path is not None,
                        "status": "READY" if path else "BLOCKED",
                        "detail": path or f"{binary} tidak ditemukan di PATH lingkungan ini; adapter tidak dibuat palsu."})
        return out

    def providers(self, probe: bool = False) -> list[dict[str, Any]]:
        targets = [("freellmapi", os.environ.get("AAZ_FREELLMAPI_BASE_URL", "http://127.0.0.1:3001/v1")),
                   ("llama_cpp", os.environ.get("LLAMA_CPP_BASE_URL", "http://127.0.0.1:8080"))]
        out = []
        for name, base in targets:
            entry: dict[str, Any] = {"provider": name, "base_url": base, "status": "UNKNOWN",
                                     "detail": "Tidak diprobe; gunakan ?probe=1."}
            if probe:
                entry.update(self._probe(base))
            out.append(entry)
        return out

    @staticmethod
    def _probe(base: str) -> dict[str, Any]:
        url = base.rstrip("/") + "/models"
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:  # noqa: S310 loopback config
                return {"status": "HEALTHY" if resp.status == 200 else "DEGRADED",
                        "detail": f"HTTP {resp.status}"}
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                # Layanan hidup tetapi probe tanpa kredensial: bukan mati,
                # bukan DEGRADED. Aplikasi pemegang key yang membuktikan.
                return {"status": "AUTH_REQUIRED",
                        "detail": f"HTTP {exc.code}; layanan hidup, probe tanpa auth"}
            note = "rate limit 429; tidak di-retry" if exc.code == 429 else f"HTTP {exc.code}"
            return {"status": "DEGRADED", "detail": note}
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return {"status": "UNAVAILABLE", "detail": f"Tidak terjangkau dari lingkungan ini: {exc.__class__.__name__}"}

    def status(self, probe: bool = False) -> dict[str, Any]:
        return {"ok": True, "service": "aaz-gateway", "version": "v1",
                "readiness": "PARTIALLY_READY",
                "tasks": self.store.count_tasks(),
                "pending_approvals": len(self.store.list_approvals("pending")),
                "departments": self.departments(),
                "workers": self.workers(),
                "providers": self.providers(probe=probe),
                "audit": self.store.verify_audit(),
                "device": self.store.device_state(),
                "automatic_spending_limit_idr": 0}

    # --- tasks ---------------------------------------------------------
    def submit_task(self, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ServiceError("Body harus objek JSON.")
        goal = body.get("goal")
        if not isinstance(goal, str) or not goal.strip() or len(goal) > MAX_GOAL:
            raise ServiceError("goal wajib teks 1..4000 karakter.")
        action = body.get("action")
        if action is not None and not isinstance(action, dict):
            raise ServiceError("action harus objek JSON.")
        if isinstance(action, dict) and isinstance(action.get("content"), str) \
                and len(action["content"]) > MAX_CONTENT:
            raise ServiceError("content terlalu besar.", 413)
        try:
            department = route_department(goal, body.get("department"))
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        plan = make_plan(goal.strip(), department, action)
        task = self.store.create_task(goal.strip(), department, plan, action)
        self.store.audit("owner", "task_submitted", task_id=task["id"],
                         detail={"department": department, "action_type": (action or {}).get("type")})
        policy = evaluate_action(action)
        self.store.audit("policy", "policy_decision", task_id=task["id"],
                         detail={"decision": policy.decision, "reason": policy.reason,
                                 "risk": policy.risk, "cost_idr": policy.cost_idr})
        if policy.decision == "deny":
            return self.store.update_task(task["id"], "REJECTED",
                                          {"policy": asdict(policy), "executed": False})
        if policy.decision == "require_approval":
            approval = self.store.create_approval(
                task_id=task["id"], action=action or {}, fingerprint=fingerprint(action or {}),
                reason=policy.reason, risk=policy.risk, cost_idr=policy.cost_idr)
            self.store.audit("approval", "approval_requested", task_id=task["id"],
                             approval_id=approval["id"],
                             detail={"action_type": approval["action_type"], "risk": policy.risk,
                                     "cost_idr": policy.cost_idr})
            task = self.store.update_task(task["id"], "WAITING_APPROVAL",
                                          {"policy": asdict(policy), "approval_id": approval["id"],
                                           "executed": False})
            task["approval"] = approval
            return task
        result = {"policy": asdict(policy), "executed": False,
                  "summary": "Rencana dibuat dan dirutekan; tidak ada mutasi sistem.",
                  "reviewer": "rencana dan kebijakan valid",
                  "verifier": "tidak ada action berisiko; audit tercatat"}
        task = self.store.update_task(task["id"], "COMPLETED", result)
        self.store.audit("runtime", "task_completed", task_id=task["id"],
                         detail={"department": department})
        return task

    def get_task(self, task_id: str) -> dict[str, Any]:
        try:
            return self.store.get_task(task_id)
        except StoreError as exc:
            raise ServiceError(str(exc), 404) from exc

    # --- approvals -----------------------------------------------------
    def create_approval(self, body: dict[str, Any]) -> dict[str, Any]:
        action = body.get("action") if isinstance(body, dict) else None
        if not isinstance(action, dict) or not action.get("type"):
            raise ServiceError("action dengan type wajib diisi.")
        policy = evaluate_action(action)
        if policy.decision == "allow":
            raise ServiceError("Action ini tidak memerlukan approval.")
        if policy.decision == "deny":
            raise ServiceError(policy.reason, 403)
        approval = self.store.create_approval(
            task_id=body.get("task_id"), action=action, fingerprint=fingerprint(action),
            reason=str(body.get("reason") or policy.reason)[:500],
            risk=policy.risk, cost_idr=policy.cost_idr)
        self.store.audit("approval", "approval_requested", task_id=body.get("task_id"),
                         approval_id=approval["id"],
                         detail={"action_type": approval["action_type"], "cost_idr": policy.cost_idr})
        return approval

    def decide_approval(self, approval_id: str, body: dict[str, Any]) -> dict[str, Any]:
        decision = body.get("decision") if isinstance(body, dict) else None
        if decision not in ("approve", "reject"):
            raise ServiceError("decision harus 'approve' atau 'reject'.")
        try:
            approval = self.store.decide_approval(approval_id, decision == "approve")
        except StoreError as exc:
            raise ServiceError(str(exc), 409) from exc
        self.store.audit("owner", f"approval_{decision}d" if decision == "approve" else "approval_rejected",
                         task_id=approval["task_id"], approval_id=approval_id, detail={})
        task_id = approval["task_id"]
        if decision == "reject":
            if approval["payload"].get("type") == "device_action":
                self.store.update_device_action(
                    str(approval["payload"].get("device_action_id")), "REJECTED",
                    approval_id=approval_id)
            if task_id:
                self.store.update_task(task_id, "REJECTED",
                                       {"approval_id": approval_id, "executed": False,
                                        "summary": "Owner menolak; tindakan dibatalkan."})
            return {"approval": approval, "executed": False}
        # Approve: consume single-use + revalidasi fingerprint dari payload tersimpan.
        action = approval["payload"]
        try:
            consumed = self.store.consume_approval(approval_id, fingerprint(action))
        except StoreError as exc:
            raise ServiceError(str(exc), 409) from exc
        if action.get("type") == "device_action":
            # Approval ter-consume: aksi perangkat masuk antrean untuk APK.
            device_action = self.store.update_device_action(
                str(action.get("device_action_id")), "QUEUED", approval_id=approval_id)
            self.store.audit("runtime", "device_action_queued", approval_id=approval_id,
                             detail={"device_action_id": device_action["id"],
                                     "action_type": device_action["type"]})
            return {"approval": consumed, "executed": False, "queued": True,
                    "device_action": self._device_view(device_action)}
        policy = evaluate_action(action)
        if not policy.executable_after_approval:
            if task_id:
                self.store.update_task(task_id, "BLOCKED",
                                       {"approval_id": approval_id, "executed": False,
                                        "summary": "Disetujui Owner tetapi gateway tidak mengeksekusi penghapusan/pembayaran."})
            self.store.audit("runtime", "execution_blocked", task_id=task_id,
                             approval_id=approval_id,
                             detail={"action_type": approval["action_type"]})
            return {"approval": consumed, "executed": False,
                    "detail": "Executor destruktif/berbayar tidak diaktifkan di gateway."}
        return self._execute_write(approval, action)

    # --- device control --------------------------------------------------
    @staticmethod
    def _device_view(action: dict[str, Any]) -> dict[str, Any]:
        view = dict(action)
        view["payload"] = sanitize_action(action.get("payload") or {})
        return view

    def device_status(self) -> dict[str, Any]:
        return {"ok": True, "device": self.store.device_state()}

    def register_device(self, body: dict[str, Any]) -> dict[str, Any]:
        capabilities = body.get("capabilities") or []
        if not isinstance(capabilities, list) or len(capabilities) > 32 \
                or not all(isinstance(c, str) and len(c) <= 64 for c in capabilities):
            raise ServiceError("capabilities harus daftar teks pendek.")
        package = body.get("current_package")
        if package is not None and (not isinstance(package, str) or len(package) > 128):
            raise ServiceError("current_package tidak valid.")
        state = self.store.register_device(
            accessibility_enabled=body.get("accessibility_enabled") is True,
            current_package=package, capabilities=capabilities,
            app_version=str(body.get("app_version"))[:64] if body.get("app_version") else None)
        return {"ok": True, "device": state}

    def set_trusted_session(self, body: dict[str, Any]) -> dict[str, Any]:
        """Sesi terpercaya eksplisit Owner, default OFF, maks 30 menit.

        Hanya boleh dipanggil dari UI Owner; token lokal adalah batas
        autentikasinya. Selama aktif, mutasi perangkat tidak meminta
        approval per aksi, tetapi aksi terlarang tetap ditolak dan
        semuanya tetap tercatat di audit.
        """
        from datetime import datetime, timedelta, timezone
        if body.get("enable") is True:
            minutes = body.get("minutes", 15)
            if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) \
                    or not 1 <= int(minutes) <= 30:
                raise ServiceError("minutes sesi terpercaya harus 1..30.")
            until = (datetime.now(timezone.utc) + timedelta(minutes=int(minutes))).isoformat()
            state = self.store.set_trusted_until(until)
            self.store.audit("owner", "device_trusted_session_enabled",
                             detail={"minutes": int(minutes)})
        else:
            state = self.store.set_trusted_until(None)
            self.store.audit("owner", "device_trusted_session_disabled", detail={})
        return {"ok": True, "device": state}

    def submit_device_action(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            action = validate_device_action(body)
        except DevicePolicyError as exc:
            self.store.audit("policy", "device_action_denied",
                             detail={"action_type": (body or {}).get("type"),
                                     "reason": str(exc)})
            raise ServiceError(str(exc), exc.status) from exc
        kind = action["type"]
        if kind not in MUTATION_ACTIONS:
            queued = self.store.create_device_action(action, "QUEUED")
            self.store.audit("runtime", "device_action_queued",
                             detail={"device_action_id": queued["id"], "action_type": kind,
                                     "approval": "not_required_read"})
            return {"ok": True, "device_action": self._device_view(queued)}
        if self.store.device_state()["trusted_session"]["active"]:
            queued = self.store.create_device_action(action, "QUEUED")
            self.store.audit("runtime", "device_action_queued",
                             detail={"device_action_id": queued["id"], "action_type": kind,
                                     "approval": "trusted_session",
                                     "payload": sanitize_action(action)})
            return {"ok": True, "device_action": self._device_view(queued)}
        pending = self.store.create_device_action(action, "WAITING_APPROVAL")
        approval_payload = {
            "type": "device_action",
            "device_action_id": pending["id"],
            "action_type": kind,
            # Mengikat persis payload (termasuk teks) tanpa menampilkannya.
            "payload_sha256": fingerprint(action),
        }
        approval = self.store.create_approval(
            task_id=None, action=approval_payload,
            fingerprint=fingerprint(approval_payload),
            reason=f"Mutasi perangkat {kind} memerlukan persetujuan Owner.",
            risk="sedang", cost_idr=0)
        pending = self.store.update_device_action(
            pending["id"], "WAITING_APPROVAL", approval_id=approval["id"])
        self.store.audit("approval", "device_action_approval_requested",
                         approval_id=approval["id"],
                         detail={"device_action_id": pending["id"], "action_type": kind,
                                 "payload": sanitize_action(action)})
        return {"ok": True, "device_action": self._device_view(pending),
                "approval": approval}

    def get_device_action(self, action_id: str) -> dict[str, Any]:
        try:
            return {"ok": True,
                    "device_action": self._device_view(self.store.get_device_action(action_id))}
        except StoreError as exc:
            raise ServiceError(str(exc), 404) from exc

    def list_device_actions(self, limit: int = 50) -> dict[str, Any]:
        return {"ok": True, "device_actions": [
            self._device_view(a) for a in self.store.list_device_actions(limit)]}

    def claim_device_action(self) -> dict[str, Any]:
        """Polling APK: ambil satu aksi QUEUED (payload utuh untuk APK)."""
        claimed = self.store.claim_next_device_action()
        if claimed is None:
            return {"ok": True, "device_action": None}
        self.store.audit("device", "device_action_dispatched",
                         detail={"device_action_id": claimed["id"],
                                 "action_type": claimed["type"]})
        return {"ok": True, "device_action": claimed}

    def report_device_result(self, action_id: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            current = self.store.get_device_action(action_id)
        except StoreError as exc:
            raise ServiceError(str(exc), 404) from exc
        if current["status"] != "DISPATCHED":
            raise ServiceError(
                f"Hasil hanya diterima untuk aksi DISPATCHED, bukan {current['status']}.", 409)
        ok = body.get("ok") is True
        result = body.get("result") if isinstance(body.get("result"), dict) else {}
        detail = str(body.get("detail") or "")[:500]
        stored = {"ok": ok, "detail": detail, "result": result}
        updated = self.store.update_device_action(
            action_id, "COMPLETED" if ok else "FAILED", result=stored)
        summary: dict[str, Any] = {"ok": ok, "detail": detail}
        snapshot = result.get("snapshot") if isinstance(result, dict) else None
        if isinstance(snapshot, dict):
            nodes = snapshot.get("nodes")
            summary["snapshot_package"] = snapshot.get("package")
            summary["snapshot_nodes"] = len(nodes) if isinstance(nodes, list) else 0
        self.store.audit("device", "device_action_completed" if ok else "device_action_failed",
                         detail={"device_action_id": action_id,
                                 "action_type": current["type"], **summary})
        return {"ok": True, "device_action": self._device_view(updated)}

    # --- general agent loop (ala Manus/OpenManus, berbatas) ----------------
    """Loop tugas umum: plan -> tool/device action -> observe -> replan.

    Gateway adalah pengendali loop (state, batas iterasi, policy,
    approval, audit). Otak pengusul langkah berikutnya adalah provider/
    worker/APK yang memanggil /step; gateway tidak mengarang hasil LLM.
    Penghentian aman: finish/fail/stop/batas iterasi, dan restart
    mengubah run aktif menjadi RECOVERY_REQUIRED.
    """

    def start_agent_run(self, body: dict[str, Any]) -> dict[str, Any]:
        goal = body.get("goal")
        if not isinstance(goal, str) or not goal.strip() or len(goal) > MAX_GOAL:
            raise ServiceError("goal wajib teks 1..4000 karakter.")
        max_iterations = body.get("max_iterations", 12)
        if isinstance(max_iterations, bool) \
                or not isinstance(max_iterations, (int, float)) \
                or not 1 <= int(max_iterations) <= 25:
            raise ServiceError("max_iterations harus 1..25.")
        try:
            department = route_department(goal, body.get("department"))
        except ValueError as exc:
            raise ServiceError(str(exc)) from exc
        plan = make_plan(goal.strip(), department, {"type": "agent_loop"})
        run = self.store.create_agent_run(goal.strip(), department, plan,
                                          int(max_iterations))
        self.store.audit("owner", "agent_run_started",
                         detail={"run_id": run["id"], "department": department,
                                 "max_iterations": run["max_iterations"]})
        return {"ok": True, "run": run, "next": "propose_action"}

    def get_agent_run(self, run_id: str) -> dict[str, Any]:
        try:
            return {"ok": True, "run": self.store.get_agent_run(run_id)}
        except StoreError as exc:
            raise ServiceError(str(exc), 404) from exc

    def stop_agent_run(self, run_id: str) -> dict[str, Any]:
        run = self.get_agent_run(run_id)["run"]
        if run["status"] in ("COMPLETED", "FAILED", "STOPPED", "MAX_ITERATIONS"):
            return {"ok": True, "run": run}
        run = self.store.update_agent_run(run_id, status="STOPPED",
                                          summary="Dihentikan aman oleh Owner.")
        self.store.audit("owner", "agent_run_stopped", detail={"run_id": run_id})
        return {"ok": True, "run": run}

    def step_agent_run(self, run_id: str, body: dict[str, Any]) -> dict[str, Any]:
        run = self.get_agent_run(run_id)["run"]
        if run["status"] in ("COMPLETED", "FAILED", "STOPPED",
                             "MAX_ITERATIONS", "RECOVERY_REQUIRED"):
            raise ServiceError(f"Run sudah berhenti ({run['status']}).", 409)
        kind = str(body.get("kind") or "").strip().lower()
        history = list(run["history"])

        def record(entry: dict[str, Any]) -> None:
            history.append({"iteration": run["iteration"], **entry})

        if kind == "observe":
            pending_id = run["pending_device_action_id"]
            if not pending_id:
                raise ServiceError("Tidak ada aksi perangkat yang menunggu observasi.")
            action = self.store.get_device_action(pending_id)
            if action["status"] in ("QUEUED", "DISPATCHED", "WAITING_APPROVAL"):
                status = "WAITING_APPROVAL" if action["status"] == "WAITING_APPROVAL" \
                    else "WAITING_OBSERVATION"
                run = self.store.update_agent_run(run_id, status=status)
                return {"ok": True, "run": run, "next": "wait"}
            result = action.get("result") or {}
            observation = {"device_action_id": pending_id, "type": action["type"],
                           "status": action["status"], "ok": result.get("ok"),
                           "detail": str(result.get("detail") or "")[:300]}
            snapshot = (result.get("result") or {}).get("snapshot")
            if isinstance(snapshot, dict):
                observation["snapshot_package"] = snapshot.get("package")
                nodes = snapshot.get("nodes")
                observation["snapshot_nodes"] = len(nodes) if isinstance(nodes, list) else 0
            record({"event": "observe", **observation})
            iteration = run["iteration"] + 1
            exhausted = iteration >= run["max_iterations"]
            run = self.store.update_agent_run(
                run_id, iteration=iteration, history=history,
                pending_device_action_id=None,
                status="MAX_ITERATIONS" if exhausted else "RUNNING",
                summary="Batas iterasi tercapai; berhenti aman." if exhausted else run["summary"])
            self.store.audit("runtime", "agent_run_observed",
                             detail={"run_id": run_id, **observation})
            return {"ok": True, "run": run,
                    "next": "stopped" if exhausted else "replan"}

        if run["pending_device_action_id"]:
            raise ServiceError(
                "Masih ada aksi perangkat belum diobservasi; panggil kind=observe dulu.", 409)
        if kind == "device":
            device_action = body.get("device_action")
            if not isinstance(device_action, dict):
                raise ServiceError("device_action wajib objek JSON.")
            submitted = self.submit_device_action(device_action)
            action = submitted["device_action"]
            record({"event": "device_action", "device_action_id": action["id"],
                    "type": action["type"], "status": action["status"]})
            status = "WAITING_APPROVAL" if action["status"] == "WAITING_APPROVAL" \
                else "WAITING_OBSERVATION"
            run = self.store.update_agent_run(
                run_id, status=status, history=history,
                pending_device_action_id=action["id"])
            self.store.audit("runtime", "agent_run_step",
                             detail={"run_id": run_id, "kind": kind,
                                     "device_action_id": action["id"]})
            out = {"ok": True, "run": run, "next": "observe",
                   "device_action": action}
            if "approval" in submitted:
                out["approval"] = submitted["approval"]
            return out
        if kind == "replan":
            plan = body.get("plan")
            if not isinstance(plan, list) or not plan or len(plan) > 25 \
                    or not all(isinstance(s, (str, dict)) for s in plan):
                raise ServiceError("plan harus daftar 1..25 langkah.")
            record({"event": "replan", "steps": len(plan)})
            iteration = run["iteration"] + 1
            exhausted = iteration >= run["max_iterations"]
            run = self.store.update_agent_run(
                run_id, iteration=iteration, plan=plan, history=history,
                status="MAX_ITERATIONS" if exhausted else "RUNNING",
                summary="Batas iterasi tercapai; berhenti aman." if exhausted else run["summary"])
            self.store.audit("runtime", "agent_run_replanned",
                             detail={"run_id": run_id, "steps": len(plan)})
            return {"ok": True, "run": run,
                    "next": "stopped" if exhausted else "propose_action"}
        if kind == "finish":
            summary = str(body.get("summary") or "")[:2000]
            if not summary:
                raise ServiceError("summary hasil wajib diisi untuk finish.")
            record({"event": "finish"})
            run = self.store.update_agent_run(
                run_id, status="COMPLETED", history=history, summary=summary)
            self.store.audit("runtime", "agent_run_completed",
                             detail={"run_id": run_id, "iterations": run["iteration"]})
            return {"ok": True, "run": run, "next": "stopped"}
        if kind == "fail":
            reason = str(body.get("reason") or "Gagal tanpa alasan.")[:2000]
            record({"event": "fail", "reason": reason[:300]})
            run = self.store.update_agent_run(
                run_id, status="FAILED", history=history, summary=reason)
            self.store.audit("runtime", "agent_run_failed",
                             detail={"run_id": run_id, "reason": reason[:300]})
            return {"ok": True, "run": run, "next": "stopped"}
        raise ServiceError("kind harus device/observe/replan/finish/fail.")

    def _execute_write(self, approval: dict[str, Any], action: dict[str, Any]) -> dict[str, Any]:
        rel = str(action.get("path", ""))
        target = (self.workspace_root / rel).resolve()
        if self.workspace_root not in target.parents and target != self.workspace_root:
            raise ServiceError("Path di luar workspace yang diizinkan.", 403)
        if target.exists():
            raise ServiceError("File sudah ada; writer CREATE-only menolak menimpa.", 409)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(action.get("content", "")), encoding="utf-8")
        verified = target.read_text(encoding="utf-8") == str(action.get("content", ""))
        if approval["task_id"]:
            self.store.update_task(approval["task_id"], "COMPLETED" if verified else "FAILED",
                                   {"approval_id": approval["id"], "executed": True,
                                    "path": rel, "verifier": "isi file cocok" if verified else "isi tidak cocok"})
        self.store.audit("executor", "write_file_executed", task_id=approval["task_id"],
                         approval_id=approval["id"], detail={"path": rel, "verified": verified})
        return {"approval": self.store.get_approval(approval["id"]),
                "executed": True, "path": rel, "verified": verified}

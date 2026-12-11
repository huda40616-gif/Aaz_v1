"""Safe Mutation Pipeline: Backup -> Working Copy Isolation -> Test -> Commit atau Auto-Rollback."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Callable

from security.path_guard import WorkspaceGuard
from self_management.backup_manager import BackupManager
from self_management.delete_gate import DeleteApprovalError, DeleteApprovalGate
from self_management.dependency_and_builder import TestEngine
from self_management.models import DepartmentId, DepartmentStatus, MutationResult
from self_management.store import SelfManagementStore


class WorkingCopyPipeline:
    """Menjalankan modifikasi kode hanya lewat salinan kerja terisolasi + rollback otomatis."""

    def __init__(
        self,
        repo_root: Path | str,
        store: SelfManagementStore,
        backup_manager: BackupManager,
        delete_gate: DeleteApprovalGate,
        test_engine: TestEngine | None = None,
    ) -> None:
        self.guard = WorkspaceGuard(Path(repo_root))
        self.store = store
        self.backup_manager = backup_manager
        self.delete_gate = delete_gate
        self.test_engine = test_engine or TestEngine()

    def apply_safe_edit(
        self,
        relative_target: str,
        transform_fn: Callable[[str], str],
        *,
        verifier: Callable[[Path], bool] | None = None,
    ) -> MutationResult:
        """Urutan wajib:
        1. Backup snapshot file aktif
        2. Salin ke working copy sementara terisolasi
        3. Terapkan transformasi hanya di working copy
        4. Uji dengan py_compile + verifier kustom
        5. Jika lulus -> terapkan atomik ke target; jika gagal -> auto-rollback
        """
        target_path = self.guard.resolve(relative_target)
        if not target_path.is_file():
            raise FileNotFoundError(f"Berkas target tidak ditemukan: {target_path}")

        self.store.update_department(
            DepartmentId.DEVELOPMENT,
            DepartmentStatus.ACTIVE,
            current_task=f"Menyiapkan snapshot dan working copy untuk {relative_target}.",
        )
        snapshot = self.backup_manager.create_snapshot(target_path)

        wc_dir = Path(tempfile.mkdtemp(prefix="aaz_working_copy_"))
        wc_file = wc_dir / target_path.name
        try:
            shutil.copy2(target_path, wc_file)
            original_content = wc_file.read_text(encoding="utf-8")
            updated_content = transform_fn(original_content)
            wc_file.write_text(updated_content, encoding="utf-8")

            passed = True
            detail = "Verifikasi working copy berhasil."
            if wc_file.suffix == ".py":
                syntax_res = self.test_engine.run_python_syntax_check(wc_file)
                if not syntax_res.success:
                    passed = False
                    detail = f"Gagal kompilasi sintaks Python: {syntax_res.stderr}"

            if passed and verifier is not None:
                passed = bool(verifier(wc_file))
                if not passed:
                    detail = "Verifier pengujian mengembalikan hasil gagal."

            if not passed:
                self.backup_manager.restore_snapshot(snapshot.snapshot_id)
                self.store.update_department(
                    DepartmentId.DEVELOPMENT,
                    DepartmentStatus.DEGRADED,
                    current_task=f"Mutasi {relative_target} dibatalkan (auto-rollback).",
                    last_error=detail,
                )
                self.store.append_audit(
                    component="WorkingCopyPipeline",
                    action="apply_safe_edit",
                    outcome="ROLLED_BACK",
                    details=f"Rollback ke snapshot {snapshot.snapshot_id} untuk {relative_target}: {detail}",
                )
                return MutationResult(
                    snapshot_id=snapshot.snapshot_id,
                    working_copy_path=str(wc_file),
                    target_path=str(target_path),
                    test_passed=False,
                    committed=False,
                    rolled_back=True,
                    detail=detail,
                )

            try:
                tmp_target = target_path.with_name(f".{target_path.name}.tmp")
                tmp_target.write_text(updated_content, encoding="utf-8")
                tmp_target.replace(target_path)
            except Exception as exc:
                self.backup_manager.restore_snapshot(snapshot.snapshot_id)
                raise RuntimeError(f"Gagal commit; rollback otomatis selesai: {exc}") from exc

            self.store.update_department(
                DepartmentId.DEVELOPMENT,
                DepartmentStatus.IDLE,
                current_task=f"Perubahan {relative_target} terverifikasi dan diterapkan.",
            )
            self.store.append_audit(
                component="WorkingCopyPipeline",
                action="apply_safe_edit",
                outcome="COMMITTED",
                details=f"Snapshot {snapshot.snapshot_id} -> {relative_target} lulus verifikasi dan diterapkan.",
            )
            return MutationResult(
                snapshot_id=snapshot.snapshot_id,
                working_copy_path=str(wc_file),
                target_path=str(target_path),
                test_passed=True,
                committed=True,
                rolled_back=False,
                detail="Perubahan lulus verifikasi dan diterapkan dari working copy.",
            )
        finally:
            shutil.rmtree(wc_dir, ignore_errors=True)

    def request_delete(self, target_path: str, reason: str, requested_by: str = "WorkingCopyPipeline"):
        """Semua usulan hapus wajib melewati DeleteApprovalGate (tidak pernah hapus langsung)."""
        return self.delete_gate.propose_delete(
            target_path=target_path,
            reason=reason,
            requested_by=requested_by,
        )

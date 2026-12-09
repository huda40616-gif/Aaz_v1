from __future__ import annotations

from pathlib import Path

import pytest

from security.approval import ApprovalError, ApprovalManager, ApprovalStatus
from security.path_guard import PathGuardError, WorkspaceGuard
from runtime.paste_patch import (
    ApprovalManagerAdapter,
    PatchError,
    apply_plan,
    build_plan,
    parse_unified_diff,
)


@pytest.fixture
def ws(tmp_path: Path) -> tuple[Path, WorkspaceGuard]:
    (tmp_path / "a.txt").write_text("satu\ndua\ntiga\n", encoding="utf-8")
    return tmp_path, WorkspaceGuard(tmp_path)


VALID_DIFF = """\
--- a/a.txt
+++ b/a.txt
@@ -1,3 +1,3 @@
 satu
-dua
+DUA
 tiga
"""


def test_parse_valid_diff() -> None:
    files = parse_unified_diff(VALID_DIFF)
    assert len(files) == 1
    assert files[0].target == "a.txt"
    assert files[0].op == "modify"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "bukan diff sama sekali",
        "--- a/a.txt\n+++ b/a.txt\n@@ rusak @@\n satu\n",
        "--- a/a.txt\n+++ b/a.txt\n@@ -1,3 +1,3 @@\n satu\n",
        "--- a/a.txt\n@@ -1 +1 @@\n-x\n+y\n",
    ],
)
def test_parse_rejects_malformed(bad: str) -> None:
    with pytest.raises(PatchError):
        parse_unified_diff(bad)


@pytest.mark.parametrize("target", ["../../etc/passwd", "/etc/passwd", "sub/../../x"])
def test_plan_rejects_path_outside_workspace(ws: tuple[Path, WorkspaceGuard], target: str) -> None:
    _, guard = ws
    diff = f"--- a/{target}\n+++ b/{target}\n@@ -1 +1 @@\n-x\n+y\n"
    with pytest.raises(PatchError, match="WorkspaceGuard"):
        build_plan(parse_unified_diff(diff), guard)


def test_plan_rejects_symlink_escape(ws: tuple[Path, WorkspaceGuard], tmp_path_factory) -> None:
    root, guard = ws
    outside = tmp_path_factory.mktemp("luar") / "rahasia.txt"
    outside.write_text("rahasia\n", encoding="utf-8")
    (root / "tautan.txt").symlink_to(outside)
    diff = "--- a/tautan.txt\n+++ b/tautan.txt\n@@ -1 +1 @@\n-rahasia\n+bocor\n"
    with pytest.raises(PatchError):
        build_plan(parse_unified_diff(diff), guard)


def test_plan_rejects_context_mismatch(ws: tuple[Path, WorkspaceGuard]) -> None:
    _, guard = ws
    diff = "--- a/a.txt\n+++ b/a.txt\n@@ -1,3 +1,3 @@\n satu\n-SALAH\n+X\n tiga\n"
    with pytest.raises(PatchError, match="konteks tidak cocok"):
        build_plan(parse_unified_diff(diff), guard)


def test_preview_does_not_touch_disk(ws: tuple[Path, WorkspaceGuard]) -> None:
    root, guard = ws
    before = (root / "a.txt").read_bytes()
    plan = build_plan(parse_unified_diff(VALID_DIFF), guard)
    assert (root / "a.txt").read_bytes() == before
    assert plan.files[0].added == 1 and plan.files[0].removed == 1
    assert "+1 -1" in plan.summary()


def test_apply_valid_diff_after_real_approval(ws: tuple[Path, WorkspaceGuard]) -> None:
    root, guard = ws
    mgr = ApprovalManager()
    adapter = ApprovalManagerAdapter(mgr, {})

    plan = build_plan(parse_unified_diff(VALID_DIFF), guard)
    req_id = adapter.request_for_plan(plan)
    mgr.decide(req_id, ApprovalStatus.APPROVED)

    apply_plan(plan, guard, adapter, req_id)

    assert (root / "a.txt").read_text(encoding="utf-8") == "satu\nDUA\ntiga\n"
    (root / "a.txt").write_text("satu\ndua\ntiga\n", encoding="utf-8")
    with pytest.raises(PatchError, match="approval ditolak"):
        apply_plan(plan, guard, adapter, req_id)


def test_apply_rejects_unapproved(ws: tuple[Path, WorkspaceGuard]) -> None:
    root, guard = ws
    mgr = ApprovalManager()
    adapter = ApprovalManagerAdapter(mgr, {})

    plan = build_plan(parse_unified_diff(VALID_DIFF), guard)
    req_id = adapter.request_for_plan(plan)

    with pytest.raises(PatchError, match="approval ditolak"):
        apply_plan(plan, guard, adapter, req_id)
    assert (root / "a.txt").read_text(encoding="utf-8") == "satu\ndua\ntiga\n"


def test_apply_rejects_if_file_changed_after_preview_without_burning_approval(
    ws: tuple[Path, WorkspaceGuard],
) -> None:
    root, guard = ws
    mgr = ApprovalManager()
    adapter = ApprovalManagerAdapter(mgr, {})

    plan = build_plan(parse_unified_diff(VALID_DIFF), guard)
    req_id = adapter.request_for_plan(plan)
    mgr.decide(req_id, ApprovalStatus.APPROVED)

    (root / "a.txt").write_text("berubah\n", encoding="utf-8")

    with pytest.raises(PatchError, match="berubah sejak preview"):
        apply_plan(plan, guard, adapter, req_id)

    # Approval belum dikonsumsi karena gagal re-validasi sebelum consume.
    assert mgr.get(req_id).consumed_at is None
    assert (root / "a.txt").read_text(encoding="utf-8") == "berubah\n"


def test_apply_create_and_delete(ws: tuple[Path, WorkspaceGuard]) -> None:
    root, guard = ws
    mgr = ApprovalManager()
    adapter = ApprovalManagerAdapter(mgr, {})

    diff = "--- /dev/null\n+++ b/baru.txt\n@@ -0,0 +1 @@\n+halo\n"
    plan = build_plan(parse_unified_diff(diff), guard)
    req_id = adapter.request_for_plan(plan)
    mgr.decide(req_id, ApprovalStatus.APPROVED)
    apply_plan(plan, guard, adapter, req_id)
    assert (root / "baru.txt").read_text(encoding="utf-8") == "halo\n"

    del_diff = "--- a/baru.txt\n+++ /dev/null\n@@ -1 +0,0 @@\n-halo\n"
    plan2 = build_plan(parse_unified_diff(del_diff), guard)
    req_id2 = adapter.request_for_plan(plan2)
    mgr.decide(req_id2, ApprovalStatus.APPROVED)
    apply_plan(plan2, guard, adapter, req_id2)
    assert not (root / "baru.txt").exists()


def test_cli_preview_and_apply_paste_flow(tmp_path: Path, capsys) -> None:
    import re
    from types import SimpleNamespace
    from runtime.cli import run_chatbot

    ws_dir = tmp_path / "ws"
    ws_dir.mkdir()
    target = ws_dir / "note.txt"
    target.write_text("alpha\nbeta\n", encoding="utf-8")

    approvals = ApprovalManager()
    fake_loop = SimpleNamespace(
        runtime=SimpleNamespace(workspace=ws_dir, approvals=approvals)
    )

    # 1. /preview-paste tanpa /paste sebelumnya harus ditolak fail-closed.
    answers_empty = iter(["/preview-paste", "/exit"])
    run_chatbot(loop=fake_loop, input_fn=lambda _p: next(answers_empty))
    out_empty = capsys.readouterr().out
    assert "DITOLAK:" in out_empty
    assert target.read_text(encoding="utf-8") == "alpha\nbeta\n"

    # 2. /paste -> /preview-paste -> /apply-paste tanpa approval harus ditolak.
    diff_lines = [
        "--- a/note.txt",
        "+++ b/note.txt",
        "@@ -1,2 +1,2 @@",
        " alpha",
        "-beta",
        "+BETA",
        "/..",
    ]
    seq_unapproved = iter(["/paste", *diff_lines, "/preview-paste"])
    # Ambil approval_id dari output preview, lalu coba apply sebelum di-approve.
    def scripted_input(_prompt: str) -> str:
        try:
            return next(seq_unapproved)
        except StopIteration:
            return "/exit"

    run_chatbot(loop=fake_loop, input_fn=scripted_input)
    out_preview = capsys.readouterr().out
    m = re.search(r"Approval id:\s*(\S+)", out_preview)
    assert m, f"Approval id tidak ditemukan pada output:\n{out_preview}"
    approval_id = m.group(1)

    answers_unapproved = iter([f"/apply-paste {approval_id}", "/exit"])
    run_chatbot(loop=fake_loop, input_fn=lambda _p: next(answers_unapproved))
    out_unapproved = capsys.readouterr().out
    assert "DITOLAK:" in out_unapproved
    assert target.read_text(encoding="utf-8") == "alpha\nbeta\n"

    # 3. Preview ulang, approve id baru, lalu /apply-paste menerapkan perubahan ke disk.
    answers_repreview = iter(["/preview-paste", "/exit"])
    run_chatbot(loop=fake_loop, input_fn=lambda _p: next(answers_repreview))
    out_repreview = capsys.readouterr().out
    m2 = re.search(r"Approval id:\s*(\S+)", out_repreview)
    assert m2, f"Approval id baru tidak ditemukan:\n{out_repreview}"
    approval_id_2 = m2.group(1)

    approvals.decide(approval_id_2, ApprovalStatus.APPROVED)
    answers_approved = iter([f"/apply-paste {approval_id_2}", "/exit"])
    run_chatbot(loop=fake_loop, input_fn=lambda _p: next(answers_approved))
    out_approved = capsys.readouterr().out
    assert "Berhasil menerapkan 1 berkas." in out_approved
    assert target.read_text(encoding="utf-8") == "alpha\nBETA\n"

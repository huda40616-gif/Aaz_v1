"""Parse, preview, dan terapkan unified diff dari teks paste secara fail-closed."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
MAX_DIFF_BYTES = 512 * 1024
MAX_FILES = 20


class PatchError(Exception):
    """Diff ditolak. Selalu fail-closed."""


class GuardLike(Protocol):
    """Antarmuka kompatibel dengan security.path_guard.WorkspaceGuard."""

    def resolve(
        self,
        requested_path: str,
        *,
        must_exist: bool = False,
        allow_root: bool = True,
    ) -> Path: ...


class ApprovalLike(Protocol):
    """Antarmuka yang diharapkan oleh apply_plan."""

    def consume_for_digest(self, approval_id: str, expected_digest: str) -> object: ...


Op = Literal["modify", "create", "delete"]


@dataclass(frozen=True)
class Hunk:
    old_start: int
    lines: tuple[str, ...]  # diawali ' ', '+', '-'


@dataclass(frozen=True)
class FilePatch:
    old_path: str | None
    new_path: str | None
    hunks: tuple[Hunk, ...]

    @property
    def op(self) -> Op:
        if self.old_path is None:
            return "create"
        if self.new_path is None:
            return "delete"
        return "modify"

    @property
    def target(self) -> str:
        target = self.new_path or self.old_path
        if not target:
            raise PatchError("path target kosong")
        return target


@dataclass
class FilePlan:
    rel_path: str
    op: Op
    abs_path: Path
    original_sha256: str | None
    new_content: str | None
    added: int
    removed: int


@dataclass
class PatchPlan:
    files: list[FilePlan] = field(default_factory=list)

    @property
    def digest(self) -> str:
        """Digest stabil untuk approval: mengikat plan ke isi yang akan ditulis."""
        h = hashlib.sha256()
        for f in sorted(self.files, key=lambda x: x.rel_path):
            h.update(f"{f.op}|{f.rel_path}|{f.original_sha256}|".encode("utf-8"))
            h.update((f.new_content or "").encode("utf-8"))
            h.update(b"\x00")
        return h.hexdigest()

    def summary(self) -> str:
        lines = [f"{len(self.files)} berkas akan diubah (digest {self.digest[:12]}):"]
        for f in self.files:
            lines.append(f"  [{f.op:6}] {f.rel_path}  +{f.added} -{f.removed}")
        return "\n".join(lines)


class ApprovalManagerAdapter:
    """Adapter tipis ke security.approval.ApprovalManager asli."""

    def __init__(self, manager: object, digests: dict[str, str]) -> None:
        self._manager = manager
        self._digests = digests

    def request_for_plan(self, plan: PatchPlan, *, task_id: str | None = None) -> str:
        req = self._manager.request(  # type: ignore[attr-defined]
            action=f"paste_patch:{plan.digest[:16]}"[:200],
            reason=plan.summary()[:2000],
            task_id=task_id,
            tool="paste_patch",
            fingerprint=plan.digest,
        )
        approval_id = str(req.id)
        self._digests[approval_id] = plan.digest
        return approval_id

    def consume_for_digest(self, approval_id: str, expected_digest: str) -> object:
        expected = self._digests.get(approval_id)
        if not expected or expected != expected_digest:
            raise PatchError("digest approval tidak cocok atau id tidak dikenal")
        try:
            return self._manager.consume(approval_id)  # type: ignore[attr-defined]
        except Exception as exc:
            raise PatchError(f"approval ditolak: {exc}") from exc


def _strip_prefix(path: str) -> str | None:
    path = path.split("\t", 1)[0].strip()
    if path == "/dev/null":
        return None
    if path.startswith(("a/", "b/")):
        path = path[2:]
    if not path or "\x00" in path:
        raise PatchError(f"path tidak valid: {path!r}")
    return path


def parse_unified_diff(text: str) -> list[FilePatch]:
    """Parse diff secara ketat. Format tak dikenal -> PatchError."""
    if len(text.encode("utf-8")) > MAX_DIFF_BYTES:
        raise PatchError("diff terlalu besar")

    lines = text.replace("\r\n", "\n").split("\n")
    files: list[FilePatch] = []
    i = 0

    while i < len(lines):
        if not lines[i].startswith("--- "):
            if lines[i].strip() == "":
                i += 1
                continue
            raise PatchError(f"baris di luar hunk: {lines[i]!r}")

        old = _strip_prefix(lines[i][4:])
        if i + 1 >= len(lines) or not lines[i + 1].startswith("+++ "):
            raise PatchError("header '+++' hilang")
        new = _strip_prefix(lines[i + 1][4:])
        if old is None and new is None:
            raise PatchError("diff tanpa berkas asal maupun tujuan")
        i += 2

        hunks: list[Hunk] = []
        while i < len(lines) and not lines[i].startswith("--- "):
            m = HUNK_RE.match(lines[i])
            if not m:
                if lines[i] == "":
                    i += 1
                    continue
                raise PatchError(f"header hunk rusak: {lines[i]!r}")
            old_start = int(m.group(1))
            old_len = int(m.group(2) or 1)
            new_len = int(m.group(4) or 1)
            i += 1

            body: list[str] = []
            o = n = 0
            while o < old_len or n < new_len:
                if i >= len(lines):
                    raise PatchError("hunk terpotong")
                line = lines[i]
                tag = line[:1]
                if tag == " " or line == "":
                    if line == "" and o >= old_len and n >= new_len:
                        break
                    body.append(" " + line[1:])
                    o += 1
                    n += 1
                elif tag == "-":
                    body.append(line)
                    o += 1
                elif tag == "+":
                    body.append(line)
                    n += 1
                elif line.startswith("\\"):
                    pass
                else:
                    raise PatchError(f"baris hunk tak dikenal: {line!r}")
                i += 1
                if o > old_len or n > new_len:
                    raise PatchError("jumlah baris hunk tidak sesuai header")

            hunks.append(Hunk(old_start, tuple(body)))

        if not hunks and old is not None and new is not None:
            raise PatchError(f"tidak ada hunk untuk {new}")
        files.append(FilePatch(old, new, tuple(hunks)))

        if len(files) > MAX_FILES:
            raise PatchError("terlalu banyak berkas dalam satu diff")

    if not files:
        raise PatchError("tidak ada diff yang ditemukan")
    return files


def _apply_hunks(original: list[str], hunks: tuple[Hunk, ...], rel: str) -> list[str]:
    """Terapkan hunk; konteks dan hapus harus cocok persis dengan isi asli."""
    out: list[str] = []
    cursor = 0
    for h in hunks:
        start = max(h.old_start - 1, 0) if h.old_start else 0
        if start < cursor:
            raise PatchError(f"hunk tumpang tindih di {rel}")
        out.extend(original[cursor:start])
        pos = start
        for line in h.lines:
            tag, text = line[:1], line[1:]
            if tag in (" ", "-"):
                if pos >= len(original) or original[pos] != text:
                    raise PatchError(f"konteks tidak cocok di {rel} baris {pos + 1}")
                pos += 1
                if tag == " ":
                    out.append(text)
            else:
                out.append(text)
        cursor = pos
    out.extend(original[cursor:])
    return out


def _count(lines: tuple[str, ...]) -> tuple[int, int]:
    added = sum(1 for line in lines if line.startswith("+"))
    removed = sum(1 for line in lines if line.startswith("-"))
    return added, removed


def build_plan(patches: list[FilePatch], guard: GuardLike) -> PatchPlan:
    """Validasi path dan konteks, lalu bangun plan. Tidak menulis apa pun."""
    plan = PatchPlan()
    seen: set[str] = set()

    for fp in patches:
        rel = fp.target
        if rel in seen:
            raise PatchError(f"berkas muncul dua kali: {rel}")
        seen.add(rel)

        try:
            abs_path = guard.resolve(rel, must_exist=False, allow_root=False)
        except Exception as exc:
            raise PatchError(f"path ditolak oleh WorkspaceGuard: {rel}") from exc

        added, removed = _count(tuple(l for h in fp.hunks for l in h.lines))

        if fp.op == "create":
            if abs_path.exists() or abs_path.is_symlink():
                raise PatchError(f"berkas sudah ada: {rel}")
            original: list[str] = []
            sha = None
        else:
            if abs_path.is_symlink() or not abs_path.is_file():
                raise PatchError(f"berkas tidak ada: {rel}")
            raw = abs_path.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            original = raw.decode("utf-8").split("\n")
            if original and original[-1] == "":
                original.pop()

        if fp.op == "delete":
            new_content = None
        else:
            new_lines = _apply_hunks(original, fp.hunks, rel)
            new_content = "\n".join(new_lines) + ("\n" if new_lines else "")

        plan.files.append(
            FilePlan(
                rel_path=rel,
                op=fp.op,
                abs_path=abs_path,
                original_sha256=sha,
                new_content=new_content,
                added=added,
                removed=removed,
            )
        )
    return plan


def _revalidate_plan(plan: PatchPlan, guard: GuardLike) -> None:
    """Pastikan kondisi berkas tidak berubah sejak preview."""
    for f in plan.files:
        try:
            current = guard.resolve(f.rel_path, must_exist=False, allow_root=False)
        except Exception as exc:
            raise PatchError(f"path ditolak oleh WorkspaceGuard saat apply: {f.rel_path}") from exc

        if current != f.abs_path or current.is_symlink():
            raise PatchError(f"path berubah saat apply: {f.rel_path}")

        if f.op == "create":
            if current.exists():
                raise PatchError(f"berkas muncul sejak preview: {f.rel_path}")
        else:
            if not current.is_file():
                raise PatchError(f"berkas hilang sejak preview: {f.rel_path}")
            sha = hashlib.sha256(current.read_bytes()).hexdigest()
            if sha != f.original_sha256:
                raise PatchError(f"berkas berubah sejak preview: {f.rel_path}")


def apply_plan(
    plan: PatchPlan,
    guard: GuardLike,
    approvals: ApprovalLike,
    approval_id: str,
) -> None:
    """Validasi ulang sebelum consume, lalu tulis atomik."""
    _revalidate_plan(plan, guard)
    approvals.consume_for_digest(approval_id, plan.digest)
    _revalidate_plan(plan, guard)

    for f in plan.files:
        if f.op == "delete":
            f.abs_path.unlink()
            continue
        f.abs_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(f.abs_path, f.new_content or "")


def _atomic_write(target: Path, content: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".aaz-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

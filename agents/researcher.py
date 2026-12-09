"""Researcher read-only untuk sumber lokal yang diizinkan.

Researcher tidak memiliki akses shell, tidak menulis file, tidak mengakses
jaringan, dan tidak membaca lokasi di luar root penelitian. Akses dibatasi
oleh kombinasi allowlist root/sumber, denylist nama sensitif, batas ukuran,
deteksi kredensial, dan redaksi output. Seluruh isi sumber ditandai sebagai
data tidak tepercaya.
"""

import os
import re
import stat
from pathlib import Path
from typing import Iterable

from agents.models import ResearchFinding, ResearchResult
from security.path_guard import PathGuardError, WorkspaceGuard
from security.redaction import (
    contains_secret,
    looks_high_entropy,
    redact_text,
)


MAX_SOURCES = 5
MAX_SOURCE_BYTES = 64 * 1024
MAX_EXCERPT_CHARS = 600
MAX_TOTAL_EXCERPT_BYTES = 8 * 1024
_TEXT_SUFFIXES = {".txt", ".md", ".rst", ".json", ".log"}
_SENSITIVE_NAMES = {
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "freellmapi-secret-plan.json",
    "credentials.json",
    "secrets.json",
    "service.json",
    "id_rsa",
    "id_ed25519",
}
_SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}
_SENSITIVE_PARTS = {
    ".git",
    ".ssh",
    ".gnupg",
    ".config",
    "credentials",
    "secrets",
    "node_modules",
    "__pycache__",
    "models",
}
_SENSITIVE_NAME_TOKEN = re.compile(
    r"(?i)(?:secret|password|passwd|credential|api[_-]?key|apikey|"
    r"private[_-]?key|auth[_-]?token)"
)
_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?im)^\s*[\"']?[A-Za-z0-9_.-]*"
    r"(?:TOKEN|SECRET|PASSWORD|PASSWD|API[_-]?KEY|APIKEY|"
    r"PRIVATE[_-]?KEY|CREDENTIAL)[A-Za-z0-9_.-]*[\"']?\s*[:=]\s*\S+"
)
_TOKEN_CANDIDATE = re.compile(r"[A-Za-z0-9_+/=.-]{32,}")


class ResearchError(ValueError):
    """Sumber penelitian tidak aman atau tidak dapat dibaca."""


def _is_sensitive(path: Path, root: Path) -> bool:
    name = path.name.lower()

    if name in _SENSITIVE_NAMES or name.startswith(".env"):
        return True
    if path.suffix.lower() in _SENSITIVE_SUFFIXES:
        return True
    if _SENSITIVE_NAME_TOKEN.search(name):
        return True

    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return True

    lowered = {part.lower() for part in parts}
    return bool(lowered & _SENSITIVE_PARTS)


def _looks_sensitive_content(text: str) -> bool:
    """Deteksi gabungan: pola kredensial, assignment, dan entropi token."""
    if contains_secret(text):
        return True

    if _SENSITIVE_ASSIGNMENT.search(text):
        return True

    for match in _TOKEN_CANDIDATE.finditer(text):
        if looks_high_entropy(match.group(0)):
            return True

    return False


def _iter_text_files(
    root: Path,
    guard: WorkspaceGuard,
    *,
    limit: int,
) -> Iterable[Path]:
    seen = 0

    try:
        candidates = sorted(root.rglob("*"))
    except OSError:
        return

    for candidate in candidates:
        if seen >= limit:
            break
        try:
            if not candidate.is_file():
                continue
            if candidate.suffix.lower() not in _TEXT_SUFFIXES:
                continue
            if _is_sensitive(candidate, guard.root):
                continue
            resolved = guard.resolve(str(candidate), must_exist=True)
        except (OSError, PathGuardError):
            continue
        if _is_sensitive(resolved, guard.root):
            continue
        if not resolved.is_file():
            continue
        seen += 1
        yield resolved


def _select_excerpt(text: str, question: str) -> str:
    lowered = text.lower()
    tokens = [
        token.strip(".,:;!?()[]{}\"'")
        for token in question.lower().split()
        if len(token.strip(".,:;!?()[]{}\"'")) >= 4
    ]

    for token in tokens[:8]:
        index = lowered.find(token)
        if index >= 0:
            start = max(0, index - 120)
            end = min(len(text), index + MAX_EXCERPT_CHARS)
            return text[start:end].strip()

    return text[:MAX_EXCERPT_CHARS].strip()


class Researcher:
    """Mengumpulkan kutipan dari sumber lokal terbatas dan teredaksi."""

    def __init__(
        self,
        root: Path | str,
        *,
        max_sources: int = MAX_SOURCES,
        max_source_bytes: int = MAX_SOURCE_BYTES,
        allowed_sources: list[str] | None = None,
    ) -> None:
        try:
            self.guard = WorkspaceGuard(root)
        except PathGuardError as exc:
            raise ValueError(str(exc)) from None

        self.root = self.guard.root

        if not 1 <= max_sources <= MAX_SOURCES:
            raise ValueError("max_sources Researcher tidak valid.")
        if not 128 <= max_source_bytes <= MAX_SOURCE_BYTES:
            raise ValueError("max_source_bytes Researcher tidak valid.")

        self.max_sources = max_sources
        self.max_source_bytes = max_source_bytes
        self.allowed_sources = (
            [str(item) for item in allowed_sources]
            if allowed_sources is not None
            else None
        )

    def _allowed(self, candidate: Path) -> bool:
        if self.allowed_sources is None:
            return True

        try:
            relative = candidate.relative_to(self.root).as_posix()
        except ValueError:
            return False

        for allowed in self.allowed_sources:
            normalized = allowed.strip().lstrip("./")
            if relative == normalized or relative.startswith(normalized + "/"):
                return True
        return False

    def _read_text(self, candidate: Path) -> str:
        with self.guard.open_read(str(candidate)) as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ResearchError("Sumber bukan file regular.")
            if info.st_size > self.max_source_bytes:
                raise ResearchError("Sumber melebihi batas ukuran.")
            payload = file.read(self.max_source_bytes + 1)

        if len(payload) > self.max_source_bytes:
            raise ResearchError("Sumber melebihi batas ukuran.")

        try:
            return payload.decode("utf-8")
        except UnicodeDecodeError:
            raise ResearchError("Sumber bukan UTF-8 valid.") from None

    def research(
        self,
        question: str,
        sources: list[str] | None = None,
    ) -> ResearchResult:
        if not isinstance(question, str) or not question.strip():
            return ResearchResult(
                status="FAIL",
                error="Pertanyaan penelitian tidak valid.",
            )

        # Jangan memakai pertanyaan yang memuat kredensial sebagai token
        # pencarian; pertanyaan juga tidak pernah ditulis ke findings.
        safe_question = (
            "" if contains_secret(question) else question
        )

        candidates: list[Path] = []
        errors: list[str] = []

        if sources:
            for source in sources[: self.max_sources]:
                if not isinstance(source, str) or not source.strip():
                    errors.append("Sumber tidak valid.")
                    continue
                try:
                    candidate = self.guard.resolve(
                        source,
                        must_exist=True,
                    )
                except PathGuardError:
                    errors.append("Sumber ditolak: berada di luar root.")
                    continue
                if not self._allowed(candidate):
                    errors.append("Sumber ditolak: tidak ada di allowlist.")
                    continue
                if _is_sensitive(candidate, self.root):
                    errors.append("Sumber sensitif ditolak.")
                    continue
                if candidate.is_dir():
                    candidates.extend(
                        _iter_text_files(
                            candidate,
                            self.guard,
                            limit=self.max_sources,
                        )
                    )
                elif candidate.is_file():
                    candidates.append(candidate)
                else:
                    errors.append("Sumber bukan file atau folder.")
        else:
            scan_root = self.root

            if self.allowed_sources is not None:
                for allowed in self.allowed_sources[: self.max_sources]:
                    try:
                        candidate = self.guard.resolve(
                            allowed,
                            must_exist=True,
                        )
                    except PathGuardError:
                        continue
                    if _is_sensitive(candidate, self.root):
                        continue
                    if candidate.is_dir():
                        candidates.extend(
                            _iter_text_files(
                                candidate,
                                self.guard,
                                limit=self.max_sources,
                            )
                        )
                    elif candidate.is_file():
                        candidates.append(candidate)
            else:
                candidates.extend(
                    _iter_text_files(
                        scan_root,
                        self.guard,
                        limit=self.max_sources,
                    )
                )

        unique: list[Path] = []
        seen: set[Path] = set()
        for candidate in candidates:
            try:
                candidate = self.guard.resolve(
                    str(candidate),
                    must_exist=True,
                )
            except PathGuardError:
                continue
            if not self._allowed(candidate):
                continue
            if candidate in seen:
                continue
            seen.add(candidate)
            unique.append(candidate)

        findings: list[ResearchFinding] = []
        scanned: list[str] = []
        total_bytes = 0

        for candidate in unique[: self.max_sources]:
            try:
                if not self._allowed(candidate):
                    continue
                if _is_sensitive(candidate, self.root):
                    continue
                if not candidate.is_file():
                    continue

                text = self._read_text(candidate)
            except (PathGuardError, OSError, ResearchError):
                errors.append("Sumber tidak dapat dibaca sebagai UTF-8.")
                continue

            scanned.append(str(candidate.relative_to(self.root)))

            # Konten eksternal dianggap untrusted. Jika terdeteksi memuat
            # kredensial, sumber dilewati dan isinya tidak pernah dikutip.
            if _looks_sensitive_content(text):
                errors.append(
                    "Sumber memuat indikasi kredensial dan dilewati."
                )
                continue

            excerpt = _select_excerpt(text, safe_question)

            if not excerpt:
                continue

            # Lapisan terakhir: redaksi selalu diterapkan pada output,
            # termasuk bila deteksi pola tidak menemukan apa pun.
            excerpt = redact_text(
                excerpt,
                max_string=MAX_EXCERPT_CHARS,
            )

            if not excerpt or excerpt == "[REDACTED]":
                errors.append("Kutipan dilewati setelah redaksi.")
                continue

            excerpt_bytes = len(excerpt.encode("utf-8"))

            if total_bytes + excerpt_bytes > MAX_TOTAL_EXCERPT_BYTES:
                errors.append("Batas total keluaran penelitian tercapai.")
                break

            total_bytes += excerpt_bytes

            findings.append(
                ResearchFinding(
                    source=str(candidate.relative_to(self.root)),
                    excerpt=excerpt,
                    untrusted=True,
                )
            )

        if findings:
            status = "PASS"
        elif errors:
            status = "FAIL"
        else:
            status = "NOT_RUN"

        return ResearchResult(
            status=status,
            findings=findings,
            scanned_sources=scanned,
            error="; ".join(errors[:5]) if errors else None,
        )

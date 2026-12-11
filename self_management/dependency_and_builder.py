"""Dependency Manager, Auto Builder, Auto Installer, dan Test Engine aman untuk AAZ v2."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


ALLOWED_PIP_PACKAGES = frozenset({
    "pytest",
    "requests",
    "httpx",
    "uvicorn",
    "fastapi",
})


@dataclass(frozen=True, slots=True)
class CommandOutcome:
    success: bool
    return_code: int
    stdout: str
    stderr: str


class DependencyManager:
    """Memeriksa dependensi Python yang dibutuhkan secara aman (tanpa biaya berbayar)."""

    @staticmethod
    def is_module_available(module_name: str) -> bool:
        return importlib.util.find_spec(module_name) is not None

    def missing_modules(self, required: Sequence[str]) -> list[str]:
        return [mod for mod in required if not self.is_module_available(mod)]


class AutoInstaller:
    """Instalasi paket Python dari daftar allowlist gratis menggunakan sys.executable -m pip."""

    def __init__(self, *, allow_network: bool = False) -> None:
        self.allow_network = allow_network

    def install_safe_package(self, package_name: str, *, timeout_sec: int = 60) -> CommandOutcome:
        clean = package_name.strip().lower()
        if clean not in ALLOWED_PIP_PACKAGES:
            return CommandOutcome(
                success=False,
                return_code=1,
                stdout="",
                stderr=f"Paket '{clean}' tidak ada di allowlist instalasi otomatis aman.",
            )
        if not self.allow_network:
            return CommandOutcome(
                success=False,
                return_code=1,
                stdout="",
                stderr="Instalasi paket jaringan dinonaktifkan pada mode offline.",
            )
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-input", clean],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            shell=False,
            check=False,
        )
        return CommandOutcome(
            success=proc.returncode == 0,
            return_code=proc.returncode,
            stdout=proc.stdout[-2000:],
            stderr=proc.stderr[-2000:],
        )


class TestEngine:
    """Menjalankan pengujian unittest / pytest atau pemeriksaan sintaks Python pada working copy."""

    def run_python_syntax_check(self, target_file: Path, *, timeout_sec: int = 30) -> CommandOutcome:
        proc = subprocess.run(
            [sys.executable, "-m", "py_compile", str(target_file)],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            shell=False,
            check=False,
        )
        return CommandOutcome(
            success=proc.returncode == 0,
            return_code=proc.returncode,
            stdout=proc.stdout[-2000:],
            stderr=proc.stderr[-2000:],
        )

    def run_unittest(
        self,
        cwd: Path,
        test_targets: Sequence[str],
        *,
        timeout_sec: int = 120,
    ) -> CommandOutcome:
        if not test_targets:
            return CommandOutcome(success=True, return_code=0, stdout="No test targets", stderr="")
        cmd = [sys.executable, "-m", "unittest", *test_targets, "-v"]
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            shell=False,
            check=False,
        )
        return CommandOutcome(
            success=proc.returncode == 0,
            return_code=proc.returncode,
            stdout=proc.stdout[-4000:],
            stderr=proc.stderr[-4000:],
        )


class AutoBuilder:
    """Menjalankan build APK Gradle debug atau preflight Gradle saat tersedia."""

    def assemble_debug_apk(self, project_root: Path, *, timeout_sec: int = 300) -> CommandOutcome:
        gradlew = project_root / "gradlew"
        gradle_cmd = str(gradlew) if gradlew.is_file() else shutil.which("gradle")
        if not gradle_cmd:
            return CommandOutcome(
                success=False,
                return_code=1,
                stdout="",
                stderr="Gradle wrapper atau biner gradle tidak tersedia.",
            )
        proc = subprocess.run(
            [gradle_cmd, ":app:assembleDebug", "--no-daemon", "--console=plain"],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            shell=False,
            check=False,
        )
        return CommandOutcome(
            success=proc.returncode == 0,
            return_code=proc.returncode,
            stdout=proc.stdout[-4000:],
            stderr=proc.stderr[-4000:],
        )

#!/data/data/com.termux/files/usr/bin/python3
"""Start script for Agentic AI Zero on Termux.

Usage:
    cd ~/agentic-ai-zero && ./start.sh

or directly:
    ./start.sh  (from within the agentic-ai-zero directory)
"""

import sys
import os
import signal
import subprocess
from pathlib import Path

# ---------------------------------------------------------------------------
# Project directory determination
# ---------------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent

if not PROJECT_DIR.is_dir():
    print("❌ Error: Cannot determine project directory.", file=sys.stderr)
    sys.exit(1)

# Allow override via environment for flexibility
if os.getenv("AAZ_PROJECT_DIR"):
    PROJECT_DIR = Path(os.getenv("AAZ_PROJECT_DIR")).resolve()

# ---------------------------------------------------------------------------
# Python availability and version check
# ---------------------------------------------------------------------------
PYTHON = sys.executable
if not PYTHON:
    print("❌ Error: Python executable not found.", file=sys.stderr)
    sys.exit(1)

python_version = sys.version_info
if python_version < (3, 11):
    print(
        f"❌ Error: Python >= 3.11 required (found {python_version.major}."
        f"{python_version.minor}).",
        file=sys.stderr,
    )
    sys.exit(1)

# ---------------------------------------------------------------------------
# Basic dependency check (runtime package import)
# ---------------------------------------------------------------------------
def check_python_import(module_name: str, error_msg: str) -> bool:
    """Try importing a module; return True if successful."""
    try:
        __import__(module_name)
        return True
    except ImportError:
        return False

# Check core runtime modules
core_modules = ["runtime.config", "runtime.llm_client", "providers.factory"]
missing_modules = []
for mod in core_modules:
    if not check_python_import(mod, f"Missing {mod}"):
        missing_modules.append(mod)

if missing_modules:
    print(
        "⚠️  Peringatan: Modul berikut tidak dapat diimport (fungsi mungkin "
        "terbatas):",
        file=sys.stderr,
    )
    for m in missing_modules:
        print(f"   - {m}", file=sys.stderr)

# ---------------------------------------------------------------------------
# Configuration check
# ---------------------------------------------------------------------------
def load_settings():
    """Load and return settings, with graceful degradation."""
    sys.path.insert(0, str(PROJECT_DIR))
    from runtime.config import load_settings as _load_settings
    try:
        return _load_settings()
    except Exception as exc:
        print(f"⚠️  Konfigurasi error: {exc}", file=sys.stderr)
        # Return minimal default so we can still check provider
        from runtime.config import Settings
        return Settings()

settings = load_settings()

# ---------------------------------------------------------------------------
# Backend AI check
# ---------------------------------------------------------------------------
provider = settings.provider
model = getattr(settings, "model", "auto") or os.getenv("AAZ_MODEL", "auto")

# Determine API URL based on provider
if provider == "freellmapi":
    api_url = os.getenv("AAZ_BASE_URL", "http://127.0.0.1:3001/v1").rstrip("/")
    api_key = os.getenv("FREELLMAPI_API_KEY")
    backend_ok = bool(api_key) and api_url
elif provider == "llama_cpp":
    api_url = os.getenv("LLAMA_CPP_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
    # For llama_cpp we check if the endpoint is reachable via a quick probe
    import http.client
    try:
        host, port, path = api_url.rsplit("/", 2) if "/" in api_url else (api_url, 80, "")
        conn = http.client.HTTPConnection(host, int(port), timeout=5)
        conn.request("GET", path or "/")
        response = conn.getresponse()
        backend_ok = 200 <= response.status < 300
        conn.close()
    except Exception:
        backend_ok = False
else:
    backend_ok = False
    api_url = "unknown"

# ---------------------------------------------------------------------------
# Startup status display
# ---------------------------------------------------------------------------
APP_NAME = "Agentic AI Zero"
APP_VERSION = "0.1.0"

def show_status():
    """Display startup status to the user."""
    print("=" * 42)
    print(f"          {APP_NAME}")
    print(f"          Versi {APP_VERSION}")
    print("=" * 42)
    print()
    print("=== STATUS RUNTIME ===")
    print(f"Python    : {python_version.major}.{python_version.minor}.{python_version.micro}")
    print(f"Provider  : {provider}")
    print(f"Model     : {model}")
    print(f"API URL   : {api_url}")
    print(f"Workspace : {PROJECT_DIR / 'workspace'}")
    print()
    print("=== STATUS BACKEND AI ===")
    if backend_ok:
        print("✅  Backend AI: Tersedia dan responsif")
    else:
        print("⚠️  Backend AI: Tidak tersedia (offline mode)")
        if provider == "freellmapi":
            print("   - Pastikan FREELLMAPI_API_KEY sudah di-set")
        elif provider == "llama_cpp":
            print("   - Pastikan llama-server berjalan di http://127.0.0.1:8080")
    print()
    print("=== PETA NAVIGASI ===")
    print("Ketik /help untuk melihat perintah yang tersedia")
    print("Ketik /exit atau exit untuk keluar")
    print()

# ---------------------------------------------------------------------------
# Graceful shutdown handling
# ---------------------------------------------------------------------------
def signal_handler(signum, frame):
    print("\n👋 Sampai jumpa!")
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# ---------------------------------------------------------------------------
# Launch the application
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    show_status()

    # Launch the runtime CLI in a subprocess so we can cleanly exit
    # when the user types /exit or sends Ctrl+C
    try:
        result = subprocess.run(
            [PYTHON, "-m", "runtime.cli"],
            cwd=PROJECT_DIR,
            timeout=0,  # No timeout - runs until user exits
        )
    except KeyboardInterrupt:
        print("\n👋 Sampai jumpa!")
    except Exception as e:
        print(f"❌ Error menjalankan runtime: {e}", file=sys.stderr)
        sys.exit(1)

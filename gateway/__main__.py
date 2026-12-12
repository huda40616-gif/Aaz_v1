"""Jalankan gateway: python -m gateway --port 3002

Token wajib dari environment AAZ_GATEWAY_TOKEN. Database default
``~/.aaz/gateway.db`` (di luar repo), workspace tulis default
``~/.aaz/workspace``. Keduanya bisa diubah lewat argumen/env.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from gateway.server import GatewayServer
from gateway.service import AazCoreService
from gateway.store import GatewayStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gateway", description="AAZ Secure Runtime Gateway v1")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3002)
    parser.add_argument("--db", default=os.environ.get(
        "AAZ_GATEWAY_DB", str(Path.home() / ".aaz" / "gateway.db")))
    parser.add_argument("--workspace", default=os.environ.get(
        "AAZ_GATEWAY_WORKSPACE", str(Path.home() / ".aaz" / "workspace")))
    args = parser.parse_args(argv)
    store = GatewayStore(args.db)
    service = AazCoreService(store, workspace_root=args.workspace)
    try:
        server = GatewayServer(service, host=args.host, port=args.port)
    except ValueError as exc:
        print(f"Gateway tidak start: {exc}", file=sys.stderr)
        print("Setel token lokal, contoh: export AAZ_GATEWAY_TOKEN=$(python3 -c "
              "'import secrets; print(secrets.token_urlsafe(32))')", file=sys.stderr)
        return 2
    port = server.start_background()
    print(f"AAZ Gateway v1 mendengarkan http://{args.host}:{port}/v1 (loopback, token wajib)")
    try:
        threading_event_wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        store.close()
    return 0


def threading_event_wait() -> None:
    import threading

    threading.Event().wait()


if __name__ == "__main__":
    raise SystemExit(main())

"""One-command launcher for the Health Intelligence Platform synthetic vertical slice + /ui & /admin."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "checks"))
from _paths import ensure_paths  # noqa: E402

ensure_paths()

import uvicorn  # noqa: E402
from runtime_wiring.bootstrap import create_asgi_app  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Health Intelligence Platform synthetic ASGI server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--check", action="store_true", help="Build & verify ASGI app without binding network port")
    args = parser.parse_args(argv)

    app = create_asgi_app()
    if args.check:
        print(f"ASGI APP READY: {app.title} ({len(app.routes)} routes)")
        return 0
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

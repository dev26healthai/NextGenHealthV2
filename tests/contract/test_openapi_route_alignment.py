"""OpenAPI Route Alignment Tests ensuring zero undocumented endpoints (ARC-19)."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

from fastapi.routing import APIRoute

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from runtime_wiring.bootstrap import create_asgi_app


def _normalize_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{param}", path)


class TestOpenApiRouteAlignment(unittest.TestCase):
    def test_every_registered_api_route_exists_in_openapi_contract(self) -> None:
        openapi = json.loads((REPO_ROOT / "contracts" / "openapi.json").read_text(encoding="utf-8"))
        spec_ops: set[tuple[str, str]] = set()
        for path, methods in openapi["paths"].items():
            for method in methods:
                spec_ops.add((method.upper(), _normalize_path(path)))

        app = create_asgi_app()
        registered: list[tuple[str, str]] = []
        for route in app.routes:
            if not isinstance(route, APIRoute):
                continue
            if route.path == "/healthz" or route.path.startswith("/openapi") or route.path.startswith("/docs"):
                continue
            for method in route.methods or set():
                if method in {"HEAD", "OPTIONS"}:
                    continue
                registered.append((method.upper(), _normalize_path(route.path)))

        self.assertGreater(len(registered), 30)
        for op in registered:
            self.assertIn(op, spec_ops, f"Undocumented API route outside contracts/openapi.json: {op}")


if __name__ == "__main__":
    unittest.main()

"""Zero-Drift OpenAPI 3.1.0 Spec Synchronizer & Conformance Checker (Blueprint v1.6 ARC-19)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from api_contracts.schemas import ProviderWebhookBody
from entitlement_contracts.models import ProblemDetail
from runtime_wiring.bootstrap import create_asgi_app

PROBLEM_ERROR_RESPONSES: dict[str, str] = {
    "401": "Unauthenticated",
    "403": "Policy, consent, or clinical gate denied",
    "409": "Idempotency, generation, or revision conflict",
    "422": "Request schema validation or unmapped product error",
    "503": "Safe unavailable / circuit breaker open",
}


def _problem_ref_entry(description: str) -> dict[str, Any]:
    return {
        "description": description,
        "content": {
            "application/problem+json": {
                "schema": {"$ref": "#/components/schemas/Problem"},
            }
        },
    }


def build_expected_openapi(spec_path: Path | None = None) -> dict[str, Any]:
    """Build deterministic OpenAPI 3.1.0 document directly from the live FastAPI app."""
    target_path = spec_path or (REPO_ROOT / "contracts" / "openapi.json")
    existing = json.loads(target_path.read_text(encoding="utf-8"))
    existing_paths = existing.get("paths", {})

    app = create_asgi_app()
    live = app.openapi()
    live_paths = live.get("paths", {})

    merged_paths: dict[str, dict[str, Any]] = {}
    for path in sorted(k for k in live_paths if k != "/healthz"):
        live_item = live_paths[path]
        prev_item = existing_paths.get(path, {})
        out_item: dict[str, Any] = {}
        for method in sorted(live_item):
            live_op = live_item[method]
            prev_op = prev_item.get(method, {})
            origin_status = prev_op.get("x-blueprint-origin-status") or prev_op.get(
                "x-contract-status", "INVENTORY_ONLY_FIELD_MAPPING_PENDING"
            )
            op_entry: dict[str, Any] = {
                "summary": prev_op.get("summary") or live_op.get("summary", ""),
                "operationId": live_op["operationId"],
                "x-contract-status": "IMPLEMENTED_TYPED_SYNTHETIC",
                "x-blueprint-origin-status": origin_status,
            }
            if "parameters" in live_op:
                op_entry["parameters"] = live_op["parameters"]
            if "requestBody" in live_op:
                op_entry["requestBody"] = live_op["requestBody"]

            responses: dict[str, Any] = {
                "200": live_op["responses"]["200"],
            }
            for code, desc in PROBLEM_ERROR_RESPONSES.items():
                responses[code] = _problem_ref_entry(desc)
            op_entry["responses"] = responses
            out_item[method] = op_entry
        merged_paths[path] = out_item

    schemas = dict(live.get("components", {}).get("schemas", {}))
    schemas.pop("HTTPValidationError", None)
    schemas.pop("ValidationError", None)
    schemas["Problem"] = ProblemDetail.model_json_schema(ref_template="#/components/schemas/{model}")
    schemas["ProviderWebhookBody"] = ProviderWebhookBody.model_json_schema(
        ref_template="#/components/schemas/{model}"
    )

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Health Intelligence Platform API",
            "version": "1.6.0-synthetic",
            "description": (
                "Blueprint v1.6 Ch. 53 canonical endpoint catalog "
                "(65 typed synthetic operations derived directly from FastAPI/Pydantic contracts; ARC-19)."
            ),
        },
        "paths": merged_paths,
        "components": {
            "schemas": {name: schemas[name] for name in sorted(schemas)},
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Synchronize or verify contracts/openapi.json against live ASGI app.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Regenerate contracts/openapi.json from live app.")
    mode.add_argument("--check", action="store_true", help="Fail if contracts/openapi.json drifts from live app.")
    args = parser.parse_args(argv)

    spec_path = REPO_ROOT / "contracts" / "openapi.json"
    expected = build_expected_openapi(spec_path)
    expected_text = json.dumps(expected, indent=2, sort_keys=False) + "\n"

    if args.write:
        spec_path.write_text(expected_text, encoding="utf-8")
        op_count = sum(len(ms) for ms in expected["paths"].values())
        schema_count = len(expected["components"]["schemas"])
        print(f"OPENAPI SYNCED: {op_count} operations, {schema_count} component schemas -> {spec_path.name}")
        return 0

    current = json.loads(spec_path.read_text(encoding="utf-8"))
    if current != expected:
        print("OPENAPI DRIFT DETECTED: contracts/openapi.json differs from live FastAPI schemas.", file=sys.stderr)
        return 1
    op_count = sum(len(ms) for ms in expected["paths"].values())
    schema_count = len(expected["components"]["schemas"])
    print(f"OPENAPI CONFORMANCE PASSED: 0 drift ({op_count} operations, {schema_count} component schemas).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

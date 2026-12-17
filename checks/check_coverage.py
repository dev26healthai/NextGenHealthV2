"""Stdlib trace + bytecode-linetable Code Coverage Verifier (minimum 85.0% overall and on critical modules)."""

from __future__ import annotations

import dis
import sys
import threading
import trace
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MIN_OVERALL_COVERAGE = 85.0
MIN_CRITICAL_COVERAGE = 85.0

CRITICAL_MODULES = (
    "platform/policy-engine/policy_engine/evaluator.py",
    "platform/consent/consent_service/service.py",
    "clinical/independent-safety/safety_guard/guard.py",
    "intelligence/biological-baseline/baseline_engine/model.py",
)


def _bytecode_executable_lines(py_path: Path) -> set[int]:
    """Return exact line numbers emitted by Python 3.13 bytecode for the file (matches sys.settrace / trace)."""
    source = py_path.read_text(encoding="utf-8")
    code = compile(source, str(py_path), "exec")
    lines: set[int] = set()

    def walk_code(co: types.CodeType) -> None:
        for _offset, lineno in dis.findlinestarts(co):
            if lineno is not None and lineno > 0:
                lines.add(lineno)
        for const in co.co_consts:
            if isinstance(const, types.CodeType):
                # Skip Protocol method ellipsis-only code objects
                if len(const.co_code) <= 4 and const.co_consts == (None,):
                    continue
                walk_code(const)

    walk_code(code)
    return lines


def _discover_and_run() -> unittest.TestResult:
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(REPO_ROOT / "tests"),
        top_level_dir=str(REPO_ROOT),
    )
    runner = unittest.TextTestRunner(verbosity=0)
    return runner.run(suite)


def run_coverage(min_overall: float = MIN_OVERALL_COVERAGE) -> tuple[float, dict[str, tuple[int, int, float]], list[str]]:
    tracer = trace.Trace(count=True, trace=False)
    threading.settrace(tracer.globaltrace)
    try:
        test_result = tracer.runfunc(_discover_and_run)
    finally:
        threading.settrace(None)
    if not test_result.wasSuccessful():
        return 0.0, {}, ["Unit test suite failed during coverage measurement."]

    results = tracer.results()
    hit_by_file: dict[Path, set[int]] = {}
    for (filename, lineno), count in results.counts.items():
        if count > 0:
            p = Path(filename).resolve()
            hit_by_file.setdefault(p, set()).add(lineno)

    per_file: dict[str, tuple[int, int, float]] = {}
    total_exec = 0
    total_hit = 0
    failures: list[str] = []

    for py_file in sorted(REPO_ROOT.rglob("*.py")):
        rel = py_file.relative_to(REPO_ROOT).as_posix()
        if rel.startswith(("tests/", "checks/")) or py_file.name == "__init__.py":
            continue
        exec_set = _bytecode_executable_lines(py_file)
        if not exec_set:
            continue
        hits = hit_by_file.get(py_file.resolve(), set()).intersection(exec_set)
        pct = round((len(hits) / len(exec_set)) * 100.0, 2)
        per_file[rel] = (len(hits), len(exec_set), pct)
        total_hit += len(hits)
        total_exec += len(exec_set)
        if rel in CRITICAL_MODULES and pct < MIN_CRITICAL_COVERAGE:
            failures.append(f"Critical module {rel} coverage {pct:.2f}% < {MIN_CRITICAL_COVERAGE:.1f}%")

    overall = round((total_hit / total_exec) * 100.0, 2) if total_exec > 0 else 0.0
    if overall < min_overall:
        failures.append(f"Overall coverage {overall:.2f}% < {min_overall:.1f}%")

    return overall, per_file, failures


def main() -> int:
    overall, per_file, failures = run_coverage()
    print("=== MODULE BYTECODE-LINE COVERAGE REPORT ===")
    for rel, (hits, total, pct) in sorted(per_file.items()):
        print(f"  {pct:6.2f}%  ({hits:3d}/{total:3d})  {rel}")
    print(f"=== OVERALL COVERAGE: {overall:.2f}% ===")
    if failures:
        print("COVERAGE THRESHOLD FAILED:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

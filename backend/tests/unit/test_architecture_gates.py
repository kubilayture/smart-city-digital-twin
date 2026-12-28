"""Automated SOLID & Clean Architecture CI guardrails for `backend/app/`."""

from __future__ import annotations

import ast
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2] / "app"
MAX_LOGIC_FILE_LINES = 350
MAX_ROUTER_FILE_LINES = 120
CITY_LITERALS = ("istanbul", "ankara")


def _is_static_city_data_file(path: Path) -> bool:
    rel = path.relative_to(APP_ROOT).as_posix()
    return "/data/" in rel and rel.startswith("cities/")


def test_all_backend_logic_files_respect_max_line_budget() -> None:
    violations: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        if "__pycache__" in py_file.parts or _is_static_city_data_file(py_file):
            continue
        lines = len(py_file.read_text(encoding="utf-8").splitlines())
        if lines > MAX_LOGIC_FILE_LINES:
            rel = py_file.relative_to(APP_ROOT).as_posix()
            violations.append(f"{rel}: {lines} lines (limit {MAX_LOGIC_FILE_LINES})")
    assert not violations, "Logic files exceeding line budget:\n" + "\n".join(violations)


def test_all_domain_routers_stay_thin() -> None:
    violations: list[str] = []
    for router_file in sorted((APP_ROOT / "modules").glob("*/router.py")):
        lines = len(router_file.read_text(encoding="utf-8").splitlines())
        if lines > MAX_ROUTER_FILE_LINES:
            rel = router_file.relative_to(APP_ROOT).as_posix()
            violations.append(f"{rel}: {lines} lines (limit {MAX_ROUTER_FILE_LINES})")
    assert not violations, "Domain routers exceeding thin-controller cap:\n" + "\n".join(violations)


def test_domain_modules_contain_zero_hardcoded_city_literals() -> None:
    """Ensure `app/modules/` remains 100% city-agnostic (OCP for adding new cities)."""
    violations: list[str] = []
    for py_file in sorted((APP_ROOT / "modules").rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                lowered = node.value.lower()
                if any(lit in lowered for lit in CITY_LITERALS):
                    rel = py_file.relative_to(APP_ROOT).as_posix()
                    violations.append(f"{rel}:{node.lineno} literal={node.value!r}")
    assert not violations, "Hardcoded city literals leaked into app/modules/:\n" + "\n".join(violations)

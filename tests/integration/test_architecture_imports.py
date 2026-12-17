"""AST-based import boundary test enforcing layered architecture rules."""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "order_routing"

FORBIDDEN_TOP_LEVEL_BY_LAYER: dict[str, set[str]] = {
    "domain": {"fastapi", "starlette", "uvicorn", "sqlite3"},
    "ingest": {"fastapi", "starlette", "uvicorn", "sqlite3"},
    "db": {"fastapi", "starlette", "uvicorn"},
    "services": {"fastapi", "starlette", "uvicorn"},
    "api": {"sqlite3"},
}

FORBIDDEN_INTERNAL_BY_LAYER: dict[str, set[str]] = {
    "domain": {
        "order_routing.db",
        "order_routing.services",
        "order_routing.api",
        "order_routing.ingest",
    },
    "ingest": {"order_routing.db", "order_routing.services", "order_routing.api"},
    "db": {"order_routing.ingest", "order_routing.services", "order_routing.api"},
    "services": {"order_routing.api"},
    "api": {"order_routing.db", "order_routing.ingest"},
}


def _imported_modules(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def test_layered_import_boundaries() -> None:
    violations: list[str] = []

    for layer in ("domain", "ingest", "db", "services", "api"):
        layer_dir = PACKAGE_ROOT / layer
        for py_file in layer_dir.rglob("*.py"):
            imported = _imported_modules(py_file)
            for mod in imported:
                top = mod.split(".", maxsplit=1)[0]
                if top in FORBIDDEN_TOP_LEVEL_BY_LAYER[layer]:
                    violations.append(
                        f"{py_file.relative_to(PACKAGE_ROOT)}: forbidden import {mod!r}"
                    )
                for forbidden_prefix in FORBIDDEN_INTERNAL_BY_LAYER[layer]:
                    if mod == forbidden_prefix or mod.startswith(f"{forbidden_prefix}."):
                        violations.append(
                            f"{py_file.relative_to(PACKAGE_ROOT)}: forbidden layer import {mod!r}"
                        )

    assert violations == []

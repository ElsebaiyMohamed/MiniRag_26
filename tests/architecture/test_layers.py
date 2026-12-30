"""AST-based 5-layer dependency guard for src/minirag/."""

import ast
import pathlib
import sys
from collections.abc import Callable
from dataclasses import dataclass

import pytest

SRC_ROOT = pathlib.Path(__file__).resolve().parents[2] / "src" / "minirag"

FORBIDDEN_API_SDKS = (
    "sqlalchemy",
    "openai",
    "cohere",
    "psycopg",
    "asyncpg",
    "pgvector",
    "qdrant_client",
)


@dataclass(frozen=True)
class LayerViolation:
    layer: str
    path: str
    line: int
    module: str
    rule: str


def _is_stdlib(module_name: str) -> bool:
    return module_name.split(".")[0] in sys.stdlib_module_names


def _resolve_relative_import(
    file_path: pathlib.Path,
    level: int,
    module: str | None,
) -> str:
    rel_parts = file_path.relative_to(SRC_ROOT.parent).parts
    # Drop filename to get package parts; go up (level - 1) additional levels.
    pkg_parts = list(rel_parts[:-1])
    if level > 1:
        pkg_parts = pkg_parts[: -(level - 1)]
    if module:
        pkg_parts.extend(module.split("."))
    return ".".join(pkg_parts)


def collect_imports(source: str, file_path: pathlib.Path) -> list[tuple[int, str]]:
    """Parse all imported module names with their line numbers."""
    tree = ast.parse(source, filename=str(file_path))
    imports: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                resolved = _resolve_relative_import(file_path, node.level, node.module)
                imports.append((node.lineno, resolved))
            elif node.module:
                imports.append((node.lineno, node.module))
    return imports


def _matches_prefix(module_name: str, prefixes: tuple[str, ...]) -> bool:
    return any(
        module_name == prefix or module_name.startswith(f"{prefix}.")
        for prefix in prefixes
    )


LAYER_RULES: dict[str, tuple[str, Callable[[str], bool]]] = {
    "domain": (
        "domain may import Python stdlib and minirag.domain only",
        lambda mod: _is_stdlib(mod) or _matches_prefix(mod, ("minirag.domain",)),
    ),
    "application": (
        "application may import Python stdlib, minirag.domain, and minirag.application only",
        lambda mod: _is_stdlib(mod)
        or _matches_prefix(mod, ("minirag.domain", "minirag.application")),
    ),
    "infrastructure": (
        "infrastructure must not import minirag.api or minirag.bootstrap",
        lambda mod: not _matches_prefix(mod, ("minirag.api", "minirag.bootstrap")),
    ),
    "api": (
        "api must not import minirag.infrastructure, SQLAlchemy, or provider SDKs",
        lambda mod: not _matches_prefix(
            mod, ("minirag.infrastructure", *FORBIDDEN_API_SDKS)
        ),
    ),
}


def check_layer_source(
    layer: str,
    source: str,
    file_path: pathlib.Path,
) -> list[LayerViolation]:
    rule_description, is_allowed = LAYER_RULES[layer]
    violations: list[LayerViolation] = []
    for line, module_name in collect_imports(source, file_path):
        if not is_allowed(module_name):
            violations.append(
                LayerViolation(
                    layer=layer,
                    path=str(file_path),
                    line=line,
                    module=module_name,
                    rule=rule_description,
                )
            )
    return violations


def format_violations(violations: list[LayerViolation]) -> str:
    return "\n".join(
        f"  [{v.layer}] {v.path}:{v.line} imports '{v.module}' ({v.rule})"
        for v in violations
    )


def test_live_codebase_respects_layer_boundaries():
    violations: list[LayerViolation] = []
    for layer in LAYER_RULES:
        layer_dir = SRC_ROOT / layer
        assert layer_dir.is_dir(), f"Expected layer directory missing: {layer_dir}"
        for py_file in sorted(layer_dir.rglob("*.py")):
            source = py_file.read_text(encoding="utf-8")
            violations.extend(check_layer_source(layer, source, py_file))

    assert not violations, "Layer boundary violations detected:\n" + format_violations(
        violations
    )


@pytest.mark.parametrize(
    ("layer", "rel_path", "source", "expected_module"),
    [
        (
            "domain",
            "src/minirag/domain/sample.py",
            "from minirag.application.errors import ApplicationError\n",
            "minirag.application.errors",
        ),
        (
            "domain",
            "src/minirag/domain/sample.py",
            "import pydantic\n",
            "pydantic",
        ),
        (
            "application",
            "src/minirag/application/sample.py",
            "from fastapi import Depends\n",
            "fastapi",
        ),
        (
            "application",
            "src/minirag/application/sample.py",
            "from sqlalchemy.ext.asyncio import AsyncSession\n",
            "sqlalchemy.ext.asyncio",
        ),
        (
            "application",
            "src/minirag/application/sample.py",
            "import openai\n",
            "openai",
        ),
        (
            "infrastructure",
            "src/minirag/infrastructure/sample.py",
            "from minirag.api.handlers import install_exception_handlers\n",
            "minirag.api.handlers",
        ),
        (
            "infrastructure",
            "src/minirag/infrastructure/sample.py",
            "from minirag.bootstrap.container import Container\n",
            "minirag.bootstrap.container",
        ),
        (
            "api",
            "src/minirag/api/sample.py",
            "from minirag.infrastructure.adapters import LocalFileStorage\n",
            "minirag.infrastructure.adapters",
        ),
        (
            "api",
            "src/minirag/api/sample.py",
            "import cohere\n",
            "cohere",
        ),
        (
            "domain",
            "src/minirag/domain/sample.py",
            "from ..application import errors\n",
            "minirag.application",
        ),
    ],
)
def test_layer_guard_detects_illegal_imports(
    layer: str,
    rel_path: str,
    source: str,
    expected_module: str,
):
    fake_path = SRC_ROOT.parents[1] / rel_path
    violations = check_layer_source(layer, source, fake_path)
    assert len(violations) == 1
    assert violations[0].module == expected_module
    assert expected_module in format_violations(violations)


@pytest.mark.parametrize(
    ("layer", "rel_path", "source"),
    [
        (
            "domain",
            "src/minirag/domain/sample.py",
            "from dataclasses import dataclass\nfrom minirag.domain.language import Language\n",
        ),
        (
            "application",
            "src/minirag/application/sample.py",
            "import asyncio\nfrom minirag.domain.projects import AssetStatus\n",
        ),
        (
            "infrastructure",
            "src/minirag/infrastructure/sample.py",
            "from sqlalchemy.orm import sessionmaker\nfrom minirag.application.use_cases.rag.ports import QueryEmbedder\n",
        ),
        (
            "api",
            "src/minirag/api/sample.py",
            "from fastapi import Depends\nfrom minirag.application.errors import ApplicationError\n",
        ),
    ],
)
def test_layer_guard_allows_valid_imports(layer: str, rel_path: str, source: str):
    fake_path = SRC_ROOT.parents[1] / rel_path
    assert check_layer_source(layer, source, fake_path) == []

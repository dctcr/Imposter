"""Layering and randomness rules of spec §6.1, enforced by an AST scan of the package."""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src" / "imposter"
STDLIB = sys.stdlib_module_names


def _module_name(path: Path) -> str:
    relative = path.relative_to(PACKAGE_ROOT.parent).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


MODULES = {_module_name(p): p for p in sorted(PACKAGE_ROOT.rglob("*.py"))}


def _imports(path: Path, *, module_level_only: bool = False) -> Iterator[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = _module_name(path)
    if path.name != "__init__.py":
        package = package.rpartition(".")[0]
    nodes = tree.body if module_level_only else list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - node.level + 1]
                yield ".".join([*base, node.module] if node.module else base)
            elif node.module:
                yield node.module


def _layer(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else "root"


ALLOWED: dict[str, set[str]] = {
    "shared": {"shared"},
    "content": {"shared", "content"},
    "core": {"shared", "content", "core"},
    "persistence": {"shared", "content", "core", "persistence"},
    "app": {"shared", "content", "core", "persistence", "app"},
    "data": set(),
}


def _violations() -> Iterator[str]:
    for module, path in MODULES.items():
        layer = _layer(module)
        for imported in _imports(path):
            top = imported.split(".")[0]
            if top == "PySide6" and layer != "ui":
                yield f"{module} imports PySide6 (only imposter.ui may)"
            if top == "imposter":
                target = _layer(imported)
                if layer in ALLOWED and target not in ALLOWED[layer] and target != "root":
                    yield f"{module} imports {imported}"
                if (
                    layer == "core"
                    and imported.startswith("imposter.content.")
                    and (imported.split(".")[2] not in {"model", "catalog"})
                ):
                    yield f"{module} imports {imported} (core may use content models/catalog only)"
                if (
                    layer == "persistence"
                    and target == "content"
                    and imported != "imposter.content.model"
                ):
                    yield f"{module} imports {imported} (persistence may use content models only)"
            elif top not in STDLIB and top != "PySide6" and top != "imposter":
                yield f"{module} imports third-party {imported}"
            if layer == "shared" and top == "imposter" and _layer(imported) != "shared":
                yield f"{module} (shared) imports {imported}"


def test_layer_import_rules() -> None:
    assert list(_violations()) == []


def test_only_ui_and_entry_point_import_app() -> None:
    offenders = [
        module
        for module, path in MODULES.items()
        if _layer(module) not in {"ui", "app", "root"}
        and any(i.startswith("imposter.app") for i in _imports(path))
    ]
    assert offenders == []


def _module_level_random_calls(path: Path) -> Iterator[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "random":
            names = {a.name for a in node.names} - {"Random"}
            if names:
                yield f"from random import {sorted(names)}"
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "random"
            and node.attr not in {"Random"}
        ):
            yield f"random.{node.attr}"


@pytest.mark.parametrize("module", sorted(m for m in MODULES if _layer(m) != "ui"), ids=lambda m: m)
def test_no_global_randomness_outside_ui(module: str) -> None:
    assert list(_module_level_random_calls(MODULES[module])) == []


def test_no_import_cycles() -> None:
    graph = {
        module: {
            imported
            for imported in _imports(path, module_level_only=True)
            if imported in MODULES and imported != module
        }
        for module, path in MODULES.items()
    }
    visiting: set[str] = set()
    done: set[str] = set()
    cycles: list[list[str]] = []

    def visit(node: str, trail: list[str]) -> None:
        if node in done:
            return
        if node in visiting:
            cycles.append([*trail[trail.index(node) :], node])
            return
        visiting.add(node)
        for nxt in sorted(graph[node]):
            visit(nxt, [*trail, node])
        visiting.discard(node)
        done.add(node)

    for module in sorted(graph):
        visit(module, [])
    assert cycles == []


def test_no_network_modules() -> None:
    banned = {"socket", "urllib", "http", "ssl", "ftplib", "smtplib", "requests", "asyncio"}
    offenders = [
        f"{module}: {imported}"
        for module, path in MODULES.items()
        for imported in _imports(path)
        if imported.split(".")[0] in banned
    ]
    assert offenders == []

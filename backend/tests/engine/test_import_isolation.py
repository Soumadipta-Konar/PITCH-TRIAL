"""Verify deterministic engine has zero LLM, network, or DB imports."""

from __future__ import annotations

import ast
from pathlib import Path

FORBIDDEN_MODULES = frozenset(
    {
        "httpx",
        "requests",
        "urllib",
        "urllib3",
        "aiohttp",
        "socket",
        "openai",
        "anthropic",
        "groq",
        "langgraph",
        "langchain",
        "sqlite3",
        "aiosqlite",
        "qdrant_client",
        "fastapi",
        "starlette",
        "os",
    }
)
FORBIDDEN_INTERNAL_PREFIXES = (
    "pitchtrial.llm",
    "pitchtrial.agents",
    "pitchtrial.evidence",
    "pitchtrial.graph",
    "pitchtrial.voice",
    "pitchtrial.api",
)


def test_engine_has_no_forbidden_imports() -> None:
    engine_dir = Path(__file__).resolve().parents[2] / "pitchtrial" / "engine"
    py_files = list(engine_dir.glob("*.py"))
    assert py_files, "Expected engine Python modules"

    violations: list[str] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in FORBIDDEN_MODULES or alias.name.startswith(
                        FORBIDDEN_INTERNAL_PREFIXES
                    ):
                        violations.append(f"{path.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in FORBIDDEN_MODULES or node.module.startswith(
                    FORBIDDEN_INTERNAL_PREFIXES
                ):
                    violations.append(f"{path.name}: from {node.module}")

    assert not violations, f"Forbidden imports in engine/: {violations}"

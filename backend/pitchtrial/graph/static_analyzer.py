"""Language-aware static AST analyzer and shared RepoAnalyzer protocol."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pitchtrial.engine.models import Evidence, ReliabilityClass
from pitchtrial.graph.repo_ingest import RepoAttestation

_JS_IMPORT_RE = re.compile(r"""import\s+.*?\s+from\s+['"]([^'"]+)['"]""")
_ROUTE_RE = re.compile(r"""@\w+\.(?:get|post|put|delete|route)\(['"]([^'"]+)['"]""")
_DISTRIBUTED_IMPORTS = frozenset({"celery", "kombu", "kafka", "pika", "ray", "dask", "grpc"})
_SYNC_HTTP_CALLS = frozenset({"requests", "httpx", "urllib"})


@dataclass(frozen=True)
class RepoAnalysisFinding:
    confirmed_findings: tuple[str, ...]
    uncertain_inferences: tuple[str, ...]
    services_count: int
    imports: tuple[str, ...]
    routes: tuple[str, ...]
    evidence: Evidence


class RepoAnalyzer(Protocol):
    def analyze(self, repo_dir: Path, attestation: RepoAttestation) -> RepoAnalysisFinding: ...


class StaticAstAnalyzer:
    """Zero-execution static Python/JS AST & import analyzer."""

    def analyze(self, repo_dir: Path, attestation: RepoAttestation) -> RepoAnalysisFinding:
        py_files = sorted(repo_dir.rglob("*.py"))
        js_files = sorted(list(repo_dir.rglob("*.ts")) + list(repo_dir.rglob("*.js")))

        imports: set[str] = set()
        routes: list[str] = []
        services = 0
        has_sync_calls = False
        has_async_defs = False
        has_distributed = False

        for py_path in py_files:
            src = py_path.read_text(encoding="utf-8", errors="ignore")
            routes.extend(_ROUTE_RE.findall(src))
            try:
                tree = ast.parse(src, filename=py_path.name)
            except SyntaxError:
                continue
            file_has_app = "FastAPI(" in src or "Flask(" in src
            if file_has_app:
                services += 1
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        imports.add(top)
                        if top in _DISTRIBUTED_IMPORTS:
                            has_distributed = True
                        if top in _SYNC_HTTP_CALLS:
                            has_sync_calls = True
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    imports.add(top)
                    if top in _DISTRIBUTED_IMPORTS:
                        has_distributed = True
                    if top in _SYNC_HTTP_CALLS:
                        has_sync_calls = True
                elif isinstance(node, ast.AsyncFunctionDef):
                    has_async_defs = True

        for js_path in js_files:
            src = js_path.read_text(encoding="utf-8", errors="ignore")
            imports.update(_JS_IMPORT_RE.findall(src))

        confirmed: list[str] = [
            (
                f"Inspected {attestation.file_count} files "
                f"({len(py_files)} Python, {len(js_files)} JS/TS)."
            ),
            (
                f"Detected {max(1, services) if py_files else services} entry service module(s) "
                f"and {len(routes)} HTTP route(s)."
            ),
        ]
        if has_sync_calls and not has_async_defs:
            confirmed.append(
                "Inspected code uses synchronous HTTP/client calls without async handlers "
                "or queue workers."
            )
        if not has_distributed:
            confirmed.append(
                "No distributed queue/broker imports (e.g., celery, kafka, ray) were found "
                "in inspected files."
            )

        uncertain: list[str] = [
            "Uncertain inference: Additional microservices, external workers, or infrastructure "
            "outside this inspected repository snapshot cannot be ruled out; absence in inspected "
            "files does not prove the overall architecture cannot scale."
        ]

        summary = " ".join(confirmed + uncertain)
        evidence = Evidence(
            id=f"EV_REPO_{attestation.provenance_hash.split(':')[-1][:8]}",
            source_type="repo_static",
            source_reference=attestation.repo_reference,
            excerpt_locator=f"files:{attestation.file_count}",
            retrieval_timestamp=attestation.timestamp,
            provenance_hash=attestation.provenance_hash,
            reliability_class=ReliabilityClass.REPO_STATIC,
            summary=summary[:950],
        )

        return RepoAnalysisFinding(
            confirmed_findings=tuple(confirmed),
            uncertain_inferences=tuple(uncertain),
            services_count=max(1, services) if py_files else services,
            imports=tuple(sorted(imports)),
            routes=tuple(routes),
            evidence=evidence,
        )

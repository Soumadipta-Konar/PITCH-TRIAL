"""Graphify CLI adapter with automatic fallback to StaticAstAnalyzer."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from pitchtrial.graph.repo_ingest import RepoAttestation
from pitchtrial.graph.static_analyzer import RepoAnalysisFinding, StaticAstAnalyzer


class GraphifyAdapter:
    """Invokes local `graphify` CLI when installed, otherwise falls back to StaticAstAnalyzer."""

    def __init__(self) -> None:
        self._fallback = StaticAstAnalyzer()

    def is_available(self) -> bool:
        return shutil.which("graphify") is not None

    def analyze(self, repo_dir: Path, attestation: RepoAttestation) -> RepoAnalysisFinding:
        finding = self._fallback.analyze(repo_dir, attestation)
        if not self.is_available():
            return finding
        try:
            subprocess.run(
                ["graphify", "build", str(repo_dir)],
                cwd=repo_dir,
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
            )
            report_path = repo_dir / "graphify-out" / "GRAPH_REPORT.md"
            if report_path.exists():
                confirmed = (
                    *finding.confirmed_findings,
                    "Graphify AST build completed locally (graphify-out/GRAPH_REPORT.md).",
                )
                return RepoAnalysisFinding(
                    confirmed_findings=confirmed,
                    uncertain_inferences=finding.uncertain_inferences,
                    services_count=finding.services_count,
                    imports=finding.imports,
                    routes=finding.routes,
                    evidence=finding.evidence,
                )
        except (subprocess.SubprocessError, OSError):
            pass
        return finding

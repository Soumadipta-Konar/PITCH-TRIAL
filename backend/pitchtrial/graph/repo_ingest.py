"""Quarantined static repository ingestion, symlink guard, secret scan, and attestation."""

from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

MAX_REPO_FILES = 200
MAX_REPO_BYTES = 10 * 1024 * 1024  # 10 MiB

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Groq key", re.compile(r"\bgsk_[A-Za-z0-9_-]{20,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private key PEM", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)


class RepoSecurityError(ValueError):
    """Raised when repository ingestion violates quarantine, symlink, size, or secret rules."""


@dataclass(frozen=True)
class RepoAttestation:
    authorized_by: str
    repo_reference: str
    timestamp: str
    provenance_hash: str
    file_count: int
    total_bytes: int


def ingest_local_repo_to_quarantine(
    source_dir: Path,
    quarantine_root: Path,
    *,
    authorized_by: str,
    repo_reference: str,
    block_on_secrets: bool = True,
) -> tuple[Path, RepoAttestation, list[str]]:
    """Copy authorized repository into an isolated quarantine folder without running any code.

    - Rejects symlinks pointing outside source_dir and skips `.git`/venv/node_modules.
    - Enforces file count and total size caps.
    - Scans for secrets before allowing external transmission or inspection.
    """
    src = source_dir.resolve()
    if not src.exists() or not src.is_dir():
        raise RepoSecurityError(f"Repository path does not exist: {source_dir}")

    dest = quarantine_root / hashlib.sha256(f"{repo_reference}:{src}".encode()).hexdigest()[:12]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    file_count = 0
    total_bytes = 0
    secret_findings: list[str] = []
    hasher = hashlib.sha256()

    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        if any(part in {".git", "node_modules", ".venv", "__pycache__"} for part in rel.parts):
            continue
        if path.is_symlink():
            resolved = path.resolve()
            if not resolved.is_relative_to(src):
                raise RepoSecurityError(f"Symlink escapes sandbox: {rel}")
            continue
        if path.is_dir():
            continue

        file_count += 1
        if file_count > MAX_REPO_FILES:
            raise RepoSecurityError(f"Repository exceeds max file limit ({MAX_REPO_FILES}).")

        data = path.read_bytes()
        total_bytes += len(data)
        if total_bytes > MAX_REPO_BYTES:
            raise RepoSecurityError(f"Repository exceeds max size limit ({MAX_REPO_BYTES} bytes).")

        text = data.decode("utf-8", errors="ignore")
        for label, pattern in _SECRET_PATTERNS:
            if pattern.search(text):
                secret_findings.append(f"{rel.as_posix()}: detected {label}")

        out_path = dest / rel
        if not out_path.resolve().is_relative_to(dest.resolve()):
            raise RepoSecurityError(f"Path traversal detected: {rel}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
        hasher.update(rel.as_posix().encode("utf-8"))
        hasher.update(data)

    if block_on_secrets and secret_findings:
        raise RepoSecurityError(
            "Repository contains potential secrets and was blocked from analysis: "
            + "; ".join(secret_findings)
        )

    attestation = RepoAttestation(
        authorized_by=authorized_by,
        repo_reference=repo_reference,
        timestamp=datetime.now(UTC).isoformat(),
        provenance_hash=f"sha256:{hasher.hexdigest()[:16]}",
        file_count=file_count,
        total_bytes=total_bytes,
    )
    return dest, attestation, secret_findings

"""Deterministic local secret scanner for CI and pre-commit checks.

Scans tracked/repository text files (excluding .env.example placeholders and
virtualenvs/node_modules) for accidental committed secrets or tracked .env files.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN_PATHS = {".env"}
IGNORE_PREFIXES = (
    "backend/.venv/",
    "frontend/node_modules/",
    "frontend/.next/",
    ".git/",
    ".pytest_cache/",
    ".mypy_cache/",
    ".ruff_cache/",
)
IGNORE_SUFFIXES = (".docx", ".png", ".jpg", ".jpeg", ".ico", ".db", ".woff2")

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Groq key", re.compile(r"\bgsk_[A-Za-z0-9_-]{20,}\b")),
    ("Prune key", re.compile(r"\bprune_[A-Za-z0-9_-]{16,}\b")),
    ("Featherless key", re.compile(r"\brc_[A-Za-z0-9_-]{20,}\b")),
    ("Adaption live key", re.compile(r"\bpt_live_[A-Za-z0-9_-]{12,}\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private Key PEM", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)


def list_candidate_files(root: Path) -> list[Path]:
    """Use git ls-files when available; otherwise walk workspace."""
    try:
        out = subprocess.check_output(
            ["git", "ls-files"], cwd=root, text=True, stderr=subprocess.DEVNULL
        )
        files = [root / line.strip() for line in out.splitlines() if line.strip()]
        if files:
            return files
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    return [p for p in root.rglob("*") if p.is_file()]


def scan_repo(root: Path) -> list[str]:
    findings: list[str] = []
    for path in list_candidate_files(root):
        rel = path.relative_to(root).as_posix()
        if rel in FORBIDDEN_PATHS:
            findings.append(f"Forbidden secret file tracked/present: {rel}")
            continue
        if rel.startswith(IGNORE_PREFIXES) or rel.endswith(IGNORE_SUFFIXES):
            continue
        if rel == ".env.example" or rel == "scripts/check_secrets.py":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PATTERNS:
                if pattern.search(line):
                    findings.append(f"{rel}:{lineno}: potential {label}")
    return findings


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    findings = scan_repo(root)
    if findings:
        print("SECRET SCAN FAILED:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("Secret scan passed: 0 findings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

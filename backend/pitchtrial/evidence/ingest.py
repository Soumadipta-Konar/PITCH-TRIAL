"""Safe untrusted document ingestion and metadata-preserving chunking."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pypdf import PdfReader

from pitchtrial.engine.models import Evidence, ReliabilityClass
from pitchtrial.evidence.citations import StoredPassage

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".txt", ".md", ".pdf", ".json", ".csv"})
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MiB limit


class UnsafeUploadError(ValueError):
    """Raised when an uploaded file violates size, path, or extension guardrails."""


@dataclass(frozen=True)
class DocumentChunk:
    evidence: Evidence
    passage: StoredPassage


def parse_document_bytes(filename: str, content: bytes) -> list[tuple[str, str]]:
    """Parse untrusted document bytes into (locator, text) sections without executing anything."""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise UnsafeUploadError(f"Unsupported document extension '{suffix}'.")
    if len(content) > MAX_FILE_BYTES:
        raise UnsafeUploadError(f"File '{filename}' exceeds 5 MiB limit.")

    if suffix == ".pdf":
        import io

        reader = PdfReader(io.BytesIO(content))
        pages: list[tuple[str, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append((f"p.{idx}", text))
        return pages

    decoded = content.decode("utf-8", errors="replace").strip()
    return [("sec.1", decoded)] if decoded else []


def chunk_document(
    *,
    filename: str,
    content: bytes,
    scope_id: str,
    source_type: str = "founder_doc",
    reliability_class: ReliabilityClass = ReliabilityClass.PRIMARY_DOC,
    chunk_size: int = 700,
    overlap: int = 100,
) -> list[DocumentChunk]:
    """Chunk parsed document into provenance-hashed Evidence + StoredPassage pairs."""
    sections = parse_document_bytes(filename, content)
    file_hash = hashlib.sha256(content).hexdigest()[:16]
    timestamp = datetime.now(UTC).isoformat()
    safe_name = Path(filename).name
    chunks: list[DocumentChunk] = []

    chunk_idx = 0
    for locator, text in sections:
        start = 0
        while start < len(text):
            end = min(len(text), start + chunk_size)
            slice_text = text[start:end].strip()
            if slice_text:
                chunk_idx += 1
                chunk_hash = hashlib.sha256(
                    f"{scope_id}:{file_hash}:{chunk_idx}:{slice_text}".encode()
                ).hexdigest()[:12]
                ev_id = f"E_{file_hash[:6]}_{chunk_idx}"
                full_locator = f"{locator}@{start}-{end}"
                evidence = Evidence(
                    id=ev_id,
                    source_type=source_type,
                    source_reference=safe_name,
                    excerpt_locator=full_locator,
                    retrieval_timestamp=timestamp,
                    provenance_hash=f"sha256:{chunk_hash}",
                    reliability_class=reliability_class,
                    summary=slice_text[:220],
                )
                passage = StoredPassage(
                    evidence_id=ev_id,
                    scope_id=scope_id,
                    source_reference=safe_name,
                    excerpt_locator=full_locator,
                    text=slice_text,
                    provenance_hash=f"sha256:{chunk_hash}",
                    reliability_class=str(reliability_class),
                )
                chunks.append(DocumentChunk(evidence=evidence, passage=passage))
            if end >= len(text):
                break
            start = max(start + 1, end - overlap)
    return chunks

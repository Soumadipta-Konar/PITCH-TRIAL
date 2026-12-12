"""Evidence ingestion, claim extraction, contradiction detection, and citation checks."""

from pitchtrial.evidence.citations import (
    CitationValidationResult,
    StoredPassage,
    validate_citations,
)
from pitchtrial.evidence.claims import (
    detect_metric,
    extract_claims_from_text,
    normalize_inr_from_text,
)
from pitchtrial.evidence.contradictions import (
    DetectedContradiction,
    detect_numeric_contradictions,
)
from pitchtrial.evidence.ingest import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_BYTES,
    DocumentChunk,
    UnsafeUploadError,
    chunk_document,
    parse_document_bytes,
)
from pitchtrial.evidence.retrieve import EvidenceStore

__all__ = [
    "ALLOWED_EXTENSIONS",
    "CitationValidationResult",
    "DetectedContradiction",
    "DocumentChunk",
    "EvidenceStore",
    "MAX_FILE_BYTES",
    "StoredPassage",
    "UnsafeUploadError",
    "chunk_document",
    "detect_metric",
    "detect_numeric_contradictions",
    "extract_claims_from_text",
    "normalize_inr_from_text",
    "parse_document_bytes",
    "validate_citations",
]

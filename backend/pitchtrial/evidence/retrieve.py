"""Session-scoped hybrid evidence store (SQLite FTS5 lexical + Qdrant vector)."""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
import threading
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from pitchtrial.evidence.citations import StoredPassage
from pitchtrial.evidence.ingest import DocumentChunk

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_VECTOR_DIM = 128


def _hashed_embedding(text: str, dim: int = _VECTOR_DIM) -> list[float]:
    """Deterministic zero-dependency local feature-hashed embedding vector."""
    vec = [0.0] * dim
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class EvidenceStore:
    """Scoped evidence ledger + hybrid retriever (SQLite FTS5 + Qdrant local)."""

    def __init__(
        self,
        *,
        sqlite_path: Path | str = ":memory:",
        qdrant_path: Path | str | None = None,
        enable_qdrant: bool = True,
    ) -> None:
        self.sqlite_path = str(sqlite_path)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        if self.sqlite_path != ":memory:":
            with self._lock:
                self._conn.execute("PRAGMA journal_mode=WAL;")
        self._init_sqlite()

        self._qdrant: QdrantClient | None = None
        self._collection = "pitchtrial_evidence"
        if enable_qdrant:
            try:
                self._qdrant = (
                    QdrantClient(path=str(qdrant_path))
                    if qdrant_path is not None
                    else QdrantClient(":memory:")
                )
                if not self._qdrant.collection_exists(self._collection):
                    self._qdrant.create_collection(
                        collection_name=self._collection,
                        vectors_config=qmodels.VectorParams(
                            size=_VECTOR_DIM, distance=qmodels.Distance.COSINE
                        ),
                    )
            except Exception:
                # Fall back to SQLite FTS5 lexical search if Qdrant fails to initialize.
                self._qdrant = None

    def _init_sqlite(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS passages (
                evidence_id TEXT PRIMARY KEY,
                scope_id TEXT NOT NULL,
                source_reference TEXT NOT NULL,
                excerpt_locator TEXT NOT NULL,
                text TEXT NOT NULL,
                provenance_hash TEXT NOT NULL,
                reliability_class TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
                evidence_id UNINDEXED,
                scope_id UNINDEXED,
                source_reference,
                text
            )
            """
        )
        self._conn.commit()

    def add_chunks(self, chunks: list[DocumentChunk]) -> list[StoredPassage]:
        stored: list[StoredPassage] = []
        points: list[qmodels.PointStruct] = []
        with self._lock:
            for chunk in chunks:
                p = chunk.passage
                existing = self._conn.execute(
                    "SELECT 1 FROM passages WHERE provenance_hash = ? AND scope_id = ?",
                    (p.provenance_hash, p.scope_id),
                ).fetchone()
                if existing:
                    continue
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO passages
                    (evidence_id, scope_id, source_reference, excerpt_locator, text,
                     provenance_hash, reliability_class)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p.evidence_id,
                        p.scope_id,
                        p.source_reference,
                        p.excerpt_locator,
                        p.text,
                        p.provenance_hash,
                        p.reliability_class,
                    ),
                )
                self._conn.execute(
                    "INSERT INTO passages_fts (evidence_id, scope_id, source_reference, text) "
                    "VALUES (?, ?, ?, ?)",
                    (p.evidence_id, p.scope_id, p.source_reference, p.text),
                )
                stored.append(p)
                if self._qdrant is not None:
                    point_id = int.from_bytes(
                        hashlib.sha256(p.evidence_id.encode()).digest()[:8], "little"
                    )
                    points.append(
                        qmodels.PointStruct(
                            id=point_id,
                            vector=_hashed_embedding(p.text),
                            payload={
                                "evidence_id": p.evidence_id,
                                "scope_id": p.scope_id,
                                "provenance_hash": p.provenance_hash,
                            },
                        )
                    )
            self._conn.commit()
            if self._qdrant is not None and points:
                self._qdrant.upsert(collection_name=self._collection, points=points)
        return stored

    def get_scope_passages(
        self, scope_id: str, *, include_curated: bool = True
    ) -> dict[str, StoredPassage]:
        scopes = (scope_id, "curated_global") if include_curated else (scope_id,)
        placeholders = ",".join("?" for _ in scopes)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM passages WHERE scope_id IN ({placeholders})",
                scopes,
            ).fetchall()
        return {
            str(r["evidence_id"]): StoredPassage(
                evidence_id=str(r["evidence_id"]),
                scope_id=str(r["scope_id"]),
                source_reference=str(r["source_reference"]),
                excerpt_locator=str(r["excerpt_locator"]),
                text=str(r["text"]),
                provenance_hash=str(r["provenance_hash"]),
                reliability_class=str(r["reliability_class"]),
            )
            for r in rows
        }

    def search(
        self,
        query: str,
        *,
        scope_id: str,
        include_curated: bool = True,
        limit: int = 5,
    ) -> list[StoredPassage]:
        """Hybrid scoped search combining SQLite FTS5 lexical hits and Qdrant vector hits."""
        allowed_scopes = [scope_id, "curated_global"] if include_curated else [scope_id]
        passages_map = self.get_scope_passages(scope_id, include_curated=include_curated)
        if not passages_map:
            return []

        scores: dict[str, float] = {}
        tokens = _TOKEN_RE.findall(query.lower())
        with self._lock:
            if tokens:
                fts_query = " OR ".join(dict.fromkeys(tokens[:12]))
                placeholders = ",".join("?" for _ in allowed_scopes)
                fts_rows = self._conn.execute(
                    f"""
                    SELECT evidence_id, bm25(passages_fts) AS rank
                    FROM passages_fts
                    WHERE passages_fts MATCH ? AND scope_id IN ({placeholders})
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (fts_query, *allowed_scopes, limit * 2),
                ).fetchall()
                for idx, row in enumerate(fts_rows):
                    eid = str(row["evidence_id"])
                    scores[eid] = scores.get(eid, 0.0) + 1.0 / (idx + 1)

            if self._qdrant is not None:
                q_hits = self._qdrant.query_points(
                    collection_name=self._collection,
                    query=_hashed_embedding(query),
                    query_filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="scope_id", match=qmodels.MatchAny(any=allowed_scopes)
                            )
                        ]
                    ),
                    limit=limit * 2,
                ).points
                for idx, hit in enumerate(q_hits):
                    if hit.score is not None and hit.score <= 0.05:
                        continue
                    payload = hit.payload or {}
                    eid = str(payload.get("evidence_id", ""))
                    if eid in passages_map:
                        scores[eid] = scores.get(eid, 0.0) + 0.8 / (idx + 1)

        ranked_ids = sorted(scores.keys(), key=lambda eid: scores[eid], reverse=True)[:limit]
        return [passages_map[eid] for eid in ranked_ids if eid in passages_map]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
            if self._qdrant is not None:
                self._qdrant.close()

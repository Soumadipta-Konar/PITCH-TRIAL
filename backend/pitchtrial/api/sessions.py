"""Session ownership, rate limiting, SSE stream store, and API route handlers."""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from pitchtrial.agents import ArenaOrchestrator
from pitchtrial.config import Settings
from pitchtrial.engine import (
    DifficultyLevel,
    FounderProfile,
    SimulationConfig,
    load_simulation_config,
)
from pitchtrial.engine.events import AttachEvidenceAction
from pitchtrial.engine.state_machine import apply
from pitchtrial.evidence import EvidenceStore, UnsafeUploadError, chunk_document
from pitchtrial.evidence.citations import StoredPassage
from pitchtrial.evidence.ingest import DocumentChunk
from pitchtrial.graph import (
    GraphifyAdapter,
    MarketKnowledgeGraph,
    RepoSecurityError,
    ingest_local_repo_to_quarantine,
)
from pitchtrial.llm.guard import CreditGuard
from pitchtrial.llm.router import ProviderRouter
from pitchtrial.voice.adapter import MAX_AUDIO_BYTES, GnaniVoiceAdapter


class CreateSessionRequest(BaseModel):
    startup_name: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=2000)
    funding_ask_inr: int = Field(gt=0, le=10_000_000_000)
    equity_offered_bps: int = Field(ge=1, le=9999)
    stage: str = Field(default="seed", min_length=1, max_length=60)
    authorized_repo: str | None = Field(default=None, max_length=300)
    difficulty: DifficultyLevel = DifficultyLevel.STANDARD
    include_predatory: bool = False
    seed: int = 42


class FounderTurnRequest(BaseModel):
    message: str = Field(default="", max_length=4000)
    action_kind: Literal[
        "pitch",
        "defense",
        "accept_offer",
        "reject_offer",
        "counter_offer",
        "walk_away",
    ] = "pitch"
    target_offer_id: str | None = Field(default=None, max_length=64)
    counter_amount_inr: int | None = Field(default=None, gt=0)
    counter_equity_bps: int | None = Field(default=None, ge=1, le=9999)
    supplied_evidence_ids: list[str] = Field(default_factory=list, max_length=10)
    correct_claim_id: str | None = Field(default=None, max_length=64)


class RepoAuditRequest(BaseModel):
    repo_path: str | None = Field(default=None, max_length=300)


class SynthesizeSpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    investor_id: str = Field(default="fin_skeptic", max_length=64)
    language: str = Field(default="en-IN", max_length=16)


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter keyed by IP or session."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self._hits[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Slow down and try again.",
            )
        q.append(now)


class SessionService:
    """Owns SQLite session tokens, SSE event log, EvidenceStore, and ArenaOrchestrator."""

    def __init__(
        self,
        settings: Settings,
        *,
        router: ProviderRouter | None = None,
        enable_qdrant: bool = True,
    ) -> None:
        self.settings = settings
        db_path = Path(settings.pitchtrial_sqlite_path)
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._db_lock = threading.Lock()
        if str(db_path) != ":memory:":
            with self._db_lock:
                self._conn.execute("PRAGMA journal_mode=WAL;")
        self._init_tables()

        ev_path = db_path.parent / "evidence.db" if str(db_path) != ":memory:" else ":memory:"
        qdrant_path = db_path.parent / "qdrant" if str(db_path) != ":memory:" else None
        self.evidence_store = EvidenceStore(
            sqlite_path=ev_path,
            qdrant_path=qdrant_path,
            enable_qdrant=enable_qdrant,
        )
        self.guard = CreditGuard.from_settings(settings)
        self.router = router or ProviderRouter.from_settings(settings, guard=self.guard)
        self.voice_adapter = GnaniVoiceAdapter.from_settings(settings, guard=self.guard)
        self.market_graph = MarketKnowledgeGraph()
        sim_cfg = (
            load_simulation_config(settings.pitchtrial_simulation_config_path)
            if settings.pitchtrial_simulation_config_path.exists()
            else SimulationConfig()
        )
        self.orchestrator_standard = ArenaOrchestrator(
            router=self.router,
            evidence_store=self.evidence_store,
            checkpoint_db_path=settings.pitchtrial_checkpoint_db_path,
            simulation_config=sim_cfg,
            include_predatory=False,
        )
        self.orchestrator_predatory = ArenaOrchestrator(
            router=self.router,
            evidence_store=self.evidence_store,
            checkpoint_db_path=settings.pitchtrial_checkpoint_db_path,
            simulation_config=sim_cfg,
            include_predatory=True,
        )
        self.rate_limiter = SlidingWindowRateLimiter(max_requests=120, window_seconds=60.0)

    def _init_tables(self) -> None:
        with self._db_lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS session_owners (
                    session_id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL,
                    include_predatory INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sse_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    event_name TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            self._conn.commit()

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _get_orchestrator(self, include_predatory: bool) -> ArenaOrchestrator:
        return self.orchestrator_predatory if include_predatory else self.orchestrator_standard

    def _verify_owner(self, session_id: str, token: str | None) -> bool:
        with self._db_lock:
            row = self._conn.execute(
                "SELECT token_hash, include_predatory FROM session_owners WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
        if not token or not secrets.compare_digest(
            str(row["token_hash"]), self._hash_token(token)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing session ownership token.",
            )
        return bool(row["include_predatory"])

    def _emit_sse(self, session_id: str, event_name: str, payload: dict[str, Any]) -> int:
        with self._db_lock:
            cur = self._conn.execute(
                "INSERT INTO sse_events (session_id, event_name, payload_json, created_at) "
                "VALUES (?, ?, ?, ?)",
                (session_id, event_name, json.dumps(payload), time.time()),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def list_sse_since(self, session_id: str, last_event_id: int) -> list[dict[str, Any]]:
        with self._db_lock:
            rows = self._conn.execute(
                "SELECT id, event_name, payload_json FROM sse_events "
                "WHERE session_id = ? AND id > ? ORDER BY id ASC",
                (session_id, last_event_id),
            ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "event": str(r["event_name"]),
                "data": str(r["payload_json"]),
            }
            for r in rows
        ]

    def create_session(self, req: CreateSessionRequest) -> dict[str, Any]:
        session_id = f"sess_{secrets.token_hex(8)}"
        token = secrets.token_urlsafe(32)
        include_pred = req.include_predatory
        orch = self._get_orchestrator(include_pred)

        founder = FounderProfile(
            startup_name=req.startup_name,
            summary=req.summary,
            funding_ask_inr=req.funding_ask_inr,
            equity_offered_bps=req.equity_offered_bps,
            stage=req.stage,
            authorized_repo=req.authorized_repo,
        )
        snapshot = orch.start_session(
            session_id=session_id,
            founder=founder,
            difficulty=req.difficulty,
            seed=req.seed,
        )
        with self._db_lock:
            self._conn.execute(
                "INSERT INTO session_owners "
                "(session_id, token_hash, include_predatory, created_at) "
                "VALUES (?, ?, ?, ?)",
                (session_id, self._hash_token(token), int(include_pred), time.time()),
            )
            self._conn.commit()
        self._emit_sse(session_id, "session_created", {"session": snapshot})
        return {
            "session_id": session_id,
            "session_token": token,
            "session": snapshot,
            "mock_mode": self.settings.pitchtrial_offline_mode,
        }

    def get_session(self, session_id: str, token: str | None) -> dict[str, Any]:
        include_pred = self._verify_owner(session_id, token)
        orch = self._get_orchestrator(include_pred)
        return {
            "session": orch.get_public_snapshot(session_id),
            "mock_mode": self.settings.pitchtrial_offline_mode,
        }

    def get_market_graph(
        self, session_id: str, token: str | None, *, query: str | None = None
    ) -> dict[str, Any]:
        include_pred = self._verify_owner(session_id, token)
        orch = self._get_orchestrator(include_pred)
        snapshot = orch.get_public_snapshot(session_id)
        founder = snapshot.get("founder", {})
        claims_text = " ".join(
            str(c.get("statement", "")) for c in snapshot.get("claims", [])[:5]
        )
        default_q = (
            f"{founder.get('startup_name', '')} {founder.get('summary', '')} {claims_text}"
        ).strip()
        effective_q = (query or "").strip() or default_q
        paths = self.market_graph.query_multi_hop(effective_q, max_hops=3, limit=6)
        return {
            "session_id": session_id,
            "query": effective_q,
            "paths": [p.to_dict() for p in paths],
            "node_count": len(self.market_graph.nodes),
            "edge_count": len(self.market_graph.edges),
            "mock_mode": self.settings.pitchtrial_offline_mode,
        }

    def run_turn(
        self, session_id: str, token: str | None, req: FounderTurnRequest
    ) -> dict[str, Any]:
        include_pred = self._verify_owner(session_id, token)
        orch = self._get_orchestrator(include_pred)
        snapshot = orch.run_founder_turn(
            session_id,
            req.message,
            action_kind=req.action_kind,
            target_offer_id=req.target_offer_id,
            counter_amount_inr=req.counter_amount_inr,
            counter_equity_bps=req.counter_equity_bps,
            supplied_evidence_ids=req.supplied_evidence_ids,
            correct_claim_id=req.correct_claim_id,
        )
        self._emit_sse(session_id, "turn_completed", {"session": snapshot})
        return {
            "session": snapshot,
            "mock_mode": self.settings.pitchtrial_offline_mode,
        }

    def upload_evidence(
        self,
        session_id: str,
        token: str | None,
        *,
        filename: str,
        content: bytes,
        target_claim_id: str | None = None,
    ) -> dict[str, Any]:
        include_pred = self._verify_owner(session_id, token)
        orch = self._get_orchestrator(include_pred)
        try:
            chunks = chunk_document(filename=filename, content=content, scope_id=session_id)
        except UnsafeUploadError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded document contained no extractable text.",
            )

        self.evidence_store.add_chunks(chunks)
        cfg = {"configurable": {"thread_id": session_id}}
        gs = orch.graph.get_state(cfg)
        from pitchtrial.engine.models import SessionState

        state = SessionState.model_validate(gs.values["session_state_json"])
        events_json = list(gs.values["events_json"])

        attached_ids: list[str] = []
        for idx, ch in enumerate(chunks[:5]):
            claim_target = (
                target_claim_id if (idx == 0 and target_claim_id in state.claims) else None
            )
            res = apply(
                state,
                AttachEvidenceAction(
                    evidence=ch.evidence,
                    target_claim_id=claim_target,
                    support_kind="supports" if claim_target else "inconclusive",
                ),
            )
            if res.accepted:
                state = res.state
                events_json.extend(ev.model_dump(mode="json") for ev in res.events)
                attached_ids.append(ch.evidence.id)

        orch.graph.update_state(
            cfg,
            {"session_state_json": state.model_dump(mode="json"), "events_json": events_json},
        )
        snapshot = orch.get_public_snapshot(session_id)
        self._emit_sse(
            session_id,
            "evidence_uploaded",
            {"evidence_ids": attached_ids, "session": snapshot},
        )
        return {"evidence_ids": attached_ids, "session": snapshot}

    def _resolve_authorized_repo_dir(self, raw_ref: str) -> tuple[Path, str]:
        ref = raw_ref.strip()
        if not ref:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No authorized repository reference configured for this session.",
            )
        if ref.startswith(("http://", "https://", "git@", "ssh://")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Remote git URLs are blocked in local static audit mode; supply a path "
                    "inside the configured audit root or 'fixture://single_service_repo'."
                ),
            )
        audit_root = self.settings.pitchtrial_repo_audit_root.resolve()
        if ref.startswith("fixture://"):
            rel_name = ref[len("fixture://") :].lstrip("/")
            candidate = (audit_root / rel_name).resolve()
        else:
            raw_path = Path(ref)
            if raw_path.is_absolute():
                candidate = raw_path.resolve()
            else:
                cwd_candidate = (Path.cwd() / raw_path).resolve()
                candidate = (
                    cwd_candidate
                    if cwd_candidate.is_relative_to(audit_root)
                    else (audit_root / raw_path).resolve()
                )
        if not candidate.is_relative_to(audit_root):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Repository path is outside the allowed static audit root.",
            )
        if not candidate.exists() or not candidate.is_dir():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Authorized repository directory does not exist: {ref}",
            )
        return candidate, ref

    def audit_repo(
        self, session_id: str, token: str | None, repo_path: str | None = None
    ) -> dict[str, Any]:
        include_pred = self._verify_owner(session_id, token)
        orch = self._get_orchestrator(include_pred)
        cfg = {"configurable": {"thread_id": session_id}}
        gs = orch.graph.get_state(cfg)
        from pitchtrial.engine.models import SessionState

        state = SessionState.model_validate(gs.values["session_state_json"])
        events_json = list(gs.values["events_json"])

        target_ref = repo_path if repo_path is not None else (state.founder.authorized_repo or "")
        repo_dir, display_ref = self._resolve_authorized_repo_dir(target_ref)
        quarantine_root = self.settings.pitchtrial_sqlite_path.parent / "quarantine"
        try:
            q_dir, attestation, _ = ingest_local_repo_to_quarantine(
                repo_dir,
                quarantine_root,
                authorized_by=f"session:{session_id}",
                repo_reference=display_ref,
                block_on_secrets=True,
            )
        except RepoSecurityError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

        finding = GraphifyAdapter().analyze(q_dir, attestation)
        chunk = DocumentChunk(
            evidence=finding.evidence,
            passage=StoredPassage(
                evidence_id=finding.evidence.id,
                scope_id=session_id,
                source_reference=finding.evidence.source_reference,
                excerpt_locator=finding.evidence.excerpt_locator,
                text=" ".join((*finding.confirmed_findings, *finding.uncertain_inferences)),
                provenance_hash=finding.evidence.provenance_hash,
                reliability_class=str(finding.evidence.reliability_class),
            ),
        )
        self.evidence_store.add_chunks([chunk])

        res = apply(
            state,
            AttachEvidenceAction(
                evidence=finding.evidence,
                target_claim_id=None,
                support_kind="inconclusive",
            ),
        )
        if res.accepted:
            state = res.state
            events_json.extend(ev.model_dump(mode="json") for ev in res.events)
            orch.graph.update_state(
                cfg,
                {"session_state_json": state.model_dump(mode="json"), "events_json": events_json},
            )

        snapshot = orch.get_public_snapshot(session_id)
        payload: dict[str, Any] = {
            "confirmed_findings": list(finding.confirmed_findings),
            "uncertain_inferences": list(finding.uncertain_inferences),
            "services_count": finding.services_count,
            "imports": list(finding.imports),
            "routes": list(finding.routes),
            "evidence": finding.evidence.model_dump(mode="json"),
            "session": snapshot,
        }
        self._emit_sse(session_id, "repo_audited", payload)
        return payload

    def close(self) -> None:
        self.orchestrator_standard.close()
        self.orchestrator_predatory.close()
        self.evidence_store.close()
        with self._db_lock:
            self._conn.close()


def build_session_router(service: SessionService) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["sessions"])

    @router.get("/demo/aarogya-preset")
    def demo_preset() -> dict[str, Any]:
        return {
            "demo_data": True,
            "label": "Fictional Demo Startup",
            "startup_name": "Aarogya Relay (Fictional)",
            "summary": (
                "Offline-first regional language AI clinical triage assistant built for small "
                "rural Indian clinics with intermittent connectivity."
            ),
            "funding_ask_inr": 15_000_000,
            "equity_offered_bps": 800,
            "stage": "seed",
            "opening_pitch": (
                "Aarogya Relay brings offline-first vernacular AI triage to rural clinics. "
                "Our monthly revenue is ₹5 lakh and we have live pilots across 14 clinics "
                "with no direct competitors in rural offline triage."
            ),
        }

    @router.post("/sessions", status_code=status.HTTP_201_CREATED)
    def create_session_route(request: Request, body: CreateSessionRequest) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"ip:{client_ip}")
        return service.create_session(body)

    @router.get("/sessions/{session_id}")
    def get_session_route(
        session_id: str,
        request: Request,
        x_session_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"ip:{client_ip}")
        return service.get_session(session_id, x_session_token)

    @router.get("/sessions/{session_id}/market-graph")
    def get_market_graph_route(
        session_id: str,
        request: Request,
        q: str | None = Query(default=None, max_length=300),
        x_session_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"ip:{client_ip}")
        return service.get_market_graph(session_id, x_session_token, query=q)

    @router.post("/sessions/{session_id}/turns")
    def run_turn_route(
        session_id: str,
        body: FounderTurnRequest,
        request: Request,
        x_session_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"sess:{session_id}:{client_ip}")
        return service.run_turn(session_id, x_session_token, body)

    @router.post("/sessions/{session_id}/evidence")
    async def upload_evidence_route(
        session_id: str,
        request: Request,
        file: Annotated[UploadFile, File()],
        target_claim_id: str | None = Query(default=None),
        x_session_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"upload:{session_id}:{client_ip}")
        content = await file.read()
        return service.upload_evidence(
            session_id,
            x_session_token,
            filename=file.filename or "upload.txt",
            content=content,
            target_claim_id=target_claim_id,
        )

    @router.post("/sessions/{session_id}/repo-audit")
    def repo_audit_route(
        session_id: str,
        request: Request,
        body: RepoAuditRequest | None = None,
        x_session_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"audit:{session_id}:{client_ip}")
        return service.audit_repo(
            session_id,
            x_session_token,
            repo_path=body.repo_path if body else None,
        )

    @router.get("/voice/status")
    def voice_status_route() -> dict[str, Any]:
        return {
            "gnani_enabled": service.voice_adapter.enabled,
            "gnani_configured": bool(service.settings.gnani_api_key.get_secret_value()),
            "offline_mode": service.settings.pitchtrial_offline_mode,
            "budget_remaining_units": service.guard.remaining("gnani"),
        }

    @router.post("/sessions/{session_id}/voice/transcribe")
    async def voice_transcribe_route(
        session_id: str,
        request: Request,
        file: Annotated[UploadFile, File()],
        language: str = Query(default="en-IN", max_length=16),
        x_session_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"voice_stt:{session_id}:{client_ip}")
        service._verify_owner(session_id, x_session_token)
        audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
        result = service.voice_adapter.transcribe(audio_bytes, language=language)
        return {
            "text": result.text,
            "used_voice_provider": result.used_voice_provider,
            "fallback_reason": result.fallback_reason,
        }

    @router.post("/sessions/{session_id}/voice/synthesize")
    def voice_synthesize_route(
        session_id: str,
        body: SynthesizeSpeechRequest,
        request: Request,
        x_session_token: str | None = Header(default=None),
    ) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        service.rate_limiter.check(f"voice_tts:{session_id}:{client_ip}")
        service._verify_owner(session_id, x_session_token)
        result = service.voice_adapter.synthesize(
            body.text,
            investor_id=body.investor_id,
            language=body.language,
        )
        if result.used_voice_provider and result.audio_bytes:
            return Response(
                content=result.audio_bytes,
                media_type=result.mime_type or "audio/wav",
                headers={"X-Voice-Provider": "gnani"},
            )
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "used_voice_provider": False,
                "text_fallback": result.text_fallback,
                "fallback_reason": result.fallback_reason,
            },
        )

    @router.get("/sessions/{session_id}/stream")
    async def stream_session_events(
        session_id: str,
        request: Request,
        token: str | None = Query(default=None),
        last_event_id_query: int = Query(default=0, alias="last_event_id"),
        last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID"),
        x_session_token: str | None = Header(default=None),
    ) -> StreamingResponse:
        auth_token = x_session_token or token
        service._verify_owner(session_id, auth_token)
        cursor = last_event_id_query
        if last_event_id_header and last_event_id_header.isdigit():
            cursor = max(cursor, int(last_event_id_header))

        async def event_generator() -> AsyncIterator[str]:
            nonlocal cursor
            # Emit existing backlog since cursor, then keep-alive ping once for fast SSE response.
            events = service.list_sse_since(session_id, cursor)
            for ev in events:
                cursor = ev["id"]
                yield f"id: {ev['id']}\nevent: {ev['event']}\ndata: {ev['data']}\n\n"
            yield ": heartbeat\n\n"
            for tick in range(40):
                if await request.is_disconnected():
                    break
                await asyncio.sleep(0.5)
                new_events = service.list_sse_since(session_id, cursor)
                for ev in new_events:
                    cursor = ev["id"]
                    yield f"id: {ev['id']}\nevent: {ev['event']}\ndata: {ev['data']}\n\n"
                if tick > 0 and tick % 20 == 0:
                    yield ": heartbeat\n\n"

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    return router

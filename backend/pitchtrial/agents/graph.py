"""Stateful LangGraph multi-agent orchestration wired to the deterministic engine."""

from __future__ import annotations

import logging
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, TypedDict, cast

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from pitchtrial.agents.personas import (
    InvestorPersonaConfig,
    load_investor_personas,
    serialize_public_session,
)
from pitchtrial.agents.prompts import assemble_investor_messages, classify_prompt_injection
from pitchtrial.agents.router import OrchestrationCaps, route_investors_for_turn
from pitchtrial.agents.tools import validate_proposed_action
from pitchtrial.engine import (
    DifficultyLevel,
    EngineEvent,
    FounderProfile,
    Objection,
    ObjectionSeverity,
    ObjectionState,
    OfferContribution,
    SessionPhase,
    SessionState,
    SessionStatus,
    SimulationConfig,
    apply,
    create_session,
)
from pitchtrial.engine.events import (
    AbandonSessionAction,
    AcceptOfferAction,
    AdjustConfidenceAction,
    AdvancePhaseAction,
    AdvanceRoundAction,
    AttachEvidenceAction,
    CorrectClaimAction,
    CounterOfferAction,
    EndInvestorParticipationAction,
    EngineAction,
    MarkContradictionAction,
    OpenObjectionAction,
    ProposeOfferAction,
    RecordManipulationAttemptAction,
    RegisterClaimAction,
    RejectOfferAction,
    ResolveObjectionAction,
    WithdrawOfferAction,
)
from pitchtrial.engine.models import ClaimStatus, InvestorStatus
from pitchtrial.evidence import (
    EvidenceStore,
    chunk_document,
    detect_numeric_contradictions,
    extract_claims_from_text,
    validate_citations,
)
from pitchtrial.graph.market_graph import MarketKnowledgeGraph
from pitchtrial.llm.router import ProviderRouter
from pitchtrial.llm.schemas import (
    ChallengeClaimAction,
    EndParticipationProposalAction,
    InvestorTurnEnvelope,
    ProposeOfferProposalAction,
    RejectInvestmentAction,
    RequestClarificationAction,
    RespondToInvestorAction,
    RetrieveEvidenceToolAction,
    WithdrawOfferProposalAction,
)

logger = logging.getLogger("pitchtrial.agents.graph")


class GraphState(TypedDict):
    session_state_json: dict[str, Any]
    events_json: list[dict[str, Any]]
    founder_message: str
    founder_action_kind: str
    target_offer_id: str | None
    counter_amount_inr: int | None
    counter_equity_bps: int | None
    supplied_evidence_ids: list[str]
    correct_claim_id: str | None
    injection_flagged: bool
    injection_labels: list[str]
    selected_investors: list[str]
    proposed_envelopes: dict[str, dict[str, Any]]
    retrieved_evidence: dict[str, list[dict[str, str]]]
    validation_errors: dict[str, list[str]]
    transcript_messages: list[dict[str, Any]]
    cross_talk_count: int
    llm_calls_this_turn: int
    caps_tripped: list[str]
    turn_started_monotonic: float
    debrief_report: dict[str, Any] | None


def _load_state(data: dict[str, Any]) -> SessionState:
    return SessionState.model_validate(data)


def _dump_state(state: SessionState) -> dict[str, Any]:
    return state.model_dump(mode="json")


def _apply_and_record(
    state: SessionState,
    events_json: list[dict[str, Any]],
    action: EngineAction,
) -> tuple[SessionState, list[dict[str, Any]], str | None]:
    res = apply(state, action)
    if res.accepted:
        new_events = list(events_json)
        new_events.extend(ev.model_dump(mode="json") for ev in res.events)
        return res.state, new_events, None
    err_msg = res.rejection.message if res.rejection else "action rejected"
    return state, events_json, err_msg


def _build_debrief(
    state: SessionState,
    transcript: list[dict[str, Any]],
    personas: dict[str, InvestorPersonaConfig],
) -> dict[str, Any]:
    challenged = [
        {
            "claim_id": c.id,
            "statement": c.statement,
            "status": str(c.status),
            "evidence_refs": list(c.evidence_refs),
        }
        for c in state.claims.values()
        if str(c.status) != "unverified"
    ]
    defended = [
        c
        for c in challenged
        if c["status"] in {"supported", "corrected_by_founder"}
    ]
    unresolved_objections = [
        {
            "objection_id": o.id,
            "investor_id": o.investor_id,
            "severity": str(o.severity),
            "state": str(o.state),
            "summary": o.summary,
        }
        for o in state.objections.values()
        if o.state in {ObjectionState.OPEN, ObjectionState.ADDRESSED}
    ]
    contradictions = [
        {
            "claim_id": c.id,
            "contradicts": list(c.contradicts_claim_ids),
            "statement": c.statement,
        }
        for c in state.claims.values()
        if c.contradicts_claim_ids
    ]
    tactical_bluffs = [
        {
            "investor_id": m.get("investor_id"),
            "round": m.get("round"),
            "message": m.get("message"),
        }
        for m in transcript
        if m.get("tactical_bluff") is True
    ]
    investor_outcomes = []
    for iid, inv in state.investors.items():
        inv_offers = [o for o in state.offers.values() if iid in o.investor_ids]
        inv_objs = [o for o in state.objections.values() if o.investor_id == iid]
        persona = personas.get(iid)
        investor_outcomes.append(
            {
                "investor_id": iid,
                "name": inv.name,
                "role": inv.role,
                "final_status": str(inv.status),
                "final_posture": str(
                    inv.posture(state.config.effective_offer_threshold(state.difficulty))
                ),
                "budget_remaining_inr": inv.budget_remaining_inr,
                "offers_count": len(inv_offers),
                "open_objections_count": sum(
                    1 for o in inv_objs if o.state == ObjectionState.OPEN
                ),
                "private_objectives_revealed": dict(
                    persona.private_objectives if persona else inv.private_objectives
                ),
            }
        )

    what_would_have_helped: list[str] = []
    for obj in unresolved_objections:
        what_would_have_helped.append(f"Resolve {obj['investor_id']} objection: {obj['summary']}")
    if not state.evidence:
        what_would_have_helped.append(
            "Supply verifiable documents (bank statements, pilot letters)."
        )

    return {
        "verdict_status": str(state.status),
        "verdict_reason": state.verdict_reason,
        "total_equity_committed_bps": state.total_equity_committed_bps,
        "challenged_claims": challenged,
        "defended_claims": defended,
        "unresolved_objections": unresolved_objections,
        "contradictions": contradictions,
        "tactical_bluffs": tactical_bluffs,
        "manipulation_attempts": list(state.manipulation_attempts),
        "investor_outcomes": investor_outcomes,
        "what_would_have_helped": what_would_have_helped,
    }


class ArenaOrchestrator:
    """Persistent LangGraph session orchestrator backed by SQLite & EvidenceStore."""

    def __init__(
        self,
        *,
        router: ProviderRouter,
        evidence_store: EvidenceStore,
        checkpoint_db_path: Path | str = ":memory:",
        simulation_config: SimulationConfig | None = None,
        personas_dir: Path | str = Path("config/investors"),
        include_predatory: bool = False,
        caps: OrchestrationCaps | None = None,
        curated_dir: Path | str = Path("data/curated"),
    ) -> None:
        self.router = router
        self.evidence_store = evidence_store
        self.market_graph = MarketKnowledgeGraph()
        self.sim_config = simulation_config or SimulationConfig()
        self.personas = load_investor_personas(
            personas_dir, include_predatory=include_predatory
        )
        self.caps = caps or OrchestrationCaps()

        db_str = str(checkpoint_db_path)
        if db_str != ":memory:":
            Path(db_str).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_str, check_same_thread=False)
        if db_str != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._checkpointer = SqliteSaver(self._conn)
        self._checkpointer.setup()

        self._load_curated_evidence(Path(curated_dir))
        self.graph = self._compile_graph()

    def _load_curated_evidence(self, curated_dir: Path) -> None:
        if not curated_dir.exists():
            return
        for doc_path in sorted(curated_dir.glob("*.md")):
            if doc_path.name.upper() == "SOURCES.MD":
                continue
            chunks = chunk_document(
                filename=doc_path.name,
                content=doc_path.read_bytes(),
                scope_id="curated_global",
                source_type="curated_public",
            )
            self.evidence_store.add_chunks(chunks)

    def _compile_graph(self) -> Any:
        builder = StateGraph(GraphState)
        nodes: list[tuple[str, Any]] = [
            ("intake_sanitize", self._node_intake_sanitize),
            ("claim_extract", self._node_claim_extract),
            ("contradiction_check", self._node_contradiction_check),
            ("objection_update", self._node_objection_update),
            ("route_turn", self._node_route_turn),
            ("run_investors", self._node_run_investors),
            ("action_validate", self._node_action_validate),
            ("commit_events", self._node_commit_events),
            ("investor_cross_talk", self._node_investor_cross_talk),
            ("phase_advance", self._node_phase_advance),
            ("verdict_debrief", self._node_verdict_debrief),
        ]
        for node_name, fn in nodes:
            builder.add_node(node_name, cast(Any, fn))

        builder.add_edge(START, "intake_sanitize")
        builder.add_edge("intake_sanitize", "claim_extract")
        builder.add_edge("claim_extract", "contradiction_check")
        builder.add_edge("contradiction_check", "objection_update")
        builder.add_edge("objection_update", "route_turn")
        builder.add_conditional_edges(
            "route_turn",
            self._after_route_turn,
            {"run_investors": "run_investors", "verdict_debrief": "verdict_debrief"},
        )
        builder.add_edge("run_investors", "action_validate")
        builder.add_edge("action_validate", "commit_events")
        builder.add_conditional_edges(
            "commit_events",
            self._after_commit_events,
            {
                "cross_talk": "investor_cross_talk",
                "phase_advance": "phase_advance",
                "verdict_debrief": "verdict_debrief",
            },
        )
        builder.add_edge("investor_cross_talk", "phase_advance")
        builder.add_conditional_edges(
            "phase_advance",
            self._after_phase_advance,
            {"done": END, "verdict_debrief": "verdict_debrief"},
        )
        builder.add_edge("verdict_debrief", END)

        return builder.compile(checkpointer=self._checkpointer)

    def _node_intake_sanitize(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        events_json = list(gstate["events_json"])
        transcript = list(gstate["transcript_messages"])
        msg = gstate["founder_message"].strip()

        flagged, labels = classify_prompt_injection(msg)
        if flagged and state.status == SessionStatus.ACTIVE:
            state, events_json, _ = _apply_and_record(
                state,
                events_json,
                RecordManipulationAttemptAction(message_excerpt=msg[:450]),
            )
            logger.warning(
                "Prompt injection attempt flagged",
                extra={"session_id": state.session_id, "correlation_id": ",".join(labels)},
            )

        if msg:
            transcript.append(
                {
                    "speaker": "founder",
                    "role": "Founder",
                    "round": state.round,
                    "phase": str(state.phase),
                    "message": msg,
                }
            )

        kind = gstate.get("founder_action_kind", "pitch")
        if state.status == SessionStatus.ACTIVE:
            if state.phase == SessionPhase.ONBOARDING:
                state, events_json, _ = _apply_and_record(
                    state, events_json, AdvancePhaseAction(target_phase=SessionPhase.OPENING_PITCH)
                )
            elif kind == "walk_away":
                state, events_json, _ = _apply_and_record(
                    state, events_json, AbandonSessionAction(reason="founder_walked_away")
                )
            elif kind == "accept_offer" and gstate.get("target_offer_id"):
                state, events_json, err = _apply_and_record(
                    state,
                    events_json,
                    AcceptOfferAction(offer_id=str(gstate["target_offer_id"])),
                )
                if err:
                    transcript.append(
                        {
                            "speaker": "system",
                            "role": "Arena Rules",
                            "round": state.round,
                            "message": err,
                        }
                    )
            elif kind == "reject_offer" and gstate.get("target_offer_id"):
                state, events_json, _ = _apply_and_record(
                    state,
                    events_json,
                    RejectOfferAction(offer_id=str(gstate["target_offer_id"])),
                )
            elif kind == "counter_offer" and gstate.get("target_offer_id"):
                counter_amt = gstate.get("counter_amount_inr")
                counter_eq = gstate.get("counter_equity_bps")
                parent = state.offers.get(str(gstate["target_offer_id"]))
                if (
                    parent
                    and parent.investor_ids
                    and counter_amt is not None
                    and counter_eq is not None
                ):
                    iid = parent.investor_ids[0]
                    cid = f"OFF_C_{state.round}_{state.event_count + 1}"
                    state, events_json, err = _apply_and_record(
                        state,
                        events_json,
                        CounterOfferAction(
                            offer_id=cid,
                            parent_offer_id=parent.id,
                            contributions=(
                                OfferContribution(
                                    investor_id=iid,
                                    amount_inr=counter_amt,
                                    equity_bps=counter_eq,
                                ),
                            ),
                            actor_id="founder",
                        ),
                    )
                    if err:
                        transcript.append(
                            {
                                "speaker": "system",
                                "role": "Arena Rules",
                                "round": state.round,
                                "message": err,
                            }
                        )

        return {
            "session_state_json": _dump_state(state),
            "events_json": events_json,
            "transcript_messages": transcript,
            "injection_flagged": flagged,
            "injection_labels": labels,
            "llm_calls_this_turn": 0,
            "cross_talk_count": 0,
            "proposed_envelopes": {},
            "retrieved_evidence": {},
            "validation_errors": {},
            "caps_tripped": [],
            "turn_started_monotonic": time.monotonic(),
        }

    def _node_claim_extract(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE or gstate["injection_flagged"]:
            return {}
        events_json = list(gstate["events_json"])
        extracted = extract_claims_from_text(
            gstate["founder_message"],
            round_made=state.round,
            existing_count=len(state.claims),
        )
        for claim in extracted:
            state, events_json, _ = _apply_and_record(
                state, events_json, RegisterClaimAction(claim=claim)
            )
        return {"session_state_json": _dump_state(state), "events_json": events_json}

    def _node_contradiction_check(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE:
            return {}
        events_json = list(gstate["events_json"])
        findings = detect_numeric_contradictions(state.claims)
        fin_id = "fin_skeptic" if "fin_skeptic" in state.investors else next(iter(state.investors))
        for finding in findings:
            obj_id = f"OBJ_CONTRA_{finding.claim_id}_{finding.contradicting_claim_id}"[:60]
            if obj_id in state.objections:
                continue
            state, events_json, _ = _apply_and_record(
                state,
                events_json,
                MarkContradictionAction(
                    claim_id=finding.claim_id,
                    contradicting_claim_id=finding.contradicting_claim_id,
                    investor_id=fin_id,
                    objection_id=obj_id,
                    summary=finding.reason[:480],
                    severity=ObjectionSeverity.CRITICAL,
                ),
            )
            state, events_json, _ = _apply_and_record(
                state,
                events_json,
                AdjustConfidenceAction(
                    investor_id=fin_id,
                    delta=-state.config.confidence.penalty_per_contradiction,
                    reason_kind="contradiction",
                    contradiction_claim_ids=(finding.claim_id, finding.contradicting_claim_id),
                ),
            )
        return {"session_state_json": _dump_state(state), "events_json": events_json}

    def _node_objection_update(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE:
            return {}
        events_json = list(gstate["events_json"])
        supplied = [ev for ev in gstate.get("supplied_evidence_ids", []) if ev in state.evidence]
        correct_id = gstate.get("correct_claim_id")

        if correct_id and correct_id in state.claims and gstate["founder_message"]:
            state, events_json, _ = _apply_and_record(
                state,
                events_json,
                CorrectClaimAction(
                    claim_id=correct_id,
                    corrected_statement=gstate["founder_message"][:900],
                    reason="Founder clarified during defense.",
                    evidence_id=supplied[0] if supplied else None,
                    prompt_before_caught=True,
                ),
            )

        boosted_investors: set[str] = set()
        if supplied:
            # Resolve open or addressed objections linked to supplied defense evidence.
            for obj in list(state.objections.values()):
                if obj.state in {ObjectionState.OPEN, ObjectionState.ADDRESSED}:
                    state, events_json, _ = _apply_and_record(
                        state,
                        events_json,
                        ResolveObjectionAction(
                            objection_id=obj.id,
                            evidence_refs=tuple(supplied[:2]),
                            new_state=ObjectionState.RESOLVED,
                            concession_note="Supporting evidence supplied by founder.",
                        ),
                    )
                    res_gain = _apply_and_record(
                        state,
                        events_json,
                        AdjustConfidenceAction(
                            investor_id=obj.investor_id,
                            delta=state.config.confidence.gain_per_resolved_objection,
                            reason_kind="resolved_objection",
                            evidence_refs=tuple(supplied[:2]),
                            resolved_objection_ids=(obj.id,),
                        ),
                    )
                    state, events_json, _ = res_gain
                    boosted_investors.add(obj.investor_id)

            # Proactively validate unverified active claims supported by supplied primary docs.
            primary_ev_id = supplied[0]
            primary_ev = state.evidence.get(primary_ev_id)
            if primary_ev is not None:
                supported_any = False
                for cid, claim in list(state.claims.items()):
                    if claim.status == ClaimStatus.UNVERIFIED:
                        state, events_json, err_att = _apply_and_record(
                            state,
                            events_json,
                            AttachEvidenceAction(
                                evidence=primary_ev,
                                target_claim_id=cid,
                                support_kind="supports",
                            ),
                        )
                        if err_att is None:
                            supported_any = True
                if supported_any:
                    gain = state.config.confidence.gain_per_supported_evidence
                    for iid, inv in state.investors.items():
                        if iid in boosted_investors or inv.status != InvestorStatus.PARTICIPATING:
                            continue
                        has_critical = any(
                            o.investor_id == iid
                            and o.severity == ObjectionSeverity.CRITICAL
                            and o.state in {ObjectionState.OPEN, ObjectionState.ADDRESSED}
                            for o in state.objections.values()
                        )
                        if has_critical:
                            continue
                        state, events_json, _ = _apply_and_record(
                            state,
                            events_json,
                            AdjustConfidenceAction(
                                investor_id=iid,
                                delta=gain,
                                reason_kind="supported_evidence",
                                evidence_refs=tuple(supplied[:2]),
                            ),
                        )
        return {"session_state_json": _dump_state(state), "events_json": events_json}

    def _node_route_turn(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE:
            return {"selected_investors": []}
        selected = route_investors_for_turn(
            state,
            self.personas,
            max_speakers=self.caps.max_investors_per_turn,
            founder_message=gstate["founder_message"],
        )
        return {"selected_investors": selected}

    def _after_route_turn(self, gstate: GraphState) -> str:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE or not gstate["selected_investors"]:
            return "verdict_debrief"
        return "run_investors"

    def _invoke_single_investor(
        self,
        iid: str,
        state: SessionState,
        gstate: GraphState,
    ) -> tuple[str, InvestorTurnEnvelope, list[dict[str, str]], int]:
        persona = self.personas[iid]
        calls_used = 0
        snippets: list[dict[str, str]] = []

        # Pre-surface founder-uploaded session evidence & Market Graph multi-hop intel.
        if state.evidence:
            query_txt = f"{gstate['founder_message']} {' '.join(persona.priority_domains)}".strip()
            session_hits = self.evidence_store.search(
                query_txt, scope_id=state.session_id, include_curated=False, limit=3
            )
            if not session_hits:
                session_hits = list(
                    self.evidence_store.get_scope_passages(
                        state.session_id, include_curated=False
                    ).values()
                )[:3]
            snippets = [
                {
                    "id": p.evidence_id,
                    "source": f"{p.source_reference} ({p.excerpt_locator})",
                    "text": p.text,
                }
                for p in session_hits
            ]

        if iid == "market_detective":
            mg_query = (
                f"{state.founder.startup_name} {state.founder.summary} {gstate['founder_message']}"
            ).strip()
            mg_paths = self.market_graph.query_multi_hop(mg_query, max_hops=3, limit=2)
            if mg_paths:
                self.evidence_store.add_chunks(
                    [gp.to_chunk(scope_id="curated_global") for gp in mg_paths]
                )
                for gp in mg_paths:
                    snippets.append(
                        {
                            "id": gp.evidence_id,
                            "source": f"Market Graph Inference ({' -> '.join(gp.node_labels)})",
                            "text": gp.summary,
                        }
                    )

        messages = assemble_investor_messages(
            state,
            persona,
            gstate["founder_message"],
            retrieved_snippets=snippets or None,
            injection_flagged=gstate["injection_flagged"],
        )
        env, _meta = self.router.generate_investor_turn(
            iid, messages, purpose=f"turn:{state.session_id}:r{state.round}:{iid}"
        )
        calls_used += 1

        # Optional bounded 1-step tool execution if investor asks to retrieve evidence.
        if isinstance(env.action, RetrieveEvidenceToolAction):
            hits = self.evidence_store.search(
                env.action.query, scope_id=state.session_id, include_curated=True, limit=3
            )
            snippets = [
                {
                    "id": p.evidence_id,
                    "source": f"{p.source_reference} ({p.excerpt_locator})",
                    "text": p.text,
                }
                for p in hits
            ]
            mg_paths = self.market_graph.query_multi_hop(env.action.query, max_hops=3, limit=2)
            if mg_paths:
                self.evidence_store.add_chunks(
                    [gp.to_chunk(scope_id="curated_global") for gp in mg_paths]
                )
                existing_ids = {s["id"] for s in snippets}
                for gp in mg_paths:
                    if gp.evidence_id not in existing_ids:
                        snippets.append(
                            {
                                "id": gp.evidence_id,
                                "source": (
                                    f"Market Graph Inference ({' -> '.join(gp.node_labels)})"
                                ),
                                "text": gp.summary,
                            }
                        )
            followup_msgs = assemble_investor_messages(
                state,
                persona,
                gstate["founder_message"],
                retrieved_snippets=snippets,
                injection_flagged=gstate["injection_flagged"],
            )
            env, _ = self.router.generate_investor_turn(
                iid, followup_msgs, purpose=f"turn_post_rag:{state.session_id}:{iid}"
            )
            calls_used += 1

        return iid, env, snippets, calls_used

    def _node_run_investors(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        selected = gstate["selected_investors"]
        caps_tripped = list(gstate["caps_tripped"])
        calls_used = gstate["llm_calls_this_turn"]

        proposed: dict[str, dict[str, Any]] = {}
        retrieved: dict[str, list[dict[str, str]]] = {}

        budgeted_investors = []
        for iid in selected:
            if calls_used >= self.caps.max_llm_calls_per_turn:
                caps_tripped.append("max_llm_calls_per_turn")
                break
            elapsed = time.monotonic() - gstate["turn_started_monotonic"]
            if elapsed > self.caps.wall_clock_timeout_s:
                caps_tripped.append("wall_clock_timeout_s")
                break
            budgeted_investors.append(iid)
            calls_used += 1

        pool = ThreadPoolExecutor(max_workers=max(1, len(budgeted_investors)))
        future_map = {
            pool.submit(self._invoke_single_investor, iid, state, gstate): iid
            for iid in budgeted_investors
        }
        elapsed_now = time.monotonic() - gstate["turn_started_monotonic"]
        remaining = max(1.0, self.caps.wall_clock_timeout_s - elapsed_now)
        done, not_done = wait(future_map.keys(), timeout=remaining)
        for fut in done:
            iid = future_map[fut]
            try:
                res_iid, env, snippets, used = fut.result()
                proposed[res_iid] = env.model_dump(mode="json")
                if snippets:
                    retrieved[res_iid] = snippets
                calls_used = max(calls_used, gstate["llm_calls_this_turn"] + used)
            except Exception as exc:
                logger.warning("Investor future failed (%s): %s", iid, type(exc).__name__)
                proposed[iid] = InvestorTurnEnvelope(
                    action=RequestClarificationAction(
                        investor_id=iid,
                        message="Provide verifiable metrics and documentation before we continue.",
                        rationale="Safe degradation after investor invocation error.",
                    ),
                    inferred_notes=("Investor invocation degraded safely.",),
                ).model_dump(mode="json")
        if not_done:
            caps_tripped.append("wall_clock_timeout_s")
            for fut in not_done:
                fut.cancel()
                iid = future_map[fut]
                proposed[iid] = InvestorTurnEnvelope(
                    action=RequestClarificationAction(
                        investor_id=iid,
                        message="Time cap reached; please clarify your primary claim.",
                        rationale="Safe degradation after wall_clock_timeout_s.",
                    ),
                    inferred_notes=("Wall-clock turn cap tripped.",),
                ).model_dump(mode="json")
        pool.shutdown(wait=False, cancel_futures=True)

        return {
            "proposed_envelopes": proposed,
            "retrieved_evidence": retrieved,
            "llm_calls_this_turn": calls_used,
            "caps_tripped": caps_tripped,
        }

    def _node_action_validate(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        scope_passages = self.evidence_store.get_scope_passages(
            state.session_id, include_curated=True
        )
        available_ev_ids = set(scope_passages.keys()) | set(state.evidence.keys())

        validated: dict[str, dict[str, Any]] = {}
        all_errors: dict[str, list[str]] = {}
        calls_used = gstate["llm_calls_this_turn"]

        for iid, raw_env in gstate["proposed_envelopes"].items():
            persona = self.personas[iid]
            env = InvestorTurnEnvelope.model_validate(raw_env)
            errs = validate_proposed_action(
                env, state=state, persona=persona, available_evidence_ids=available_ev_ids
            )
            if env.action.cited_evidence_ids:
                cit = validate_citations(
                    env.action.cited_evidence_ids, scope_passages, scope_id=state.session_id
                )
                errs.extend(cit.rejection_reasons)

            if errs and calls_used < self.caps.max_llm_calls_per_turn:
                # 1 bounded retry with validation errors explained.
                retry_msgs = assemble_investor_messages(
                    state,
                    persona,
                    gstate["founder_message"] + f"\n[VALIDATION ERROR TO FIX: {'; '.join(errs)}]",
                    retrieved_snippets=gstate["retrieved_evidence"].get(iid),
                    injection_flagged=gstate["injection_flagged"],
                )
                env, _ = self.router.generate_investor_turn(
                    iid, retry_msgs, purpose=f"retry_validate:{state.session_id}:{iid}"
                )
                calls_used += 1
                errs = validate_proposed_action(
                    env, state=state, persona=persona, available_evidence_ids=available_ev_ids
                )
                if env.action.cited_evidence_ids:
                    cit = validate_citations(
                        env.action.cited_evidence_ids, scope_passages, scope_id=state.session_id
                    )
                    errs.extend(cit.rejection_reasons)

            if errs:
                all_errors[iid] = errs
                env = InvestorTurnEnvelope(
                    action=RequestClarificationAction(
                        investor_id=iid,
                        message="Provide verifiable documentation before we proceed.",
                        rationale=f"Validation fallback: {'; '.join(errs)[:200]}",
                    ),
                    inferred_notes=(
                        "Action degraded to safe clarification after validation error.",
                    ),
                )
            validated[iid] = env.model_dump(mode="json")

        return {
            "proposed_envelopes": validated,
            "validation_errors": all_errors,
            "llm_calls_this_turn": calls_used,
        }

    def _node_commit_events(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        events_json = list(gstate["events_json"])
        transcript = list(gstate["transcript_messages"])

        for iid, raw_env in gstate["proposed_envelopes"].items():
            if state.status != SessionStatus.ACTIVE:
                break
            env = InvestorTurnEnvelope.model_validate(raw_env)
            act = env.action
            persona = self.personas[iid]

            if isinstance(act, ChallengeClaimAction):
                obj_id = f"OBJ_{iid}_{state.round}_{state.event_count + 1}"[:60]
                state, events_json, _ = _apply_and_record(
                    state,
                    events_json,
                    OpenObjectionAction(
                        objection=Objection(
                            id=obj_id,
                            investor_id=iid,
                            target_claim_id=act.claim_id,
                            summary=act.message[:480],
                            severity=act.severity,
                        )
                    ),
                )
            elif isinstance(act, ProposeOfferProposalAction):
                off_id = f"OFF_{iid}_{state.round}_{state.event_count + 1}"[:60]
                state, events_json, err = _apply_and_record(
                    state,
                    events_json,
                    ProposeOfferAction(
                        offer_id=off_id,
                        contributions=(
                            OfferContribution(
                                investor_id=iid,
                                amount_inr=act.amount_inr,
                                equity_bps=act.equity_bps,
                            ),
                        ),
                        conditions=act.conditions,
                    ),
                )
                if err:
                    # Engine rejected invalid/low-confidence offer; keep message as observation.
                    logger.info("Engine rejected proposed offer: %s", err)
            elif isinstance(act, WithdrawOfferProposalAction):
                state, events_json, _ = _apply_and_record(
                    state,
                    events_json,
                    WithdrawOfferAction(offer_id=act.offer_id, investor_id=iid),
                )
            elif isinstance(act, (RejectInvestmentAction, EndParticipationProposalAction)):
                state, events_json, _ = _apply_and_record(
                    state,
                    events_json,
                    EndInvestorParticipationAction(investor_id=iid, reason=act.message[:250]),
                )

            transcript.append(
                {
                    "speaker": iid,
                    "investor_id": iid,
                    "name": persona.name,
                    "role": persona.role,
                    "round": state.round,
                    "phase": str(state.phase),
                    "action_type": act.action_type,
                    "message": act.message,
                    "rationale": act.rationale,
                    "cited_evidence_ids": list(act.cited_evidence_ids),
                    "inferred_notes": list(env.inferred_notes),
                    "tactical_bluff": act.tactical_bluff,
                }
            )

        return {
            "session_state_json": _dump_state(state),
            "events_json": events_json,
            "transcript_messages": transcript,
        }

    def _after_commit_events(self, gstate: GraphState) -> str:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE:
            return "verdict_debrief"
        if (
            state.phase in {SessionPhase.INVESTOR_DELIBERATION, SessionPhase.NEGOTIATION}
            and gstate["cross_talk_count"] < self.caps.max_cross_talk_per_round
            and len(gstate["selected_investors"]) >= 2
        ):
            return "cross_talk"
        return "phase_advance"

    def _node_investor_cross_talk(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        transcript = list(gstate["transcript_messages"])
        selected = gstate["selected_investors"]
        count = gstate["cross_talk_count"]
        if len(selected) < 2 or count >= self.caps.max_cross_talk_per_round:
            return {}

        speaker_id = selected[-1]
        other_id = selected[0]
        other_msg = next(
            (m["message"] for m in reversed(transcript) if m.get("investor_id") == other_id),
            "",
        )
        persona = self.personas[speaker_id]
        msgs = assemble_investor_messages(
            state,
            persona,
            gstate["founder_message"],
            cross_talk_context=f"{other_id} publicly stated: '{other_msg[:300]}'",
        )
        env, _ = self.router.generate_investor_turn(
            speaker_id, msgs, purpose=f"crosstalk:{state.session_id}:{speaker_id}"
        )
        act = env.action
        if isinstance(act, RespondToInvestorAction) or act.message:
            transcript.append(
                {
                    "speaker": speaker_id,
                    "investor_id": speaker_id,
                    "name": persona.name,
                    "role": persona.role,
                    "round": state.round,
                    "phase": str(state.phase),
                    "action_type": "respond_to_investor",
                    "message": act.message,
                    "rationale": act.rationale,
                    "cited_evidence_ids": [],
                    "inferred_notes": list(env.inferred_notes),
                    "tactical_bluff": act.tactical_bluff,
                }
            )
            count += 1
        return {"transcript_messages": transcript, "cross_talk_count": count}

    def _node_phase_advance(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        events_json = list(gstate["events_json"])
        if state.status != SessionStatus.ACTIVE:
            return {}

        next_phase_map = {
            SessionPhase.OPENING_PITCH: SessionPhase.INVESTOR_ASSESSMENT,
            SessionPhase.INVESTOR_ASSESSMENT: SessionPhase.CROSS_EXAMINATION,
            SessionPhase.CROSS_EXAMINATION: SessionPhase.FOUNDER_DEFENSE,
            SessionPhase.FOUNDER_DEFENSE: (
                SessionPhase.INVESTOR_DELIBERATION
                if state.round >= max(2, state.max_rounds - 3)
                else SessionPhase.CROSS_EXAMINATION
            ),
            SessionPhase.INVESTOR_DELIBERATION: SessionPhase.NEGOTIATION,
            SessionPhase.NEGOTIATION: SessionPhase.NEGOTIATION,
        }
        target = next_phase_map.get(state.phase)
        if target and target != state.phase:
            state, events_json, _ = _apply_and_record(
                state, events_json, AdvancePhaseAction(target_phase=target)
            )
        if state.status == SessionStatus.ACTIVE and state.phase not in {
            SessionPhase.OPENING_PITCH,
            SessionPhase.INVESTOR_ASSESSMENT,
        }:
            state, events_json, _ = _apply_and_record(state, events_json, AdvanceRoundAction())
        return {"session_state_json": _dump_state(state), "events_json": events_json}

    def _after_phase_advance(self, gstate: GraphState) -> str:
        state = _load_state(gstate["session_state_json"])
        if state.status != SessionStatus.ACTIVE:
            return "verdict_debrief"
        return "done"

    def _node_verdict_debrief(self, gstate: GraphState) -> dict[str, Any]:
        state = _load_state(gstate["session_state_json"])
        events_json = list(gstate["events_json"])
        if state.phase == SessionPhase.VERDICT:
            state, events_json, _ = _apply_and_record(
                state, events_json, AdvancePhaseAction(target_phase=SessionPhase.DEBRIEF)
            )
        debrief = _build_debrief(state, gstate["transcript_messages"], self.personas)
        return {
            "session_state_json": _dump_state(state),
            "events_json": events_json,
            "debrief_report": debrief,
        }

    def start_session(
        self,
        *,
        session_id: str,
        founder: FounderProfile,
        difficulty: DifficultyLevel = DifficultyLevel.STANDARD,
        seed: int = 42,
    ) -> dict[str, Any]:
        investors = [
            p.to_investor_state(self.sim_config.confidence.initial_value)
            for p in self.personas.values()
        ]
        state = create_session(
            session_id=session_id,
            founder=founder,
            investors=investors,
            config=self.sim_config,
            difficulty=difficulty,
            seed=seed,
        )
        initial_graph_state: GraphState = {
            "session_state_json": _dump_state(state),
            "events_json": [],
            "founder_message": "",
            "founder_action_kind": "pitch",
            "target_offer_id": None,
            "counter_amount_inr": None,
            "counter_equity_bps": None,
            "supplied_evidence_ids": [],
            "correct_claim_id": None,
            "injection_flagged": False,
            "injection_labels": [],
            "selected_investors": [],
            "proposed_envelopes": {},
            "retrieved_evidence": {},
            "validation_errors": {},
            "transcript_messages": [],
            "cross_talk_count": 0,
            "llm_calls_this_turn": 0,
            "caps_tripped": [],
            "turn_started_monotonic": time.monotonic(),
            "debrief_report": None,
        }
        config = {"configurable": {"thread_id": session_id}}
        self.graph.update_state(config, initial_graph_state)
        return self.get_public_snapshot(session_id)

    def run_founder_turn(
        self,
        session_id: str,
        founder_message: str,
        *,
        action_kind: str = "pitch",
        target_offer_id: str | None = None,
        counter_amount_inr: int | None = None,
        counter_equity_bps: int | None = None,
        supplied_evidence_ids: list[str] | None = None,
        correct_claim_id: str | None = None,
    ) -> dict[str, Any]:
        config = {
            "configurable": {"thread_id": session_id},
            "recursion_limit": self.caps.graph_recursion_limit,
        }
        snapshot = self.graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise KeyError(f"Session '{session_id}' not found in checkpointer.")

        payload = {
            "founder_message": founder_message,
            "founder_action_kind": action_kind,
            "target_offer_id": target_offer_id,
            "counter_amount_inr": counter_amount_inr,
            "counter_equity_bps": counter_equity_bps,
            "supplied_evidence_ids": list(supplied_evidence_ids or []),
            "correct_claim_id": correct_claim_id,
        }
        self.graph.invoke(payload, config=config)
        return self.get_public_snapshot(session_id)

    def get_state(self, session_id: str) -> SessionState:
        snapshot = self.graph.get_state({"configurable": {"thread_id": session_id}})
        if not snapshot or not snapshot.values:
            raise KeyError(f"Session '{session_id}' not found.")
        return _load_state(snapshot.values["session_state_json"])

    def get_events(self, session_id: str) -> list[EngineEvent]:
        snapshot = self.graph.get_state({"configurable": {"thread_id": session_id}})
        if not snapshot or not snapshot.values:
            raise KeyError(f"Session '{session_id}' not found.")
        return [EngineEvent.model_validate(e) for e in snapshot.values["events_json"]]

    def get_public_snapshot(self, session_id: str) -> dict[str, Any]:
        snapshot = self.graph.get_state({"configurable": {"thread_id": session_id}})
        if not snapshot or not snapshot.values:
            raise KeyError(f"Session '{session_id}' not found.")
        state = _load_state(snapshot.values["session_state_json"])
        out = serialize_public_session(
            state, messages=list(snapshot.values.get("transcript_messages", []))
        )
        if state.phase == SessionPhase.DEBRIEF:
            out["debrief"] = snapshot.values.get("debrief_report")
        return out

    def close(self) -> None:
        self._conn.close()

export type SessionPhase =
  | "onboarding"
  | "opening_pitch"
  | "investor_assessment"
  | "cross_examination"
  | "founder_defense"
  | "investor_deliberation"
  | "negotiation"
  | "verdict"
  | "debrief";

export type SessionStatus = "active" | "deal_closed" | "no_deal" | "abandoned";
export type DifficultyLevel = "standard" | "demanding" | "adversarial";
export type InvestorPosture = "skeptical" | "wavering" | "leaning_in" | "committed" | "withdrawn";

export interface InvestorPublic {
  id: string;
  name: string;
  role: string;
  public_persona: string;
  status: string;
  posture: InvestorPosture;
  risk_tolerance: string;
  private_objectives?: Record<string, unknown>;
  budget_total_inr?: number;
  budget_remaining_inr?: number;
}

export interface ClaimRecord {
  id: string;
  statement: string;
  metric: string | null;
  normalized_annual_inr: number | null;
  status: string;
  evidence_refs: string[];
  contradicts_claim_ids: string[];
  round_made: number;
}

export interface EvidenceRecord {
  id: string;
  source_type: string;
  source_reference: string;
  excerpt_locator: string;
  retrieval_timestamp: string;
  provenance_hash: string;
  reliability_class: string;
  summary: string;
}

export interface ObjectionRecord {
  id: string;
  investor_id: string;
  target_claim_id: string | null;
  summary: string;
  severity: "minor" | "major" | "critical";
  state: "open" | "addressed" | "resolved" | "dismissed";
  resolution_evidence_refs: string[];
  round_opened: number;
}

export interface OfferRecord {
  id: string;
  investor_ids: string[];
  amount_inr: number;
  equity_bps: number;
  implied_post_money_valuation_inr: number;
  conditions: string[];
  status: "proposed" | "countered" | "accepted" | "rejected" | "withdrawn" | "expired";
  created_round: number;
  expires_after_round: number;
  parent_offer_id: string | null;
  proposed_by: string;
  simulation: boolean;
}

export interface TranscriptMessage {
  speaker: string;
  investor_id?: string;
  name?: string;
  role: string;
  round: number;
  phase?: string;
  action_type?: string;
  message: string;
  rationale?: string;
  cited_evidence_ids?: string[];
  inferred_notes?: string[];
  tactical_bluff?: boolean;
}

export interface DebriefReport {
  verdict_status: string;
  verdict_reason: string;
  total_equity_committed_bps: number;
  challenged_claims: Array<{
    claim_id: string;
    statement: string;
    status: string;
    evidence_refs: string[];
  }>;
  defended_claims: Array<{
    claim_id: string;
    statement: string;
    status: string;
  }>;
  unresolved_objections: Array<{
    objection_id: string;
    investor_id: string;
    severity: string;
    state: string;
    summary: string;
  }>;
  contradictions: Array<{
    claim_id: string;
    contradicts: string[];
    statement: string;
  }>;
  tactical_bluffs: Array<{
    investor_id: string | null;
    round: number | null;
    message: string;
  }>;
  manipulation_attempts: string[];
  investor_outcomes: Array<{
    investor_id: string;
    name: string;
    role: string;
    final_status: string;
    final_posture: string;
    budget_remaining_inr: number;
    offers_count: number;
    open_objections_count: number;
    private_objectives_revealed: Record<string, unknown>;
  }>;
  what_would_have_helped: string[];
}

export interface SessionSnapshot {
  session_id: string;
  simulation: boolean;
  phase: SessionPhase;
  round: number;
  max_rounds: number;
  status: SessionStatus;
  difficulty: DifficultyLevel;
  founder: {
    startup_name: string;
    summary: string;
    funding_ask_inr: number;
    equity_offered_bps: number;
    implied_post_money_valuation_inr: number;
    stage: string;
    authorized_repo: string | null;
  };
  investors: InvestorPublic[];
  claims: ClaimRecord[];
  evidence: EvidenceRecord[];
  objections: ObjectionRecord[];
  offers: OfferRecord[];
  total_equity_committed_bps: number;
  verdict_reason: string;
  manipulation_attempts_count: number;
  manipulation_attempts: string[];
  messages: TranscriptMessage[];
  debrief?: DebriefReport | null;
}

export interface RepoAuditResult {
  confirmed_findings: string[];
  uncertain_inferences: string[];
  services_count: number;
  imports: string[];
  routes: string[];
  evidence: EvidenceRecord;
  session: SessionSnapshot;
}

export interface MarketGraphNodeRef {
  id: string;
  label: string;
}

export interface MarketGraphPath {
  path_id: string;
  evidence_id: string;
  score: number;
  nodes: MarketGraphNodeRef[];
  relations: string[];
  summary: string;
  source_reference: string;
  reliability_class: string;
}

export interface MarketGraphResponse {
  session_id: string;
  query: string;
  paths: MarketGraphPath[];
  node_count: number;
  edge_count: number;
  mock_mode: boolean;
}

export function computeImpliedPostMoneyInr(amountInr: number, equityBps: number): number {
  if (!Number.isFinite(amountInr) || !Number.isFinite(equityBps) || amountInr <= 0 || equityBps <= 0) {
    return 0;
  }
  return Math.floor((Math.trunc(amountInr) * 10_000) / Math.trunc(equityBps));
}

export function formatInr(amountInr: number): string {
  if (amountInr >= 10_000_000) {
    return `₹${(amountInr / 10_000_000).toFixed(2)} Cr`;
  }
  if (amountInr >= 100_000) {
    return `₹${(amountInr / 100_000).toFixed(2)} L`;
  }
  return `₹${amountInr.toLocaleString("en-IN")}`;
}

export function formatBps(bps: number): string {
  return `${(bps / 100).toFixed(2)}%`;
}

export function getNextActionGuidance(session: SessionSnapshot): string {
  if (session.phase === "debrief" || session.status !== "active") {
    return "Session complete — review the evidence-linked debrief and revealed investor objectives below.";
  }
  const liveOffers = session.offers.filter((o) => o.status === "proposed" || o.status === "countered");
  if (liveOffers.length > 0) {
    return "Next action: Review live simulated offer(s) in the Offers panel to accept, counter, or reject.";
  }
  const openObjs = session.objections.filter((o) => o.state === "open" || o.state === "addressed");
  if (session.phase === "onboarding" || session.messages.length === 0) {
    return "Next action: Deliver your opening pitch with specific traction, revenue, and technical claims.";
  }
  if (openObjs.length > 0) {
    return `Next action: Answer ${openObjs.length} open investor objection(s) or upload supporting evidence.`;
  }
  return "Next action: Respond to the panel's questions or upload verifiable documents.";
}

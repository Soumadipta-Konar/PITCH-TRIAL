import type {
  DifficultyLevel,
  MarketGraphResponse,
  RepoAuditResult,
  SessionSnapshot,
} from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

export interface DemoPreset {
  demo_data: boolean;
  label: string;
  startup_name: string;
  summary: string;
  funding_ask_inr: number;
  equity_offered_bps: number;
  stage: string;
  opening_pitch: string;
}

export interface SessionEnvelope {
  session_id?: string;
  session_token?: string;
  session: SessionSnapshot;
  mock_mode: boolean;
}

async function parseJsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = (await res.json()) as { detail?: string };
      if (errBody.detail) {
        detail = errBody.detail;
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function fetchDemoPreset(): Promise<DemoPreset> {
  const res = await fetch(`${API_BASE}/api/demo/aarogya-preset`);
  return parseJsonOrThrow<DemoPreset>(res);
}

export async function createSession(payload: {
  startup_name: string;
  summary: string;
  funding_ask_inr: number;
  equity_offered_bps: number;
  stage: string;
  authorized_repo: string | null;
  difficulty: DifficultyLevel;
  include_predatory: boolean;
}): Promise<SessionEnvelope> {
  const res = await fetch(`${API_BASE}/api/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<SessionEnvelope>(res);
}

export async function getSession(sessionId: string, token: string): Promise<SessionEnvelope> {
  const res = await fetch(`${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}`, {
    headers: { "X-Session-Token": token },
  });
  return parseJsonOrThrow<SessionEnvelope>(res);
}

export async function submitFounderTurn(
  sessionId: string,
  token: string,
  payload: {
    message: string;
    action_kind:
      | "pitch"
      | "defense"
      | "accept_offer"
      | "reject_offer"
      | "counter_offer"
      | "walk_away";
    target_offer_id?: string;
    counter_amount_inr?: number;
    counter_equity_bps?: number;
    supplied_evidence_ids?: string[];
    correct_claim_id?: string;
  },
): Promise<SessionEnvelope> {
  const res = await fetch(`${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/turns`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-Token": token,
    },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<SessionEnvelope>(res);
}

export async function uploadEvidenceFile(
  sessionId: string,
  token: string,
  file: File,
  targetClaimId?: string,
): Promise<{ evidence_ids: string[]; session: SessionSnapshot }> {
  const form = new FormData();
  form.append("file", file);
  const qs = targetClaimId ? `?target_claim_id=${encodeURIComponent(targetClaimId)}` : "";
  const res = await fetch(
    `${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/evidence${qs}`,
    {
      method: "POST",
      headers: { "X-Session-Token": token },
      body: form,
    },
  );
  return parseJsonOrThrow<{ evidence_ids: string[]; session: SessionSnapshot }>(res);
}

export async function runRepoAudit(
  sessionId: string,
  token: string,
  repoPath?: string,
): Promise<RepoAuditResult> {
  const res = await fetch(
    `${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/repo-audit`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Session-Token": token,
      },
      body: JSON.stringify(repoPath ? { repo_path: repoPath } : {}),
    },
  );
  return parseJsonOrThrow<RepoAuditResult>(res);
}

export function buildStreamUrl(sessionId: string, token: string, lastEventId = 0): string {
  return `${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/stream?token=${encodeURIComponent(
    token,
  )}&last_event_id=${lastEventId}`;
}

export interface VoiceStatus {
  gnani_enabled: boolean;
  gnani_configured: boolean;
  offline_mode: boolean;
  budget_remaining_units: number;
}

export async function fetchVoiceStatus(): Promise<VoiceStatus> {
  const res = await fetch(`${API_BASE}/api/voice/status`);
  return parseJsonOrThrow<VoiceStatus>(res);
}

export async function transcribeSessionAudio(
  sessionId: string,
  token: string,
  audioBlob: Blob,
  language = "en-IN",
): Promise<{ text: string; used_voice_provider: boolean; fallback_reason?: string | null }> {
  const form = new FormData();
  form.append("file", audioBlob, "pitch.wav");
  const res = await fetch(
    `${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/voice/transcribe?language=${encodeURIComponent(
      language,
    )}`,
    {
      method: "POST",
      headers: { "X-Session-Token": token },
      body: form,
    },
  );
  return parseJsonOrThrow<{
    text: string;
    used_voice_provider: boolean;
    fallback_reason?: string | null;
  }>(res);
}

export async function synthesizeInvestorSpeech(
  sessionId: string,
  token: string,
  text: string,
  investorId: string,
  language = "en-IN",
): Promise<{ blob: Blob | null; used_voice_provider: boolean; fallback_reason?: string | null }> {
  const res = await fetch(
    `${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/voice/synthesize`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Session-Token": token,
      },
      body: JSON.stringify({ text, investor_id: investorId, language }),
    },
  );
  if (!res.ok) {
    return { blob: null, used_voice_provider: false, fallback_reason: `HTTP ${res.status}` };
  }
  const ctype = res.headers.get("content-type") ?? "";
  if (ctype.startsWith("audio/")) {
    const blob = await res.blob();
    return { blob, used_voice_provider: true, fallback_reason: null };
  }
  const body = (await res.json()) as {
    used_voice_provider?: boolean;
    fallback_reason?: string | null;
  };
  return {
    blob: null,
    used_voice_provider: Boolean(body.used_voice_provider),
    fallback_reason: body.fallback_reason ?? null,
  };
}

export async function fetchMarketGraph(
  sessionId: string,
  token: string,
  query?: string,
): Promise<MarketGraphResponse> {
  const qs = query?.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
  const res = await fetch(
    `${API_BASE}/api/sessions/${encodeURIComponent(sessionId)}/market-graph${qs}`,
    {
      headers: { "X-Session-Token": token },
    },
  );
  return parseJsonOrThrow<MarketGraphResponse>(res);
}

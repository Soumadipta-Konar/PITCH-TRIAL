import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ArenaView } from "../components/ArenaView";
import type { SessionSnapshot } from "../lib/types";

const BASE_SESSION: SessionSnapshot = {
  session_id: "sess_audit_test",
  status: "active",
  phase: "opening_pitch",
  round: 1,
  max_rounds: 8,
  difficulty: "standard",
  simulation: true,
  founder: {
    startup_name: "Aarogya Relay (Fictional)",
    summary: "Offline clinic triage platform",
    funding_ask_inr: 15_000_000,
    equity_offered_bps: 800,
    implied_post_money_valuation_inr: 187_500_000,
    stage: "seed",
    authorized_repo: "fixture://single_service_repo",
  },
  investors: [],
  claims: [],
  evidence: [],
  objections: [],
  offers: [],
  total_equity_committed_bps: 0,
  verdict_reason: "",
  manipulation_attempts_count: 0,
  manipulation_attempts: [],
  messages: [],
  debrief: null,
};

vi.mock("../lib/api", () => ({
  buildStreamUrl: (sid: string) => `http://localhost:8000/api/sessions/${sid}/stream`,
  getSession: vi.fn(async () => ({
    session: BASE_SESSION,
    mock_mode: true,
  })),
  submitFounderTurn: vi.fn(),
  uploadEvidenceFile: vi.fn(),
  runRepoAudit: vi.fn(async () => ({
    confirmed_findings: [
      "Inspected 1 files (1 Python, 0 JS/TS).",
      "Inspected code uses synchronous HTTP/client calls without async handlers or queue workers.",
    ],
    uncertain_inferences: [
      "Uncertain inference: Additional microservices outside this inspected repository snapshot cannot be ruled out.",
    ],
    services_count: 1,
    imports: ["fastapi", "requests"],
    routes: ["/health"],
    evidence: {
      id: "EV_REPO_abc123",
      source_type: "repo_static",
      source_reference: "fixture://single_service_repo",
      excerpt_locator: "files:1",
      retrieval_timestamp: "2026-12-13T00:00:00Z",
      provenance_hash: "sha256:abc123",
      reliability_class: "repo_static",
      summary: "Inspected 1 Python service.",
    },
    session: {
      ...BASE_SESSION,
      evidence: [
        {
          id: "EV_REPO_abc123",
          source_type: "repo_static",
          source_reference: "fixture://single_service_repo",
          excerpt_locator: "files:1",
          retrieval_timestamp: "2026-12-13T00:00:00Z",
          provenance_hash: "sha256:abc123",
          reliability_class: "repo_static",
          summary: "Inspected 1 Python service.",
        },
      ],
    },
  })),
  fetchVoiceStatus: vi.fn(async () => ({
    gnani_enabled: false,
    gnani_configured: false,
    offline_mode: true,
    budget_remaining_units: 0,
  })),
  transcribeSessionAudio: vi.fn(),
  synthesizeInvestorSpeech: vi.fn(),
}));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("ArenaView Ledger Static Repo Audit", () => {
  it("runs static repo audit and renders Confirmed Findings vs Uncertain Inferences", async () => {
    class FakeEventSource {
      onopen: (() => void) | null = null;
      onerror: (() => void) | null = null;
      addEventListener = vi.fn();
      close = vi.fn();
    }
    Object.defineProperty(window, "EventSource", {
      configurable: true,
      value: FakeEventSource,
    });

    sessionStorage.setItem("pitchtrial_token_sess_audit_test", "tok_audit_123");
    render(<ArenaView sessionId="sess_audit_test" />);

    const ledgerTab = await screen.findByRole("button", { name: /Ledger \(0\/0\)/i });
    fireEvent.click(ledgerTab);

    const auditBtn = screen.getByRole("button", { name: /Run Static Repo Audit/i });
    fireEvent.click(auditBtn);

    await waitFor(() => {
      expect(screen.getByText("Confirmed Findings")).toBeTruthy();
      expect(screen.getByText("Uncertain Inferences")).toBeTruthy();
      expect(screen.getByText(/synchronous HTTP\/client calls/i)).toBeTruthy();
      expect(screen.getByText("EV_REPO_abc123")).toBeTruthy();
      expect(screen.getByText("1 evidence linked")).toBeTruthy();
    });
  });
});

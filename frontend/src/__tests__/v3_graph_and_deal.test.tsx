import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ArenaView } from "../components/ArenaView";
import { computeImpliedPostMoneyInr, type SessionSnapshot } from "../lib/types";

const SESSION_WITH_OFFER: SessionSnapshot = {
  session_id: "sess_v3_test",
  status: "active",
  phase: "negotiation",
  round: 4,
  max_rounds: 8,
  difficulty: "standard",
  simulation: true,
  founder: {
    startup_name: "Aarogya Relay (Fictional)",
    summary: "Offline vernacular clinic triage",
    funding_ask_inr: 15_000_000,
    equity_offered_bps: 800,
    implied_post_money_valuation_inr: 187_500_000,
    stage: "seed",
    authorized_repo: null,
  },
  investors: [],
  claims: [],
  evidence: [],
  objections: [],
  offers: [
    {
      id: "offer_1",
      investor_ids: ["fin_skeptic"],
      amount_inr: 10_000_000,
      equity_bps: 1000,
      implied_post_money_valuation_inr: 100_000_000,
      conditions: ["Quarterly milestone audit"],
      status: "proposed",
      created_round: 4,
      expires_after_round: 6,
      parent_offer_id: null,
      proposed_by: "fin_skeptic",
      simulation: true,
    },
  ],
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
    session: SESSION_WITH_OFFER,
    mock_mode: true,
  })),
  fetchVoiceStatus: vi.fn(async () => ({
    gnani_enabled: false,
    gnani_configured: false,
    offline_mode: true,
    budget_remaining_units: 0,
  })),
  fetchMarketGraph: vi.fn(async () => ({
    session_id: "sess_v3_test",
    query: "SwasthyaFlow clinic",
    node_count: 17,
    edge_count: 18,
    mock_mode: true,
    paths: [
      {
        path_id: "mkg_path_1",
        evidence_id: "ev_mkg_1234567890",
        score: 2.1,
        nodes: [
          { id: "co:swasthyaflow", label: "SwasthyaFlow (Fictional)" },
          { id: "vc:apex_health", label: "Apex Digital Health Partners (Fictional)" },
          { id: "co:karyaops", label: "KaryaOps Cloud (Fictional)" },
        ],
        relations: ["funded_by", "also_invested_in"],
        summary: "[Graph Inference - Simulated Market Fixture] Multi-hop chain.",
        source_reference: "data/curated/SOURCES.md",
        reliability_class: "graph_inference",
      },
    ],
  })),
  submitFounderTurn: vi.fn(),
  uploadEvidenceFile: vi.fn(),
  runRepoAudit: vi.fn(),
  synthesizeInvestorSpeech: vi.fn(),
  transcribeSessionAudio: vi.fn(),
}));

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("PitchTrial v3 Arena features (Market Graph tab, counter preview, dossier export)", () => {
  it("computes deterministic integer post-money valuation cleanly", () => {
    expect(computeImpliedPostMoneyInr(10_000_000, 800)).toBe(125_000_000);
    expect(computeImpliedPostMoneyInr(0, 800)).toBe(0);
    expect(computeImpliedPostMoneyInr(10_000_000, 0)).toBe(0);
  });

  it("loads Multi-Hop Market Graph chains and previews counter-offer valuation", async () => {
    class MockEventSource {
      addEventListener() {}
      close() {}
    }
    vi.stubGlobal("EventSource", MockEventSource);
    const createUrlSpy = vi.fn(() => "blob:mock-dossier");
    const revokeUrlSpy = vi.fn();
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: createUrlSpy,
      revokeObjectURL: revokeUrlSpy,
    });

    sessionStorage.setItem("pitchtrial_token_sess_v3_test", "tok_test");
    render(<ArenaView sessionId="sess_v3_test" />);

    await waitFor(() => expect(screen.getByText(/offer_1|1.00 Cr for 10.00%/i)).toBeTruthy());

    // Counter preview check
    fireEvent.click(screen.getByRole("button", { name: /^Counter$/i }));
    const preview = await screen.findByLabelText("Counter Valuation Preview");
    expect(preview.textContent).toContain("₹12.50 Cr");
    expect(preview.textContent).toContain("Within 49% cap");

    // Export dossier click check
    fireEvent.click(screen.getByRole("button", { name: /Export Dossier/i }));
    expect(createUrlSpy).toHaveBeenCalledTimes(1);
    expect(revokeUrlSpy).toHaveBeenCalledTimes(1);

    // Market Graph tab check
    fireEvent.click(screen.getByRole("button", { name: /^Graph$/i }));
    await waitFor(() =>
      expect(screen.getByText(/Apex Digital Health Partners \(Fictional\)/i)).toBeTruthy(),
    );
    expect(screen.getByText(/Graph Inference · Simulated Fixture/i)).toBeTruthy();
    expect(screen.getByText(/17 nodes · 18 edges/i)).toBeTruthy();
  });
});

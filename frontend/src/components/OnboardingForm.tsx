"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { createSession, fetchDemoPreset } from "@/lib/api";
import { DifficultyLevel, formatBps, formatInr } from "@/lib/types";

export function OnboardingForm() {
  const router = useRouter();
  const [startupName, setStartupName] = useState("");
  const [summary, setSummary] = useState("");
  const [fundingAskInr, setFundingAskInr] = useState(15_000_000);
  const [equityBps, setEquityBps] = useState(800);
  const [stage, setStage] = useState("seed");
  const [authorizedRepo, setAuthorizedRepo] = useState("");
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("standard");
  const [includePredatory, setIncludePredatory] = useState(false);
  const [showGlossary, setShowGlossary] = useState(false);
  const [demoBadge, setDemoBadge] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const impliedValuation =
    equityBps > 0 ? Math.floor((fundingAskInr * 10_000) / equityBps) : 0;

  async function handleLoadDemo() {
    setError(null);
    try {
      const preset = await fetchDemoPreset();
      setStartupName(preset.startup_name);
      setSummary(preset.summary);
      setFundingAskInr(preset.funding_ask_inr);
      setEquityBps(preset.equity_offered_bps);
      setStage(preset.stage);
      setDemoBadge(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load demo preset.");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await createSession({
        startup_name: startupName.trim(),
        summary: summary.trim(),
        funding_ask_inr: Number(fundingAskInr),
        equity_offered_bps: Number(equityBps),
        stage,
        authorized_repo: authorizedRepo.trim() || null,
        difficulty,
        include_predatory: includePredatory,
      });
      if (created.session_id && created.session_token) {
        sessionStorage.setItem(
          `pitchtrial_token_${created.session_id}`,
          created.session_token,
        );
        router.push(`/arena/${encodeURIComponent(created.session_id)}`);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not initialize arena session.");
      setSubmitting(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-xl border border-arena-border bg-arena-navy p-6 sm:p-8 shadow-xl"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-arena-border pb-4">
        <div>
          <span className="font-mono text-xs uppercase tracking-widest text-arena-accent">
            Phase 1 · Startup Onboarding
          </span>
          <h2 className="mt-1 font-editorial text-2xl text-arena-ink">
            Enter the Investment Arena
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {demoBadge && (
            <span className="rounded border border-arena-accent/50 bg-arena-accent/15 px-2.5 py-1 font-mono text-xs text-arena-accent">
              Demo Data (Fictional)
            </span>
          )}
          <button
            type="button"
            onClick={handleLoadDemo}
            className="rounded border border-arena-border px-3 py-1.5 text-xs font-medium text-arena-ink hover:border-arena-accent hover:text-arena-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent"
          >
            Load Fictional Demo
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded border border-arena-danger/60 bg-arena-danger/15 px-4 py-3 text-sm text-arena-ink"
        >
          {error}
        </div>
      )}

      <div className="mt-6 grid grid-cols-1 gap-5 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label htmlFor="startupName" className="block text-sm font-medium text-arena-ink">
            Startup Name
          </label>
          <input
            id="startupName"
            required
            maxLength={120}
            value={startupName}
            onChange={(e) => setStartupName(e.target.value)}
            placeholder="e.g., Aarogya Relay"
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 text-sm text-arena-ink placeholder:text-arena-muted/60 focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="summary" className="block text-sm font-medium text-arena-ink">
            Problem, Solution & Target Market
          </label>
          <textarea
            id="summary"
            required
            rows={3}
            maxLength={2000}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Describe what you are building, who pays for it, and what traction or proof exists."
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 text-sm text-arena-ink placeholder:text-arena-muted/60 focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          />
        </div>

        <div>
          <label htmlFor="fundingAsk" className="block text-sm font-medium text-arena-ink">
            Simulated Funding Ask (INR)
          </label>
          <input
            id="fundingAsk"
            type="number"
            min={10000}
            step={50000}
            required
            value={fundingAskInr}
            onChange={(e) => setFundingAskInr(Number(e.target.value))}
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 font-mono text-sm text-arena-ink focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          />
          <p className="mt-1 font-mono text-xs text-arena-muted">
            {formatInr(fundingAskInr)} (Simulation)
          </p>
        </div>

        <div>
          <label htmlFor="equityBps" className="block text-sm font-medium text-arena-ink">
            Equity Offered (Basis Points: 100 bps = 1%)
          </label>
          <input
            id="equityBps"
            type="number"
            min={1}
            max={4900}
            required
            value={equityBps}
            onChange={(e) => setEquityBps(Number(e.target.value))}
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 font-mono text-sm text-arena-ink focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          />
          <p className="mt-1 font-mono text-xs text-arena-muted">
            {formatBps(equityBps)} · Implied Post-Money:{" "}
            <span className="text-arena-accent">{formatInr(impliedValuation)}</span>
          </p>
        </div>

        <div>
          <label htmlFor="stage" className="block text-sm font-medium text-arena-ink">
            Company Stage
          </label>
          <select
            id="stage"
            value={stage}
            onChange={(e) => setStage(e.target.value)}
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 text-sm text-arena-ink focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          >
            <option value="pre-seed">Pre-Seed</option>
            <option value="seed">Seed</option>
            <option value="series-a">Series A</option>
          </select>
        </div>

        <div>
          <label htmlFor="difficulty" className="block text-sm font-medium text-arena-ink">
            Panel Scrutiny Difficulty
          </label>
          <select
            id="difficulty"
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value as DifficultyLevel)}
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 text-sm text-arena-ink focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          >
            <option value="standard">Standard (Balanced Threshold)</option>
            <option value="demanding">Demanding (Stricter Proof)</option>
            <option value="adversarial">Adversarial (Maximum Scrutiny)</option>
          </select>
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="authRepo" className="block text-sm font-medium text-arena-ink">
            Authorized Repository Path or Public URL (Optional)
          </label>
          <input
            id="authRepo"
            value={authorizedRepo}
            onChange={(e) => setAuthorizedRepo(e.target.value)}
            placeholder="Optional public/authorized repo for static technical due diligence"
            className="mt-1.5 w-full rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 text-sm text-arena-ink placeholder:text-arena-muted/60 focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
          />
        </div>

        <div className="sm:col-span-2 flex items-center justify-between gap-4 rounded-md border border-arena-border/70 bg-arena-ground/60 px-4 py-3">
          <label className="flex items-center gap-2.5 text-sm text-arena-ink cursor-pointer">
            <input
              type="checkbox"
              checked={includePredatory}
              onChange={(e) => setIncludePredatory(e.target.checked)}
              className="h-4 w-4 accent-[#C99A3B]"
            />
            <span>Include 4th Investor: Predatory Negotiator (Tactical Bluffs & Aggressive Terms)</span>
          </label>

          <button
            type="button"
            onClick={() => setShowGlossary((prev) => !prev)}
            className="text-xs font-mono text-arena-accent underline underline-offset-4 hover:opacity-80"
          >
            {showGlossary ? "Hide Terms" : "What do bps & valuation mean?"}
          </button>
        </div>

        {showGlossary && (
          <div className="sm:col-span-2 rounded-md border border-arena-accent/40 bg-arena-ground p-4 text-xs leading-relaxed text-arena-muted">
            <p>
              <strong className="text-arena-ink">Basis Points (bps):</strong> 100 bps equals 1.00%
              equity. Using integer basis points prevents rounding drift.
            </p>
            <p className="mt-1.5">
              <strong className="text-arena-ink">Implied Post-Money Valuation:</strong> Ask ÷ Equity
              %. Asking for ₹1.50 Cr for 8.00% values the company at ₹18.75 Cr post-investment.
            </p>
          </div>
        )}
      </div>

      <div className="mt-6 flex items-center justify-between gap-4">
        <p className="text-xs text-arena-muted">
          Core panel: Financial Skeptic · Technical Skeptic · Market Detective
        </p>
        <button
          type="submit"
          disabled={submitting}
          className="rounded-md bg-arena-accent px-6 py-2.5 text-sm font-semibold text-[#0E1116] transition hover:opacity-90 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-ink"
        >
          {submitting ? "Convening Panel…" : "Begin Pitch Session"}
        </button>
      </div>
    </form>
  );
}

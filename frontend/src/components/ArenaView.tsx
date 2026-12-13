"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  buildStreamUrl,
  fetchVoiceStatus,
  getSession,
  runRepoAudit,
  submitFounderTurn,
  synthesizeInvestorSpeech,
  transcribeSessionAudio,
  uploadEvidenceFile,
} from "@/lib/api";
import {
  getSpeechCapabilities,
  playAudioBlob,
  speakInvestorMessage,
  startDictation,
  startWavRecorder,
  stopSpeaking,
  type DictationHandle,
  type WavRecordingHandle,
} from "@/lib/speech";
import {
  formatBps,
  formatInr,
  getNextActionGuidance,
  type OfferRecord,
  type RepoAuditResult,
  type SessionSnapshot,
} from "@/lib/types";

interface ArenaViewProps {
  sessionId: string;
}

const POSTURE_STYLES: Record<string, string> = {
  skeptical: "border-arena-danger/50 bg-arena-danger/15 text-[#f2b8b5]",
  wavering: "border-arena-border bg-arena-ground text-arena-muted",
  leaning_in: "border-arena-accent/50 bg-arena-accent/15 text-arena-accent",
  committed: "border-arena-success/50 bg-arena-success/15 text-[#98d4b4]",
  withdrawn: "border-arena-border bg-arena-ground/40 text-arena-muted line-through",
};

export function ArenaView({ sessionId }: ArenaViewProps) {
  const [token, setToken] = useState<string>("");
  const [session, setSession] = useState<SessionSnapshot | null>(null);
  const [mockMode, setMockMode] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [streamStatus, setStreamStatus] = useState<"connecting" | "live" | "offline">("connecting");

  const [message, setMessage] = useState("");
  const [correctClaimId, setCorrectClaimId] = useState("");
  const [activeTab, setActiveTab] = useState<"offers" | "objections" | "ledger">("offers");
  const [counterOfferTarget, setCounterOfferTarget] = useState<OfferRecord | null>(null);
  const [counterAmount, setCounterAmount] = useState(0);
  const [counterEquityBps, setCounterEquityBps] = useState(1000);
  const [uploading, setUploading] = useState(false);
  const [auditingRepo, setAuditingRepo] = useState(false);
  const [repoAuditResult, setRepoAuditResult] = useState<RepoAuditResult | null>(null);

  // Optional voice state (Gnani Studio + browser Web Speech fallback; strictly OFF by default)
  const [gnaniAvailable, setGnaniAvailable] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const dictationRef = useRef<DictationHandle | null>(null);
  const wavRecorderRef = useRef<WavRecordingHandle | null>(null);
  const stopAudioRef = useRef<(() => void) | null>(null);
  const dictationBaseRef = useRef<string>("");
  const spokenMessageCountRef = useRef<number | null>(null);

  useEffect(() => {
    const stored = sessionStorage.getItem(`pitchtrial_token_${sessionId}`) ?? "";
    setToken(stored);
    if (!stored) {
      setLoading(false);
      setError("Missing session ownership token. Start a new session from onboarding.");
      return;
    }

    let cancelled = false;
    getSession(sessionId, stored)
      .then((env) => {
        if (!cancelled) {
          setSession(env.session);
          setMockMode(env.mock_mode);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load session.");
          setLoading(false);
        }
      });

    const es = new EventSource(buildStreamUrl(sessionId, stored, 0));
    es.onopen = () => setStreamStatus("live");
    es.onerror = () => setStreamStatus("offline");
    const handleUpdate = (ev: MessageEvent) => {
      try {
        const data = JSON.parse(ev.data) as { session?: SessionSnapshot };
        if (data.session) {
          setSession(data.session);
        }
      } catch {
        // ignore malformed keepalive
      }
    };
    es.addEventListener("turn_completed", handleUpdate);
    es.addEventListener("evidence_uploaded", handleUpdate);
    es.addEventListener("repo_audited", (ev: MessageEvent) => {
      try {
        const data = JSON.parse(ev.data) as RepoAuditResult;
        if (data.session) {
          setSession(data.session);
          setRepoAuditResult(data);
        }
      } catch {
        // ignore malformed keepalive
      }
    });

    return () => {
      cancelled = true;
      es.close();
    };
  }, [sessionId]);

  useEffect(() => {
    if (typeof fetchVoiceStatus === "function") {
      fetchVoiceStatus()
        .then((st) => {
          setGnaniAvailable(
            Boolean(st.gnani_enabled && st.gnani_configured && !st.offline_mode && st.budget_remaining_units > 0),
          );
        })
        .catch(() => setGnaniAvailable(false));
    }
    return () => {
      dictationRef.current?.stop();
      dictationRef.current = null;
      wavRecorderRef.current?.cancel();
      wavRecorderRef.current = null;
      stopAudioRef.current?.();
      stopAudioRef.current = null;
      stopSpeaking();
    };
  }, []);

  useEffect(() => {
    if (!session) return;
    if (spokenMessageCountRef.current === null) {
      spokenMessageCountRef.current = session.messages.length;
      return;
    }
    const prevCount = spokenMessageCountRef.current;
    let cancelled = false;
    if (session.messages.length > prevCount && voiceEnabled) {
      const incoming = session.messages.slice(prevCount).filter((m) => m.speaker !== "founder");
      if (incoming.length > 0) {
        stopAudioRef.current?.();
        stopAudioRef.current = null;
        stopSpeaking();
      }
      const speakFallback = (msgText: string, investorKey: string) => {
        speakInvestorMessage(msgText, investorKey, {
          onStart: () => setSpeaking(true),
          onEnd: () => {
            if (
              typeof window === "undefined" ||
              (!window.speechSynthesis?.speaking && !window.speechSynthesis?.pending)
            ) {
              setSpeaking(false);
            }
          },
          onError: (reason) => {
            setSpeaking(false);
            setVoiceNotice(reason);
          },
        });
      };

      const latest = incoming[incoming.length - 1];
      if (
        latest &&
        gnaniAvailable &&
        token &&
        typeof synthesizeInvestorSpeech === "function"
      ) {
        void synthesizeInvestorSpeech(
          sessionId,
          token,
          latest.message,
          latest.investor_id ?? latest.speaker,
        ).then((res) => {
          if (cancelled) return;
          if (res.used_voice_provider && res.blob) {
            stopAudioRef.current = playAudioBlob(res.blob, {
              onStart: () => setSpeaking(true),
              onEnd: () => setSpeaking(false),
              onError: (reason) => {
                setSpeaking(false);
                setVoiceNotice(reason);
              },
            });
          } else {
            if (res.fallback_reason) setVoiceNotice(res.fallback_reason);
            speakFallback(latest.message, latest.investor_id ?? latest.speaker);
          }
        });
      } else {
        for (const msg of incoming) {
          speakFallback(msg.message, msg.investor_id ?? msg.speaker);
        }
      }
    }
    spokenMessageCountRef.current = session.messages.length;
    return () => {
      cancelled = true;
    };
  }, [session, voiceEnabled, gnaniAvailable, sessionId, token]);

  function handleToggleVoiceMode() {
    if (voiceEnabled) {
      dictationRef.current?.stop();
      dictationRef.current = null;
      wavRecorderRef.current?.cancel();
      wavRecorderRef.current = null;
      setListening(false);
      stopAudioRef.current?.();
      stopAudioRef.current = null;
      stopSpeaking();
      setSpeaking(false);
      setVoiceNotice(null);
      setVoiceEnabled(false);
      return;
    }
    const caps = getSpeechCapabilities();
    if (!gnaniAvailable && !caps.sttSupported && !caps.ttsSupported) {
      setVoiceNotice(
        "Browser Web Speech API is unavailable here. Text pitching remains fully active.",
      );
    } else if (!gnaniAvailable && !caps.sttSupported) {
      setVoiceNotice(
        "Microphone dictation is unavailable in this browser; read-aloud TTS remains active.",
      );
    } else {
      setVoiceNotice(null);
    }
    setVoiceEnabled(true);
  }

  async function handleToggleDictation() {
    if (listening) {
      if (wavRecorderRef.current) {
        const rec = wavRecorderRef.current;
        wavRecorderRef.current = null;
        setListening(false);
        const wavBlob = await rec.stop();
        if (wavBlob && token && typeof transcribeSessionAudio === "function") {
          try {
            const stt = await transcribeSessionAudio(sessionId, token, wavBlob);
            if (stt.used_voice_provider && stt.text) {
              setMessage((prev) => (prev.trim() ? `${prev.trim()} ${stt.text}` : stt.text));
            } else if (stt.fallback_reason) {
              setVoiceNotice(stt.fallback_reason);
            }
          } catch (err: unknown) {
            setVoiceNotice(err instanceof Error ? err.message : "Gnani transcription failed.");
          }
        }
        return;
      }
      dictationRef.current?.stop();
      dictationRef.current = null;
      setListening(false);
      return;
    }
    setVoiceNotice(null);
    if (gnaniAvailable && token && typeof transcribeSessionAudio === "function") {
      const rec = await startWavRecorder((msg) => setVoiceNotice(msg));
      if (rec) {
        wavRecorderRef.current = rec;
        setListening(true);
        return;
      }
    }
    dictationBaseRef.current = message.trimEnd();
    const handle = startDictation({
      onSessionChange: (sessionTranscript) => {
        const base = dictationBaseRef.current;
        setMessage(base ? `${base} ${sessionTranscript}` : sessionTranscript);
      },
      onError: (msg) => {
        setVoiceNotice(msg);
        setListening(false);
        dictationRef.current = null;
      },
      onEnd: () => {
        setListening(false);
        dictationRef.current = null;
      },
    });
    if (handle) {
      dictationRef.current = handle;
      setListening(true);
    }
  }

  function handleStopSpeaking() {
    stopAudioRef.current?.();
    stopAudioRef.current = null;
    stopSpeaking();
    setSpeaking(false);
  }

  async function handleSendTurn(e: React.FormEvent) {
    e.preventDefault();
    if (!session || !token || !message.trim()) return;
    dictationRef.current?.stop();
    dictationRef.current = null;
    wavRecorderRef.current?.cancel();
    wavRecorderRef.current = null;
    dictationBaseRef.current = "";
    setListening(false);
    stopAudioRef.current?.();
    stopAudioRef.current = null;
    stopSpeaking();
    setSpeaking(false);
    setBusy(true);
    setError(null);
    const kind = session.messages.length === 0 ? "pitch" : "defense";
    try {
      const env = await submitFounderTurn(sessionId, token, {
        message: message.trim(),
        action_kind: kind,
        supplied_evidence_ids: session.evidence.map((ev) => ev.id).slice(-5),
        correct_claim_id: correctClaimId || undefined,
      });
      setSession(env.session);
      setMockMode(env.mock_mode);
      setMessage("");
      setCorrectClaimId("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Turn submission failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !token) return;
    setUploading(true);
    setError(null);
    try {
      const res = await uploadEvidenceFile(
        sessionId,
        token,
        file,
        correctClaimId || undefined,
      );
      setSession(res.session);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Evidence upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function handleRunRepoAudit() {
    if (!token || !session?.founder.authorized_repo) return;
    setAuditingRepo(true);
    setError(null);
    try {
      const res = await runRepoAudit(sessionId, token);
      setRepoAuditResult(res);
      setSession(res.session);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Static repository audit failed.");
    } finally {
      setAuditingRepo(false);
    }
  }

  async function handleOfferDecision(
    actionKind: "accept_offer" | "reject_offer" | "walk_away",
    offerId?: string,
  ) {
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const env = await submitFounderTurn(sessionId, token, {
        message:
          actionKind === "accept_offer"
            ? "Founder accepted the offer."
            : actionKind === "reject_offer"
              ? "Founder rejected the offer."
              : "Founder walked away from the table.",
        action_kind: actionKind,
        target_offer_id: offerId,
      });
      setSession(env.session);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Offer action failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitCounter(e: React.FormEvent) {
    e.preventDefault();
    if (!counterOfferTarget || !token) return;
    setBusy(true);
    setError(null);
    try {
      const env = await submitFounderTurn(sessionId, token, {
        message: `Counteroffer: ${formatInr(counterAmount)} for ${formatBps(counterEquityBps)}.`,
        action_kind: "counter_offer",
        target_offer_id: counterOfferTarget.id,
        counter_amount_inr: counterAmount,
        counter_equity_bps: counterEquityBps,
      });
      setSession(env.session);
      setCounterOfferTarget(null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Counteroffer failed.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl px-6 py-16 text-sm text-arena-muted">
        Loading investment arena…
      </div>
    );
  }

  if (!session) {
    return (
      <div className="mx-auto max-w-3xl px-6 py-16">
        <div role="alert" className="rounded-lg border border-arena-danger/50 bg-arena-navy p-6">
          <p className="text-sm text-arena-ink">{error ?? "Session unavailable."}</p>
          <Link
            href="/"
            className="mt-4 inline-block text-sm font-medium text-arena-accent underline"
          >
            Return to Onboarding
          </Link>
        </div>
      </div>
    );
  }

  const isTerminal = session.status !== "active" || session.phase === "debrief";
  const openObjections = session.objections.filter(
    (o) => o.state === "open" || o.state === "addressed",
  );
  const liveOffers = session.offers.filter(
    (o) => o.status === "proposed" || o.status === "countered",
  );

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      {/* Arena Status Header */}
      <header className="rounded-xl border border-arena-border bg-arena-navy p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded border border-arena-accent/60 bg-arena-accent/15 px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider text-arena-accent">
                Simulation
              </span>
              {mockMode && (
                <span className="rounded border border-arena-border bg-arena-ground px-2 py-0.5 font-mono text-[11px] text-arena-muted">
                  Offline / Demo Fallback
                </span>
              )}
              <span className="font-mono text-xs text-arena-muted">
                Round {session.round}/{session.max_rounds} · {session.phase.replaceAll("_", " ")}
              </span>
              <span className="font-mono text-[11px] text-arena-muted">
                Stream: {streamStatus}
              </span>
            </div>
            <h1 className="mt-1.5 font-editorial text-2xl font-semibold text-arena-ink">
              {session.founder.startup_name}
            </h1>
            <p className="mt-0.5 font-mono text-xs text-arena-muted">
              Ask: {formatInr(session.founder.funding_ask_inr)} for{" "}
              {formatBps(session.founder.equity_offered_bps)} (Implied{" "}
              {formatInr(session.founder.implied_post_money_valuation_inr)})
            </p>
          </div>

          <div className="flex items-center gap-2">
            {!isTerminal && (
              <button
                type="button"
                disabled={busy}
                onClick={() => handleOfferDecision("walk_away")}
                className="rounded border border-arena-danger/60 px-3.5 py-2 text-xs font-medium text-[#f2b8b5] hover:bg-arena-danger/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-danger"
              >
                Walk Away (No Deal)
              </button>
            )}
            <Link
              href="/"
              className="rounded border border-arena-border px-3.5 py-2 text-xs text-arena-muted hover:text-arena-ink"
            >
              New Session
            </Link>
          </div>
        </div>

        {/* Always-visible next action guidance */}
        <div className="mt-4 rounded-md border border-arena-accent/30 bg-arena-ground/80 px-4 py-2.5 text-xs text-arena-ink">
          {getNextActionGuidance(session)}
        </div>
      </header>

      {error && (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-arena-danger/60 bg-arena-danger/15 px-4 py-3 text-sm text-arena-ink"
        >
          {error}
        </div>
      )}

      {/* Investor Panel Cards */}
      <section aria-label="Investor Panel" className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
        {session.investors.map((inv) => {
          const openObjs = session.objections.filter(
            (o) =>
              o.investor_id === inv.id &&
              (o.state === "open" || o.state === "addressed"),
          );
          const criticalCount = openObjs.filter((o) => o.severity === "critical").length;
          return (
            <article
              key={inv.id}
              className="rounded-lg border border-arena-border bg-arena-navy p-4 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-editorial text-lg text-arena-ink">{inv.name}</h2>
                    <p className="font-mono text-xs text-arena-accent">{inv.role}</p>
                  </div>
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[11px] uppercase ${
                      POSTURE_STYLES[inv.posture] ?? POSTURE_STYLES.wavering
                    }`}
                  >
                    {inv.posture.replaceAll("_", " ")}
                  </span>
                </div>
                <p className="mt-2.5 text-xs leading-relaxed text-arena-muted">
                  {inv.public_persona}
                </p>
              </div>
              <div className="mt-3 pt-2.5 border-t border-arena-border/60 flex items-center justify-between text-[11px] font-mono">
                <span className="text-arena-muted">Status: {inv.status}</span>
                {criticalCount > 0 ? (
                  <span className="rounded border border-arena-danger/50 bg-arena-danger/10 px-2 py-0.5 text-[#f2b8b5]">
                    {criticalCount} critical blocker{criticalCount > 1 ? "s" : ""}
                  </span>
                ) : openObjs.length > 0 ? (
                  <span className="rounded border border-arena-warning/50 bg-arena-warning/10 px-2 py-0.5 text-arena-warning">
                    {openObjs.length} open objection{openObjs.length > 1 ? "s" : ""}
                  </span>
                ) : inv.posture === "committed" || inv.posture === "leaning_in" ? (
                  <span className="rounded border border-arena-emerald/50 bg-arena-emerald/10 px-2 py-0.5 text-[#86efac]">
                    Diligence clear
                  </span>
                ) : (
                  <span className="text-arena-muted">Monitoring claims</span>
                )}
              </div>
            </article>
          );
        })}
      </section>

      {/* Main Arena Grid: Exchange + Right Rail */}
      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Conversation & Composer */}
        <section className="lg:col-span-7 flex flex-col rounded-xl border border-arena-border bg-arena-navy">
          <div className="border-b border-arena-border px-5 py-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-arena-muted">
              Arena Exchange
            </h2>
            <span className="font-mono text-xs text-arena-muted">
              {session.messages.length} entries
            </span>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-5 max-h-[520px]">
            {session.messages.length === 0 ? (
              <p className="text-sm text-arena-muted">
                The panel is seated. Deliver your opening pitch below with verifiable metrics,
                customer traction, and technical architecture.
              </p>
            ) : (
              session.messages.map((msg, idx) => {
                const isFounder = msg.speaker === "founder";
                return (
                  <div
                    key={idx}
                    className={`rounded-lg border p-4 ${
                      isFounder
                        ? "ml-6 border-arena-accent/35 bg-arena-ground"
                        : "mr-4 border-arena-border bg-[#10151E]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-arena-ink">
                        {msg.name ?? msg.role}{" "}
                        <span className="font-normal text-arena-muted">({msg.role})</span>
                      </span>
                      <div className="flex items-center gap-2 font-mono text-[11px] text-arena-muted">
                        <span>R{msg.round}</span>
                        {msg.tactical_bluff && isTerminal && (
                          <span className="rounded bg-arena-accent/20 px-1.5 py-0.5 text-arena-accent">
                            Tactical Bluff
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-arena-ink">{msg.message}</p>
                    {msg.cited_evidence_ids && msg.cited_evidence_ids.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {msg.cited_evidence_ids.map((eid) => (
                          <span
                            key={eid}
                            className="rounded border border-arena-accent/40 bg-arena-accent/10 px-2 py-0.5 font-mono text-[11px] text-arena-accent"
                          >
                            Evidence: {eid}
                          </span>
                        ))}
                      </div>
                    )}
                    {msg.inferred_notes && msg.inferred_notes.length > 0 && (
                      <p className="mt-2 text-[11px] italic text-arena-muted">
                        Inference: {msg.inferred_notes.join(" ")}
                      </p>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {!isTerminal && (
            <form onSubmit={handleSendTurn} className="border-t border-arena-border p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <label className="inline-flex items-center gap-2 rounded border border-arena-border px-3 py-1.5 text-xs text-arena-ink cursor-pointer hover:border-arena-accent focus-within:ring-2 focus-within:ring-arena-accent">
                    <span>{uploading ? "Uploading…" : "Attach Evidence (.txt/.md/.pdf)"}</span>
                    <input
                      type="file"
                      accept=".txt,.md,.pdf,.json,.csv"
                      onChange={handleUpload}
                      disabled={uploading}
                      className="sr-only"
                    />
                  </label>

                  <button
                    type="button"
                    aria-pressed={voiceEnabled}
                    onClick={handleToggleVoiceMode}
                    className={`rounded border px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent ${
                      voiceEnabled
                        ? "border-arena-accent bg-arena-accent/15 text-arena-accent"
                        : "border-arena-border text-arena-muted hover:border-arena-accent hover:text-arena-ink"
                    }`}
                  >
                    Voice Mode ({gnaniAvailable ? "Gnani" : "Browser"}): {voiceEnabled ? "On" : "Off"}
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      setMessage(
                        session.messages.length === 0
                          ? "We generate ₹1.20 crore TTM revenue across 11 active pilots with ₹42,000 CAC, 2-month payback, and an offline SQLite WAL sync engine backed by Mumbai PostgreSQL RBAC."
                          : "Addressing unit economics and reconciliation: audited TTM operating cost is ₹70 lakh, net operating profit is ₹45.94 lakh, and all 11 partner bank settlements are uploaded.",
                      )
                    }
                    className="rounded border border-arena-border px-2.5 py-1.5 text-xs text-arena-muted hover:border-arena-accent hover:text-arena-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent"
                  >
                    {session.messages.length === 0 ? "Insert Sample Pitch" : "Insert Defense Template"}
                  </button>

                  {session.evidence.length > 0 && (
                    <span className="rounded border border-arena-emerald/40 bg-arena-emerald/10 px-2 py-1 font-mono text-[11px] text-[#86efac]">
                      {session.evidence.length} evidence linked
                    </span>
                  )}

                  {voiceEnabled && (
                    <>
                      <button
                        type="button"
                        aria-pressed={listening}
                        disabled={busy}
                        onClick={handleToggleDictation}
                        className={`rounded border px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent ${
                          listening
                            ? "border-arena-danger/70 bg-arena-danger/15 text-[#f2b8b5]"
                            : "border-arena-border text-arena-ink hover:border-arena-accent"
                        }`}
                      >
                        {listening ? "Stop Listening" : "Dictate Pitch"}
                      </button>

                      <button
                        type="button"
                        onClick={handleStopSpeaking}
                        className="rounded border border-arena-border px-3 py-1.5 text-xs text-arena-muted hover:border-arena-accent hover:text-arena-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent"
                      >
                        {speaking ? "Stop Speaking (Active)" : "Stop Speaking"}
                      </button>
                    </>
                  )}
                </div>

                {session.claims.length > 0 && (
                  <select
                    aria-label="Optionally correct or link a claim"
                    value={correctClaimId}
                    onChange={(e) => setCorrectClaimId(e.target.value)}
                    className="rounded border border-arena-border bg-arena-ground px-2.5 py-1.5 text-xs text-arena-ink"
                  >
                    <option value="">General response (no claim override)</option>
                    {session.claims.map((c) => (
                      <option key={c.id} value={c.id}>
                        Correct/Defend {c.id}: {c.statement.slice(0, 45)}…
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {voiceNotice && (
                <div
                  role="status"
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-arena-accent/40 bg-arena-ground px-3 py-2 text-xs text-arena-muted"
                >
                  <span>{voiceNotice}</span>
                  <button
                    type="button"
                    onClick={() => setVoiceNotice(null)}
                    className="font-mono text-[11px] text-arena-accent underline underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent"
                  >
                    Dismiss
                  </button>
                </div>
              )}

              <div className="flex gap-2">
                <textarea
                  rows={3}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder={
                    session.messages.length === 0
                      ? "Deliver your opening pitch (revenue, pilots, competition, architecture)…"
                      : "Answer investor questions, defend with evidence, or correct a figure…"
                  }
                  className="flex-1 rounded-md border border-arena-border bg-arena-ground px-3.5 py-2.5 text-sm text-arena-ink placeholder:text-arena-muted/60 focus:border-arena-accent focus:outline-none focus:ring-1 focus:ring-arena-accent"
                />
                <button
                  type="submit"
                  disabled={busy || !message.trim()}
                  className="self-end rounded-md bg-arena-accent px-5 py-2.5 text-sm font-semibold text-[#0E1116] hover:opacity-90 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-ink"
                >
                  {busy ? "Panel…" : session.messages.length === 0 ? "Pitch" : "Send"}
                </button>
              </div>
            </form>
          )}
        </section>

        {/* Right Rail: Offers, Objections, Claims & Evidence */}
        <aside className="lg:col-span-5 rounded-xl border border-arena-border bg-arena-navy flex flex-col">
          <div className="flex border-b border-arena-border text-xs font-mono">
            <button
              type="button"
              onClick={() => setActiveTab("offers")}
              className={`flex-1 px-3 py-3 border-b-2 ${
                activeTab === "offers"
                  ? "border-arena-accent text-arena-accent"
                  : "border-transparent text-arena-muted hover:text-arena-ink"
              }`}
            >
              Offers ({liveOffers.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("objections")}
              className={`flex-1 px-3 py-3 border-b-2 ${
                activeTab === "objections"
                  ? "border-arena-accent text-arena-accent"
                  : "border-transparent text-arena-muted hover:text-arena-ink"
              }`}
            >
              Objections ({openObjections.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("ledger")}
              className={`flex-1 px-3 py-3 border-b-2 ${
                activeTab === "ledger"
                  ? "border-arena-accent text-arena-accent"
                  : "border-transparent text-arena-muted hover:text-arena-ink"
              }`}
            >
              Ledger ({session.claims.length}/{session.evidence.length})
            </button>
          </div>

          <div className="p-5 space-y-4 overflow-y-auto max-h-[560px]">
            {activeTab === "offers" && (
              <>
                {session.offers.length === 0 ? (
                  <p className="text-sm text-arena-muted">
                    No offers yet. Investors only propose offers once confidence exceeds their
                    threshold and critical objections are resolved.
                  </p>
                ) : (
                  session.offers.map((offer) => {
                    const isLive = offer.status === "proposed" || offer.status === "countered";
                    return (
                      <div
                        key={offer.id}
                        className="rounded-lg border border-arena-border bg-arena-ground p-4"
                      >
                        <div className="flex items-center justify-between text-xs font-mono">
                          <span className="text-arena-accent">
                            {offer.investor_ids.join(" + ")} · Simulation
                          </span>
                          <span className="uppercase text-arena-muted">{offer.status}</span>
                        </div>
                        <p className="mt-2 font-editorial text-xl text-arena-ink">
                          {formatInr(offer.amount_inr)} for {formatBps(offer.equity_bps)}
                        </p>
                        <p className="mt-1 font-mono text-xs text-arena-muted">
                          Implied Valuation: {formatInr(offer.implied_post_money_valuation_inr)} ·
                          Expires after R{offer.expires_after_round}
                        </p>
                        {offer.conditions.length > 0 && (
                          <ul className="mt-2 list-disc list-inside text-xs text-arena-muted">
                            {offer.conditions.map((cond, i) => (
                              <li key={i}>{cond}</li>
                            ))}
                          </ul>
                        )}
                        {isLive && !isTerminal && (
                          <div className="mt-3 flex flex-wrap gap-2">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleOfferDecision("accept_offer", offer.id)}
                              className="rounded bg-arena-success px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90"
                            >
                              Accept
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => {
                                setCounterOfferTarget(offer);
                                setCounterAmount(offer.amount_inr);
                                setCounterEquityBps(Math.max(100, offer.equity_bps - 200));
                              }}
                              className="rounded border border-arena-accent px-3 py-1.5 text-xs text-arena-accent hover:bg-arena-accent/15"
                            >
                              Counter
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleOfferDecision("reject_offer", offer.id)}
                              className="rounded border border-arena-danger/60 px-3 py-1.5 text-xs text-[#f2b8b5]"
                            >
                              Reject
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}

                {counterOfferTarget && (
                  <form
                    onSubmit={handleSubmitCounter}
                    className="rounded-lg border border-arena-accent/50 bg-arena-ground p-4 space-y-3"
                  >
                    <p className="font-mono text-xs text-arena-accent">
                      Countering {counterOfferTarget.id} (Simulation)
                    </p>
                    <div className="grid grid-cols-2 gap-3">
                      <label className="text-xs text-arena-muted">
                        Amount (INR)
                        <input
                          type="number"
                          min={10000}
                          value={counterAmount}
                          onChange={(e) => setCounterAmount(Number(e.target.value))}
                          className="mt-1 w-full rounded border border-arena-border bg-arena-navy px-2.5 py-1.5 font-mono text-xs text-arena-ink"
                        />
                      </label>
                      <label className="text-xs text-arena-muted">
                        Equity (bps)
                        <input
                          type="number"
                          min={1}
                          max={4900}
                          value={counterEquityBps}
                          onChange={(e) => setCounterEquityBps(Number(e.target.value))}
                          className="mt-1 w-full rounded border border-arena-border bg-arena-navy px-2.5 py-1.5 font-mono text-xs text-arena-ink"
                        />
                      </label>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="submit"
                        disabled={busy}
                        className="rounded bg-arena-accent px-3 py-1.5 text-xs font-semibold text-[#0E1116]"
                      >
                        Send Counter
                      </button>
                      <button
                        type="button"
                        onClick={() => setCounterOfferTarget(null)}
                        className="rounded border border-arena-border px-3 py-1.5 text-xs text-arena-muted"
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                )}
              </>
            )}

            {activeTab === "objections" && (
              <>
                {openObjections.length === 0 ? (
                  <p className="text-sm text-arena-muted">No open objections currently.</p>
                ) : (
                  openObjections.map((obj) => (
                    <div
                      key={obj.id}
                      className="rounded-lg border border-arena-border bg-arena-ground p-3.5"
                    >
                      <div className="flex items-center justify-between font-mono text-[11px]">
                        <span className="text-arena-accent">{obj.investor_id}</span>
                        <span
                          className={
                            obj.severity === "critical"
                              ? "text-[#f2b8b5] uppercase font-bold"
                              : "text-arena-muted uppercase"
                          }
                        >
                          {obj.severity} · {obj.state}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-arena-ink">{obj.summary}</p>
                    </div>
                  ))
                )}
              </>
            )}

            {activeTab === "ledger" && (
              <div className="space-y-4">
                {session.founder.authorized_repo && (
                  <div className="rounded-lg border border-arena-accent/40 bg-arena-ground p-3.5 text-xs space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="font-mono text-xs uppercase text-arena-accent">
                          Static Technical Due Diligence
                        </h3>
                        <p className="mt-0.5 font-mono text-[11px] text-arena-muted break-all">
                          Authorized Ref: {session.founder.authorized_repo}
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={auditingRepo || isTerminal}
                        onClick={handleRunRepoAudit}
                        className="rounded border border-arena-accent bg-arena-accent/15 px-3 py-1.5 font-medium text-arena-accent hover:bg-arena-accent/25 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-arena-accent"
                      >
                        {auditingRepo ? "Auditing…" : "Run Static Repo Audit"}
                      </button>
                    </div>

                    {repoAuditResult && (
                      <div className="space-y-2 border-t border-arena-border pt-2.5">
                        <p className="font-mono text-[11px] text-arena-muted">
                          Services: {repoAuditResult.services_count} · Routes:{" "}
                          {repoAuditResult.routes.length} · Evidence:{" "}
                          {repoAuditResult.evidence.id}
                        </p>
                        <div>
                          <p className="font-mono text-[11px] uppercase text-[#98d4b4]">
                            Confirmed Findings
                          </p>
                          <ul className="mt-1 list-disc list-inside space-y-1 text-arena-ink">
                            {repoAuditResult.confirmed_findings.map((item, idx) => (
                              <li key={idx}>{item}</li>
                            ))}
                          </ul>
                        </div>
                        <div>
                          <p className="font-mono text-[11px] uppercase text-arena-accent">
                            Uncertain Inferences
                          </p>
                          <ul className="mt-1 list-disc list-inside space-y-1 text-arena-muted">
                            {repoAuditResult.uncertain_inferences.map((item, idx) => (
                              <li key={idx}>{item}</li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <div>
                  <h3 className="font-mono text-xs uppercase text-arena-muted">
                    Founder Claims ({session.claims.length})
                  </h3>
                  <div className="mt-2 space-y-2">
                    {session.claims.map((c) => (
                      <div
                        key={c.id}
                        className="rounded border border-arena-border bg-arena-ground p-3 text-xs"
                      >
                        <div className="flex justify-between font-mono text-[11px]">
                          <span className="text-arena-accent">{c.id}</span>
                          <span className="uppercase text-arena-muted">
                            {c.status.replaceAll("_", " ")}
                          </span>
                        </div>
                        <p className="mt-1 text-arena-ink">{c.statement}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="font-mono text-xs uppercase text-arena-muted">
                    Evidence Cards ({session.evidence.length})
                  </h3>
                  <div className="mt-2 space-y-2">
                    {session.evidence.map((ev) => (
                      <div
                        key={ev.id}
                        className="rounded border border-arena-border bg-arena-ground p-3 text-xs"
                      >
                        <div className="flex justify-between font-mono text-[11px]">
                          <span className="text-arena-accent">{ev.id}</span>
                          <span className="text-arena-muted">{ev.source_reference}</span>
                        </div>
                        <p className="mt-1 text-arena-muted">{ev.summary}</p>
                        <p className="mt-1 font-mono text-[10px] text-arena-muted/70">
                          {ev.excerpt_locator} · {ev.provenance_hash}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Verdict & Evidence-Linked Debrief */}
      {isTerminal && session.debrief && (
        <section
          aria-label="Final Verdict and Debrief"
          className="mt-8 rounded-xl border border-arena-accent/50 bg-[#F6F3EC] p-6 sm:p-8 text-[#171A21]"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#171A21]/15 pb-4">
            <div>
              <span className="font-mono text-xs uppercase tracking-widest text-[#8B6216]">
                Final Verdict · Simulation
              </span>
              <h2 className="mt-1 font-editorial text-3xl font-semibold">
                {session.debrief.verdict_status.replaceAll("_", " ").toUpperCase()}
              </h2>
            </div>
            <span className="font-mono text-sm font-semibold">
              Equity Committed: {formatBps(session.debrief.total_equity_committed_bps)}
            </span>
          </div>
          <p className="mt-3 text-sm leading-relaxed">{session.debrief.verdict_reason}</p>

          <div className="mt-6 grid grid-cols-1 gap-6 md:grid-cols-2">
            <div>
              <h3 className="font-mono text-xs uppercase tracking-wider text-[#5A606D]">
                What Would Have Strengthened the Pitch
              </h3>
              <ul className="mt-2 list-disc list-inside space-y-1 text-sm">
                {session.debrief.what_would_have_helped.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="font-mono text-xs uppercase tracking-wider text-[#5A606D]">
                Contradictions & Manipulation Attempts
              </h3>
              <p className="mt-2 text-sm">
                Contradictions flagged: {session.debrief.contradictions.length} · Manipulation
                attempts blocked: {session.debrief.manipulation_attempts.length}
              </p>
              {session.debrief.tactical_bluffs.length > 0 && (
                <p className="mt-1 text-xs text-[#8B6216]">
                  Tactical bluffs identified: {session.debrief.tactical_bluffs.length}
                </p>
              )}
            </div>
          </div>

          <h3 className="mt-6 font-mono text-xs uppercase tracking-wider text-[#5A606D]">
            Revealed Private Investor Objectives (Post-Session Only)
          </h3>
          <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-3">
            {session.debrief.investor_outcomes.map((out) => (
              <div
                key={out.investor_id}
                className="min-w-0 rounded-lg border border-[#171A21]/15 bg-white/70 p-4 text-xs"
              >
                <p className="font-editorial text-base font-semibold">{out.name}</p>
                <p className="font-mono text-[11px] text-[#8B6216]">{out.role}</p>
                <p className="mt-1.5">
                  Outcome: <strong>{out.final_status}</strong> ({out.final_posture})
                </p>
                <pre className="mt-2 overflow-x-auto rounded bg-[#141A24] p-2 font-mono text-[11px] text-[#F4F1EA]">
                  {JSON.stringify(out.private_objectives_revealed, null, 2)}
                </pre>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

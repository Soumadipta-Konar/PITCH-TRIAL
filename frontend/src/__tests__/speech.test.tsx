import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ArenaView } from "../components/ArenaView";
import {
  encodeWav16kMono,
  encodeWav16kMonoBytes,
  getSpeechCapabilities,
  getVoiceProfile,
  speakInvestorMessage,
  startDictation,
  stopSpeaking,
  type SpeechRecognitionInstance,
} from "../lib/speech";
import type { SessionSnapshot } from "../lib/types";

const MOCK_SESSION: SessionSnapshot = {
  session_id: "sess_voice_test",
  status: "active",
  phase: "opening_pitch",
  round: 1,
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
  investors: [
    {
      id: "fin_skeptic",
      name: "Nandini Rao",
      role: "Financial Skeptic",
      public_persona: "Scrutinizes unit economics.",
      status: "participating",
      posture: "skeptical",
      risk_tolerance: "low",
    },
  ],
  claims: [],
  evidence: [],
  objections: [],
  offers: [],
  total_equity_committed_bps: 0,
  verdict_reason: "",
  messages: [],
  manipulation_attempts_count: 0,
  manipulation_attempts: [],
  debrief: null,
};

vi.mock("../lib/api", () => ({
  buildStreamUrl: (sid: string) => `http://localhost:8000/api/sessions/${sid}/stream`,
  getSession: vi.fn(async () => ({
    session: MOCK_SESSION,
    mock_mode: true,
  })),
  submitFounderTurn: vi.fn(async () => ({
    session: {
      ...MOCK_SESSION,
      messages: [
        { speaker: "founder", role: "Founder", round: 1, message: "Test pitch" },
        {
          speaker: "tech_skeptic",
          investor_id: "tech_skeptic",
          name: "Kabir Sen",
          role: "Technical Skeptic",
          round: 1,
          message: "Explain your model quantization benchmarks.",
        },
      ],
    },
    mock_mode: true,
  })),
  uploadEvidenceFile: vi.fn(),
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

describe("Browser Web Speech helpers (frontend/src/lib/speech.ts)", () => {
  it("assigns distinct synthetic pitch/rate voice profiles per investor role", () => {
    const fin = getVoiceProfile("fin_skeptic");
    const tech = getVoiceProfile("tech_skeptic");
    const mkt = getVoiceProfile("market_detective");
    const pred = getVoiceProfile("predatory_neg");

    expect(new Set([fin.pitch, tech.pitch, mkt.pitch, pred.pitch]).size).toBe(4);
    expect(fin.lang).toBe("en-IN");
  });

  it("speaks investor messages with role profile and cancels on stopSpeaking()", () => {
    const speakMock = vi.fn();
    const cancelMock = vi.fn();
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: { speak: speakMock, cancel: cancelMock },
    });

    const ok = speakInvestorMessage("Show verified bank receipts.", "fin_skeptic");
    expect(ok).toBe(true);
    expect(speakMock).toHaveBeenCalledTimes(1);
    const spokenUtterance = speakMock.mock.calls[0]?.[0] as {
      text: string;
      pitch: number;
      rate: number;
      lang: string;
    };
    expect(spokenUtterance.text).toBe("Show verified bank receipts.");
    expect(spokenUtterance.pitch).toBe(0.92);
    expect(spokenUtterance.rate).toBe(0.96);

    stopSpeaking();
    expect(cancelMock).toHaveBeenCalledTimes(1);
  });

  it("handles missing Web Speech APIs gracefully without throwing", () => {
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: undefined,
    });
    const winRecord = window as unknown as Record<string, unknown>;
    delete winRecord.SpeechRecognition;
    delete winRecord.webkitSpeechRecognition;

    const caps = getSpeechCapabilities();
    expect(caps.sttSupported).toBe(false);
    expect(caps.ttsSupported).toBe(false);

    const onTtsErr = vi.fn();
    expect(speakInvestorMessage("Hello", "fin_skeptic", { onError: onTtsErr })).toBe(false);
    expect(onTtsErr).toHaveBeenCalledWith(expect.stringMatching(/unavailable/i));

    const onSttErr = vi.fn();
    const handle = startDictation({ onTranscript: vi.fn(), onError: onSttErr });
    expect(handle).toBeNull();
    expect(onSttErr).toHaveBeenCalledWith(expect.stringMatching(/text mode/i), "unsupported");
  });

  it("captures speech recognition transcript and surfaces microphone permission denial cleanly", () => {
    const fakeRec: SpeechRecognitionInstance = {
      lang: "",
      interimResults: true,
      continuous: true,
      onresult: null,
      onerror: null,
      onend: null,
      start: vi.fn(),
      stop: vi.fn(),
    };
    class FakeRecognition implements SpeechRecognitionInstance {
      lang = "";
      interimResults = true;
      continuous = true;
      get onresult() {
        return fakeRec.onresult;
      }
      set onresult(fn) {
        fakeRec.onresult = fn;
      }
      get onerror() {
        return fakeRec.onerror;
      }
      set onerror(fn) {
        fakeRec.onerror = fn;
      }
      get onend() {
        return fakeRec.onend;
      }
      set onend(fn) {
        fakeRec.onend = fn;
      }
      start = () => fakeRec.start();
      stop = () => fakeRec.stop();
    }
    Object.defineProperty(window, "SpeechRecognition", {
      configurable: true,
      value: FakeRecognition,
    });

    const onTranscript = vi.fn();
    const onError = vi.fn();
    const handle = startDictation({ onTranscript, onError });
    expect(handle).not.toBeNull();

    fakeRec.onresult?.({
      results: [{ 0: { transcript: "Our monthly revenue is 5 lakh" }, length: 1 }],
    });
    expect(onTranscript).toHaveBeenCalledWith("Our monthly revenue is 5 lakh");

    fakeRec.onerror?.({ error: "not-allowed" });
    expect(onError).toHaveBeenCalledWith(
      expect.stringMatching(/Microphone permission was denied/i),
      "not-allowed",
    );
  });
});

describe("ArenaView optional Browser Voice UI integration", () => {
  it("keeps Voice Mode OFF by default and falls back non-blockingly on mic permission denial", async () => {
    const speakMock = vi.fn();
    const cancelMock = vi.fn();
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: { speak: speakMock, cancel: cancelMock },
    });

    class DeniedRecognition implements SpeechRecognitionInstance {
      lang = "";
      interimResults = false;
      continuous = false;
      onresult: SpeechRecognitionInstance["onresult"] = null;
      onerror: SpeechRecognitionInstance["onerror"] = null;
      onend: SpeechRecognitionInstance["onend"] = null;
      start = vi.fn(() => {
        this.onerror?.({ error: "not-allowed" });
      });
      stop = vi.fn();
    }
    Object.defineProperty(window, "SpeechRecognition", {
      configurable: true,
      value: DeniedRecognition,
    });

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

    sessionStorage.setItem("pitchtrial_token_sess_voice_test", "tok_test_123");
    render(<ArenaView sessionId="sess_voice_test" />);

    const toggleBtn = await screen.findByRole("button", { name: /Voice Mode \(Browser\): Off/i });
    expect(toggleBtn.getAttribute("aria-pressed")).toBe("false");

    // Turn Voice Mode ON
    fireEvent.click(toggleBtn);
    expect(
      screen.getByRole("button", { name: /Voice Mode \(Browser\): On/i }).getAttribute(
        "aria-pressed",
      ),
    ).toBe("true");

    const dictateBtn = screen.getByRole("button", { name: /Dictate Pitch/i });
    const stopBtn = screen.getByRole("button", { name: /Stop Speaking/i });
    fireEvent.click(dictateBtn);

    await waitFor(() => {
      expect(screen.getByRole("status").textContent).toMatch(/Microphone permission was denied/i);
    });

    // Text composer stays usable even after mic denial
    const textarea = screen.getByPlaceholderText(/Deliver your opening pitch/i) as HTMLTextAreaElement;
    expect(textarea.disabled).toBe(false);
    fireEvent.change(textarea, { target: { value: "Typed text pitch fallback" } });
    fireEvent.click(screen.getByRole("button", { name: "Pitch" }));

    await waitFor(() => {
      expect(speakMock).toHaveBeenCalled();
    });

    fireEvent.click(stopBtn);
    expect(cancelMock).toHaveBeenCalled();
  });

  it("does not double progressive SpeechRecognition interim/final transcripts", async () => {
    const fakeRec: SpeechRecognitionInstance = {
      lang: "",
      interimResults: true,
      continuous: true,
      onresult: null,
      onerror: null,
      onend: null,
      start: vi.fn(),
      stop: vi.fn(),
    };
    class ProgressiveRecognition implements SpeechRecognitionInstance {
      lang = "";
      interimResults = true;
      continuous = true;
      get onresult() {
        return fakeRec.onresult;
      }
      set onresult(fn) {
        fakeRec.onresult = fn;
      }
      get onerror() {
        return fakeRec.onerror;
      }
      set onerror(fn) {
        fakeRec.onerror = fn;
      }
      get onend() {
        return fakeRec.onend;
      }
      set onend(fn) {
        fakeRec.onend = fn;
      }
      start = () => fakeRec.start();
      stop = () => fakeRec.stop();
    }
    Object.defineProperty(window, "SpeechRecognition", {
      configurable: true,
      value: ProgressiveRecognition,
    });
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

    sessionStorage.setItem("pitchtrial_token_sess_voice_test", "tok_test_123");
    render(<ArenaView sessionId="sess_voice_test" />);

    const toggleBtn = await screen.findByRole("button", { name: /Voice Mode \(Browser\): Off/i });
    fireEvent.click(toggleBtn);

    const textarea = screen.getByPlaceholderText(/Deliver your opening pitch/i) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "Intro:" } });

    fireEvent.click(screen.getByRole("button", { name: /Dictate Pitch/i }));

    // Simulate Chrome firing progressive cumulative interim + final events
    fakeRec.onresult?.({
      results: [{ 0: { transcript: "Uh" }, isFinal: false, length: 1 }],
    });
    fakeRec.onresult?.({
      results: [{ 0: { transcript: "Uh so" }, isFinal: false, length: 1 }],
    });
    fakeRec.onresult?.({
      results: [{ 0: { transcript: "Uh so I have seen" }, isFinal: true, length: 1 }],
    });

    await waitFor(() => {
      expect(textarea.value).toBe("Intro: Uh so I have seen");
    });
  });

  it("encodes valid 16kHz mono RIFF WAV bytes for Gnani STT upload", () => {
    const samples = new Float32Array(4800).fill(0.25);
    const buf = encodeWav16kMonoBytes(samples, 48000);
    const wav = encodeWav16kMono(samples, 48000);
    expect(wav.type).toBe("audio/wav");
    expect(wav.size).toBe(3244);
    const riff = String.fromCharCode(...buf.slice(0, 4));
    const wave = String.fromCharCode(...buf.slice(8, 12));
    expect(riff).toBe("RIFF");
    expect(wave).toBe("WAVE");
    // 4800 samples at 48kHz -> 1600 samples at 16kHz -> 44 + 3200 = 3244 bytes
    expect(buf.length).toBe(3244);
  });
});

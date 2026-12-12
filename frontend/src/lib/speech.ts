export interface InvestorVoiceProfile {
  pitch: number;
  rate: number;
  lang: string;
  label: string;
}

export const INVESTOR_VOICE_PROFILES: Record<string, InvestorVoiceProfile> = {
  fin_skeptic: {
    pitch: 0.92,
    rate: 0.96,
    lang: "en-IN",
    label: "Crisp Measured",
  },
  tech_skeptic: {
    pitch: 0.84,
    rate: 1.04,
    lang: "en-IN",
    label: "Dry Analytic",
  },
  market_detective: {
    pitch: 1.08,
    rate: 1.02,
    lang: "en-IN",
    label: "Direct Inquisitive",
  },
  predatory_neg: {
    pitch: 0.78,
    rate: 1.08,
    lang: "en-IN",
    label: "Low Firm",
  },
  default: {
    pitch: 1.0,
    rate: 1.0,
    lang: "en-IN",
    label: "Neutral Panel",
  },
};

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  0: SpeechRecognitionAlternativeLike;
  isFinal?: boolean;
  length: number;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error?: string;
}

export interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort?: () => void;
}

export type SpeechRecognitionConstructor = new () => SpeechRecognitionInstance;

interface WindowWithWebSpeech extends Window {
  SpeechRecognition?: SpeechRecognitionConstructor;
  webkitSpeechRecognition?: SpeechRecognitionConstructor;
}

export interface SpeechCapabilities {
  sttSupported: boolean;
  ttsSupported: boolean;
}

export function getVoiceProfile(investorId?: string): InvestorVoiceProfile {
  if (!investorId) {
    return INVESTOR_VOICE_PROFILES.default;
  }
  return INVESTOR_VOICE_PROFILES[investorId] ?? INVESTOR_VOICE_PROFILES.default;
}

export function getSpeechCapabilities(): SpeechCapabilities {
  if (typeof window === "undefined") {
    return { sttSupported: false, ttsSupported: false };
  }
  const win = window as WindowWithWebSpeech;
  const sttSupported = Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
  const ttsSupported =
    typeof win.speechSynthesis !== "undefined" &&
    typeof win.speechSynthesis.speak === "function";
  return { sttSupported, ttsSupported };
}

export function stopSpeaking(): void {
  if (typeof window === "undefined") return;
  if (
    typeof window.speechSynthesis !== "undefined" &&
    typeof window.speechSynthesis.cancel === "function"
  ) {
    window.speechSynthesis.cancel();
  }
}

export interface SpeakCallbacks {
  onStart?: () => void;
  onEnd?: () => void;
  onError?: (reason: string) => void;
}

export function speakInvestorMessage(
  text: string,
  investorId?: string,
  callbacks?: SpeakCallbacks,
): boolean {
  const trimmed = text.trim();
  if (!trimmed) return false;
  if (typeof window === "undefined") {
    callbacks?.onError?.("Browser speech synthesis is unavailable outside browser context.");
    return false;
  }
  const synth = window.speechSynthesis;
  if (!synth || typeof synth.speak !== "function") {
    callbacks?.onError?.(
      "Text-to-Speech is unavailable in this browser. Text mode remains active.",
    );
    return false;
  }

  const profile = getVoiceProfile(investorId);
  const UtteranceCtor =
    typeof SpeechSynthesisUtterance !== "undefined" ? SpeechSynthesisUtterance : null;
  const utterance: SpeechSynthesisUtterance = UtteranceCtor
    ? new UtteranceCtor(trimmed)
    : ({
        text: trimmed,
        pitch: profile.pitch,
        rate: profile.rate,
        lang: profile.lang,
        onstart: null,
        onend: null,
        onerror: null,
      } as unknown as SpeechSynthesisUtterance);

  utterance.pitch = profile.pitch;
  utterance.rate = profile.rate;
  utterance.lang = profile.lang;
  utterance.onstart = () => callbacks?.onStart?.();
  utterance.onend = () => callbacks?.onEnd?.();
  utterance.onerror = () =>
    callbacks?.onError?.("Voice playback encountered an error. Text mode remains active.");

  try {
    synth.speak(utterance);
    return true;
  } catch {
    callbacks?.onError?.("Unable to start browser voice playback. Text mode remains active.");
    return false;
  }
}

export interface DictationCallbacks {
  onTranscript?: (transcript: string) => void;
  onSessionChange?: (fullSessionTranscript: string) => void;
  onError: (message: string, code?: string) => void;
  onEnd?: () => void;
  lang?: string;
}

export interface DictationHandle {
  stop: () => void;
}

function mapRecognitionError(code: string): string {
  if (code === "not-allowed" || code === "service-not-allowed") {
    return "Microphone permission was denied. You can continue typing your pitch in text mode.";
  }
  if (code === "audio-capture") {
    return "No microphone was detected. Continue typing in text mode.";
  }
  if (code === "no-speech") {
    return "No speech was detected. Try dictating again or type below.";
  }
  return `Voice dictation unavailable (${code || "error"}). Text pitching remains active.`;
}

export function startDictation(callbacks: DictationCallbacks): DictationHandle | null {
  if (typeof window === "undefined") {
    callbacks.onError("Voice dictation is unavailable outside the browser.", "unsupported");
    return null;
  }
  const win = window as WindowWithWebSpeech;
  const RecognitionCtor = win.SpeechRecognition || win.webkitSpeechRecognition;
  if (!RecognitionCtor) {
    callbacks.onError(
      "Browser Speech-to-Text (Web Speech API) is not supported here. Type your pitch in text mode.",
      "unsupported",
    );
    return null;
  }

  const recognition = new RecognitionCtor();
  recognition.lang = callbacks.lang ?? "en-IN";
  recognition.interimResults = true;
  recognition.continuous = true;

  let lastEmittedFinalCount = 0;

  recognition.onresult = (event) => {
    const finalParts: string[] = [];
    const interimParts: string[] = [];
    let prevFinal = "";

    for (let i = 0; i < event.results.length; i += 1) {
      const item = event.results[i];
      const text = item?.[0]?.transcript?.trim();
      if (!text) continue;
      if (item.isFinal === false) {
        interimParts.push(text);
      } else {
        if (text.toLowerCase() === prevFinal.toLowerCase()) {
          continue;
        }
        prevFinal = text;
        finalParts.push(text);
      }
    }

    const combinedFinal = finalParts.join(" ").trim();
    const combinedInterim = interimParts.join(" ").trim();
    const sessionTranscript = [combinedFinal, combinedInterim].filter(Boolean).join(" ").trim();

    if (sessionTranscript) {
      callbacks.onSessionChange?.(sessionTranscript);
    }

    if (finalParts.length > lastEmittedFinalCount && callbacks.onTranscript) {
      const delta = finalParts.slice(lastEmittedFinalCount).join(" ").trim();
      lastEmittedFinalCount = finalParts.length;
      if (delta) {
        callbacks.onTranscript(delta);
      }
    }
  };

  recognition.onerror = (event) => {
    const code = event?.error ?? "unknown";
    callbacks.onError(mapRecognitionError(code), code);
  };

  recognition.onend = () => {
    callbacks.onEnd?.();
  };

  try {
    recognition.start();
  } catch {
    callbacks.onError("Could not start microphone dictation. Text mode remains active.", "start_failed");
    return null;
  }

  return {
    stop: () => {
      try {
        recognition.stop();
      } catch {
        // Ignore stop calls after recognition already ended.
      }
    },
  };
}

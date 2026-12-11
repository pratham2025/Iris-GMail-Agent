import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  Loader2,
  Pause,
  Pencil,
  Play,
  Send,
  Sparkles,
  Square,
  Volume2,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type {
  CompanionAskResponse,
  CompanionBriefingResponse,
  CompanionVoiceOption,
  TriagedEmail,
} from "../types";
import { CATEGORY_LABELS, formatRelativeTime, TIER_META } from "../utils/formatting";

interface IrisBotCompanionProps {
  open: boolean;
  isReading: boolean;
  selectedEmail: TriagedEmail | null;
  emails: TriagedEmail[];
  loading: boolean;
  counts: {
    primary: number;
    ai_signal: number;
    filtered: number;
  };
  onClose: () => void;
  onReplay: () => void;
  onOpenEmail: (email: TriagedEmail) => void;
}

const NAME_STORAGE_KEY = "iris_user_name";
const VOICE_STORAGE_KEY = "iris_bot_voice";
const FLIGHT_PAUSED_KEY = "iris_bot_flight_paused";
const DEFAULT_KOKORO_VOICE = "af_heart";

const VOICE_OPTIONS: CompanionVoiceOption[] = [
  { id: "af_heart", label: "Heart · Warm & Natural" },
  { id: "af_bella", label: "Bella · Expressive & Friendly" },
  { id: "af_sky", label: "Sky · Bright & Clear" },
  { id: "bf_emma", label: "Emma · Warm British" },
];

const LEGACY_VOICE_MAP: Record<string, string> = {
  "en-US-AvaMultilingualNeural": "af_heart",
  "en-US-JennyNeural": "af_bella",
  "en-IN-NeerjaExpressiveNeural": "af_sky",
  "en-GB-SoniaNeural": "bf_emma",
  "en-US-EmmaMultilingualNeural": "af_heart",
};

function normalizeVoiceId(
  raw: string | null | undefined,
  options: CompanionVoiceOption[] = VOICE_OPTIONS
): string {
  if (!raw) return options[0]?.id ?? DEFAULT_KOKORO_VOICE;
  const mapped = LEGACY_VOICE_MAP[raw] ?? raw;
  if (options.some((v) => v.id === mapped)) return mapped;
  return options[0]?.id ?? DEFAULT_KOKORO_VOICE;
}

function getTimeGreeting(name: string): { headline: string; spokenLead: string } {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) {
    return {
      headline: `Good morning, ${name}! How are you? I hope your day is off to an amazing start!`,
      spokenLead: `Good morning ${name}! How are you doing? I hope your morning is off to a lovely start.`,
    };
  }
  if (hour >= 12 && hour < 17) {
    return {
      headline: `Good afternoon, ${name}! How are you doing? Hope your day is going well!`,
      spokenLead: `Hey ${name}, good afternoon! Hope your day has been going really well so far.`,
    };
  }
  if (hour >= 17 && hour < 22) {
    return {
      headline: `Good evening, ${name}! How are you? I hope your day has gone well!`,
      spokenLead: `Good evening ${name}! How are you? I hope your day has gone really well.`,
    };
  }
  return {
    headline: `Hey ${name}! Still going strong? Hope your day went well — here's your quick catch-up!`,
    spokenLead: `Hey ${name}! Hope your day went well. Here's a quick catch-up before you wrap up.`,
  };
}

function buildFriendlyBriefingSpeech(
  name: string,
  latestTwo: TriagedEmail[],
  counts: { primary: number; ai_signal: number; filtered: number }
): string {
  const { spokenLead } = getTimeGreeting(name);
  if (latestTwo.length === 0) {
    return `${spokenLead} Everything looks quiet in your inbox right now. Whenever you're ready, hit Sync Mail and I'll sort things out for you.`;
  }

  const intro =
    counts.primary > 0
      ? `${spokenLead} You have ${counts.primary} important ${counts.primary === 1 ? "message" : "messages"} waiting.`
      : `${spokenLead} Your inbox looks calm, with ${counts.ai_signal} radar updates to browse.`;

  const parts = latestTwo.map((email, idx) => {
    const sender = (email.sender_name || email.sender_email).replace(/<[^>]+>/g, "").trim();
    const summary = (email.tldr || email.snippet || email.subject).trim();
    const leadWord = idx === 0 ? "First up" : "And next";
    return `${leadWord}, ${sender} wrote about ${email.subject}. ${summary}`;
  });

  return `${intro} Here are your latest ${latestTwo.length === 1 ? "email" : "two emails"}. ${parts.join(" ")}`;
}

function buildFriendlyThreadSpeech(name: string, email: TriagedEmail): string {
  const sender = (email.sender_name || email.sender_email).replace(/<[^>]+>/g, "").trim();
  const summary = (email.tldr || email.snippet || email.subject).trim();
  const firstAction = email.action_items?.[0]?.task;
  const actionLine = firstAction ? ` Suggested next step: ${firstAction}.` : "";
  return `Hey ${name}, here's a quick summary of this email from ${sender}. ${summary}${actionLine}`;
}

function pickBestFemaleBrowserVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  if (!voices.length) return null;
  const scoreVoice = (v: SpeechSynthesisVoice): number => {
    const name = v.name.toLowerCase();
    const lang = v.lang.toLowerCase();
    let s = lang.startsWith("en") ? 20 : 0;
    if (/(aria|ava|jenny|emma|sonia|neerja|libby|clara|samantha|victoria|karen|zira|hazel|susan)/.test(name)) {
      s += 45;
    }
    if (/female|woman/.test(name)) s += 35;
    if (/google uk english female|google us english/.test(name)) s += 40;
    if (/natural|online|neural/.test(name)) s += 30;
    if (/(david|mark|george|ryan|guy|chris|eric|roger|male)/.test(name)) s -= 60;
    return s;
  };
  return [...voices].sort((a, b) => scoreVoice(b) - scoreVoice(a))[0] || null;
}

function FlyingRobotSvg({
  sizePx = 148,
  speaking = false,
  eyeOffset = { x: 0, y: 0 },
  eyesGroupRef,
}: {
  sizePx?: number;
  speaking?: boolean;
  eyeOffset?: { x: number; y: number };
  eyesGroupRef?: React.RefObject<SVGGElement>;
}) {
  return (
    <svg
      width={sizePx}
      height={sizePx}
      viewBox="0 0 180 180"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="drop-shadow-[0_14px_24px_rgba(79,70,229,0.28)] select-none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="botShellGrad" x1="34" y1="26" x2="146" y2="142" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="65%" stopColor="#EEF2FF" />
          <stop offset="100%" stopColor="#DBEAFE" />
        </linearGradient>
        <linearGradient id="botAccentGrad" x1="40" y1="30" x2="140" y2="140" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#22D3EE" />
          <stop offset="50%" stopColor="#4F46E5" />
          <stop offset="100%" stopColor="#9333EA" />
        </linearGradient>
        <linearGradient id="botFlameGrad" x1="90" y1="138" x2="90" y2="174" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="55%" stopColor="#818CF8" stopOpacity="0.85" />
          <stop offset="100%" stopColor="#C084FC" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* Jet Thruster Plasma */}
      <g className="iris-bot-thruster">
        <path
          d="M72 138 C76 160 84 172 90 175 C96 172 104 160 108 138 Z"
          fill="url(#botFlameGrad)"
        />
        <ellipse cx="90" cy="144" rx="10" ry="6" fill="#67E8F9" fillOpacity="0.85" />
      </g>

      {/* Side Aero Winglets */}
      <path d="M44 98 L20 112 L34 124 L52 114 Z" fill="url(#botAccentGrad)" opacity="0.9" />
      <path d="M136 98 L160 112 L146 124 L128 114 Z" fill="url(#botAccentGrad)" opacity="0.9" />

      {/* Waving Left Arm */}
      <g className="iris-bot-wave">
        <path d="M46 102 C31 94 22 76 26 60" stroke="#CBD5E1" strokeWidth="8" strokeLinecap="round" />
        <path
          d="M46 102 C31 94 22 76 26 60"
          stroke="url(#botAccentGrad)"
          strokeWidth="4"
          strokeLinecap="round"
        />
        <circle cx="26" cy="57" r="7.5" fill="#FFFFFF" stroke="#6366F1" strokeWidth="2.5" />
      </g>

      {/* Right Arm */}
      <path
        d="M134 102 C148 106 154 114 148 122"
        stroke="#CBD5E1"
        strokeWidth="7.5"
        strokeLinecap="round"
      />
      <circle cx="148" cy="122" r="6.5" fill="#FFFFFF" stroke="#38BDF8" strokeWidth="2.5" />

      {/* Antenna */}
      <line x1="90" y1="18" x2="90" y2="33" stroke="#6366F1" strokeWidth="4" strokeLinecap="round" />
      <circle cx="90" cy="15" r="6" fill="#38BDF8" />
      <circle cx="90" cy="15" r="9.5" fill="#38BDF8" fillOpacity="0.25" />

      {/* Body Pod */}
      <path
        d="M54 96 C54 88 126 88 126 96 L118 133 C116 139 108 142 90 142 C72 142 64 139 62 133 Z"
        fill="url(#botShellGrad)"
        stroke="#C7D2FE"
        strokeWidth="2.5"
      />
      {/* Chest Core */}
      <rect x="74" y="106" width="32" height="18" rx="9" fill="#0B111D" />
      <path
        d="M90 109 L92.6 113.4 L97 115 L92.6 116.6 L90 121 L87.4 116.6 L83 115 L87.4 113.4 Z"
        fill="#38BDF8"
      />

      {/* Head Helmet */}
      <rect
        x="42"
        y="31"
        width="96"
        height="64"
        rx="28"
        fill="url(#botShellGrad)"
        stroke="#C7D2FE"
        strokeWidth="2.5"
      />
      {/* Ear Pods */}
      <rect x="34" y="52" width="10" height="22" rx="5" fill="url(#botAccentGrad)" />
      <rect x="136" y="52" width="10" height="22" rx="5" fill="url(#botAccentGrad)" />

      {/* Dark Visor Screen */}
      <rect x="52" y="42" width="76" height="42" rx="18" fill="#0B111D" />

      {/* Cursor-Tracking Blinking Eyes */}
      <g
        ref={eyesGroupRef}
        style={{
          transform: `translate3d(${eyeOffset.x}px, ${eyeOffset.y}px, 0)`,
          transition: eyesGroupRef ? undefined : "transform 120ms ease-out",
        }}
      >
        <g className="iris-bot-eye">
          <ellipse cx="73" cy="59" rx="7.5" ry="9" fill="#38BDF8" />
          <circle cx="75.5" cy="56" r="2.6" fill="#FFFFFF" />
        </g>
        <g className="iris-bot-eye">
          <ellipse cx="107" cy="59" rx="7.5" ry="9" fill="#818CF8" />
          <circle cx="109.5" cy="56" r="2.6" fill="#FFFFFF" />
        </g>

        {/* Visor Mouth: Happy smile or animated speaking waveform */}
        {speaking ? (
          <ellipse
            cx="90"
            cy="74"
            rx="8.5"
            ry="4.2"
            fill="#67E8F9"
            className="iris-bot-mouth-speak"
          />
        ) : (
          <path
            d="M82 72 Q90 78 98 72"
            stroke="#67E8F9"
            strokeWidth="2.8"
            strokeLinecap="round"
            fill="none"
          />
        )}
      </g>
    </svg>
  );
}

export function IrisBotCompanion({
  open,
  isReading,
  selectedEmail,
  emails,
  loading,
  counts,
  onClose,
  onReplay,
  onOpenEmail,
}: IrisBotCompanionProps) {
  const [userName, setUserName] = useState<string>(() => {
    try {
      return localStorage.getItem(NAME_STORAGE_KEY)?.trim() || "Bosco";
    } catch {
      return "Bosco";
    }
  });
  const [selectedVoice, setSelectedVoice] = useState<string>(() => {
    try {
      return normalizeVoiceId(localStorage.getItem(VOICE_STORAGE_KEY));
    } catch {
      return DEFAULT_KOKORO_VOICE;
    }
  });
  const [flightPaused, setFlightPaused] = useState<boolean>(() => {
    try {
      return localStorage.getItem(FLIGHT_PAUSED_KEY) === "true";
    } catch {
      return false;
    }
  });

  const [editingName, setEditingName] = useState(false);
  const [nameDraft, setNameDraft] = useState(userName);
  const [typedCount, setTypedCount] = useState(0);
  const [speaking, setSpeaking] = useState(false);
  const [threadBubbleOpen, setThreadBubbleOpen] = useState(false);
  const [briefing, setBriefing] = useState<CompanionBriefingResponse | null>(null);
  const [briefingLoading, setBriefingLoading] = useState(false);
  const [askQuestion, setAskQuestion] = useState("");
  const [askLoading, setAskLoading] = useState(false);
  const [askResponse, setAskResponse] = useState<CompanionAskResponse | null>(null);
  const [askError, setAskError] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  // Physics refs for silky-smooth 60fps always-flying companion without React re-renders
  const flyerRef = useRef<HTMLDivElement>(null);
  const eyesRef = useRef<SVGGElement>(null);
  const mouseRef = useRef({
    x: typeof window !== "undefined" ? window.innerWidth * 0.6 : 600,
    y: typeof window !== "undefined" ? window.innerHeight * 0.45 : 360,
  });
  const posRef = useRef({
    x: typeof window !== "undefined" ? window.innerWidth - 130 : 900,
    y: typeof window !== "undefined" ? window.innerHeight - 150 : 600,
    vx: 0,
    vy: 0,
  });

  const greeting = useMemo(() => getTimeGreeting(userName), [userName]);
  const voiceOptions = useMemo(
    () => (briefing?.voices && briefing.voices.length > 0 ? briefing.voices : VOICE_OPTIONS),
    [briefing]
  );
  const displayedGreeting = briefing?.spoken_greeting || greeting.headline;

  const latestTwo = useMemo(() => {
    const meaningful = emails.filter((e) => e.importance_tier !== "NOT_IMPORTANT");
    return (meaningful.length > 0 ? meaningful : emails).slice(0, 2);
  }, [emails]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setBriefingLoading(true);
    api
      .getCompanionBriefing(userName)
      .then((res) => {
        if (cancelled) return;
        setBriefing(res);
        setSelectedVoice((prev) => normalizeVoiceId(prev, res.voices));
      })
      .catch(() => {
        /* Keep deterministic client greeting if companion endpoint unavailable */
      })
      .finally(() => {
        if (!cancelled) setBriefingLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, userName]);

  const stopSpeech = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = "";
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  };

  // Close bubbles smoothly whenever user switches into reading an email or settings
  useEffect(() => {
    setThreadBubbleOpen(false);
    if (isReading && open) {
      onClose();
    }
  }, [isReading, selectedEmail?.id]);

  // Typewriter reveal whenever welcome dialog opens
  useEffect(() => {
    if (!open) {
      stopSpeech();
      return;
    }
    setTypedCount(0);
    const total = displayedGreeting.length;
    const id = window.setInterval(() => {
      setTypedCount((prev) => {
        if (prev >= total) {
          window.clearInterval(id);
          return prev;
        }
        return prev + 2;
      });
    }, 22);
    return () => window.clearInterval(id);
  }, [open, displayedGreeting]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (open) onClose();
        if (threadBubbleOpen) setThreadBubbleOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, threadBubbleOpen, onClose]);

  useEffect(() => {
    return () => stopSpeech();
  }, []);

  // Track cursor coordinates globally for eye gaze + cursor-sensitive flight
  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      mouseRef.current.x = e.clientX;
      mouseRef.current.y = e.clientY;
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, []);

  // Always-flying cursor-aware physics loop when dialog is closed
  useEffect(() => {
    if (open) return;

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    let rafId = 0;
    const startMs = performance.now();

    const tick = (now: number) => {
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const mx = mouseRef.current.x;
      const my = mouseRef.current.y;
      const t = (now - startMs) / 1000;

      const perched = isReading || flightPaused;

      let targetX: number;
      let targetY: number;

      if (perched) {
        // Quiet bottom-right perch tucked right above the Ask Iris Bot dock
        targetX = Math.max(24, vw - 78);
        targetY = Math.max(84, vh - 110 + Math.sin(t * 1.8) * 2.5);
      } else {
        // Always flying beside the cursor with a comfortable offset so it never blocks clicks
        const flipLeft = mx > vw - 220;
        const offsetX = flipLeft ? -132 : 112;
        const hoverWaveY = Math.sin(t * 2.3) * 11;
        const hoverWaveX = Math.cos(t * 1.6) * 8;
        targetX = Math.max(80, Math.min(vw - 108, mx + offsetX + hoverWaveX));
        targetY = Math.max(86, Math.min(vh - 130, my - 72 + hoverWaveY));
      }

      const p = posRef.current;
      if (prefersReduced) {
        p.x = targetX;
        p.y = targetY;
        p.vx = 0;
        p.vy = 0;
      } else {
        const stiffness = perched ? 0.085 : 0.055;
        const damping = perched ? 0.78 : 0.84;
        p.vx = (p.vx + (targetX - p.x) * stiffness) * damping;
        p.vy = (p.vy + (targetY - p.y) * stiffness) * damping;
        p.x += p.vx;
        p.y += p.vy;
      }

      const flyer = flyerRef.current;
      if (flyer) {
        const tilt = perched
          ? -3
          : Math.max(-18, Math.min(18, p.vx * 1.25));
        const scale = perched ? 0.66 : 1;
        flyer.style.transform = `translate3d(${(p.x - 48).toFixed(1)}px, ${(p.y - 48).toFixed(1)}px, 0) rotate(${tilt.toFixed(1)}deg) scale(${scale})`;
      }

      const eyes = eyesRef.current;
      if (eyes) {
        const dx = mx - p.x;
        const dy = my - p.y;
        const dist = Math.hypot(dx, dy) || 1;
        const mag = Math.min(3.5, dist / 65);
        const ex = (dx / dist) * mag;
        const ey = (dy / dist) * mag;
        eyes.style.transform = `translate3d(${ex.toFixed(2)}px, ${ey.toFixed(2)}px, 0)`;
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [open, isReading, flightPaused]);

  const speakFriendly = async (text: string, forceStart = false) => {
    if (speaking && !forceStart) {
      stopSpeech();
      return;
    }

    stopSpeech();
    setSpeaking(true);

    // 1. Try local Kokoro ONNX female voice (with automatic Edge TTS fallback)
    try {
      const audioBlob = await api.synthesizeSpeech(text, selectedVoice);
      const url = URL.createObjectURL(audioBlob);
      audioUrlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => stopSpeech();
      audio.onerror = () => stopSpeech();
      await audio.play();
      return;
    } catch {
      /* Offline or edge-tts unavailable: fall back smoothly to smart female browser voice */
    }

    // 2. Smart female browser voice fallback
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setSpeaking(false);
      return;
    }

    const synth = window.speechSynthesis;
    const runBrowserSpeech = () => {
      const utterance = new SpeechSynthesisUtterance(text);
      const bestFemale = pickBestFemaleBrowserVoice(synth.getVoices());
      if (bestFemale) utterance.voice = bestFemale;
      utterance.rate = 1.02;
      utterance.pitch = 1.08;
      utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => setSpeaking(false);
      synth.speak(utterance);
    };

    if (synth.getVoices().length === 0) {
      synth.onvoiceschanged = () => {
        synth.onvoiceschanged = null;
        runBrowserSpeech();
      };
    }
    runBrowserSpeech();
  };

  const handleSaveName = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = nameDraft.trim() || "Bosco";
    setUserName(cleaned);
    setNameDraft(cleaned);
    setEditingName(false);
    try {
      localStorage.setItem(NAME_STORAGE_KEY, cleaned);
    } catch {
      /* ignore */
    }
  };

  const handleVoiceChange = (nextVoice: string) => {
    const normalized = normalizeVoiceId(nextVoice, voiceOptions);
    setSelectedVoice(normalized);
    try {
      localStorage.setItem(VOICE_STORAGE_KEY, normalized);
    } catch {
      /* ignore */
    }
  };

  const handleAskSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = askQuestion.trim();
    if (!cleaned || askLoading) return;
    setAskLoading(true);
    setAskError(null);
    try {
      const res = await api.askCompanion(cleaned, userName);
      setAskResponse(res);
      setAskQuestion("");
      if (res.answer) {
        void speakFriendly(res.answer, true);
      }
    } catch (err) {
      setAskError(err instanceof Error ? err.message : "Could not reach Iris brain.");
    } finally {
      setAskLoading(false);
    }
  };

  const handleToggleFlight = () => {
    setFlightPaused((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(FLIGHT_PAUSED_KEY, String(next));
      } catch {
        /* ignore */
      }
      return next;
    });
  };

  // Welcome / Launch Briefing Stage
  if (open) {
    const shownGreeting = displayedGreeting.slice(0, typedCount);
    const doneTyping = typedCount >= displayedGreeting.length;

    return (
      <div
        role="dialog"
        aria-label="Iris Bot Welcome Briefing"
        className="fixed inset-0 z-40 flex items-end justify-center bg-slate-900/15 p-4 backdrop-blur-[2px] sm:items-center"
        onClick={onClose}
      >
        <div
          onClick={(e) => e.stopPropagation()}
          className="relative flex w-full max-w-2xl flex-col items-center gap-3 sm:flex-row sm:items-end sm:gap-4"
        >
          {/* Flying Animated Robot */}
          <div className="iris-bot-fly-in relative shrink-0">
            <div className="iris-bot-hover relative">
              <div className="pointer-events-none absolute inset-4 rounded-full bg-gradient-to-tr from-cyan-400/35 via-indigo-400/25 to-purple-500/35 blur-2xl" />
              <FlyingRobotSvg sizePx={154} speaking={speaking} />
            </div>
          </div>

          {/* Holographic Speech Bubble Card */}
          <div className="iris-bubble-pop relative w-full overflow-hidden rounded-3xl border border-indigo-200/80 bg-white/95 shadow-[0_24px_60px_-15px_rgba(30,41,59,0.28)] backdrop-blur-xl">
            <div className="h-1.5 w-full bg-gradient-to-r from-cyan-400 via-blue-600 to-purple-500" />

            <div className="max-h-[86vh] space-y-3.5 overflow-y-auto p-5">
              {/* Top Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-1 text-[11px] font-semibold text-[#0B57D0]">
                    <Sparkles className="h-3 w-3" />
                    <span>Iris Companion</span>
                  </span>
                  {briefing && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                      <span>{briefing.used_qwen ? "Qwen Brain" : "Smart Briefing"}</span>
                      <span>·</span>
                      <span>{briefing.kokoro_ready ? "Kokoro Offline" : "Cloud Fallback"}</span>
                    </span>
                  )}

                  {editingName ? (
                    <form onSubmit={handleSaveName} className="inline-flex items-center gap-1">
                      <input
                        type="text"
                        value={nameDraft}
                        onChange={(e) => setNameDraft(e.target.value)}
                        autoFocus
                        maxLength={24}
                        className="w-24 rounded-lg border border-blue-300 bg-white px-2 py-0.5 text-xs font-medium text-slate-900 focus:outline-none"
                      />
                      <button
                        type="submit"
                        className="rounded-md bg-[#0B57D0] p-1 text-white"
                        title="Save name"
                      >
                        <Check className="h-3 w-3" />
                      </button>
                    </form>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        setNameDraft(userName);
                        setEditingName(true);
                      }}
                      title="Change greeting name"
                      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                    >
                      <span>Hi, {userName}</span>
                      <Pencil className="h-2.5 w-2.5" />
                    </button>
                  )}
                </div>

                <button
                  type="button"
                  onClick={onClose}
                  title="Close (Esc)"
                  className="rounded-full p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {/* Typewriter Conversational Greeting */}
              <p className="font-display min-h-[2.75rem] text-[15px] font-semibold leading-snug text-slate-900">
                {shownGreeting}
                {!doneTyping && (
                  <span className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-[#0B57D0] align-middle" />
                )}
              </p>

              {/* Quick Inbox Snapshot */}
              <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium">
                <span className="rounded-full border border-blue-200 bg-blue-50/80 px-2.5 py-0.5 text-[#0B57D0] tabular-nums">
                  {counts.primary} Primary &amp; Important
                </span>
                {counts.ai_signal > 0 && (
                  <span className="rounded-full border border-indigo-200 bg-indigo-50/80 px-2.5 py-0.5 text-indigo-700 tabular-nums">
                    {counts.ai_signal} AI Radar
                  </span>
                )}
                <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-slate-600 tabular-nums">
                  {counts.filtered} Filtered Noise
                </span>
              </div>

              {/* Qwen Spoken Inbox Summary */}
              {briefingLoading && !briefing ? (
                <div className="flex items-center gap-2 rounded-2xl border border-indigo-100 bg-indigo-50/40 px-3 py-2 text-xs text-slate-600">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-[#0B57D0]" />
                  <span>Preparing your conversational briefing...</span>
                </div>
              ) : (
                briefing?.spoken_summary && (
                  <p className="rounded-2xl border border-indigo-100/90 bg-indigo-50/45 px-3.5 py-2.5 text-xs leading-relaxed text-slate-700">
                    {briefing.spoken_summary}
                  </p>
                )
              )}

              {/* Latest 2 Emails Briefing */}
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Latest {latestTwo.length > 0 ? latestTwo.length : ""} Mail Summary
                </div>

                {loading && emails.length === 0 ? (
                  <div className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3 text-xs text-slate-500">
                    Scanning your latest messages...
                  </div>
                ) : latestTwo.length === 0 ? (
                  <div className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3 text-xs text-slate-600">
                    No triaged emails yet. Click <strong>Sync Mail</strong> to scan your inbox!
                  </div>
                ) : (
                  <div className="space-y-2">
                    {latestTwo.map((email) => {
                      const tierMeta = TIER_META[email.importance_tier];
                      const catMeta = CATEGORY_LABELS[email.category] || CATEGORY_LABELS.other;
                      const firstAction = email.action_items?.[0];
                      return (
                        <button
                          type="button"
                          key={email.id}
                          onClick={() => onOpenEmail(email)}
                          className="group flex w-full flex-col gap-1 rounded-2xl border border-slate-200/90 bg-slate-50/70 p-3 text-left transition hover:border-blue-300 hover:bg-blue-50/40"
                        >
                          <div className="flex w-full items-center justify-between gap-2">
                            <div className="flex min-w-0 items-center gap-1.5">
                              <span
                                className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-bold ${tierMeta.badge}`}
                              >
                                {tierMeta.shortLabel}
                              </span>
                              <span
                                className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-medium ${catMeta.color}`}
                              >
                                {catMeta.label}
                              </span>
                              <span className="truncate text-xs font-semibold text-slate-900">
                                {email.sender_name || email.sender_email}
                              </span>
                            </div>
                            <span className="shrink-0 text-[11px] tabular-nums text-slate-500">
                              {formatRelativeTime(email.received_at)}
                            </span>
                          </div>

                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate text-xs font-semibold text-slate-800 group-hover:text-[#0B57D0]">
                              {email.subject}
                            </span>
                            <ArrowRight className="h-3.5 w-3.5 shrink-0 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-[#0B57D0]" />
                          </div>

                          <p className="line-clamp-2 text-[11.5px] leading-relaxed text-slate-600">
                            {email.tldr || email.snippet}
                          </p>

                          {firstAction && (
                            <div className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-medium text-amber-800">
                              <CheckCircle2 className="h-3 w-3 shrink-0 text-amber-600" />
                              <span className="truncate">{firstAction.task}</span>
                            </div>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Ask Iris Anything (Qwen + FTS5) */}
              <div className="space-y-2 rounded-2xl border border-slate-200/80 bg-slate-50/60 p-2.5">
                <form onSubmit={handleAskSubmit} className="flex items-center gap-2">
                  <input
                    type="text"
                    value={askQuestion}
                    onChange={(e) => setAskQuestion(e.target.value)}
                    placeholder="Ask Iris anything about your mail..."
                    aria-label="Ask Iris anything about your mail"
                    className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-[#0B57D0] focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={askLoading || !askQuestion.trim()}
                    aria-label="Send question to Iris"
                    className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[#0B57D0] disabled:opacity-40"
                  >
                    {askLoading ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Send className="h-3.5 w-3.5" />
                    )}
                    <span>Ask</span>
                  </button>
                </form>

                {askError && (
                  <p className="text-[11px] font-medium text-rose-600">{askError}</p>
                )}

                {askResponse && (
                  <div className="space-y-1.5 rounded-xl border border-indigo-100 bg-white p-2.5">
                    <p className="text-xs leading-relaxed text-slate-800">{askResponse.answer}</p>
                    {askResponse.emails.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {askResponse.emails.map((em) => (
                          <button
                            type="button"
                            key={em.id}
                            onClick={() => onOpenEmail(em)}
                            className="inline-flex max-w-full items-center gap-1 rounded-full border border-blue-200 bg-blue-50/70 px-2 py-0.5 text-[10.5px] font-medium text-[#0B57D0] transition hover:bg-blue-100"
                          >
                            <span className="truncate max-w-[180px]">{em.subject}</span>
                            <ArrowRight className="h-2.5 w-2.5 shrink-0" />
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Voice Controls + Dismiss */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      const speechText = briefing
                        ? `${briefing.spoken_greeting} ${briefing.spoken_summary}`
                        : buildFriendlyBriefingSpeech(userName, latestTwo, counts);
                      void speakFriendly(speechText);
                    }}
                    className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                      speaking
                        ? "border-blue-400 bg-blue-50 text-[#0B57D0]"
                        : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {speaking ? (
                      <>
                        <Square className="h-3 w-3 fill-current" />
                        <span>Stop Voice</span>
                        <span className="flex h-3 items-end gap-0.5">
                          <span className="iris-sound-bar-1 h-full w-0.5 rounded-full bg-[#0B57D0]" />
                          <span className="iris-sound-bar-2 h-full w-0.5 rounded-full bg-[#0B57D0]" />
                          <span className="iris-sound-bar-3 h-full w-0.5 rounded-full bg-[#0B57D0]" />
                        </span>
                      </>
                    ) : (
                      <>
                        <Volume2 className="h-3.5 w-3.5 text-[#0B57D0]" />
                        <span>Read Aloud</span>
                      </>
                    )}
                  </button>

                  <select
                    aria-label="Voice selection"
                    value={normalizeVoiceId(selectedVoice, voiceOptions)}
                    onChange={(e) => handleVoiceChange(e.target.value)}
                    className="rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
                  >
                    {voiceOptions.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.label}
                      </option>
                    ))}
                  </select>
                </div>

                <button
                  type="button"
                  onClick={onClose}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#0B57D0] px-4 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700"
                >
                  <span>Got it, open inbox</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Always-Flying Cursor-Aware Companion + Quiet Reading Perch
  const perched = isReading || flightPaused;

  return (
    <>
      {/* Live Floating / Perched Flying Robot */}
      <div
        ref={flyerRef}
        data-testid="iris-flying-bot"
        data-mode={perched ? "perched" : "flying"}
        onClick={
          perched && selectedEmail
            ? () => setThreadBubbleOpen((p) => !p)
            : perched
            ? onReplay
            : undefined
        }
        title={
          perched && selectedEmail
            ? "Click for Iris Bot's summary of this email"
            : perched
            ? "Click to open Iris Bot briefing"
            : undefined
        }
        className={`fixed left-0 top-0 z-30 will-change-transform ${
          perched ? "pointer-events-auto cursor-pointer" : "pointer-events-none"
        }`}
      >
        <div className="relative">
          <div
            className={`pointer-events-none absolute inset-3 rounded-full blur-xl transition-opacity ${
              perched
                ? "bg-indigo-400/20 opacity-75"
                : "bg-gradient-to-tr from-cyan-400/35 via-indigo-400/25 to-purple-500/35 opacity-100"
            }`}
          />
          <FlyingRobotSvg sizePx={96} speaking={speaking} eyesGroupRef={eyesRef} />
        </div>
      </div>

      {/* Compact Thread Summary Bubble (only opens when perched robot is clicked on an open email) */}
      {perched && selectedEmail && threadBubbleOpen && (
        <div
          role="dialog"
          aria-label="Iris Bot Thread Summary"
          className="iris-bubble-pop fixed bottom-40 right-5 z-40 w-80 overflow-hidden rounded-2xl border border-indigo-200/90 bg-white/95 p-4 shadow-2xl backdrop-blur-xl"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#0B57D0]">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Thread Summary</span>
            </span>
            <button
              type="button"
              onClick={() => setThreadBubbleOpen(false)}
              className="rounded-full p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <p className="text-xs leading-relaxed text-slate-700">
            {selectedEmail.tldr || selectedEmail.snippet || selectedEmail.subject}
          </p>
          {selectedEmail.action_items.length > 0 && (
            <div className="mt-2 flex items-start gap-1.5 rounded-lg bg-amber-50/80 px-2.5 py-1.5 text-[11px] font-medium text-amber-900">
              <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-amber-600" />
              <span>{selectedEmail.action_items[0].task}</span>
            </div>
          )}
          <div className="mt-3 flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => speakFriendly(buildFriendlyThreadSpeech(userName, selectedEmail))}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                speaking
                  ? "border-blue-400 bg-blue-50 text-[#0B57D0]"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {speaking ? (
                <>
                  <Square className="h-3 w-3 fill-current" />
                  <span>Stop</span>
                </>
              ) : (
                <>
                  <Volume2 className="h-3 w-3 text-[#0B57D0]" />
                  <span>Read This Email</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                setThreadBubbleOpen(false);
                onReplay();
              }}
              className="text-[11px] font-semibold text-[#0B57D0] hover:underline"
            >
              Daily Briefing
            </button>
          </div>
        </div>
      )}

      {/* Compact Stationary Bottom-Right Companion Controls */}
      <div className="fixed bottom-4 right-5 z-30 flex items-center gap-1.5 rounded-full border border-indigo-200/90 bg-white/95 px-2 py-1 shadow-lg backdrop-blur-md">
        <button
          type="button"
          onClick={onReplay}
          title="Open Iris Bot briefing"
          className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold text-slate-800 transition hover:bg-blue-50 hover:text-[#0B57D0]"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#0B57D0]" />
          <span>Ask Iris Bot</span>
        </button>

        {!isReading && (
          <button
            type="button"
            onClick={handleToggleFlight}
            title={flightPaused ? "Resume cursor-following flight" : "Park Iris Bot in corner"}
            className="rounded-full p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
          >
            {flightPaused ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
          </button>
        )}
      </div>
    </>
  );
}

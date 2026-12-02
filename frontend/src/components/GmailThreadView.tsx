import { useEffect, useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ExternalLink,
  Layers,
  Sparkles,
  Star,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import type { ImportanceTier, TriagedEmail } from "../types";
import { CATEGORY_LABELS, getSenderInitials, TIER_META } from "../utils/formatting";

interface GmailThreadViewProps {
  email: TriagedEmail;
  hasPrev: boolean;
  hasNext: boolean;
  positionLabel: string;
  onBack: () => void;
  onPrev: () => void;
  onNext: () => void;
  onToggleSave: (emailId: number, nextSaved: boolean) => Promise<void>;
  onFeedback: (emailId: number, tier: ImportanceTier) => Promise<void>;
}

export function GmailThreadView({
  email,
  hasPrev,
  hasNext,
  positionLabel,
  onBack,
  onPrev,
  onNext,
  onToggleSave,
  onFeedback,
}: GmailThreadViewProps) {
  const [busy, setBusy] = useState(false);
  const [showTransparency, setShowTransparency] = useState(false);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onBack();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onBack]);

  const tierMeta = TIER_META[email.importance_tier];
  const catMeta = CATEGORY_LABELS[email.category] || CATEGORY_LABELS.other;
  const initials = getSenderInitials(email.sender_name, email.sender_email);
  const fullDate = new Date(email.received_at).toLocaleString([], {
    dateStyle: "medium",
    timeStyle: "short",
  });

  const handleStar = async () => {
    setBusy(true);
    try {
      await onToggleSave(email.id, !email.is_saved);
    } finally {
      setBusy(false);
    }
  };

  const handleFeedback = async (tier: ImportanceTier) => {
    setBusy(true);
    try {
      await onFeedback(email.id, tier);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-1 flex-col bg-white">
      {/* Gmail Thread Action Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 px-4 py-2">
        <div className="flex items-center gap-1.5">
          <button
            onClick={onBack}
            title="Back to list (Esc)"
            className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-900"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>Back</span>
          </button>

          <div className="mx-1 h-4 w-px bg-slate-200" />

          <button
            disabled={busy}
            onClick={handleStar}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition ${
              email.is_saved
                ? "bg-amber-50 text-amber-800"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            <Star className={`h-3.5 w-3.5 ${email.is_saved ? "fill-amber-400 text-amber-500" : ""}`} />
            <span>{email.is_saved ? "Starred" : "Star"}</span>
          </button>

          {email.importance_tier !== "IMPORTANT" && email.importance_tier !== "CRITICAL" && (
            <button
              disabled={busy}
              onClick={() => handleFeedback("IMPORTANT")}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-[#0B57D0] transition hover:bg-blue-50"
            >
              <ThumbsUp className="h-3.5 w-3.5" />
              <span>Mark Important</span>
            </button>
          )}

          {email.importance_tier !== "NOT_IMPORTANT" && (
            <button
              disabled={busy}
              onClick={() => handleFeedback("NOT_IMPORTANT")}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-rose-50 hover:text-rose-700"
            >
              <ThumbsDown className="h-3.5 w-3.5" />
              <span>Report Noise</span>
            </button>
          )}

          {email.gmail_url && (
            <a
              href={email.gmail_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 hover:text-slate-900"
            >
              <ExternalLink className="h-3.5 w-3.5 text-[#0B57D0]" />
              <span>Open in Gmail</span>
            </a>
          )}
        </div>

        <div className="flex items-center gap-2 font-mono text-xs text-slate-500">
          <span>{positionLabel}</span>
          <button
            disabled={!hasPrev}
            onClick={onPrev}
            className="rounded-full p-1.5 transition hover:bg-slate-100 disabled:opacity-30"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            disabled={!hasNext}
            onClick={onNext}
            className="rounded-full p-1.5 transition hover:bg-slate-100 disabled:opacity-30"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Thread Content */}
      <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
        {/* Subject + Labels */}
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-xl font-normal tracking-tight text-slate-900">{email.subject}</h1>
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${tierMeta.badge}`}
          >
            {email.importance_tier} · {email.importance_score}
          </span>
          <span className={`rounded border px-2 py-0.5 text-[11px] font-medium ${catMeta.color}`}>
            {catMeta.label}
          </span>
        </div>

        {/* Premium Gemini-in-Gmail Style AI Assistant Card */}
        <div className="ai-surface space-y-3 rounded-2xl border border-blue-200/80 p-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#0B57D0]">
              <Sparkles className="h-4 w-4" />
              <span>AI Summary &amp; Action Plan</span>
            </div>
            <button
              onClick={() => setShowTransparency((p) => !p)}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] text-slate-600 transition hover:bg-white/80 hover:text-slate-900"
            >
              <Layers className="h-3 w-3" />
              <span>Why {tierMeta.shortLabel}?</span>
              {showTransparency ? (
                <ChevronUp className="h-3 w-3" />
              ) : (
                <ChevronDown className="h-3 w-3" />
              )}
            </button>
          </div>

          <p className="text-sm leading-relaxed text-slate-800">{email.tldr || email.snippet}</p>

          {email.action_items.length > 0 && (
            <div className="space-y-1.5 border-t border-blue-200/60 pt-2.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-800">
                Action Items
              </div>
              {email.action_items.map((item, idx) => (
                <div key={idx} className="flex items-start gap-2 text-xs text-slate-800">
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <span>
                    {item.task}
                    {item.deadline && (
                      <span className="ml-2 rounded border border-rose-200 bg-rose-50 px-1.5 py-0.5 font-mono text-[10px] text-rose-700">
                        Due: {item.deadline}
                      </span>
                    )}
                  </span>
                </div>
              ))}
            </div>
          )}

          {showTransparency && (
            <div className="space-y-2 border-t border-blue-200/60 pt-2.5 text-xs text-slate-700">
              <div className="flex items-center justify-between">
                <span className="text-slate-600">{email.triage_reason}</span>
                <span className="font-mono text-[11px] text-slate-600">
                  Stage-1: {email.stage1_score}/100
                </span>
              </div>
              {email.stage1_tags.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {email.stage1_tags.map((tag, i) => (
                    <span
                      key={i}
                      className="rounded border border-slate-200 bg-white/90 px-2 py-0.5 font-mono text-[10px] text-slate-600"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Sender Header + Message Body */}
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div
                className={`flex h-10 w-10 items-center justify-center rounded-full border text-xs font-bold ${tierMeta.avatarBg}`}
              >
                {initials}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-1.5 text-sm">
                  <span className="font-semibold text-slate-900">
                    {email.sender_name || email.sender_email}
                  </span>
                  <span className="font-mono text-xs text-slate-500">
                    &lt;{email.sender_email}&gt;
                  </span>
                </div>
                <div className="text-xs text-slate-500">
                  {email.is_direct_to_me ? "to me" : "mailing list / bulk"}
                </div>
              </div>
            </div>

            <span className="font-mono text-xs text-slate-500">{fullDate}</span>
          </div>

          <div className="border-t border-slate-100 pt-4">
            <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800">
              {email.body_text || email.snippet || "(Empty message body)"}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}

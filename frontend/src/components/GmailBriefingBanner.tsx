import { useState } from "react";
import { AlertTriangle, ChevronDown, ChevronUp, Sparkles } from "lucide-react";
import type { SyncDigest } from "../types";
import { formatRelativeTime, renderBoldInline } from "../utils/formatting";

interface GmailBriefingBannerProps {
  digests: SyncDigest[];
  onOpenLogin: () => Promise<void>;
}

export function GmailBriefingBanner({ digests, onOpenLogin }: GmailBriefingBannerProps) {
  const [expanded, setExpanded] = useState(true);
  const [selectedIdx, setSelectedIdx] = useState(0);

  if (digests.length === 0) {
    return (
      <div className="ai-surface mx-4 mt-3 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-blue-200/80 px-4 py-3">
        <div className="flex items-center gap-2.5 text-xs text-slate-700">
          <Sparkles className="h-4 w-4 text-[#0B57D0]" />
          <span>
            <strong className="font-display text-slate-900">6-Hour AI Briefing ready:</strong> Click{" "}
            <strong className="text-[#0B57D0]">Sync Mail</strong> to scan Gmail and generate your first summary.
          </span>
        </div>
      </div>
    );
  }

  const activeDigest = digests[Math.min(selectedIdx, digests.length - 1)];
  const relTime = formatRelativeTime(activeDigest.started_at);

  return (
    <div className="ai-surface mx-4 mt-3 overflow-hidden rounded-2xl border border-blue-200/80 transition">
      {/* Compact Header Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
        <button
          onClick={() => setExpanded((prev) => !prev)}
          className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
        >
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600/15 to-violet-600/15 text-[#0B57D0]">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-display text-[13px] font-semibold text-slate-900">
                6-Hour AI Briefing
              </span>
              <span className="text-[12px] font-medium tabular-nums text-slate-500">
                #{activeDigest.id} · {relTime}
              </span>
              <span className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold tabular-nums text-rose-700">
                {activeDigest.critical_count} Critical
              </span>
              <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold tabular-nums text-amber-800">
                {activeDigest.important_count} Important
              </span>
              <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold tabular-nums text-indigo-700">
                {activeDigest.ai_signal_count} AI Signal
              </span>
              <span className="rounded-full border border-slate-200 bg-white/90 px-2.5 py-0.5 text-[11px] font-medium tabular-nums text-slate-600">
                {activeDigest.filtered_count} Filtered
              </span>
            </div>
            {!expanded && (
              <p className="mt-0.5 truncate text-xs text-slate-600">
                {activeDigest.executive_summary}
              </p>
            )}
          </div>
        </button>

        <div className="flex items-center gap-2">
          {digests.length > 1 && (
            <select
              value={selectedIdx}
              onChange={(e) => setSelectedIdx(Number(e.target.value))}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium tabular-nums text-slate-700 focus:border-blue-400 focus:outline-none"
              title="Switch 6h Digest Window"
            >
              {digests.slice(0, 8).map((d, idx) => (
                <option key={d.id} value={idx}>
                  Run #{d.id} ({new Date(d.started_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })})
                </option>
              ))}
            </select>
          )}
          <button
            onClick={() => setExpanded((prev) => !prev)}
            className="rounded-lg p-1.5 text-slate-500 transition hover:bg-black/[0.05] hover:text-slate-900"
            title={expanded ? "Collapse briefing" : "Expand briefing"}
          >
            {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Expanded Briefing Body */}
      {expanded && (
        <div className="space-y-2.5 border-t border-blue-200/60 bg-white/80 px-4 py-3">
          {activeDigest.status === "needs_login" && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              <span className="inline-flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                {activeDigest.error_message || "Gmail login required."}
              </span>
              <button
                onClick={onOpenLogin}
                className="rounded-lg bg-amber-500 px-2.5 py-1 text-xs font-semibold text-white hover:bg-amber-600"
              >
                Open Gmail Login
              </button>
            </div>
          )}

          <p className="text-[13px] leading-relaxed text-slate-700">
            {renderBoldInline(activeDigest.executive_summary || "No summary available.")}
          </p>

          {activeDigest.highlights.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-0.5">
              {activeDigest.highlights.map((h, i) => (
                <div
                  key={i}
                  className="rounded-lg border border-slate-200/90 bg-white px-2.5 py-1 text-xs text-slate-700 shadow-sm"
                >
                  {renderBoldInline(h)}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

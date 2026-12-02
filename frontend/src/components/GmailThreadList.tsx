import { useState } from "react";
import {
  CheckSquare,
  Cpu,
  ExternalLink,
  Inbox,
  RefreshCw,
  ShieldOff,
  Sparkles,
  Star,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import type { ImportanceTier, TriagedEmail } from "../types";
import { CATEGORY_LABELS, formatGmailRowTime, TIER_META } from "../utils/formatting";

export type InboxSubTab = "primary" | "ai_signal" | "filtered";

interface GmailThreadListProps {
  emails: TriagedEmail[];
  loading: boolean;
  showCategoryTabs: boolean;
  activeSubTab: InboxSubTab;
  onChangeSubTab: (tab: InboxSubTab) => void;
  counts: {
    primary: number;
    ai_signal: number;
    filtered: number;
  };
  onSync: () => Promise<void>;
  syncing: boolean;
  onSelectEmail: (email: TriagedEmail) => void;
  onToggleSave: (emailId: number, nextSaved: boolean) => Promise<void>;
  onFeedback: (emailId: number, tier: ImportanceTier) => Promise<void>;
}

export function GmailThreadList({
  emails,
  loading,
  showCategoryTabs,
  activeSubTab,
  onChangeSubTab,
  counts,
  onSync,
  syncing,
  onSelectEmail,
  onToggleSave,
  onFeedback,
}: GmailThreadListProps) {
  const [busyId, setBusyId] = useState<number | null>(null);

  const handleStar = async (e: React.MouseEvent, email: TriagedEmail) => {
    e.stopPropagation();
    setBusyId(email.id);
    try {
      await onToggleSave(email.id, !email.is_saved);
    } finally {
      setBusyId(null);
    }
  };

  const handleFeedback = async (
    e: React.MouseEvent,
    email: TriagedEmail,
    tier: ImportanceTier
  ) => {
    e.stopPropagation();
    setBusyId(email.id);
    try {
      await onFeedback(email.id, tier);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="flex flex-1 flex-col">
      {/* Gmail Top List Toolbar */}
      <div className="flex items-center justify-between border-b border-slate-200/80 px-4 py-2">
        <div className="flex items-center gap-2">
          <button
            onClick={onSync}
            disabled={syncing}
            title="Sync Gmail now"
            className="rounded-full p-2 text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin text-[#0B57D0]" : ""}`} />
          </button>
          <span className="text-xs text-slate-500">
            {loading ? "Loading mail..." : "Sorted by AI Priority & Latest"}
          </span>
        </div>

        <div className="font-mono text-xs text-slate-500">
          {emails.length > 0 ? `1–${emails.length} of ${emails.length}` : "0 messages"}
        </div>
      </div>

      {/* Gmail Category Tabs (Primary | AI Radar | Filtered) */}
      {showCategoryTabs && (
        <div className="grid grid-cols-3 border-b border-slate-200/80 bg-white">
          <button
            onClick={() => onChangeSubTab("primary")}
            className={`relative flex items-center gap-2.5 px-5 py-3 text-xs font-medium transition ${
              activeSubTab === "primary"
                ? "text-[#0B57D0]"
                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            <Inbox className="h-4 w-4" />
            <span>Primary &amp; Important</span>
            {counts.primary > 0 && (
              <span className="rounded-full bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#0B57D0]">
                {counts.primary}
              </span>
            )}
            {activeSubTab === "primary" && (
              <span className="absolute inset-x-4 bottom-0 h-[3px] rounded-t-full bg-[#0B57D0]" />
            )}
          </button>

          <button
            onClick={() => onChangeSubTab("ai_signal")}
            className={`relative flex items-center gap-2.5 px-5 py-3 text-xs font-medium transition ${
              activeSubTab === "ai_signal"
                ? "text-indigo-700"
                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            <Cpu className="h-4 w-4" />
            <span>AI Radar</span>
            {counts.ai_signal > 0 && (
              <span className="rounded-full bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-indigo-700">
                {counts.ai_signal}
              </span>
            )}
            {activeSubTab === "ai_signal" && (
              <span className="absolute inset-x-4 bottom-0 h-[3px] rounded-t-full bg-indigo-600" />
            )}
          </button>

          <button
            onClick={() => onChangeSubTab("filtered")}
            className={`relative flex items-center gap-2.5 px-5 py-3 text-xs font-medium transition ${
              activeSubTab === "filtered"
                ? "text-slate-900"
                : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`}
          >
            <ShieldOff className="h-4 w-4" />
            <span>Filtered Noise</span>
            {counts.filtered > 0 && (
              <span className="rounded-full bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                {counts.filtered}
              </span>
            )}
            {activeSubTab === "filtered" && (
              <span className="absolute inset-x-4 bottom-0 h-[3px] rounded-t-full bg-slate-700" />
            )}
          </button>
        </div>
      )}

      {/* Email Rows */}
      {emails.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center px-6 py-16 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
            <Sparkles className="h-5 w-5" />
          </div>
          <p className="mt-3 text-sm font-medium text-slate-800">Nothing in this folder yet</p>
          <p className="mt-1 text-xs text-slate-500">
            Click Sync Mail or switch tabs to inspect other triaged messages.
          </p>
        </div>
      ) : (
        <div className="divide-y divide-slate-200/70">
          {emails.map((email) => {
            const tierMeta = TIER_META[email.importance_tier];
            const catMeta = CATEGORY_LABELS[email.category] || CATEGORY_LABELS.other;
            const isBusy = busyId === email.id;

            return (
              <div
                key={email.id}
                onClick={() => onSelectEmail(email)}
                className={`group flex cursor-pointer items-center gap-3 px-4 py-2.5 transition hover:bg-[#F2F6FC] hover:shadow-[inset_0_-1px_0_#CBD5E1] ${tierMeta.rowAccent}`}
              >
                {/* Star Button (Gmail Saved Vault) */}
                <button
                  disabled={isBusy}
                  onClick={(e) => handleStar(e, email)}
                  title={email.is_saved ? "Starred in Saved Vault" : "Star to Save"}
                  className={`shrink-0 rounded-full p-1 transition ${
                    email.is_saved
                      ? "text-amber-500 hover:bg-amber-50"
                      : "text-slate-400 hover:bg-slate-200/70 hover:text-slate-700"
                  }`}
                >
                  <Star className={`h-4 w-4 ${email.is_saved ? "fill-amber-400 text-amber-500" : ""}`} />
                </button>

                {/* AI Priority Pill */}
                <span
                  className={`hidden w-16 shrink-0 items-center justify-center rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums sm:inline-flex ${tierMeta.badge}`}
                >
                  {tierMeta.shortLabel} {email.importance_score}
                </span>

                {/* Sender Name */}
                <div className="w-36 shrink-0 truncate text-[13px] font-semibold text-slate-900 sm:w-44">
                  {email.sender_name || email.sender_email}
                </div>

                {/* Subject + AI TL;DR Snippet */}
                <div className="flex min-w-0 flex-1 items-center gap-2">
                  <span
                    className={`hidden shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-medium md:inline-block ${catMeta.color}`}
                  >
                    {catMeta.label}
                  </span>

                  <p className="min-w-0 flex-1 truncate text-[13px]">
                    <span className="font-medium text-slate-900">{email.subject}</span>
                    <span className="mx-1.5 text-slate-400">—</span>
                    <span className="text-slate-600">
                      {email.tldr || email.snippet}
                    </span>
                  </p>

                  {email.action_items.length > 0 && (
                    <span
                      title="Has AI-extracted action items"
                      className="hidden shrink-0 items-center gap-1 rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 font-mono text-[10px] text-amber-800 lg:inline-flex"
                    >
                      <CheckSquare className="h-3 w-3" />
                      {email.action_items.length}
                    </span>
                  )}
                </div>

                {/* Right: Time OR Hover Quick Actions */}
                <div className="flex shrink-0 items-center justify-end">
                  <span className="font-mono text-xs tabular-nums text-slate-500 group-hover:hidden">
                    {formatGmailRowTime(email.received_at)}
                  </span>

                  <div className="hidden items-center gap-1 group-hover:flex">
                    {email.importance_tier === "NOT_IMPORTANT" ? (
                      <button
                        disabled={isBusy}
                        onClick={(e) => handleFeedback(e, email, "IMPORTANT")}
                        title="Not noise — Mark Important"
                        className="rounded-full p-1.5 text-[#0B57D0] hover:bg-blue-100/70"
                      >
                        <ThumbsUp className="h-3.5 w-3.5" />
                      </button>
                    ) : (
                      <button
                        disabled={isBusy}
                        onClick={(e) => handleFeedback(e, email, "NOT_IMPORTANT")}
                        title="Mark as Noise (Train filter)"
                        className="rounded-full p-1.5 text-slate-500 hover:bg-rose-100 hover:text-rose-700"
                      >
                        <ThumbsDown className="h-3.5 w-3.5" />
                      </button>
                    )}

                    {email.gmail_url && (
                      <a
                        href={email.gmail_url}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        title="Open in real Gmail"
                        className="rounded-full p-1.5 text-slate-500 hover:bg-slate-200/70 hover:text-slate-900"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

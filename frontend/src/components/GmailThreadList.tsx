import { useMemo, useState } from "react";
import {
  CheckSquare,
  Cpu,
  ExternalLink,
  Flame,
  Inbox,
  Paperclip,
  RefreshCw,
  ShieldOff,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import type { ImportanceTier, TriagedEmail } from "../types";
import {
  CATEGORY_LABELS,
  formatGmailRowTime,
  TIER_META,
} from "../utils/formatting";

export type InboxSubTab = "primary" | "ai_signal" | "filtered";
type QuickFilter = "all" | "critical" | "actions";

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
  onFeedback,
}: GmailThreadListProps) {
  const [busyId, setBusyId] = useState<number | null>(null);
  const [quickFilter, setQuickFilter] = useState<QuickFilter>("all");

  const filteredEmails = useMemo(() => {
    if (quickFilter === "critical") {
      return emails.filter((e) => e.importance_tier === "CRITICAL");
    }
    if (quickFilter === "actions") {
      return emails.filter((e) => e.action_items.length > 0);
    }
    return emails;
  }, [emails, quickFilter]);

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

  const subTabs: {
    id: InboxSubTab;
    label: string;
    icon: JSX.Element;
    count: number;
    activeClass: string;
    badgeActive: string;
    barClass: string;
  }[] = [
    {
      id: "primary",
      label: "Primary & Important",
      icon: <Inbox className="h-3.5 w-3.5" />,
      count: counts.primary,
      activeClass: "text-[#0B57D0] bg-blue-50/60",
      badgeActive: "bg-[#0B57D0] text-white",
      barClass: "bg-[#0B57D0]",
    },
    {
      id: "ai_signal",
      label: "AI Radar",
      icon: <Cpu className="h-3.5 w-3.5" />,
      count: counts.ai_signal,
      activeClass: "text-indigo-700 bg-indigo-50/60",
      badgeActive: "bg-indigo-600 text-white",
      barClass: "bg-indigo-600",
    },
    {
      id: "filtered",
      label: "Filtered Noise",
      icon: <ShieldOff className="h-3.5 w-3.5" />,
      count: counts.filtered,
      activeClass: "text-slate-900 bg-slate-100/80",
      badgeActive: "bg-slate-700 text-white",
      barClass: "bg-slate-700",
    },
  ];

  return (
    <div className="flex flex-1 flex-col">
      {/* Unified Compact Tabs + Quick Filter + Pager Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-white px-3 pt-1">
        {showCategoryTabs ? (
          <div className="flex items-center gap-1">
            {subTabs.map((t) => {
              const active = activeSubTab === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => {
                    onChangeSubTab(t.id);
                    setQuickFilter("all");
                  }}
                  className={`font-display relative flex items-center gap-2 rounded-t-lg px-3.5 py-2 text-[12.5px] font-medium transition ${
                    active
                      ? `font-semibold ${t.activeClass}`
                      : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  }`}
                >
                  {t.icon}
                  <span>{t.label}</span>
                  {t.count > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[10.5px] font-semibold leading-none tabular-nums ${
                        active ? t.badgeActive : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {t.count}
                    </span>
                  )}
                  {active && (
                    <span className={`absolute inset-x-2 bottom-0 h-[2.5px] rounded-t-full ${t.barClass}`} />
                  )}
                </button>
              );
            })}
          </div>
        ) : (
          <div className="py-2 pl-1 text-xs font-medium text-slate-500">
            {loading ? "Loading mail..." : "Sorted by AI Priority & Latest"}
          </div>
        )}

        {/* Compact Right Utility Controls */}
        <div className="flex items-center gap-2 pb-1">
          {(!showCategoryTabs || activeSubTab === "primary") && emails.length > 0 && (
            <div className="hidden items-center rounded-lg border border-slate-200/90 bg-slate-50/80 p-0.5 text-[11px] font-medium sm:inline-flex">
              <button
                onClick={() => setQuickFilter("all")}
                className={`rounded-md px-2 py-0.5 transition ${
                  quickFilter === "all"
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                All
              </button>
              <button
                onClick={() => setQuickFilter("critical")}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 transition ${
                  quickFilter === "critical"
                    ? "bg-white text-rose-700 shadow-sm"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                <Flame className="h-3 w-3" />
                Critical
              </button>
              <button
                onClick={() => setQuickFilter("actions")}
                className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 transition ${
                  quickFilter === "actions"
                    ? "bg-white text-amber-800 shadow-sm"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                <CheckSquare className="h-3 w-3" />
                Actions
              </button>
            </div>
          )}

          <button
            onClick={onSync}
            disabled={syncing}
            title="Sync Gmail now"
            className="rounded-full p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin text-[#0B57D0]" : ""}`} />
          </button>

          <span className="pr-1 text-[11.5px] font-medium tabular-nums text-slate-500">
            {filteredEmails.length > 0
              ? `1–${filteredEmails.length} of ${filteredEmails.length}`
              : "0 messages"}
          </span>
        </div>
      </div>

      {/* Compact Gmail Email Rows */}
      {filteredEmails.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center px-6 py-14 text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
            <Sparkles className="h-5 w-5" />
          </div>
          <p className="font-display mt-3 text-sm font-semibold text-slate-800">
            {quickFilter !== "all" ? "No emails match this filter" : "Nothing in this folder yet"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {quickFilter !== "all"
              ? "Switch back to All or try another tab."
              : "Click Sync Mail or Scan Top 200 to inspect your inbox."}
          </p>
        </div>
      ) : (
        <div className="divide-y divide-slate-100">
          {filteredEmails.map((email) => {
            const tierMeta = TIER_META[email.importance_tier];
            const catMeta = CATEGORY_LABELS[email.category] || CATEGORY_LABELS.other;
            const isBusy = busyId === email.id;

            const leftStripe =
              email.importance_tier === "CRITICAL"
                ? "bg-rose-500"
                : email.importance_tier === "IMPORTANT"
                ? "bg-amber-400"
                : email.importance_tier === "AI_SIGNAL"
                ? "bg-indigo-400"
                : "bg-transparent";

            return (
              <div
                key={email.id}
                onClick={() => onSelectEmail(email)}
                className={`group relative flex cursor-pointer items-center gap-3 pl-4 pr-3.5 py-2 transition-colors hover:bg-[#F2F6FC] hover:shadow-[inset_0_-1px_0_#E2E8F0] ${tierMeta.rowAccent}`}
              >
                {/* Thin 3px Priority Left Accent */}
                <span className={`absolute inset-y-1 left-0 w-[3px] rounded-r-full ${leftStripe}`} />

                {/* Tight Sender Name */}
                <div className="w-36 shrink-0 truncate text-[13px] font-semibold text-slate-900 sm:w-44">
                  {email.sender_name || email.sender_email}
                </div>

                {/* Category Chip + Subject + AI Summary */}
                <div className="flex min-w-0 flex-1 items-center gap-2">
                  <span
                    className={`hidden shrink-0 rounded border px-1.5 py-0.5 text-[10.5px] font-medium leading-none md:inline-block ${catMeta.color}`}
                  >
                    {catMeta.label}
                  </span>

                  <p className="min-w-0 flex-1 truncate text-[13px]">
                    <span className="font-semibold text-slate-900">{email.subject}</span>
                    <span className="mx-1.5 text-slate-300">—</span>
                    <span className="text-slate-500">{email.tldr || email.snippet}</span>
                  </p>
                </div>

                {/* Right Metadata Cluster OR Hover Action Pill */}
                <div className="flex shrink-0 items-center justify-end gap-1.5">
                  {email.attachments && email.attachments.length > 0 && (
                    <span
                      title={`${email.attachments.length} attachment(s)`}
                      className="hidden text-slate-400 group-hover:hidden lg:inline-flex"
                    >
                      <Paperclip className="h-3.5 w-3.5" />
                    </span>
                  )}

                  {email.action_items.length > 0 && (
                    <span
                      title={`${email.action_items.length} action item(s)`}
                      className="hidden items-center gap-0.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10.5px] font-semibold tabular-nums text-amber-800 group-hover:hidden lg:inline-flex"
                    >
                      <CheckSquare className="h-3 w-3" />
                      {email.action_items.length}
                    </span>
                  )}

                  <span
                    title={`AI Priority Score: ${email.importance_score}/100`}
                    className={`hidden min-w-[30px] items-center justify-center rounded-full border px-1.5 py-0.5 text-[10.5px] font-semibold leading-none tabular-nums group-hover:hidden sm:inline-flex ${tierMeta.badge}`}
                  >
                    {email.importance_score}
                  </span>

                  <span className="w-12 text-right text-[11.5px] font-medium tabular-nums text-slate-500 group-hover:hidden">
                    {formatGmailRowTime(email.received_at)}
                  </span>

                  {/* Hover Floating Action Pill */}
                  <div className="hidden items-center gap-0.5 rounded-full border border-slate-200 bg-white px-1 py-0.5 shadow-sm group-hover:flex">
                    {email.importance_tier === "NOT_IMPORTANT" ? (
                      <button
                        disabled={isBusy}
                        onClick={(e) => handleFeedback(e, email, "IMPORTANT")}
                        title="Not noise — Mark Important"
                        className="rounded-full p-1 text-[#0B57D0] transition hover:bg-blue-50"
                      >
                        <ThumbsUp className="h-3.5 w-3.5" />
                      </button>
                    ) : (
                      <button
                        disabled={isBusy}
                        onClick={(e) => handleFeedback(e, email, "NOT_IMPORTANT")}
                        title="Mark as Noise (Train filter)"
                        className="rounded-full p-1 text-slate-500 transition hover:bg-rose-50 hover:text-rose-700"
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
                        className="rounded-full p-1 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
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

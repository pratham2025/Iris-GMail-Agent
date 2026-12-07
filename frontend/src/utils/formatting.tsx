import type { ReactNode } from "react";
import type { ImportanceTier } from "../types";

export const TIER_META: Record<
  ImportanceTier,
  {
    label: string;
    shortLabel: string;
    badge: string;
    rowAccent: string;
    avatarBg: string;
  }
> = {
  CRITICAL: {
    label: "Critical",
    shortLabel: "CRIT",
    badge: "border-rose-200 bg-rose-50 text-rose-700",
    rowAccent: "bg-rose-50/45",
    avatarBg: "bg-rose-100 text-rose-700 border-rose-200",
  },
  IMPORTANT: {
    label: "Important",
    shortLabel: "IMP",
    badge: "border-amber-200 bg-amber-50 text-amber-800",
    rowAccent: "",
    avatarBg: "bg-amber-100 text-amber-800 border-amber-200",
  },
  AI_SIGNAL: {
    label: "AI Signal",
    shortLabel: "AI",
    badge: "border-indigo-200 bg-indigo-50 text-indigo-700",
    rowAccent: "",
    avatarBg: "bg-indigo-100 text-indigo-700 border-indigo-200",
  },
  NOT_IMPORTANT: {
    label: "Filtered",
    shortLabel: "NOISE",
    badge: "border-slate-200 bg-slate-100 text-slate-600",
    rowAccent: "bg-slate-50/60",
    avatarBg: "bg-slate-100 text-slate-600 border-slate-200",
  },
};

export const CATEGORY_LABELS: Record<string, { label: string; color: string }> = {
  eng_ops_alert: { label: "Ops & Security", color: "text-rose-700 bg-rose-50 border-rose-200" },
  github_pr_ci: { label: "GitHub / PR", color: "text-sky-700 bg-sky-50 border-sky-200" },
  career_recruiting: { label: "Career", color: "text-emerald-700 bg-emerald-50 border-emerald-200" },
  direct_human: { label: "Direct", color: "text-amber-800 bg-amber-50 border-amber-200" },
  ai_research_signal: { label: "AI Research", color: "text-violet-700 bg-violet-50 border-violet-200" },
  finance_account: { label: "Finance", color: "text-teal-700 bg-teal-50 border-teal-200" },
  orders_deliveries: { label: "Orders & Deliveries", color: "text-orange-800 bg-orange-50 border-orange-200" },
  bills_subscriptions: { label: "Bills & Renewals", color: "text-cyan-800 bg-cyan-50 border-cyan-200" },
  travel_bookings: { label: "Travel & Bookings", color: "text-blue-800 bg-blue-50 border-blue-200" },
  govt_legal: { label: "Docs & Compliance", color: "text-purple-800 bg-purple-50 border-purple-200" },
  promo_cold_outreach: { label: "Promotions", color: "text-slate-600 bg-slate-100 border-slate-200" },
  other: { label: "Other", color: "text-slate-600 bg-slate-100 border-slate-200" },
};

export function getSenderInitials(name: string, email: string): string {
  const source = (name || email || "?").trim();
  const words = source.split(/[\s._-]+/).filter(Boolean);
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export function formatGmailRowTime(isoDate: string): string {
  const dt = new Date(isoDate);
  if (Number.isNaN(dt.getTime())) return isoDate;
  const now = new Date();
  const sameDay =
    dt.getFullYear() === now.getFullYear() &&
    dt.getMonth() === now.getMonth() &&
    dt.getDate() === now.getDate();
  if (sameDay) {
    return dt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  return dt.toLocaleDateString([], { month: "short", day: "numeric" });
}

export function formatRelativeTime(isoDate: string): string {
  const ts = new Date(isoDate).getTime();
  if (Number.isNaN(ts)) return isoDate;
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "just now";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

export function formatCountdown(targetIso: string | null): string {
  if (!targetIso) return "06:00:00";
  const target = new Date(targetIso).getTime();
  if (Number.isNaN(target)) return "06:00:00";
  const diff = Math.max(0, Math.floor((target - Date.now()) / 1000));
  const h = String(Math.floor(diff / 3600)).padStart(2, "0");
  const m = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
  const s = String(diff % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
}

/**
 * Safely render inline **bold** segments without raw markdown asterisks.
 */
export function renderBoldInline(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

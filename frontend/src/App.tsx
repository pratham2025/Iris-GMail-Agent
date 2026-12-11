import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Cpu,
  Inbox,
  KeyRound,
  Menu,
  RefreshCw,
  Search,
  Settings,
  ShieldOff,
  Sparkles,
  Star,
  Tag,
  X,
} from "lucide-react";
import { api } from "./api/client";
import { GmailBriefingBanner } from "./components/GmailBriefingBanner";
import { GmailThreadList, type InboxSubTab } from "./components/GmailThreadList";
import { GmailThreadView } from "./components/GmailThreadView";
import { IrisBotCompanion } from "./components/IrisBotCompanion";
import { IrisLogo } from "./components/IrisLogo";
import { SettingsRules } from "./components/SettingsRules";
import type { HealthResponse, ImportanceTier, SyncDigest, TriagedEmail } from "./types";
import { CATEGORY_LABELS, formatCountdown } from "./utils/formatting";

type FolderId = "inbox" | "starred" | "radar" | "filtered" | "settings";

const SMART_LABEL_KEYS = [
  "eng_ops_alert",
  "github_pr_ci",
  "career_recruiting",
  "direct_human",
  "finance_account",
  "orders_deliveries",
  "bills_subscriptions",
  "travel_bookings",
  "govt_legal",
];

export default function App() {
  const [folder, setFolder] = useState<FolderId>("inbox");
  const [inboxSubTab, setInboxSubTab] = useState<InboxSubTab>("primary");
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [digests, setDigests] = useState<SyncDigest[]>([]);
  const [allEmails, setAllEmails] = useState<TriagedEmail[]>([]);
  const [loadingEmails, setLoadingEmails] = useState(false);

  const [selectedEmailId, setSelectedEmailId] = useState<number | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [countdown, setCountdown] = useState("06:00:00");
  const [showIntro, setShowIntro] = useState(true);
  const [botReady, setBotReady] = useState(false);
  const [botOpen, setBotOpen] = useState(false);

  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const botTimer = setTimeout(() => {
      setBotReady(true);
      setBotOpen(true);
    }, 650);
    const introTimer = setTimeout(() => setShowIntro(false), 950);
    return () => {
      clearTimeout(botTimer);
      clearTimeout(introTimer);
    };
  }, []);

  const loadMeta = useCallback(async () => {
    const [h, d] = await Promise.all([api.getHealth(), api.getDigests(20)]);
    setHealth(h);
    setDigests(d.digests);
  }, []);

  const loadEmails = useCallback(async (query: string) => {
    setLoadingEmails(true);
    try {
      const res = await api.listEmails({
        search: query.trim() || undefined,
        limit: 250,
      });
      setAllEmails(res.emails);
    } finally {
      setLoadingEmails(false);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.all([loadMeta(), loadEmails(searchQuery)]);
  }, [loadMeta, loadEmails, searchQuery]);

  useEffect(() => {
    loadMeta().catch((err) => setBanner(`Backend connection error: ${(err as Error).message}`));
  }, [loadMeta]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadEmails(searchQuery).catch((err) =>
        setBanner(`Search error: ${(err as Error).message}`)
      );
    }, 150);
    return () => clearTimeout(timer);
  }, [searchQuery, loadEmails]);

  useEffect(() => {
    const tick = () => setCountdown(formatCountdown(health?.next_run_at ?? null));
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [health?.next_run_at]);

  const isBackgroundRunning = Boolean(health?.sync_progress?.running);

  // Poll backend every 3s while scanning/triaging, or every 30s when idle
  useEffect(() => {
    const intervalMs = syncing || isBackgroundRunning ? 3_000 : 30_000;
    const pollId = setInterval(() => {
      refreshAll().catch(() => {
        /* ignore transient background poll errors */
      });
    }, intervalMs);
    return () => clearInterval(pollId);
  }, [refreshAll, syncing, isBackgroundRunning]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleSyncNow = async () => {
    setSyncing(true);
    setBanner(null);
    try {
      const res = await api.triggerSync();
      if (res.status === "needs_login") {
        setBanner("Gmail session expired. Click the Gmail Login icon in the top bar.");
      } else if (res.status === "error") {
        setBanner(`Sync failed: ${String(res.error || "Unknown error")}`);
      } else {
        setBanner(
          `Synced ${String(res.new_processed ?? 0)} new email(s) · ${String(
            res.critical_count ?? 0
          )} critical, ${String(res.important_count ?? 0)} important.`
        );
      }
      await refreshAll();
    } catch (err) {
      setBanner(`Sync error: ${(err as Error).message}`);
    } finally {
      setSyncing(false);
    }
  };

  const handleOpenLogin = async () => {
    const res = await api.openGmailLogin();
    setBanner(res.message);
  };

  const handleToggleSave = async (emailId: number, nextSaved: boolean) => {
    await api.toggleSave(emailId, nextSaved);
    await refreshAll();
  };

  const handleFeedback = async (emailId: number, tier: ImportanceTier) => {
    await api.submitFeedback(emailId, tier);
    setBanner(`Filter updated (${tier}) — learned sender preference saved.`);
    await refreshAll();
  };

  const inboxCounts = useMemo(() => {
    return {
      primary: allEmails.filter(
        (e) => e.importance_tier === "CRITICAL" || e.importance_tier === "IMPORTANT"
      ).length,
      ai_signal: allEmails.filter((e) => e.importance_tier === "AI_SIGNAL").length,
      filtered: allEmails.filter((e) => e.importance_tier === "NOT_IMPORTANT").length,
    };
  }, [allEmails]);

  const visibleEmails = useMemo(() => {
    const list = allEmails;

    if (selectedCategory) {
      return list.filter((e) => e.category === selectedCategory);
    }

    if (folder === "starred") {
      return list.filter(
        (e) => e.is_saved || e.importance_tier === "CRITICAL" || e.importance_tier === "IMPORTANT"
      );
    }
    if (folder === "radar") {
      return list.filter((e) => e.importance_tier === "AI_SIGNAL");
    }
    if (folder === "filtered") {
      return list.filter((e) => e.importance_tier === "NOT_IMPORTANT");
    }
    if (folder === "inbox") {
      if (searchQuery.trim()) {
        return list;
      }
      if (inboxSubTab === "primary") {
        return list.filter(
          (e) => e.importance_tier === "CRITICAL" || e.importance_tier === "IMPORTANT"
        );
      }
      if (inboxSubTab === "ai_signal") {
        return list.filter((e) => e.importance_tier === "AI_SIGNAL");
      }
      return list.filter((e) => e.importance_tier === "NOT_IMPORTANT");
    }
    return list;
  }, [allEmails, folder, inboxSubTab, selectedCategory, searchQuery]);

  const selectedIndex = useMemo(
    () => visibleEmails.findIndex((e) => e.id === selectedEmailId),
    [visibleEmails, selectedEmailId]
  );
  const selectedEmail = selectedIndex >= 0 ? visibleEmails[selectedIndex] : null;

  const selectFolder = (next: FolderId) => {
    setFolder(next);
    setSelectedCategory(null);
    setSelectedEmailId(null);
  };

  const selectCategory = (cat: string) => {
    setSelectedCategory((prev) => (prev === cat ? null : cat));
    setFolder("inbox");
    setSelectedEmailId(null);
  };

  const folderItems: { id: FolderId; label: string; icon: JSX.Element; count?: number }[] = [
    {
      id: "inbox",
      label: "Inbox",
      icon: <Inbox className="h-4 w-4" />,
      count: inboxCounts.primary,
    },
    {
      id: "starred",
      label: "Starred & Saved",
      icon: <Star className="h-4 w-4" />,
      count: health?.stats.saved_count,
    },
    {
      id: "radar",
      label: "AI Radar",
      icon: <Cpu className="h-4 w-4" />,
      count: inboxCounts.ai_signal,
    },
    {
      id: "filtered",
      label: "Filtered Noise",
      icon: <ShieldOff className="h-4 w-4" />,
      count: inboxCounts.filtered,
    },
  ];

  return (
    <div className="relative flex h-screen flex-col overflow-hidden bg-[#F6F8FC] text-[#1F1F1F]">
      {/* Infinite Low-Opacity Ambient Gradient Backdrop */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="iris-ambient-wash absolute inset-0" />
        <div className="iris-orb-1 absolute -left-24 -top-24 h-[28rem] w-[28rem] rounded-full bg-cyan-400/20 blur-3xl" />
        <div className="iris-orb-2 absolute -bottom-28 right-10 h-[32rem] w-[32rem] rounded-full bg-violet-400/20 blur-3xl" />
        <div className="iris-orb-3 absolute left-1/3 top-1/3 h-[24rem] w-[24rem] rounded-full bg-blue-500/15 blur-3xl" />
      </div>

      {/* App Launch Reveal Animation (non-blocking) */}
      {showIntro && (
        <div
          aria-hidden="true"
          className="iris-intro-overlay pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-[#F6F8FC]/85 backdrop-blur-xl"
        >
          <div className="iris-intro-mark relative flex flex-col items-center gap-3">
            <div className="iris-intro-halo absolute -inset-5 rounded-full bg-gradient-to-tr from-cyan-400/40 via-indigo-400/35 to-purple-500/40 blur-xl" />
            <IrisLogo className="relative h-16 w-16 shadow-lg" />
            <span className="font-display relative text-xl font-semibold tracking-tight text-slate-900">
              Iris
            </span>
          </div>
        </div>
      )}

      {/* Gmail-Style Top Header */}
      <header className="iris-enter-header relative z-10 flex h-16 shrink-0 items-center justify-between gap-3 px-3 sm:px-4">
        {/* Left: Menu + Iris Brand */}
        <div className="flex items-center gap-2 sm:w-56">
          <button
            onClick={() => setSidebarOpen((p) => !p)}
            className="rounded-full p-2.5 text-slate-600 transition hover:bg-slate-200/70"
            title="Toggle navigation"
          >
            <Menu className="h-5 w-5" />
          </button>

          <button
            onClick={() => selectFolder("inbox")}
            className="flex items-center gap-2.5 text-left"
          >
            <IrisLogo className="h-9 w-9 shadow-sm" />
            <div className="hidden sm:block">
              <div className="font-display text-[20px] font-semibold tracking-tight text-slate-900">
                Iris
              </div>
            </div>
          </button>
        </div>

        {/* Center: Iconic Wide Gmail Pill Search Bar */}
        <div className="flex flex-1 justify-center">
          <div className="relative flex w-full max-w-2xl items-center rounded-full bg-white/75 px-4 py-2.5 shadow-sm ring-1 ring-slate-200/70 backdrop-blur-md transition focus-within:bg-white focus-within:shadow-md focus-within:ring-slate-300">
            <Search className="mr-3 h-4 w-4 shrink-0 text-slate-600" />
            <input
              ref={searchInputRef}
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setSelectedEmailId(null);
              }}
              placeholder="Search mail in Iris (Ctrl+K)"
              className="w-full bg-transparent text-sm text-slate-900 placeholder:text-slate-600 focus:outline-none"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery("")}
                className="rounded-full p-1 text-slate-500 hover:bg-slate-200/80 hover:text-slate-900"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Right: Ollama Status, 6h Countdown, Login & Settings */}
        <div className="flex items-center gap-1.5 sm:gap-2">
          <div
            className="hidden items-center gap-2 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs shadow-sm md:inline-flex"
            title="Local Ollama model & next 6h scheduled sync"
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health?.ollama.reachable ? "bg-emerald-500" : "bg-rose-500"
              }`}
            />
            <span className="font-display text-[12px] font-semibold text-slate-800">
              {health?.ollama.active_model || "qwen3.5:4b"}
            </span>
            <span className="text-slate-300">·</span>
            <span className="text-[12px] font-semibold tabular-nums text-[#0B57D0]">
              {countdown}
            </span>
          </div>

          <button
            onClick={handleOpenLogin}
            title="Open Gmail Login Window"
            className="rounded-full p-2.5 text-slate-600 transition hover:bg-slate-200/70 hover:text-slate-900"
          >
            <KeyRound className="h-4 w-4" />
          </button>

          <button
            onClick={() => selectFolder("settings")}
            title="Iris Settings & Filter Rules"
            className={`rounded-full p-2.5 transition ${
              folder === "settings"
                ? "bg-[#D3E3FD] text-[#041E49]"
                : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
            }`}
          >
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Main Gmail Body: Left Rail + Rounded Frosted Inbox Pane */}
      <div className="relative z-10 flex min-h-0 flex-1 gap-2 px-2 pb-3 sm:px-3">
        {/* Gmail Left Rail */}
        {sidebarOpen && (
          <aside className="iris-enter-sidebar flex w-56 shrink-0 flex-col justify-between overflow-y-auto py-1 pr-1">
            <div className="space-y-4">
              {/* Signature Gmail Compose-Style Sync CTA */}
              <div className="px-2">
                <button
                  disabled={syncing || isBackgroundRunning}
                  onClick={handleSyncNow}
                  className="inline-flex w-full items-center gap-3 rounded-2xl bg-[#C2E7FF] px-5 py-3.5 text-sm font-medium text-[#001D35] shadow-sm transition hover:bg-[#B3DEFC] hover:shadow-md disabled:opacity-60"
                >
                  <RefreshCw className={`h-4 w-4 ${syncing || isBackgroundRunning ? "animate-spin" : ""}`} />
                  <span>{syncing || isBackgroundRunning ? "Syncing..." : "Sync Mail"}</span>
                </button>
              </div>

              {/* Gmail Folders */}
              <nav className="space-y-0.5 pr-2">
                {folderItems.map((item) => {
                  const active = folder === item.id && !selectedCategory;
                  return (
                    <button
                      key={item.id}
                      onClick={() => selectFolder(item.id)}
                      className={`flex w-full items-center justify-between rounded-r-full py-2 pl-5 pr-4 text-[13px] transition ${
                        active
                          ? "bg-[#D3E3FD] font-semibold text-[#041E49]"
                          : "font-medium text-slate-700 hover:bg-slate-200/60"
                      }`}
                    >
                      <span className="flex items-center gap-3.5">
                        {item.icon}
                        <span>{item.label}</span>
                      </span>
                      {typeof item.count === "number" && item.count > 0 && (
                        <span className="text-[12px] font-semibold tabular-nums">{item.count}</span>
                      )}
                    </button>
                  );
                })}
              </nav>

              {/* Smart Labels */}
              <div className="pt-2">
                <div className="px-5 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Labels
                </div>
                <div className="space-y-0.5 pr-2">
                  {SMART_LABEL_KEYS.map((key) => {
                    const meta = CATEGORY_LABELS[key];
                    const active = selectedCategory === key;
                    return (
                      <button
                        key={key}
                        onClick={() => selectCategory(key)}
                        className={`flex w-full items-center gap-3.5 rounded-r-full py-1.5 pl-5 pr-4 text-[13px] transition ${
                          active
                            ? "bg-[#D3E3FD] font-semibold text-[#041E49]"
                            : "text-slate-700 hover:bg-slate-200/60"
                        }`}
                      >
                        <Tag className="h-3.5 w-3.5 text-slate-500" />
                        <span className="truncate">{meta.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="px-4 py-2 text-[11px] text-slate-500">
              <div className="flex items-center gap-1.5 font-medium text-slate-600">
                <Sparkles className="h-3 w-3 text-[#0B57D0]" />
                <span>Iris · Local Privacy</span>
              </div>
              <div className="mt-0.5 text-[11px] tabular-nums text-slate-500">
                {health?.stats.total_emails ?? 0} total indexed
              </div>
            </div>
          </aside>
        )}

        {/* Gmail Rounded Main Content Surface */}
        <main className="iris-enter-surface flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-white/80 bg-white/85 shadow-sm backdrop-blur-md">
          {isBackgroundRunning && health?.sync_progress && (
            <div className="flex items-center justify-between gap-4 border-b border-blue-200 bg-[#EEF4FF] px-4 py-2 text-xs text-slate-800">
              <div className="flex items-center gap-2 font-medium">
                <RefreshCw className="h-3.5 w-3.5 animate-spin text-[#0B57D0]" />
                <span>
                  {health.sync_progress.phase === "fetching"
                    ? `Fetching Gmail emails (${health.sync_progress.fetched} / ${health.sync_progress.total})...`
                    : health.sync_progress.phase === "triaging"
                    ? `Triaging & labelling with ${health.ollama.active_model} (${health.sync_progress.processed} / ${health.sync_progress.total})...`
                    : "Building 6-hour AI briefing..."}
                </span>
              </div>
              <div className="h-1.5 w-36 overflow-hidden rounded-full bg-blue-200">
                <div
                  className="h-full rounded-full bg-[#0B57D0] transition-all duration-300"
                  style={{
                    width: `${Math.min(
                      100,
                      Math.round(
                        ((health.sync_progress.phase === "fetching"
                          ? health.sync_progress.fetched
                          : health.sync_progress.processed) /
                          Math.max(1, health.sync_progress.total)) *
                          100
                      )
                    )}%`,
                  }}
                />
              </div>
            </div>
          )}

          {banner && (
            <div className="flex items-center justify-between gap-3 border-b border-blue-200 bg-blue-50 px-4 py-2 text-xs text-blue-900">
              <span>{banner}</span>
              <button
                onClick={() => setBanner(null)}
                className="shrink-0 font-semibold text-[#0B57D0] hover:underline"
              >
                Dismiss
              </button>
            </div>
          )}

          {folder === "settings" ? (
            <div key="settings-view" className="iris-view-enter min-h-0 flex-1 overflow-y-auto bg-[#F8FAFC]/65 p-5">
              <SettingsRules health={health} onRefresh={refreshAll} />
            </div>
          ) : selectedEmail ? (
            <div key={`thread-${selectedEmail.id}`} className="iris-view-enter flex min-h-0 flex-1 flex-col">
              <GmailThreadView
                email={selectedEmail}
                hasPrev={selectedIndex > 0}
                hasNext={selectedIndex < visibleEmails.length - 1}
                positionLabel={`${selectedIndex + 1} of ${visibleEmails.length}`}
                onBack={() => setSelectedEmailId(null)}
                onPrev={() => setSelectedEmailId(visibleEmails[selectedIndex - 1].id)}
                onNext={() => setSelectedEmailId(visibleEmails[selectedIndex + 1].id)}
                onToggleSave={handleToggleSave}
                onFeedback={handleFeedback}
              />
            </div>
          ) : (
            <div key={`folder-${folder}-${selectedCategory || "all"}`} className="iris-view-enter flex min-h-0 flex-1 flex-col overflow-y-auto">
              {folder === "inbox" && !selectedCategory && !searchQuery.trim() && (
                <GmailBriefingBanner digests={digests} onOpenLogin={handleOpenLogin} />
              )}

              {selectedCategory && (
                <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-2 text-xs">
                  <span className="text-slate-700">
                    Label filter:{" "}
                    <strong className="text-slate-900">
                      {CATEGORY_LABELS[selectedCategory]?.label || selectedCategory}
                    </strong>
                  </span>
                  <button
                    onClick={() => setSelectedCategory(null)}
                    className="font-medium text-[#0B57D0] hover:underline"
                  >
                    Clear label
                  </button>
                </div>
              )}

              <div className="mt-2 flex flex-1 flex-col">
                <GmailThreadList
                  emails={visibleEmails}
                  loading={loadingEmails}
                  showCategoryTabs={folder === "inbox" && !selectedCategory && !searchQuery.trim()}
                  activeSubTab={inboxSubTab}
                  onChangeSubTab={setInboxSubTab}
                  counts={inboxCounts}
                  onSync={handleSyncNow}
                  syncing={syncing}
                  onSelectEmail={(email) => setSelectedEmailId(email.id)}
                  onFeedback={handleFeedback}
                />
              </div>
            </div>
          )}
        </main>
      </div>

      {botReady && (
        <IrisBotCompanion
          open={botOpen}
          isReading={Boolean(selectedEmail) || folder === "settings"}
          selectedEmail={selectedEmail}
          emails={allEmails}
          loading={loadingEmails}
          counts={inboxCounts}
          onClose={() => setBotOpen(false)}
          onReplay={() => setBotOpen(true)}
          onOpenEmail={(email) => {
            setSelectedCategory(null);
            setFolder("inbox");
            if (email.importance_tier === "AI_SIGNAL") {
              setInboxSubTab("ai_signal");
            } else if (email.importance_tier === "NOT_IMPORTANT") {
              setInboxSubTab("filtered");
            } else {
              setInboxSubTab("primary");
            }
            setSelectedEmailId(email.id);
            setBotOpen(false);
          }}
        />
      )}
    </div>
  );
}

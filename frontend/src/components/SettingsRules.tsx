import { useEffect, useState } from "react";
import {
  Bell,
  Brain,
  Check,
  Clock,
  Cpu,
  Globe,
  History,
  Plus,
  Send,
  Sliders,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import type { FeedbackEvent, FilterRule, HealthResponse } from "../types";
import { CATEGORY_LABELS } from "../utils/formatting";

interface SettingsRulesProps {
  health: HealthResponse | null;
  onRefresh: () => Promise<void>;
}

const MODEL_PRESETS = [
  {
    tag: "qwen3.5:4b",
    title: "Qwen 3.5 · 4B",
    badge: "Recommended · 4GB VRAM",
    desc: "Best structured JSON adherence and balanced triage.",
  },
  {
    tag: "llama3.2:3b",
    title: "Llama 3.2 · 3B",
    badge: "Fast · Low VRAM",
    desc: "Leaves extra VRAM headroom for longer 8K email threads.",
  },
  {
    tag: "gemma3:4b",
    title: "Gemma 3 · 4B",
    badge: "Prose Specialist",
    desc: "Clean natural-language 6-hour executive summaries.",
  },
];

const INTERVAL_PRESETS = [1, 3, 6, 12, 24];

const SCORE_CHIPS = [
  { label: "+35 VIP", value: 35 },
  { label: "+20 Boost", value: 20 },
  { label: "-40 Penalty", value: -40 },
  { label: "-100 Hard Block", value: -100 },
];

export function SettingsRules({ health, onRefresh }: SettingsRulesProps) {
  const [rules, setRules] = useState<FilterRule[]>([]);
  const [feedback, setFeedback] = useState<FeedbackEvent[]>([]);
  const [ruleType, setRuleType] = useState<FilterRule["rule_type"]>("vip_sender");
  const [pattern, setPattern] = useState("");
  const [scoreDelta, setScoreDelta] = useState(35);
  const [categoryHint, setCategoryHint] = useState("");
  const [description, setDescription] = useState("");

  // Effective runtime settings (hydrate immediately from health if already loaded)
  const [modelName, setModelName] = useState(
    () => health?.settings?.ollama_model ?? health?.ollama.active_model ?? "qwen3.5:4b"
  );
  const [numCtx, setNumCtx] = useState(() => health?.settings?.ollama_num_ctx ?? 4096);
  const [temperature, setTemperature] = useState(() => health?.settings?.ollama_temperature ?? 0.1);
  const [intervalHours, setIntervalHours] = useState(
    () => health?.settings?.sync_interval_hours ?? health?.sync_interval_hours ?? 6
  );
  const [windowHours, setWindowHours] = useState(
    () => health?.settings?.gmail_search_window_hours ?? 24
  );
  const [maxEmails, setMaxEmails] = useState(() => health?.settings?.max_emails_per_sync ?? 40);
  const [headlessScrape, setHeadlessScrape] = useState(() => health?.settings?.headless_scrape ?? true);
  const [browserChannel, setBrowserChannel] = useState<"chrome" | "msedge" | "chromium">(
    () => health?.settings?.browser_channel ?? "chrome"
  );
  const [toastEnabled, setToastEnabled] = useState(
    () => health?.settings?.enable_toast_notifications ?? health?.enable_toast_notifications ?? true
  );
  const [toastCriticalOnly, setToastCriticalOnly] = useState(
    () => health?.settings?.toast_only_on_critical ?? false
  );
  const [autoSaveSignal, setAutoSaveSignal] = useState(
    () => health?.settings?.auto_save_ai_signal ?? false
  );
  const [criticalThreshold, setCriticalThreshold] = useState(
    () => health?.settings?.critical_threshold ?? 85
  );
  const [importantThreshold, setImportantThreshold] = useState(
    () => health?.settings?.important_threshold ?? 60
  );

  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");
  const [saveError, setSaveError] = useState("");
  const [testingToast, setTestingToast] = useState(false);
  const [toastStatus, setToastStatus] = useState("");
  const [addingRule, setAddingRule] = useState(false);
  const [ruleStatus, setRuleStatus] = useState("");
  const [ruleError, setRuleError] = useState("");
  const [deletingRuleId, setDeletingRuleId] = useState<number | null>(null);
  const [clearingFeedback, setClearingFeedback] = useState(false);

  const loadRulesAndFeedback = async () => {
    const [rulesRes, fbRes] = await Promise.all([api.listRules(), api.listFeedback(10)]);
    setRules(rulesRes.rules);
    setFeedback(fbRes.feedback);
  };

  useEffect(() => {
    loadRulesAndFeedback().catch((err) =>
      setRuleError(`Failed to load rules: ${(err as Error).message}`)
    );
  }, []);

  useEffect(() => {
    if (dirty) return;
    const s = health?.settings;
    if (s) {
      setModelName(s.ollama_model);
      setNumCtx(s.ollama_num_ctx);
      setTemperature(s.ollama_temperature);
      setIntervalHours(s.sync_interval_hours);
      setWindowHours(s.gmail_search_window_hours);
      setMaxEmails(s.max_emails_per_sync);
      setHeadlessScrape(s.headless_scrape);
      setBrowserChannel(s.browser_channel);
      setToastEnabled(s.enable_toast_notifications);
      setToastCriticalOnly(s.toast_only_on_critical);
      setAutoSaveSignal(s.auto_save_ai_signal);
      setCriticalThreshold(s.critical_threshold);
      setImportantThreshold(s.important_threshold);
    } else if (health) {
      setModelName(health.ollama.active_model);
      setIntervalHours(health.sync_interval_hours);
      setToastEnabled(health.enable_toast_notifications);
    }
  }, [health, dirty]);

  const installedModels = health?.ollama.installed_models || [];
  const isInstalled = (tag: string) =>
    installedModels.some((m) => m === tag || m.startsWith(`${tag}-`));

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaveError("");
    setSavedMsg("");
    if (!modelName.trim()) {
      setSaveError("Active Ollama Model Tag cannot be empty.");
      return;
    }
    if (Number(importantThreshold) > Number(criticalThreshold)) {
      setSaveError("Important threshold must be less than or equal to Critical threshold.");
      return;
    }
    setSaving(true);
    try {
      await api.updateSettings({
        ollama_model: modelName.trim(),
        ollama_num_ctx: Number(numCtx),
        ollama_temperature: Number(temperature),
        sync_interval_hours: Number(intervalHours),
        gmail_search_window_hours: Number(windowHours),
        max_emails_per_sync: Number(maxEmails),
        headless_scrape: headlessScrape,
        browser_channel: browserChannel,
        enable_toast_notifications: toastEnabled,
        toast_only_on_critical: toastCriticalOnly,
        auto_save_ai_signal: autoSaveSignal,
        critical_threshold: Number(criticalThreshold),
        important_threshold: Number(importantThreshold),
      });
      setDirty(false);
      await onRefresh();
      setSavedMsg("All settings saved.");
      setTimeout(() => setSavedMsg(""), 2500);
    } catch (err) {
      setSaveError(`Could not save settings: ${(err as Error).message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleTestToast = async () => {
    setTestingToast(true);
    setToastStatus("");
    try {
      const res = await api.sendTestNotification();
      setToastStatus(res.sent ? "Test notification sent!" : "Toast skipped on this platform.");
      setTimeout(() => setToastStatus(""), 3000);
    } catch (err) {
      setToastStatus(`Toast failed: ${(err as Error).message}`);
    } finally {
      setTestingToast(false);
    }
  };

  const handleAddRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setRuleError("");
    setRuleStatus("");
    if (!pattern.trim()) {
      setRuleError("Enter a sender email, domain, or keyword pattern first.");
      return;
    }
    setAddingRule(true);
    try {
      await api.createRule({
        rule_type: ruleType,
        pattern: pattern.trim(),
        score_delta: Number(scoreDelta),
        category_hint: categoryHint || null,
        description: description.trim(),
      });
      setPattern("");
      setCategoryHint("");
      setDescription("");
      await loadRulesAndFeedback();
      setRuleStatus("Rule saved.");
      setTimeout(() => setRuleStatus(""), 2500);
    } catch (err) {
      setRuleError(`Could not add rule: ${(err as Error).message}`);
    } finally {
      setAddingRule(false);
    }
  };

  const handleDeleteRule = async (id: number) => {
    setRuleError("");
    setDeletingRuleId(id);
    try {
      await api.deleteRule(id);
      await loadRulesAndFeedback();
    } catch (err) {
      setRuleError(`Could not delete rule: ${(err as Error).message}`);
    } finally {
      setDeletingRuleId(null);
    }
  };

  const handleClearFeedback = async () => {
    setRuleError("");
    setClearingFeedback(true);
    try {
      await api.clearFeedback();
      await loadRulesAndFeedback();
    } catch (err) {
      setRuleError(`Could not clear feedback memory: ${(err as Error).message}`);
    } finally {
      setClearingFeedback(false);
    }
  };

  return (
    <div className="space-y-6 pb-24">
      <form
        onSubmit={handleSaveSettings}
        onChange={() => {
          setDirty(true);
          setSaveError("");
        }}
        className="space-y-5"
      >
        {/* 1. Schedule & Gmail Browser Settings */}
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-display flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Clock className="h-4 w-4 text-[#0B57D0]" />
              <span>Sync Schedule &amp; Gmail Browser</span>
            </div>

            <div className="flex flex-wrap items-center gap-1">
              {INTERVAL_PRESETS.map((hrs) => (
                <button
                  type="button"
                  key={hrs}
                  onClick={() => {
                    setIntervalHours(hrs);
                    setDirty(true);
                    setSaveError("");
                  }}
                  className={`rounded-lg border px-2 py-1 text-[11px] font-semibold tabular-nums transition ${
                    intervalHours === hrs
                      ? "border-blue-400 bg-blue-50 text-[#0B57D0]"
                      : "border-slate-200 bg-[#F8FAFC] text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Every {hrs}h
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="font-medium">Sync Interval (Hours)</span>
              <input
                type="number"
                step="any"
                min="0.25"
                max="168"
                value={intervalHours}
                onChange={(e) => setIntervalHours(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="font-medium">Search Lookback (Hours)</span>
              <input
                type="number"
                min="1"
                max="168"
                value={windowHours}
                onChange={(e) => setWindowHours(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="font-medium">Max Emails Per Sync</span>
              <input
                type="number"
                min="5"
                max="200"
                value={maxEmails}
                onChange={(e) => setMaxEmails(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="inline-flex items-center gap-1 font-medium">
                <Globe className="h-3.5 w-3.5 text-slate-500" />
                Browser Engine
              </span>
              <select
                value={browserChannel}
                onChange={(e) =>
                  setBrowserChannel(e.target.value as "chrome" | "msedge" | "chromium")
                }
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              >
                <option value="chrome">Google Chrome</option>
                <option value="msedge">Microsoft Edge</option>
                <option value="chromium">Playwright Chromium</option>
              </select>
            </label>
          </div>

          <label className="inline-flex items-center gap-2.5 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={headlessScrape}
              onChange={(e) => setHeadlessScrape(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 accent-[#0B57D0]"
            />
            <span>Run background Gmail sync silently (headless) — uncheck to watch browser</span>
          </label>
        </section>

        {/* 2. Local Model & Scoring Thresholds */}
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="font-display flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Brain className="h-4 w-4 text-[#0B57D0]" />
            <span>Ollama Model &amp; Priority Thresholds</span>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            {MODEL_PRESETS.map((preset) => {
              const selected = modelName === preset.tag;
              const localReady = isInstalled(preset.tag);
              return (
                <button
                  type="button"
                  key={preset.tag}
                  onClick={() => {
                    setModelName(preset.tag);
                    setDirty(true);
                    setSaveError("");
                  }}
                  className={`rounded-xl border p-3.5 text-left transition ${
                    selected
                      ? "border-blue-500 bg-blue-50/60"
                      : "border-slate-200 bg-[#F8FAFC] hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                      <Cpu className="h-3.5 w-3.5 text-[#0B57D0]" />
                      {preset.title}
                    </span>
                    {selected && <Check className="h-4 w-4 text-[#0B57D0]" />}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {preset.badge}
                    </span>
                    {localReady && (
                      <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                        Installed
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-600">{preset.desc}</p>
                </button>
              );
            })}
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <label className="space-y-1.5 text-xs text-slate-700 lg:col-span-2">
              <span className="font-medium">Active Ollama Model Tag</span>
              <input
                type="text"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                placeholder="qwen3.5:4b"
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="font-medium">Context Window</span>
              <select
                value={numCtx}
                onChange={(e) => setNumCtx(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              >
                <option value={2048}>2048 (Low VRAM)</option>
                <option value={4096}>4096 (4GB VRAM)</option>
                <option value={8192}>8192 (Long Threads)</option>
              </select>
            </label>

            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="font-medium">Critical Score &ge;</span>
              <input
                type="number"
                min="50"
                max="99"
                value={criticalThreshold}
                onChange={(e) => setCriticalThreshold(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs text-slate-700">
              <span className="font-medium">Important Score &ge;</span>
              <input
                type="number"
                min="30"
                max="95"
                value={importantThreshold}
                onChange={(e) => setImportantThreshold(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-6">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
              <span>Temperature:</span>
              <select
                value={temperature}
                onChange={(e) => setTemperature(Number(e.target.value))}
                className="rounded-lg border border-slate-300 bg-[#F8FAFC] px-2.5 py-1 text-xs font-semibold tabular-nums text-slate-900"
              >
                <option value={0}>0.0 (Strict)</option>
                <option value={0.1}>0.1 (Balanced)</option>
                <option value={0.3}>0.3 (Flexible)</option>
              </select>
            </label>

            <label className="inline-flex items-center gap-2.5 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={autoSaveSignal}
                onChange={(e) => setAutoSaveSignal(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 accent-[#0B57D0]"
              />
              <span>Auto-star Radar newsletters &amp; research digests into Saved Vault</span>
            </label>
          </div>
        </section>

        {/* 3. Desktop Notifications */}
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-display flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Bell className="h-4 w-4 text-[#0B57D0]" />
              <span>Windows Desktop Notifications</span>
            </div>

            <div className="flex items-center gap-2">
              {toastStatus && (
                <span
                  className={`text-xs font-medium ${
                    toastStatus.startsWith("Toast failed") ? "text-rose-600" : "text-emerald-700"
                  }`}
                >
                  {toastStatus}
                </span>
              )}
              <button
                type="button"
                disabled={testingToast}
                onClick={handleTestToast}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-100 disabled:opacity-60"
              >
                <Send className="h-3.5 w-3.5 text-[#0B57D0]" />
                <span>{testingToast ? "Sending..." : "Send Test Toast"}</span>
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-6">
            <label className="inline-flex items-center gap-2.5 text-xs font-medium text-slate-800">
              <input
                type="checkbox"
                checked={toastEnabled}
                onChange={(e) => setToastEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 accent-[#0B57D0]"
              />
              <span>Enable Windows Desktop Toasts</span>
            </label>

            <label className="inline-flex items-center gap-2.5 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                disabled={!toastEnabled}
                checked={toastCriticalOnly}
                onChange={(e) => setToastCriticalOnly(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 accent-[#0B57D0] disabled:opacity-50"
              />
              <span>Quiet Mode — notify only when Critical emails arrive</span>
            </label>
          </div>
        </section>

        {/* Save Bar */}
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-xl bg-[#0B57D0] px-5 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-60"
          >
            <Sliders className="h-3.5 w-3.5" />
            <span>{saving ? "Saving..." : "Save All Settings"}</span>
          </button>
          {dirty && !saving && !savedMsg && (
            <span className="text-xs font-medium text-amber-700">Unsaved changes</span>
          )}
          {savedMsg && <span className="text-xs font-semibold text-emerald-700">{savedMsg}</span>}
          {saveError && <span className="text-xs font-semibold text-rose-600">{saveError}</span>}
        </div>
      </form>

      {/* 4. Stage 1 Filter Rules */}
      <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-display text-sm font-semibold text-slate-900">
            Stage 1 Filter Rules{" "}
            <span className="ml-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold tabular-nums text-slate-700">
              {rules.length}
            </span>
          </h3>

          <div className="flex flex-wrap items-center gap-1.5">
            {SCORE_CHIPS.map((chip) => (
              <button
                type="button"
                key={chip.label}
                onClick={() => setScoreDelta(chip.value)}
                className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold tabular-nums transition ${
                  scoreDelta === chip.value
                    ? "border-blue-400 bg-blue-50 text-[#0B57D0]"
                    : "border-slate-200 bg-[#F8FAFC] text-slate-600 hover:text-slate-900"
                }`}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleAddRule} className="grid gap-2.5 md:grid-cols-7">
          <select
            value={ruleType}
            onChange={(e) => setRuleType(e.target.value as FilterRule["rule_type"])}
            className="rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-xs text-slate-800 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
          >
            <option value="vip_sender">VIP Sender</option>
            <option value="block_sender">Block Sender</option>
            <option value="vip_domain">VIP Domain</option>
            <option value="block_domain">Block Domain</option>
            <option value="keyword_boost">Keyword Boost/Penalty</option>
          </select>

          <input
            type="text"
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            placeholder="Pattern (e.g. amazon.in or out for delivery)"
            className="rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-xs text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none md:col-span-2"
          />

          <select
            value={categoryHint}
            onChange={(e) => setCategoryHint(e.target.value)}
            title="Optional category label assigned when this rule matches"
            className="rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-xs text-slate-800 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
          >
            <option value="">Label (Auto)</option>
            {Object.entries(CATEGORY_LABELS).map(([key, meta]) => (
              <option key={key} value={key}>
                {meta.label}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Optional note"
            className="rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-xs text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
          />

          <input
            type="number"
            min="-100"
            max="100"
            value={scoreDelta}
            onChange={(e) => setScoreDelta(Number(e.target.value))}
            className="rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-xs font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
            title="Score delta (-100 to +100)"
          />

          <button
            type="submit"
            disabled={addingRule}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-800 transition hover:bg-slate-200 disabled:opacity-60"
          >
            <Plus className="h-3.5 w-3.5" />
            {addingRule ? "Adding..." : "Add Rule"}
          </button>
        </form>

        {(ruleError || ruleStatus) && (
          <div className="text-xs font-semibold">
            {ruleError && <span className="text-rose-600">{ruleError}</span>}
            {ruleStatus && <span className="text-emerald-700">{ruleStatus}</span>}
          </div>
        )}

        <div className="divide-y divide-slate-200/80 overflow-hidden rounded-xl border border-slate-200 bg-[#F8FAFC]">
          {rules.map((rule) => {
            const catMeta = rule.category_hint ? CATEGORY_LABELS[rule.category_hint] : null;
            return (
              <div key={rule.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700">
                    {rule.rule_type}
                  </span>
                  <span className="font-semibold text-slate-900">{rule.pattern}</span>
                  {catMeta && (
                    <span className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${catMeta.color}`}>
                      {catMeta.label}
                    </span>
                  )}
                  <span
                    className={`rounded-md px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                      rule.score_delta >= 0
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-rose-50 text-rose-700"
                    }`}
                  >
                    {rule.score_delta >= 0 ? `+${rule.score_delta}` : rule.score_delta}
                  </span>
                  {rule.description && <span className="text-slate-600">— {rule.description}</span>}
                </div>

                <button
                  type="button"
                  disabled={deletingRuleId === rule.id}
                  onClick={() => handleDeleteRule(rule.id)}
                  className="rounded-lg p-1 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 disabled:opacity-40"
                  title="Delete rule"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* 5. Learned Feedback Memory */}
      <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between gap-2">
          <div className="font-display flex items-center gap-2 text-sm font-semibold text-slate-900">
            <History className="h-4 w-4 text-[#0B57D0]" />
            <span>Learned Feedback Memory ({feedback.length})</span>
          </div>

          {feedback.length > 0 && (
            <button
              type="button"
              disabled={clearingFeedback}
              onClick={handleClearFeedback}
              className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
            >
              {clearingFeedback ? "Clearing..." : "Clear Memory"}
            </button>
          )}
        </div>

        {feedback.length === 0 ? (
          <p className="text-xs text-slate-500">
            No manual corrections yet. Marking any email as Important or Noise teaches Iris your preferences.
          </p>
        ) : (
          <div className="divide-y divide-slate-200/70 rounded-xl border border-slate-200 bg-[#F8FAFC]">
            {feedback.map((item) => (
              <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs">
                <div className="min-w-0 flex-1 truncate">
                  <span className="font-semibold text-slate-900">{item.sender_email}</span>
                  <span className="mx-1.5 text-slate-400">—</span>
                  <span className="text-slate-600">{item.subject}</span>
                </div>
                <span className="shrink-0 text-[11px] font-semibold text-[#0B57D0]">
                  {item.previous_tier} &rarr; {item.corrected_tier}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

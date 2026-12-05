import { useEffect, useState } from "react";
import { Check, Cpu, Plus, Sliders, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { FilterRule, HealthResponse } from "../types";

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

const SCORE_CHIPS = [
  { label: "+35 VIP", value: 35 },
  { label: "+20 Boost", value: 20 },
  { label: "-40 Penalty", value: -40 },
  { label: "-100 Hard Block", value: -100 },
];

export function SettingsRules({ health, onRefresh }: SettingsRulesProps) {
  const [rules, setRules] = useState<FilterRule[]>([]);
  const [ruleType, setRuleType] = useState<FilterRule["rule_type"]>("vip_sender");
  const [pattern, setPattern] = useState("");
  const [scoreDelta, setScoreDelta] = useState(35);
  const [description, setDescription] = useState("");

  const [modelName, setModelName] = useState(health?.ollama.active_model || "qwen3.5:4b");
  const [intervalHours, setIntervalHours] = useState(health?.sync_interval_hours || 6);
  const [toastEnabled, setToastEnabled] = useState(health?.enable_toast_notifications ?? true);
  const [savedMsg, setSavedMsg] = useState("");

  const loadRules = async () => {
    const res = await api.listRules();
    setRules(res.rules);
  };

  useEffect(() => {
    loadRules();
  }, []);

  useEffect(() => {
    if (health) {
      setModelName(health.ollama.active_model);
      setIntervalHours(health.sync_interval_hours);
      setToastEnabled(health.enable_toast_notifications);
    }
  }, [health]);

  const installedModels = health?.ollama.installed_models || [];
  const isInstalled = (tag: string) =>
    installedModels.some((m) => m === tag || m.startsWith(`${tag}-`));

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.updateSettings({
      ollama_model: modelName,
      sync_interval_hours: Number(intervalHours),
      enable_toast_notifications: toastEnabled,
    });
    await onRefresh();
    setSavedMsg("Configuration saved.");
    setTimeout(() => setSavedMsg(""), 2500);
  };

  const handleAddRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pattern.trim()) return;
    await api.createRule({
      rule_type: ruleType,
      pattern: pattern.trim(),
      score_delta: Number(scoreDelta),
      description: description.trim(),
    });
    setPattern("");
    setDescription("");
    await loadRules();
  };

  const handleDeleteRule = async (id: number) => {
    await api.deleteRule(id);
    await loadRules();
  };

  return (
    <div className="space-y-6">
      {/* Model & Schedule Studio */}
      <form
        onSubmit={handleSaveSettings}
        className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Sliders className="h-4 w-4 text-[#0B57D0]" />
          Ollama Model, 6-Hour Schedule &amp; Desktop Notifications
        </div>

        {/* Model Preset Cards */}
        <div className="grid gap-3 md:grid-cols-3">
          {MODEL_PRESETS.map((preset) => {
            const selected = modelName === preset.tag;
            const localReady = isInstalled(preset.tag);
            return (
              <button
                type="button"
                key={preset.tag}
                onClick={() => setModelName(preset.tag)}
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

        <div className="grid gap-4 md:grid-cols-3">
          <label className="space-y-1.5 text-xs text-slate-700">
            <span className="font-medium">Custom / Active Ollama Model Tag</span>
            <input
              type="text"
              value={modelName}
              onChange={(e) => setModelName(e.target.value)}
              placeholder="qwen3.5:4b"
              className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
            />
          </label>

          <label className="space-y-1.5 text-xs text-slate-700">
            <span className="font-medium">Sync Interval (Hours)</span>
            <input
              type="number"
              step="0.5"
              min="0.5"
              max="72"
              value={intervalHours}
              onChange={(e) => setIntervalHours(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-sm font-medium tabular-nums text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none"
            />
          </label>

          <label className="flex items-center gap-2.5 pt-6 text-sm text-slate-800">
            <input
              type="checkbox"
              checked={toastEnabled}
              onChange={(e) => setToastEnabled(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 accent-[#0B57D0]"
            />
            <span>Enable Windows Desktop Toasts</span>
          </label>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="rounded-xl bg-[#0B57D0] px-4 py-2 text-xs font-semibold text-white transition hover:bg-blue-700"
          >
            Save Configuration
          </button>
          {savedMsg && <span className="text-xs font-medium text-emerald-700">{savedMsg}</span>}
        </div>
      </form>

      {/* Stage 1 Filter Rules */}
      <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-display text-sm font-semibold text-slate-900">
            Stage 1 AI-Engineer Filter Rules{" "}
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

        <form onSubmit={handleAddRule} className="grid gap-2.5 md:grid-cols-6">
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
            placeholder="Pattern (e.g. huggingface.co or cuda oom)"
            className="rounded-xl border border-slate-300 bg-[#F8FAFC] px-3 py-2 text-xs text-slate-900 focus:border-[#0B57D0] focus:bg-white focus:outline-none md:col-span-2"
          />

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
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-800 transition hover:bg-slate-200"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Rule
          </button>
        </form>

        <div className="divide-y divide-slate-200/80 overflow-hidden rounded-xl border border-slate-200 bg-[#F8FAFC]">
          {rules.map((rule) => (
            <div key={rule.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700">
                  {rule.rule_type}
                </span>
                <span className="font-semibold text-slate-900">{rule.pattern}</span>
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
                onClick={() => handleDeleteRule(rule.id)}
                className="rounded-lg p-1 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                title="Delete rule"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

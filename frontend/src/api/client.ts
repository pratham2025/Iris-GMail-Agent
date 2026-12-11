import type {
  EffectiveSettings,
  FeedbackEvent,
  FilterRule,
  HealthResponse,
  ImportanceTier,
  SyncDigest,
  TriagedEmail,
} from "../types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<HealthResponse>("/api/health"),

  triggerSync: () =>
    request<Record<string, unknown>>("/api/sync/trigger", { method: "POST" }),

  sendTestNotification: () =>
    request<{ sent: boolean }>("/api/notifications/test", { method: "POST" }),

  openGmailLogin: () =>
    request<{ status: string; message: string }>("/api/gmail/login", { method: "POST" }),

  getDigests: (limit = 20) =>
    request<{ digests: SyncDigest[] }>(`/api/digests?limit=${limit}`),

  listEmails: (params: {
    tier?: string;
    category?: string;
    savedOnly?: boolean;
    search?: string;
    limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (params.tier) q.set("tier", params.tier);
    if (params.category) q.set("category", params.category);
    if (params.savedOnly) q.set("saved_only", "true");
    if (params.search) q.set("search", params.search);
    if (params.limit) q.set("limit", String(params.limit));
    return request<{ emails: TriagedEmail[] }>(`/api/emails?${q.toString()}`);
  },

  toggleSave: (emailId: number, isSaved: boolean) =>
    request<{ email: TriagedEmail }>(`/api/emails/${emailId}/save`, {
      method: "POST",
      body: JSON.stringify({ is_saved: isSaved }),
    }),

  submitFeedback: (emailId: number, correctedTier: ImportanceTier, note = "") =>
    request<{ email: TriagedEmail }>(`/api/emails/${emailId}/feedback`, {
      method: "POST",
      body: JSON.stringify({
        corrected_tier: correctedTier,
        note,
        auto_create_sender_rule: true,
      }),
    }),

  listRules: () => request<{ rules: FilterRule[] }>("/api/rules"),

  createRule: (payload: {
    rule_type: FilterRule["rule_type"];
    pattern: string;
    score_delta: number;
    category_hint?: string | null;
    description?: string;
  }) =>
    request<{ rule: FilterRule }>("/api/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteRule: (ruleId: number) =>
    request<{ deleted: boolean }>(`/api/rules/${ruleId}`, { method: "DELETE" }),

  listFeedback: (limit = 12) =>
    request<{ feedback: FeedbackEvent[] }>(`/api/feedback?limit=${limit}`),

  clearFeedback: () =>
    request<{ cleared: number }>("/api/feedback", { method: "DELETE" }),

  updateSettings: (payload: Partial<EffectiveSettings>) =>
    request<HealthResponse>("/api/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  synthesizeSpeech: async (text: string, voice: string): Promise<Blob> => {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, voice, rate: "+4%" }),
    });
    if (!res.ok) {
      throw new Error(`TTS HTTP ${res.status}`);
    }
    return res.blob();
  },

  getCompanionBriefing: (name: string, refresh = false) =>
    request<import("../types").CompanionBriefingResponse>(
      `/api/companion/briefing?name=${encodeURIComponent(name)}&refresh=${refresh}`
    ),

  askCompanion: (question: string, name: string) =>
    request<import("../types").CompanionAskResponse>("/api/companion/ask", {
      method: "POST",
      body: JSON.stringify({ question, name }),
    }),
};

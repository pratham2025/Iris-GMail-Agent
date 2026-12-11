export type ImportanceTier = "CRITICAL" | "IMPORTANT" | "AI_SIGNAL" | "NOT_IMPORTANT";

export interface ActionItem {
  task: string;
  deadline: string | null;
}

export interface EmailAttachment {
  name: string;
  size?: string;
  mime_type?: string;
  local_path?: string;
}

export interface TriagedEmail {
  id: number;
  gmail_id: string;
  thread_id: string;
  sync_run_id: number | null;
  sender_name: string;
  sender_email: string;
  subject: string;
  received_at: string;
  snippet: string;
  body_text: string;
  body_html: string;
  attachments: EmailAttachment[];
  gmail_url: string;
  is_direct_to_me: boolean;
  has_unsubscribe: boolean;
  stage1_score: number;
  stage1_tags: string[];
  importance_tier: ImportanceTier;
  importance_score: number;
  category: string;
  tldr: string;
  action_items: ActionItem[];
  triage_reason: string;
  is_saved: boolean;
  user_override_tier: string | null;
  created_at: string;
}

export interface SyncDigest {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: "running" | "completed" | "needs_login" | "error";
  window_start: string | null;
  window_end: string | null;
  total_fetched: number;
  new_processed: number;
  critical_count: number;
  important_count: number;
  ai_signal_count: number;
  filtered_count: number;
  executive_summary: string;
  highlights: string[];
  error_message: string | null;
  emails: TriagedEmail[];
}

export interface FilterRule {
  id: number;
  rule_type: "vip_sender" | "block_sender" | "vip_domain" | "block_domain" | "keyword_boost";
  pattern: string;
  score_delta: number;
  category_hint: string | null;
  description: string;
  is_active: boolean;
  created_at: string;
}

export interface EffectiveSettings {
  ollama_model: string;
  ollama_num_ctx: number;
  ollama_temperature: number;
  sync_interval_hours: number;
  gmail_search_window_hours: number;
  max_emails_per_sync: number;
  headless_scrape: boolean;
  browser_channel: "chrome" | "msedge" | "chromium";
  enable_toast_notifications: boolean;
  toast_only_on_critical: boolean;
  auto_save_ai_signal: boolean;
  critical_threshold: number;
  important_threshold: number;
}

export interface FeedbackEvent {
  id: number;
  sender_email: string;
  subject: string;
  previous_tier: string;
  corrected_tier: string;
  note: string;
  created_at: string;
}

export interface HealthResponse {
  status: string;
  ollama: {
    reachable: boolean;
    active_model: string;
    model_available: boolean;
    installed_models: string[];
    error?: string;
  };
  sync_interval_hours: number;
  enable_toast_notifications: boolean;
  settings?: EffectiveSettings;
  ingestor_mode: string;
  next_run_at: string | null;
  sync_progress?: {
    running: boolean;
    phase: string;
    fetched: number;
    processed: number;
    total: number;
  };
  stats: {
    total_emails: number;
    critical_count: number;
    important_count: number;
    ai_signal_count: number;
    filtered_count: number;
    saved_count: number;
  };
  latest_sync: SyncDigest | null;
}

export interface CompanionVoiceOption {
  id: string;
  label: string;
}

export interface CompanionBriefingResponse {
  spoken_greeting: string;
  spoken_summary: string;
  time_of_day: string;
  user_name: string;
  sync_run_id: number | null;
  used_qwen: boolean;
  kokoro_ready: boolean;
  voices: CompanionVoiceOption[];
}

export interface CompanionAskResponse {
  answer: string;
  emails: TriagedEmail[];
  used_qwen: boolean;
}

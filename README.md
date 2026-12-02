<div align="center">

# ✦ Gmail AI — Local AI-Engineer Email Agent

**A privacy-first, local-LLM Gmail monitor, smart triage engine, 6-hour briefing generator, and Gmail-style web dashboard powered by Ollama (`qwen3.5:4b`) and Playwright.**

<p>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Ollama-qwen3.5%3A4b-0F172A?style=flat-square" alt="Ollama qwen3.5:4b" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-TypeScript%20%2B%20Tailwind-38BDF8?style=flat-square&logo=react&logoColor=white" alt="React + Tailwind" />
  <img src="https://img.shields.io/badge/SQLite-FTS5%20Search-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite FTS5" />
  <img src="https://img.shields.io/badge/Playwright-Browser%20Sync-2EAD33?style=flat-square" alt="Playwright" />
</p>

<p>
  <a href="#-ui-preview">UI Preview</a> ·
  <a href="SETUP.md">Full Setup Guide</a> ·
  <a href="#-architecture">Architecture</a> ·
  <a href="#-3-stage-ai-engineer-filtering">3-Stage Filter</a> ·
  <a href="#-ollama-model-recommendations">Ollama Models</a> ·
  <a href="#-cli--rest-api">CLI & API</a>
</p>

</div>

---

## Why This Exists

Standard inboxes mix production alerts, GitHub PR reviews, and interview invites together with cold sales outreach and marketing blasts. **Gmail AI** connects directly to your signed-in Gmail browser session every **6 hours**, triages new messages completely offline on your local GPU via **Ollama**, and gives you a familiar **Light-Mode Gmail interface** upgraded with built-in AI superpowers.

- **100% Local & Private** — Your emails are never sent to external LLM APIs. Everything runs locally on Ollama + SQLite.
- **Persistent Browser Session** — Signs in once via your installed Google Chrome (`./data/browser_profile`); no GCP OAuth app setup required.
- **6-Hour Automated Digests + Catch-Up** — APScheduler runs every 6 hours, catches up cleanly if your laptop slept, and deduplicates by `gmail_id`.
- **Windows Desktop Toast Alerts** — Pops native Windows 10/11 notifications via `winotify` for `CRITICAL` emails, 6-hour digests, and session-expiry warnings.
- **Adaptive Feedback Loop** — Marking any email *Important* or *Noise* in the UI automatically teaches Stage-1 sender rules and calibrates future Ollama prompts.

---

## 🖥 UI Preview

![Gmail AI Dashboard Preview](docs/gmail-ai-preview.svg)

| Surface | What You Get |
| :--- | :--- |
| **6-Hour AI Briefing Banner** | Collapsible Gemini-in-Gmail style summary card at the top of Inbox with past-run switcher and extracted highlights. |
| **Gmail Inbox & Tabs** | **Primary & Important**, **AI Radar**, and **Filtered Noise** tabs with Star-to-Save, priority badges (`CRIT 95`, `IMP 82`, `AI`), category labels, and hover actions. |
| **Thread Reader + AI Plan** | Click any email to open the Gmail thread view with an inline **AI Summary & Action Plan** card, deadline pills, and expandable **Filter Transparency** (`Why CRIT/IMP?`). |
| **FTS5 Search (`Ctrl+K`)** | Wide Gmail pill search bar backed by SQLite FTS5 full-text indexing across subjects, senders, TL;DRs, and bodies. |
| **Rules & Model Studio** | Switch Ollama models, adjust the 6-hour schedule, toggle Windows Toast alerts, and manage VIP/block/keyword rules. |

---

## 🏗 Architecture

```mermaid
flowchart LR
    Sched["6h Scheduler (APScheduler)\n+ Manual Sync CTA"] --> Ingest["Playwright Chrome Ingestor\n(./data/browser_profile)"]
    Ingest -->|"newer_than:1d + cutoff"| Dedupe["SQLite Deduplicator\n(gmail_id)"]
    Dedupe -->|Unseen Emails| S1["Stage 1: AI-Engineer Rules\n& Metadata Scorer"]
    S1 -->|"Heuristic Context"| S2["Stage 2: Ollama qwen3.5:4b\n(Strict JSON Schema)"]
    Feedback["Feedback Memory\n(VIP Rules + Few-Shot)"] --> S1
    Feedback --> S2
    S2 -->|"Triaged Emails"| S3["Stage 3: 6h Executive\nDigest Builder"]
    S2 --> DB[("SQLite + FTS5")]
    S3 --> DB
    DB --> API["FastAPI REST + Static UI\n(127.0.0.1:8000)"]
    S3 --> Toast["Windows Toast Alerts\n(winotify)"]
```

---

## 🧠 3-Stage AI-Engineer Filtering

Rather than a naive binary prompt, every email passes through a **3-stage hybrid pipeline**:

1. **Stage 1 — Deterministic Metadata & Heuristic Scorer (`rules_filter.py`)**
   - Pre-seeded with 23 AI-engineer rules (`incident`, `quota`, `rate limit`, `billing`, `api key`, `deployment failed`, `security alert`, `pull request`, `review requested`, `ci failed`, `interview`, `offer letter`, `arxiv`, `huggingface`, `tldr ai`, `the batch`, `import ai`, `latent space`, plus promo penalties).
   - Scores direct-to-me vs. `List-Unsubscribe` bulk signals and supports hard-blocking (`score_delta <= -80`).
2. **Stage 2 — Local Ollama Triage with Strict JSON Schema (`ollama_client.py`)**
   - Uses `ollama.AsyncClient.chat(..., format=TriageResult.model_json_schema())` with `think=False` and `num_ctx=4096` so `qwen3.5:4b` returns guaranteed schema-valid JSON without wasting VRAM.
   - Assigns an importance tier (`CRITICAL`, `IMPORTANT`, `AI_SIGNAL`, `NOT_IMPORTANT`), category (`eng_ops_alert`, `github_pr_ci`, `career_recruiting`, `ai_research_signal`, `direct_human`, `finance_account`, `promo_cold_outreach`, `other`), `tldr`, `action_items` with deadlines, and `triage_reason`.
   - Falls back gracefully to Stage-1 deterministic scoring if Ollama is temporarily offline.
3. **Stage 3 — Adaptive Feedback Loop (`repository.py`)**
   - One-click **Mark Important** or **Report Noise** logs a `feedback_events` record, creates/updates a learned `vip_sender` or `block_sender` rule, and injects your recent corrections as calibration examples into future Ollama prompts.

---

## 🤖 Ollama Model Recommendations

Tuned for **4 GB VRAM** laptops (e.g., NVIDIA RTX 3050 4GB) running asynchronous 6-hour background batches:

| Model Tag | VRAM (Q4) | Role & Strengths |
| :--- | :--- | :--- |
| **`qwen3.5:4b`** *(Default)* | ~3.3–3.8 GB | Best structured JSON schema adherence, crisp triage reasoning, and solid summarization inside 4 GB VRAM (`num_ctx=4096`). |
| **`llama3.2:3b`** | ~2.0–2.6 GB | Fastest option with ~1.5 GB extra VRAM headroom for longer 8K email threads without CPU spill. |
| **`gemma3:4b`** | ~3.6–4.0 GB | Strong natural-language prose for 6-hour executive digest summaries. |
| **`qwen3:8b`** / **`llama3.1:8b`** | ~5.0–5.5 GB | Higher reasoning depth (partially offloads to system RAM on 4 GB GPUs; viable for unattended 6-hour runs). |

---

## 📁 Project Structure

```text
Email-Agent/
├── README.md
├── SETUP.md                        # Step-by-step installation, Gmail login & troubleshooting guide
├── pyproject.toml                  # Python dependencies & pytest config
├── .env.example                    # Environment configuration template
├── docs/
│   └── gmail-ai-preview.svg        # Vector UI preview
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app factory, lifespan scheduler & static UI mount
│   │   ├── cli.py                  # CLI: login-gmail | sync-now | serve
│   │   ├── config.py               # Pydantic Settings
│   │   ├── db/
│   │   │   ├── database.py         # SQLite WAL schema, FTS5 triggers & seed rules
│   │   │   └── repository.py       # Persistence, FTS5 search, feedback & runtime settings
│   │   ├── ingestor/
│   │   │   ├── base.py             # BaseEmailIngestor, RawEmail & reply-chain cleaner
│   │   │   ├── gmail_playwright.py # Persistent Chrome Gmail scraper & native login helper
│   │   │   └── mock_ingestor.py    # Deterministic AI-engineer fixtures for offline testing
│   │   ├── pipeline/
│   │   │   ├── rules_filter.py     # Stage 1 heuristic scorer & fallback triage
│   │   │   ├── ollama_client.py    # Stage 2/3 Ollama structured-output client & health check
│   │   │   └── sync_orchestrator.py# End-to-end sync, dedup, triage, digest & toast dispatch
│   │   ├── notifications/
│   │   │   └── toast.py            # Windows Desktop Toast wrapper (winotify)
│   │   ├── scheduler/
│   │   │   └── jobs.py             # APScheduler 6-hour interval job
│   │   └── api/
│   │       └── routes.py           # FastAPI REST endpoints
│   └── tests/                      # Automated pytest suite
└── frontend/
    ├── package.json
    └── src/
        ├── App.tsx                 # Gmail Light Mode shell, pill search, sidebar & smart labels
        ├── api/client.ts           # Typed API client
        ├── types.ts
        ├── utils/formatting.tsx    # Tier pills, category labels, countdown & bold parser
        └── components/
            ├── GmailBriefingBanner.tsx
            ├── GmailThreadList.tsx
            ├── GmailThreadView.tsx
            └── SettingsRules.tsx
```

---

## ⚡ Quick Start

> For full step-by-step instructions, Windows tips, and troubleshooting, see **[SETUP.md](SETUP.md)**.

```powershell
# 1. Start Ollama and pull the default model
ollama serve
ollama pull qwen3.5:4b

# 2. Set up Python environment & Playwright
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
playwright install chromium

# 3. Build the Gmail AI frontend
npm --prefix frontend install
npm --prefix frontend run build

# 4. Sign into Gmail once (close the Chrome window after your inbox loads)
python -m app.cli login-gmail

# 5. Launch the dashboard & 6-hour scheduler
python -m app.cli serve
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** and click **Sync Mail**.

---

## 🛠 CLI & REST API

### CLI Commands

| Command | Description |
| :--- | :--- |
| `python -m app.cli login-gmail` | Opens native Google Chrome with `./data/browser_profile` for one-time Gmail sign-in. |
| `python -m app.cli sync-now` | Runs a single sync + Ollama triage cycle and prints JSON results. |
| `python -m app.cli sync-now --mock` | Runs a sync using deterministic AI-engineer sample emails (great for offline testing). |
| `python -m app.cli serve` | Starts FastAPI (`127.0.0.1:8000`), serves the built UI, and starts the 6-hour scheduler. |

### REST Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Ollama health, installed models, next 6h run timestamp, and stats. |
| `POST` | `/api/sync/trigger` | Triggers an immediate email sync + digest run. |
| `POST` | `/api/gmail/login` | Opens Chrome for Gmail re-authentication. |
| `GET` | `/api/digests` | Lists 6-hour `sync_runs` with executive briefings and nested emails. |
| `GET` | `/api/emails` | Queries emails (`tier`, `category`, `saved_only`, `search` via FTS5). |
| `POST` | `/api/emails/{id}/save` | Stars or unstars an email in the Saved Vault. |
| `POST` | `/api/emails/{id}/feedback` | Corrects tier (`IMPORTANT` / `NOT_IMPORTANT`) and teaches Stage-1 rules. |
| `GET` / `POST` / `DELETE` | `/api/rules` | Lists, creates, or removes Stage-1 filter rules. |
| `PATCH` | `/api/settings` | Updates `ollama_model`, `sync_interval_hours`, and `enable_toast_notifications`. |

---

## 🧪 Running Tests

```powershell
# Backend unit & integration tests
.\.venv\Scripts\pytest.exe backend/tests -v

# Frontend TypeScript check & production build
npm --prefix frontend run build
```

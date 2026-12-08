<div align="center">

# ✦ Iris — Local Email Triage & Digest Agent

**A privacy-first, local-LLM Gmail monitor, smart triage engine, 6-hour briefing generator, and Gmail-style desktop & web app powered by Ollama (`qwen3.5:4b`) and Playwright.**

<p>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Ollama-qwen3.5%3A4b-0F172A?style=flat-square" alt="Ollama qwen3.5:4b" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-TypeScript%20%2B%20Tailwind-38BDF8?style=flat-square&logo=react&logoColor=white" alt="React + Tailwind" />
  <img src="https://img.shields.io/badge/SQLite-FTS5%20Search-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite FTS5" />
  <img src="https://img.shields.io/badge/Playwright-Browser%20Sync-2EAD33?style=flat-square" alt="Playwright" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20%7C%20Web-0078D4?style=flat-square" alt="Windows 10/11 | Web" />
  <img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="MIT License" />
  <a href="https://buymeacoffee.com/pratham2025"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-pratham2025-FFDD00?style=flat-square&logo=buy-me-a-coffee&logoColor=black" alt="Buy Me a Coffee" /></a>
</p>

<p>
  <a href="#-ui-preview">UI Preview</a> ·
  <a href="#-run-247-as-a-windows-desktop-app">24/7 Tray App</a> ·
  <a href="SETUP.md">Full Setup Guide</a> ·
  <a href="#-architecture">Architecture</a> ·
  <a href="#-3-stage-filtering-pipeline">3-Stage Filter</a> ·
  <a href="#-ollama-model-recommendations">Ollama Models</a> ·
  <a href="#-cli--rest-api">CLI & API</a>
</p>

</div>

---

## Why This Exists

Standard inboxes mix production alerts, GitHub PR reviews, and interview invites together with cold sales outreach and marketing blasts. **Iris** connects directly to your signed-in Gmail browser session on a configurable schedule (every **6 hours** by default), triages new messages completely offline on your local GPU via **Ollama**, renders full HTML emails with cached attachments, and runs silently in your Windows system tray so you never miss what matters.

- **100% Local & Private** — Your emails and attachments stay on your machine (`./data/`). Everything runs locally on Ollama + SQLite.
- **Persistent Browser Session** — Signs in once via your installed Google Chrome (`./data/browser_profile`); no GCP OAuth app setup required.
- **24/7 Windows System Tray + Sleep/Wake Catch-Up** — Runs silently via `pythonw.exe` in the system tray, opens as a standalone Chrome/Edge app window, and catches up automatically when your laptop wakes from sleep.
- **Rich HTML Replica & Cached Attachments** — Sanitized HTML rendering inside an isolated iframe (`Rich Email` / `Plain Text` toggle) plus local attachment caching for instant inline preview and download.
- **Reliable Windows Desktop Alerts & Chime** — Registers a Windows `AppUserModelId` (`Iris`) for native WinRT toast notifications with `Mail` audio, with an automatic system-tray balloon + `winsound` chime fallback.
- **Adaptive Feedback Loop** — Marking any email *Important* or *Noise* in the UI automatically teaches Stage-1 sender rules and calibrates future Ollama prompts.

---

## 🖥 UI Preview

![Iris Dashboard Preview](docs/gmail-ai-preview.svg)

| Surface | What You Get |
| :--- | :--- |
| **6-Hour Briefing Banner** | Collapsible Gemini-in-Gmail style summary card at the top of Inbox with past-run switcher and extracted highlights. |
| **Compact Gmail Inbox & Tabs** | **Primary & Important**, **AI Radar**, and **Filtered Noise** tabs with left priority accent bars (`CRIT`, `IMP`, `AI`), `All` / `Critical` / `Actions` quick filters, attachment counts, and hover feedback actions. |
| **Rich Thread Reader & Attachments** | Sandboxed `Rich Email` HTML replica (with `Plain Text` toggle), inline attachment preview/download from local cache, **AI Summary & Action Plan** card with deadlines, and expandable **Filter Transparency** (`Why CRIT/IMP?`). |
| **FTS5 Search (`Ctrl+K`)** | Wide Gmail pill search bar backed by SQLite FTS5 full-text indexing across subjects, senders, TL;DRs, and bodies. |
| **Settings & Rules Studio** | Tune sync interval, lookback hours, max emails per sync, browser engine/headless mode, Ollama model/context/temperature, Critical/Important score thresholds, auto-star Radar digests, Windows notifications (`Send Test Toast`), and VIP/block/keyword rules. |

---

## 🏗 Architecture

```mermaid
flowchart LR
    Tray["Windows Tray Host\n(tray.py + Iris.lnk)"] --> Sched["APScheduler (6h + Sleep/Wake Catch-Up)"]
    Sched --> Ingest["Playwright Browser Ingestor\n(./data/browser_profile)"]
    Ingest -->|"HTML + Attachments"| Sanitize["HTML Sanitizer & Local Cache\n(./data/attachments)"]
    Ingest -->|"Unseen Emails"| Dedupe["SQLite Deduplicator\n(gmail_id)"]
    Dedupe --> S1["Stage 1: Heuristic Rules\n& Metadata Scorer"]
    S1 -->|"Heuristic Context"| S2["Stage 2: Ollama qwen3.5:4b\n(Strict JSON Schema)"]
    Feedback["Feedback Memory\n(VIP Rules + Few-Shot)"] --> S1
    Feedback --> S2
    S2 -->|"Triaged Emails"| S3["Stage 3: Executive\nDigest Builder"]
    Sanitize --> DB[("SQLite + FTS5")]
    S2 --> DB
    S3 --> DB
    DB --> API["FastAPI REST + React UI\n(127.0.0.1:8000)"]
    S3 --> Toast["Windows Notifications\n(WinRT Toast + Chime / Balloon Fallback)"]
```

---

## 🧠 3-Stage Filtering Pipeline

Rather than a naive binary prompt, every email passes through a **3-stage hybrid pipeline**:

1. **Stage 1 — Deterministic Metadata & Heuristic Scorer (`rules_filter.py`)**
   - Pre-seeded with engineering & priority rules (`incident`, `quota`, `rate limit`, `billing`, `api key`, `deployment failed`, `security alert`, `pull request`, `review requested`, `ci failed`, `interview`, `offer letter`, `arxiv`, `huggingface`, `tldr ai`, `the batch`, `import ai`, `latent space`, plus promo penalties).
   - Scores direct-to-me vs. `List-Unsubscribe` bulk signals and supports hard-blocking (`score_delta <= -80`).
2. **Stage 2 — Local Ollama Triage with Strict JSON Schema (`ollama_client.py`)**
   - Uses `ollama.AsyncClient.chat(..., format=TriageResult.model_json_schema())` with `think=False` and configurable `num_ctx` (default `4096`) so `qwen3.5:4b` returns guaranteed schema-valid JSON inside 4 GB VRAM.
   - Assigns an importance tier (`CRITICAL`, `IMPORTANT`, `AI_SIGNAL`, `NOT_IMPORTANT`), category (`eng_ops_alert`, `github_pr_ci`, `career_recruiting`, `ai_research_signal`, `direct_human`, `finance_account`, `promo_cold_outreach`, `other`), `tldr`, `action_items` with deadlines, and `triage_reason` against configurable Critical/Important thresholds.
   - Falls back gracefully to Stage-1 deterministic scoring if Ollama is temporarily offline.
3. **Stage 3 — Adaptive Feedback Loop (`repository.py`)**
   - One-click **Mark Important** or **Report Noise** logs a `feedback_events` record, creates/updates a learned `vip_sender` or `block_sender` rule, and injects recent corrections as calibration examples into future Ollama prompts.

---

## 🤖 Ollama Model Recommendations

Tuned for **4 GB VRAM** laptops running asynchronous background batches:

| Model Tag | VRAM (Q4) | Role & Strengths |
| :--- | :--- | :--- |
| **`qwen3.5:4b`** *(Default)* | ~3.3–3.8 GB | Best structured JSON schema adherence, crisp triage reasoning, and balanced summarization inside 4 GB VRAM (`num_ctx=4096`). |
| **`llama3.2:3b`** | ~2.0–2.6 GB | Fastest option with extra VRAM headroom for longer `8192`-context email threads. |
| **`gemma3:4b`** | ~3.6–4.0 GB | Strong natural-language prose for 6-hour executive digest summaries. |
| **`qwen3:8b`** / **`llama3.1:8b`** | ~5.0–5.5 GB | Higher reasoning depth (partially offloads to system RAM on 4 GB GPUs; viable for unattended background runs). |

---

## 📁 Project Structure

```text
Email-Agent/
├── README.md
├── SETUP.md                          # Full installation, Gmail login & troubleshooting guide
├── pyproject.toml                    # Python dependencies & pytest config
├── .env.example                      # Environment configuration template
├── docs/
│   └── gmail-ai-preview.svg          # Vector UI preview
├── scripts/
│   ├── install_autostart.ps1         # Registers Windows logon task, tray host, AUMID & Iris.lnk
│   └── uninstall_autostart.ps1       # Removes scheduled task & desktop/menu shortcuts
├── backend/
│   ├── app/
│   │   ├── main.py                   # FastAPI app factory, lifespan scheduler & static UI mount
│   │   ├── cli.py                    # CLI: login-gmail | sync-now | serve | tray | open | export-icon
│   │   ├── config.py                 # Pydantic Settings
│   │   ├── tray.py                   # Windows pystray host, Chrome --app launcher & Iris .ico generator
│   │   ├── db/
│   │   │   ├── database.py           # SQLite WAL schema, FTS5 triggers & seed rules
│   │   │   └── repository.py         # Persistence, FTS5 search, feedback & runtime settings
│   │   ├── ingestor/
│   │   │   ├── base.py               # BaseEmailIngestor, RawEmail, AttachmentMeta & cleaner
│   │   │   ├── gmail_playwright.py   # Persistent Chrome Gmail scraper, attachment downloader & login
│   │   │   ├── html_sanitizer.py     # Safe HTML email sanitizer for sandboxed iframe rendering
│   │   │   └── mock_ingestor.py      # Deterministic sample email fixtures for offline testing
│   │   ├── pipeline/
│   │   │   ├── rules_filter.py       # Stage 1 heuristic scorer & fallback triage
│   │   │   ├── ollama_client.py      # Stage 2/3 Ollama structured-output client & health check
│   │   │   └── sync_orchestrator.py  # End-to-end sync, dedup, triage, digest & toast dispatch
│   │   ├── notifications/
│   │   │   └── toast.py              # Windows AUMID toast + tray balloon & winsound chime fallback
│   │   ├── scheduler/
│   │   │   └── jobs.py               # APScheduler interval job + sleep/wake catch-up check
│   │   └── api/
│   │       └── routes.py             # FastAPI REST & attachment serving endpoints
│   └── tests/                        # Automated pytest suite
└── frontend/
    ├── package.json
    └── src/
        ├── App.tsx                   # Gmail Light Mode shell, pill search, sidebar & smart labels
        ├── api/client.ts             # Typed API client
        ├── types.ts
        ├── utils/formatting.tsx      # Tier pills, category labels, countdown & bold parser
        └── components/
            ├── EmailHtmlCanvas.tsx   # Sandboxed HTML email iframe renderer
            ├── GmailBriefingBanner.tsx
            ├── GmailThreadList.tsx
            ├── GmailThreadView.tsx
            ├── IrisLogo.tsx          # Custom Iris emblem SVG
            └── SettingsRules.tsx
```

---

## ⚡ Quick Start

> For step-by-step instructions, Windows tips, and troubleshooting, see **[SETUP.md](SETUP.md)**.

```powershell
# 1. Start Ollama and pull the default model
ollama serve
ollama pull qwen3.5:4b

# 2. Set up Python environment & Playwright
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
playwright install chromium

# 3. Build the Iris frontend
npm --prefix frontend install
npm --prefix frontend run build

# 4. Sign into Gmail once (close the Chrome window after your inbox loads)
python -m app.cli login-gmail

# 5. Launch the dashboard & scheduler (foreground mode)
python -m app.cli serve
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** and click **Sync Mail**.

---

## 🖥 Run 24/7 as a Windows Desktop App

To keep Iris running silently in the background across reboots and sleep/wake cycles (no terminal window required):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_autostart.ps1 -StartNow
```

This sets up:
- **System Tray Background Host (`pythonw.exe -m app.cli tray`)**: Registered in Windows Task Scheduler (`IrisEmailAgent`) to start at logon with tray actions (`Open Iris`, `Open in Browser`, `Sync Mail Now`, `Quit Iris`) and rotating logs at `data/iris.log`.
- **Desktop & Start Menu Shortcuts (`Iris.lnk`)**: Launches Iris in a dedicated Chrome/Edge `--app` window (closing the window leaves the tray host & scheduler active).
- **Windows Notification Identity**: Registers `HKCU:\Software\Classes\AppUserModelId\Iris` with `data\iris.ico` so desktop alerts and sounds trigger properly.

To uninstall auto-start and shortcuts later (preserving `./data/`):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall_autostart.ps1
```

---

## 🛠 CLI & REST API

### CLI Commands

| Command | Description |
| :--- | :--- |
| `python -m app.cli login-gmail` | Opens native Google Chrome with `./data/browser_profile` for one-time Gmail sign-in. |
| `python -m app.cli sync-now` | Runs a single sync + Ollama triage cycle and prints JSON results. |
| `python -m app.cli sync-now --mock` | Runs a sync using deterministic sample emails (great for offline testing). |
| `python -m app.cli serve` | Starts FastAPI (`127.0.0.1:8000`), serves the built UI, and starts the scheduler. |
| `python -m app.cli tray` | Runs Iris silently in the Windows system tray alongside FastAPI + scheduler. |
| `python -m app.cli open` | Ensures the background tray host is running and opens the Iris app window. |
| `python -m app.cli export-icon` | Exports the multi-resolution Iris emblem to `data/iris.ico`. |

### REST Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Ollama health, installed models, effective settings, next run timestamp, sync progress, and stats. |
| `POST` | `/api/sync/trigger` | Triggers an immediate email sync + digest run. |
| `POST` | `/api/notifications/test` | Sends a synchronous Windows Desktop Toast / fallback chime check. |
| `POST` | `/api/gmail/login` | Opens Chrome for Gmail re-authentication. |
| `GET` | `/api/digests` | Lists sync runs with executive briefings and nested emails. |
| `GET` | `/api/emails` | Queries emails (`tier`, `category`, `saved_only`, `search` via FTS5). |
| `GET` | `/api/emails/{email_id}/attachments/{att_index}` | Serves cached local email attachments inline or as a download (`?download=1`). |
| `POST` | `/api/emails/{email_id}/save` | Stars or unstars an email in the Saved Vault. |
| `POST` | `/api/emails/{email_id}/feedback` | Corrects tier (`IMPORTANT` / `NOT_IMPORTANT`) and teaches Stage-1 rules. |
| `GET` / `POST` / `DELETE` | `/api/rules` | Lists, creates, or removes Stage-1 filter rules. |
| `GET` / `DELETE` | `/api/feedback` | Lists or clears stored feedback calibration examples. |
| `PATCH` | `/api/settings` | Updates runtime settings (Ollama model/ctx/temp, schedule, thresholds, browser, toast options). |

---

## 🧪 Running Tests

```powershell
# Backend unit & integration tests
.\.venv\Scripts\pytest.exe backend/tests -v

# Frontend TypeScript check & production build
npm --prefix frontend run build
```

> **Platform note:** The core FastAPI dashboard, Playwright Gmail ingestor, and `serve` / `sync-now` commands run cross-platform, while the system tray host (`tray`), native desktop toasts, and `scripts/install_autostart.ps1` target **Windows 10/11**.

---

## 🤝 Contributing & License

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE).

---

## ☕ Support

If Iris saves you time and keeps your inbox noise-free, consider supporting its development:

<a href="https://buymeacoffee.com/pratham2025" target="_blank">
  <img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="42" />
</a>

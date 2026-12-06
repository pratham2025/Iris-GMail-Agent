# Setup & Installation Guide — Iris (AI Email Agent)

This guide walks you through setting up **Iris** on Windows from scratch, connecting your Gmail browser session, configuring Ollama (`qwen3.5:4b`), and troubleshooting common issues.

---

## 1. Prerequisites

Ensure the following tools are installed on your machine:

| Requirement | Recommended Version | Check Command |
| :--- | :--- | :--- |
| **Python** | `3.11+` | `python --version` |
| **Node.js & npm** | `18+` (tested on `v22`) | `node --version` & `npm --version` |
| **Ollama** | Latest | `ollama --version` |
| **Google Chrome** | Latest | Installed at `C:\Program Files\Google\Chrome\Application\chrome.exe` |

---

## 2. Set Up Ollama & Pull the Model

1. Start the Ollama background daemon (if not already running in your system tray):
   ```powershell
   ollama serve
   ```
2. Pull the default model optimized for **4 GB VRAM** laptops:
   ```powershell
   ollama pull qwen3.5:4b
   ```
3. *(Optional)* Pull lightweight alternative models you can switch between in the UI:
   ```powershell
   ollama pull llama3.2:3b   # Fastest with extra VRAM headroom for long threads
   ollama pull gemma3:4b     # Great natural-language digest prose
   ```
4. Verify installed models:
   ```powershell
   ollama list
   ```

---

## 3. Install Backend Dependencies

From the project root (`e:\PROJECTS\Email-Agent`):

```powershell
# Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install the package and dev/test dependencies
pip install -e ".[dev]"

# Install Playwright browser binaries
playwright install chromium
```

> **Note:** On Windows PowerShell, if script execution is restricted when activating `.venv`, run:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
> or invoke Python directly via `.\.venv\Scripts\python.exe`.

---

## 4. Build the Frontend Dashboard

Install Node dependencies and build the static React + Tailwind bundle served by FastAPI:

```powershell
npm --prefix frontend install
npm --prefix frontend run build
```

This generates `frontend/dist/`, which FastAPI mounts automatically at `http://127.0.0.1:8000`.

*(For active frontend development with hot reload on port `5173`, run `npm --prefix frontend run dev` alongside `python -m app.cli serve`.)*

---

## 5. Configure Environment Variables (Optional)

Copy `.env.example` to `.env` if you want to customize defaults:

```powershell
Copy-Item .env.example .env
```

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama API endpoint. |
| `OLLAMA_MODEL` | `qwen3.5:4b` | Default Ollama model tag (can also be changed in UI Settings). |
| `OLLAMA_NUM_CTX` | `4096` | Context window size (`4096` keeps `qwen3.5:4b` inside 4 GB VRAM). |
| `OLLAMA_TEMPERATURE` | `0.1` | Low temperature for deterministic structured JSON classification. |
| `SYNC_INTERVAL_HOURS` | `6.0` | Scheduled background sync frequency in hours. |
| `GMAIL_SEARCH_WINDOW_HOURS` | `24` | Lookback window for Gmail search (SQLite deduplicates already-seen emails). |
| `MAX_EMAILS_PER_SYNC` | `40` | Safety cap on emails extracted per sync run. |
| `INGESTOR_MODE` | `playwright` | `playwright` for live Gmail or `mock` for sample AI-engineer fixtures. |
| `HEADLESS_SCRAPE` | `true` | Run background sync scrapes invisibly (`false` to watch the browser). |
| `BROWSER_CHANNEL` | `chrome` | Uses installed Google Chrome with isolated `./data/browser_profile`. |
| `ENABLE_TOAST_NOTIFICATIONS` | `true` | Show Windows 10/11 Desktop Toasts on digests and critical alerts. |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Dashboard server bind address and port. |

---

## 6. Connect Your Gmail Session (One-Time Login)

Google blocks sign-ins from automated test browsers, so `login-gmail` launches your **real installed Google Chrome** with an isolated agent profile (`./data/browser_profile`):

```powershell
.\.venv\Scripts\python.exe -m app.cli login-gmail
```

1. A dedicated Google Chrome window opens to Gmail.
2. Sign into your Google account until your inbox loads completely.
3. **Close that Chrome window** so the session cookies are flushed to disk and the profile lock is released.

> Your regular Chrome profile is never touched or locked.

---

## 7. Run the Agent & Verify

### Start the Dashboard & 6-Hour Scheduler
```powershell
.\.venv\Scripts\python.exe -m app.cli serve
```
Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser and click **Sync Mail** in the top-left rail.

### Run a One-Off Sync from CLI
```powershell
# Live Gmail sync
.\.venv\Scripts\python.exe -m app.cli sync-now

# Offline smoke test with mock AI-engineer emails
.\.venv\Scripts\python.exe -m app.cli sync-now --mock
```

### Run the Automated Test Suite
```powershell
.\.venv\Scripts\pytest.exe backend/tests -v
```

---

## 8. Run 24/7 Like a Desktop App (Windows Auto-Start + Tray)

Run the one-time installer script to register **Iris** as a silent background app at Windows logon (with a system tray icon and a standalone **Iris** Desktop shortcut):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_autostart.ps1 -StartNow
```

What this sets up:
- **Silent System Tray App (`pythonw.exe -m app.cli tray`)**: Starts automatically when you sign into Windows (`IrisEmailAgent` Task Scheduler job) with a tray icon next to the clock (`Open Iris`, `Open in Browser`, `Sync Mail Now`, `Quit Iris`).
- **Desktop & Start Menu Shortcuts (`Iris.lnk`)**: Opens Iris in a standalone app window (no address bar/tabs); closing the window leaves the 6-hour agent alive in the tray.
- **Sleep / Wake Recovery**: If your laptop sleeps past a 6-hour interval, Iris automatically runs a catch-up sync as soon as it wakes.
- **Logs**: Background logs are written to `data/iris.log`.

To remove auto-start and shortcuts later:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall_autostart.ps1
```

---

## 9. Troubleshooting

### "Couldn't sign you in — This browser or app may not be secure"
- Make sure you sign in via `python -m app.cli login-gmail` (or the **Key** icon in the dashboard header), which launches native Google Chrome (`BROWSER_CHANNEL=chrome`) rather than Playwright's bundled Chromium.
- Ensure Google Chrome is installed at `C:\Program Files\Google\Chrome\Application\chrome.exe`.

### "The agent's Gmail browser profile is currently open"
- You left the agent's Gmail login Chrome window open. Close that Chrome window and click **Sync Mail** again.

### Ollama shows a red dot or "(pull model!)"
- Verify Ollama is running (`ollama serve`) on `http://localhost:11434`.
- Confirm `qwen3.5:4b` is pulled (`ollama pull qwen3.5:4b`).
- Note: If Ollama is temporarily offline during a sync, emails are still captured and scored using Stage-1 deterministic rules as a fallback.

### Dashboard shows `needs_login`
- Google occasionally expires long-lived cookies or requests re-verification. Click the **Key** icon in the top-right header (or run `python -m app.cli login-gmail`), sign in again, close that Chrome window, and click **Sync Mail**.

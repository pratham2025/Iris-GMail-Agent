# AI Engineer Email Agent

Local-first Gmail monitoring, filtering, and 6-hour digest dashboard built with **Playwright**, **Ollama (`qwen3.5:4b`)**, **FastAPI**, **SQLite FTS5**, and **React + Tailwind CSS**.

## Features
- **Persistent Browser Gmail Ingestion**: Uses a dedicated Playwright browser profile (`./data/browser_profile`). Sign in once and reuse your session cleanly.
- **3-Stage AI-Engineer Filter**:
  1. Deterministic metadata & AI-engineer keyword rules (GitHub PRs/CI, GPU/API billing alerts, arXiv/Hugging Face, interviews).
  2. Local Ollama `qwen3.5:4b` triage with strict Pydantic JSON Schema outputs (`CRITICAL`, `IMPORTANT`, `AI_SIGNAL`, `NOT_IMPORTANT`).
  3. Adaptive feedback loop from your dashboard corrections (`Important` / `Not Important` / `Save`).
- **6-Hour Scheduled Digests + Windows Toast Notifications**: APScheduler runs every 6 hours, catches up after sleep without duplicates, and notifies you via Windows Desktop Toasts.
- **Local Web Dashboard**: View 6-hour executive digests, searchable Important & Saved Vault, AI Signal Radar, Filtered Audit Log, and Filter Rules/Settings.

## Quick Start

1. **Pull the Ollama model & ensure Ollama is running**:
   ```powershell
   ollama pull qwen3.5:4b
   ollama serve
   ```
2. **Install Python dependencies & Playwright browser**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   playwright install chromium
   ```
3. **Build the frontend**:
   ```powershell
   cd frontend
   npm install
   npm run build
   cd ..
   ```
4. **Sign into Gmail once** (opens a dedicated browser window):
   ```powershell
   python -m app.cli login-gmail
   ```
5. **Start the agent & dashboard**:
   ```powershell
   python -m app.cli serve
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

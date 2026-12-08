# Contributing to Iris

Thanks for your interest in contributing to **Iris**!

## Local Development Setup

1. Clone the repository and create a Python 3.11+ virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   playwright install chromium
   ```
2. Install frontend dependencies:
   ```powershell
   npm --prefix frontend install
   ```
3. Run offline smoke tests without a Gmail account using mock fixtures:
   ```powershell
   python -m app.cli sync-now --mock
   ```
4. For active UI development with hot reload, run both the backend API (`python -m app.cli serve`) and Vite dev server (`npm --prefix frontend run dev`).

## Before Opening a Pull Request

Ensure both the backend test suite and frontend TypeScript/production build pass:

```powershell
pytest backend/tests -v
npm --prefix frontend run build
```

Never commit anything inside `data/`, `.env`, browser profiles, or personal email samples.

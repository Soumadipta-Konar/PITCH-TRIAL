# PitchTrial

> **Don't ask AI for validation. Fight for it.**  
> *Simulation only — all investments, equity, and negotiations in PitchTrial are simulated and do not constitute financial advice.*

## Prerequisites

- Python 3.11+ (tested on Python 3.14.3)
- Node.js 20+ and npm (tested on Node v24.14.1)
- Git

## Setup from Scratch

```powershell
# 1. Copy environment template (never commit .env)
Copy-Item .env.example .env

# 2. Backend virtual environment & dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -e "backend[dev]"

# 3. Frontend dependencies
Push-Location frontend
npm.cmd install
Pop-Location
```

## Run Locally

```powershell
# Start both FastAPI (port 8000) and Next.js (port 3000)
powershell -ExecutionPolicy Bypass -File scripts/dev.ps1
```

Or run separately:
- Backend: `cd backend; .\.venv\Scripts\uvicorn.exe pitchtrial.api.app:app --reload --port 8000`
- Frontend: `cd frontend; npm.cmd run dev`

## Run Tests, Linting & Secret Scan

```powershell
# Backend tests
backend\.venv\Scripts\python.exe -m pytest backend/tests

# Backend lint & type check
backend\.venv\Scripts\ruff.exe check backend
backend\.venv\Scripts\mypy.exe backend/pitchtrial

# Frontend tests, lint & type check
Push-Location frontend
npm.cmd test
npm.cmd run lint
npm.cmd run typecheck
Pop-Location

# Secret scan
backend\.venv\Scripts\python.exe scripts/check_secrets.py
```

# OpenScore AI

OpenScore AI reads hand-written sheets, reviews them with LLM APIs in several
stages, and exports the result in different machine-readable formats.

> **Status:** early skeleton. The kind of sheets, the review stages, the LLM
> providers and the export formats are still to be defined in the spec.

## How it is meant to work

1. **Ingest:** upload a scan or photo of a hand-written sheet.
2. **Review:** pass the sheet through several LLM review stages (for example
   transcription, validation, correction). *The exact stages are a placeholder
   until the spec is written.*
3. **Export:** write the reviewed result to one or more machine-readable
   formats. *Which formats is still open.*

## Repository layout

```
openscore-ai/
├── backend/    Python API (FastAPI)
│   ├── app/    application code
│   └── tests/  pytest tests
└── frontend/   web UI (React + TypeScript, built with Vite)
```

FastAPI and React + Vite are a starting choice for the skeleton and can be
swapped once the spec is settled.

## Contributing

All code follows the rules in [CLAUDE.md](CLAUDE.md) (summary) and
[docs/conventions.md](docs/conventions.md) (full text).

## Getting started

### Backend

Requires Python 3.12 or newer.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
uvicorn app.main:app --reload    # http://localhost:8000
pytest                           # run tests
```

Health check: `GET http://localhost:8000/api/health` returns `{"status": "ok"}`.

### Frontend

Requires Node.js 20 or newer.

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

During development, Vite forwards requests under `/api` to the backend on
port 8000, so start both to see the backend status on the page.

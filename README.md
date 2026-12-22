# OpenScore AI

OpenScore AI reads hand-written sheets, reviews them with LLM APIs in several
stages, and exports the result in different machine-readable formats.

> **Status:** early skeleton. The design lives in the layered spec diagrams
> under [docs/spec](docs/spec/README.md).

## How it is meant to work

1. **Ingest:** upload a scan or photo of a hand-written sheet.
2. **Review:** pass the sheet through several LLM review stages (for example
   transcription, validation, correction). *The exact stages are a placeholder
   until the spec is written.*
3. **Export:** write the reviewed result to one or more machine-readable
   formats. *Which formats is still open.*

How the code works today, step by step with links to the code, is in the
[code wiki](docs/wiki/README.md).

## Repository layout

```
openscore-ai/
├── docker-compose.yml  runs the whole app in Docker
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

## Run with Docker

Requires Docker with Compose v2.24 or newer.

```bash
cp .env.example .env             # then put your OpenAI API key into .env
docker compose up -d --build     # http://localhost:8080
docker compose logs -f worker    # follow the job worker
docker compose down              # stop; the data volume stays
```

Four containers start from `docker-compose.yml`:

- `migrate` brings the database schema up to date and exits. The others wait for it.
- `api` runs the backend API. It is not published on the host.
- `worker` runs the jobs. On `docker compose stop` it finishes the current job if it
  can within 2 minutes; otherwise it is stopped and the job is recovered on the next start.
  Without an API key it still runs, but every page that needs a new AI call fails with
  "request rejected" (stored results are still used).
- `web` serves the frontend on port 8080 and forwards `/api` to `api`. It refuses
  requests more than 1 MB above `OPENSCORE_MAX_UPLOAD_BYTES`.

The SQLite database and the stored PDFs and page images live in the volume
`openscore-ai_openscore-data`; `docker compose down --volumes` deletes them.
Backend settings from [backend/.env.example](backend/.env.example) can be added
to `.env` as well.

## Getting started

### Backend

Requires Python 3.12 or newer.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head             # create or migrate the database
uvicorn app.main:app --reload    # http://localhost:8000
python -m app.worker_main        # job worker, in a second terminal
pytest                           # run tests
```

The API stores uploads and creates jobs; the worker picks them up from the
database and runs the pipeline. Stop the worker with Ctrl+C: it finishes the
current job first.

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

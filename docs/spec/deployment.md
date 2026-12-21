# Deployment

[Back to overview](README.md) · Details: [jobs and storage module](modules/jobs-and-storage.md)

> **Provisional.** Choices here get an ADR once the open questions are answered.

```mermaid
flowchart LR
    browser([Browser])
    subgraph docker[Docker host]
        web[Web container<br/>frontend files,<br/>forwards /api]
        migrate[Migration step<br/>runs once at start]
        api[Backend API<br/>FastAPI]
        worker[Job worker<br/>runs the pipeline]
        db[(Database<br/>jobs, score versions,<br/>decisions, stored AI results)]
        storage[(File storage<br/>PDFs, page images)]
    end
    ai[(AI provider)]

    browser --> web
    web -- "/api/v1" --> api
    migrate --> db
    api --> db
    api --> storage
    api -- "queues job" --> worker
    worker --> db
    worker --> storage
    worker --> ai
```

- **The pipeline runs in a worker, not in the request.** AI calls take seconds
  to minutes per page. The API creates a job and the browser polls its status.
- **One AI API key** in `.env` (`OPENSCORE_OPENAI_API_KEY`), read from
  environment variables, never from code. No accounts for now: private use
  only. Without a key the worker still starts and logs one warning: it
  prepares pages and reuses stored AI results, and every page that needs a new
  call fails with `request_rejected` ("No OpenAI API key is configured."), so
  it can be retried once a key is set.
- **Sheet contents are never logged.**
- **Only the web container is published.** It serves the frontend, forwards
  `/api` to the API and refuses requests more than 1 MB above the upload limit before
  the API sees them. A one-off migration step brings the database schema up to
  date before the API and the worker start. How to run it: the
  [root README](../../README.md#run-with-docker).

The v1 choices (SQLite, a queue in the jobs table, files in a Docker volume)
are in the [jobs and storage module](modules/jobs-and-storage.md#decisions-each-gets-a-short-adr).

## Open

- Accounts and per-user limits, once others use it.

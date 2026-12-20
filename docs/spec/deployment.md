# Deployment

[Back to overview](README.md) · Details: [jobs and storage module](modules/jobs-and-storage.md)

> **Provisional.** Choices here get an ADR once the open questions are answered.

```mermaid
flowchart LR
    browser([Browser])
    subgraph docker[Docker host]
        web[Frontend<br/>static files]
        api[Backend API<br/>FastAPI]
        worker[Job worker<br/>runs the pipeline]
        db[(Database<br/>jobs, score versions,<br/>decisions, stored AI results)]
        storage[(File storage<br/>PDFs, page images)]
    end
    ai[(AI provider)]

    browser --> web
    browser -- "/api/v1" --> api
    api --> db
    api --> storage
    api -- "queues job" --> worker
    worker --> db
    worker --> storage
    worker --> ai
```

- **The pipeline runs in a worker, not in the request.** AI calls take seconds
  to minutes per page. The API creates a job and the browser polls its status.
- **One AI API key** in `.env`, read from environment variables, never from
  code. No accounts for now: private use only.
- **Sheet contents are never logged.**

The v1 choices (SQLite, a queue in the jobs table, files in a Docker volume)
are in the [jobs and storage module](modules/jobs-and-storage.md#decisions-each-gets-a-short-adr).

## Open

- Accounts and per-user limits, once others use it.

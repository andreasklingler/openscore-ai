# 1. Upload, processes and job states

[Back to the overview](README.md) · Spec: [upload](../spec/stages/1-upload.md), [jobs and storage](../spec/modules/jobs-and-storage.md)

## The running parts

```mermaid
flowchart LR
    browser[Browser] --> api[API process]
    api --> db[(Database and files)]
    worker[Worker process] --> db
    worker --> ai[AI provider]
```

The API and the worker never call each other. The API writes a job into the database, and the
worker polls the database for work. [docker-compose.yml](../../docker-compose.yml) runs them as
separate containers (plus `migrate`, which updates the database schema once, and `web`, which
serves the frontend).

| Process | Entry point | Wires together |
|---|---|---|
| API | [`create_app`](../../backend/app/main.py) | [`create_services`](../../backend/app/main.py) builds the services; routers live in [app/api](../../backend/app/api) |
| Worker | [`run_worker`](../../backend/app/worker_main.py) | [`JobWorker`](../../backend/app/services/worker/worker.py) with its dependencies |

Settings for both come from [`AppSettings`](../../backend/app/core/config.py) (environment
variables with the prefix `OPENSCORE_`, or `.env`).

## Upload

```mermaid
flowchart LR
    post[POST /api/v1/jobs] --> check[Check size and page count]
    check --> row[Create job row: uploaded]
    row --> store[Save PDF by its hash, commit]
```

- In: the PDF bytes, the file name and the "check parts first" flag
  ([`create_jobs_router`](../../backend/app/api/uploads/jobs.py)).
- [`JobService.create_job_from_upload`](../../backend/app/services/jobs/job_service.py) checks the
  limits (50 MB and 50 pages by default) with
  [`check_uploaded_pdf`](../../backend/app/services/common/upload_checks.py), which also rejects files
  that are not PDFs and pages that are too large to render. Part sheets
  ([`PartSheetService`](../../backend/app/services/part_sheets/part_sheet_service.py)) pass the same check.
- Out: a [`Job`](../../backend/app/domain/jobs/job.py) in state `uploaded`, and the PDF in the
  [`FileStore`](../../backend/app/storage/engine/file_store.py), named by its SHA-256.

## Job states

The states are [`JobState`](../../backend/app/domain/jobs/job.py).

```mermaid
stateDiagram-v2
    [*] --> uploaded
    uploaded --> preparing
    preparing --> surveying
    surveying --> awaiting_choice: check parts first
    surveying --> transcribing
    awaiting_choice --> transcribing: user confirmed
    transcribing --> ready_for_review
    ready_for_review --> retrying_page
    retrying_page --> ready_for_review
```

`preparing`, `surveying` and `transcribing` can also end in `failed`, with a
[`JobFailureReason`](../../backend/app/domain/jobs/job.py). A single unreadable page does not fail
the job; it gets a [`PageStatus`](../../backend/app/domain/jobs/job.py) of `failed`.

## How the worker picks work

[`JobWorker.run_next_work`](../../backend/app/services/worker/worker.py) takes one piece of work at a
time, in this order:

1. A queued page retry ([page 5](5-review.md#page-retry)), because the user is waiting.
2. A job whose parts the user just confirmed: read it.
3. A waiting part sheet of a job that has its score: read it with [`PartSheetReader`](../../backend/app/services/part_sheets/part_sheet_reading.py).
4. A matched part sheet to check against the score ([page 5](5-review.md#part-sheets-matched-later)): [`PartSheetChecker`](../../backend/app/services/part_sheets/part_sheet_checking.py).
5. The oldest uploaded job: prepare, survey, then read or wait.

Claiming is a database update in
[`JobRepository`](../../backend/app/storage/repositories/job_repository.py) (part sheets:
[`PartSheetRepository`](../../backend/app/storage/repositories/part_sheet_repository.py)), so work is claimed once.

**Errors.** An unreadable PDF fails the job with `pdf_unreadable`; any other unexpected error
with `internal_error`. Only the error type is logged, never the message, because it could
contain sheet contents.

**Crashes.** At start, [`JobWorker.recover_interrupted_jobs`](../../backend/app/services/worker/worker.py)
puts half-done jobs back to `uploaded`, half-done retries back into the queue and half-read part
sheets back to `uploaded`. After two
recoveries the job or page fails instead. What the AI answered before the crash is stored and not paid again.

## Overnight reading

With `OPENSCORE_OVERNIGHT_READING_ENABLED` (off) an upload can ask to be read overnight, at the
AI provider's cheaper delayed price. Such a job always pauses for the user to check the parts,
so the first look stays prompt. [worker_main.py](../../backend/app/worker_main.py) then runs a
second thread, the overnight lane: it only reads these confirmed jobs, through
[`DelayedLlmClient`](../../backend/app/llm/calls/delayed_client.py) (eight hour window), so
they do not hold up other work. The PC has to stay on. A job cut off by a restart is read again
and its open requests are sent anew. The shown AI cost uses the normal prices.
